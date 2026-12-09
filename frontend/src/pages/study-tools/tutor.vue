<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import { goBackFrom } from '../../utils/nav'
import { useUserStore } from '../../stores/user'
import type { LearningGraphNode, TutorSession } from '../../types/api'

/** 辅导缓存：按「用户 + 知识点」隔离，保存会话、草稿与来源页。 */
interface TutorCache {
  session: TutorSession | null
  draft: string
  from: string
}

/** 最近一次会话指针：按「用户 + 课程」记录，用于从工具箱二次进入时自动续聊。 */
interface LastTutor {
  sessionId: number
  knowledgeId: number
  title: string
}

const user = useUserStore()
const courseId = ref(0)
const knowledgeId = ref(0)
const from = ref('')
const graphNodes = ref<LearningGraphNode[]>([])
const session = ref<TutorSession | null>(null)
const draft = ref('')
const loading = ref(true)
const sending = ref(false)
const creating = ref(false)

const knowledgeNodes = computed(() => graphNodes.value.filter((node) => node.knowledge_point_id))

/**
 * 会话缓存键：只按「用户 + 知识点」隔离。
 * 知识点 ID 全局唯一，不再掺 courseId——否则从图谱进入（带 courseId）与
 * 从工具箱进入（不带 courseId）会命中两套不同的缓存，对话看起来就“丢了”。
 */
function cacheKey(id: number): string {
  return `tutor_cache:${user.nickname || 'anon'}:${id}`
}

/** 课程维度的「最近会话」指针键。 */
function lastKey(): string {
  return `tutor_last:${user.nickname || 'anon'}:${courseId.value || 0}`
}

function readCache(id: number): TutorCache | null {
  try {
    const raw = uni.getStorageSync(cacheKey(id))
    if (!raw) return null
    const parsed = typeof raw === 'string' ? JSON.parse(raw) : raw
    if (!parsed || typeof parsed !== 'object') return null
    return parsed as TutorCache
  } catch (e) {
    return null
  }
}

function readLast(): LastTutor | null {
  try {
    const raw = uni.getStorageSync(lastKey())
    if (!raw) return null
    const parsed = typeof raw === 'string' ? JSON.parse(raw) : raw
    return parsed && parsed.sessionId ? (parsed as LastTutor) : null
  } catch (e) {
    return null
  }
}

/** 记录当前会话为课程维度的“最近一次”，供下次进入自动续聊。 */
function rememberLast(): void {
  const current = session.value
  if (!current?.id) return
  try {
    const last: LastTutor = {
      sessionId: current.id,
      knowledgeId: current.knowledge_point_id,
      title: current.knowledge_title
    }
    uni.setStorageSync(lastKey(), JSON.stringify(last))
  } catch (e) {
    /* 写入失败不影响当前会话 */
  }
}

function writeCache(): void {
  // 会话为空时不再回写，避免把已缓存的会话覆盖成 null（原有丢失原因之一）
  const id = session.value?.knowledge_point_id || knowledgeId.value
  if (!id) return
  try {
    const cache: TutorCache = { session: session.value, draft: draft.value, from: from.value }
    uni.setStorageSync(cacheKey(id), JSON.stringify(cache))
  } catch (e) {
    /* 缓存写入失败不影响当前会话 */
  }
}

/** 草稿随输入落缓存，返回或重进页面时可直接续写。 */
watch(draft, () => writeCache())

async function loadGraph(): Promise<void> {
  if (knowledgeId.value) {
    const cached = readCache(knowledgeId.value)
    if (cached) {
      session.value = cached.session
      draft.value = cached.draft || ''
      // 本次进入携带的来源优先，避免缓存把返回目标固定在旧页面
      if (!from.value && cached.from) from.value = cached.from
    }
  }
  try {
    if (courseId.value) {
      const graph = await studyApi.graph(courseId.value)
      graphNodes.value = graph.nodes
    }
    if (session.value?.id) {
      // 缓存命中后向服务端校准一次，避免展示过期消息
      try {
        session.value = await studyApi.tutorSession(session.value.id)
        writeCache()
        rememberLast()
      } catch (e) {
        /* 服务端会话失效时保留缓存会话，下次发送失败再提示 */
      }
    } else if (knowledgeId.value) {
      // 服务端默认复用该知识点最近一次会话，本地缓存丢了也能续上
      await createSession(knowledgeId.value)
    } else if (courseId.value) {
      // 从工具箱进入（只有 courseId）：直接续上这门课最近一次讨论
      await restoreLastSession()
    }
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

/** 无 knowledgeId 时，用课程维度的“最近会话”指针恢复上次对话。 */
async function restoreLastSession(): Promise<void> {
  const last = readLast()
  if (!last?.sessionId) return
  try {
    const restored = await studyApi.tutorSession(last.sessionId)
    session.value = restored
    knowledgeId.value = restored.knowledge_point_id
    draft.value = readCache(restored.knowledge_point_id)?.draft || ''
    writeCache()
  } catch (e) {
    // 会话已不可用（被删除或权限变化）：清掉指针，回到知识点列表
    session.value = null
    try {
      uni.removeStorageSync(lastKey())
    } catch (err) {
      /* 清理失败不影响列表展示 */
    }
  }
}

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  knowledgeId.value = Number(options.knowledgeId) || 0
  from.value = options.from || ''
  user.restore()
  if (!courseId.value && !knowledgeId.value) {
    uni.showToast({ title: '请从课程中选择一个知识点', icon: 'none' })
    loading.value = false
    return
  }
  loadGraph()
})

/**
 * 打开某个知识点的辅导会话。
 * forceNew=false 时后端会复用该知识点最近的会话（退出再进来不会换新会话）；
 * forceNew=true 用于“重新开始”。
 */
async function createSession(id: number, forceNew = false): Promise<void> {
  if (!id || creating.value) return
  creating.value = true
  knowledgeId.value = id
  try {
    session.value = await studyApi.createTutorSession(id, { forceNew })
    writeCache()
    rememberLast()
  } catch (e) {
    /* 请求层已提示；保留当前列表，方便重试 */
  } finally {
    creating.value = false
  }
}

/** 重新开始：新建一段对话，旧记录仍留在服务端。 */
function restart(): void {
  if (!knowledgeId.value) return
  uni.showModal({
    title: '重新开始',
    content: '会新建一段对话。之前的记录仍保存在服务端，不会删除。',
    confirmText: '开始',
    success: (res) => {
      if (res.confirm) void createSession(knowledgeId.value, true)
    }
  })
}

/** 切回知识点列表，但不删除任何历史会话。 */
async function switchTopic(): Promise<void> {
  session.value = null
  knowledgeId.value = 0
  draft.value = ''
  if (!knowledgeNodes.value.length && courseId.value) {
    try {
      const graph = await studyApi.graph(courseId.value)
      graphNodes.value = graph.nodes
    } catch (e) {
      /* 请求层已提示 */
    }
  }
}

async function send(): Promise<void> {
  const text = draft.value.trim()
  if (!session.value || !text || sending.value) return
  sending.value = true
  try {
    const result = await studyApi.sendTutorMessage(session.value.id, text)
    session.value = result.session
    draft.value = ''
    writeCache()
    rememberLast()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    sending.value = false
  }
}

/**
 * 返回：会话中先回到本页的知识点列表，再按来源页退出。
 * 这样「退出对话」和「退出页面」是两级操作，不会一点返回就整页跳走。
 */
function back(): void {
  if (session.value) {
    void switchTopic()
    return
  }
  goBackFrom(from.value)
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <text class="back-link" @tap="back">‹ 返回</text>
      <view class="title">苏格拉底式辅导</view>
      <view class="subtitle">不急着给结论，先从一个小问题开始，帮你自己推导出答案。</view>
    </view>

    <view v-if="!session" class="card choose-card">
      <view class="choose-title">选择要讨论的知识点</view>
      <view v-if="loading || creating" class="empty-inline">正在准备知识点…</view>
      <view v-else-if="!knowledgeNodes.length" class="empty-inline">当前课程还没有解析出的知识点。</view>
      <view
        v-for="node in knowledgeNodes"
        :key="node.id"
        class="knowledge-row"
        @tap="createSession(node.knowledge_point_id)"
      >
        <view class="knowledge-name">{{ node.label }}</view>
        <wd-icon name="chevron-right" size="28rpx" color="#94a3b8" />
      </view>
    </view>

    <template v-else>
      <view class="topic-line">
        <text class="topic-label">正在讨论</text>
        <view class="topic-row">
          <text class="topic-title">{{ session.knowledge_title }}</text>
          <text class="topic-action" @tap="restart">重新开始</text>
        </view>
      </view>
      <scroll-view scroll-y class="conversation">
        <view v-if="!session.messages.length" class="coach-opening">
          我会围绕这个知识点，通过追问帮你理清思路。先说说：你已经知道了什么？
        </view>
        <view
          v-for="message in session.messages"
          :key="message.id"
          class="message-row"
          :class="message.role === 'user' ? 'from-user' : 'from-coach'"
        >
          <view class="speaker">{{ message.role === 'user' ? '我' : '引导' }}</view>
          <view class="message-bubble">{{ message.content }}</view>
        </view>
      </scroll-view>
      <view class="composer card">
        <textarea
          v-model="draft"
          class="message-input"
          maxlength="1000"
          auto-height
          placeholder="写下你的想法或卡住的地方…"
          placeholder-class="field-ph"
        />
        <button class="btn btn-primary send-btn" :disabled="sending || !draft.trim()" @tap="send">
          {{ sending ? '思考中…' : '发送' }}
        </button>
      </view>
      <view class="session-tip">回答会通过提示和追问引导思考，而不是直接替你完成推理。</view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 4rpx; }
.back-link { display: block; margin-bottom: 8rpx; color: $text-muted; font-size: $fs-caption; }
.title { color: $text-main; font-size: 38rpx; font-weight: 700; }
.subtitle { margin-top: 8rpx; color: $text-secondary; font-size: 23rpx; line-height: 1.55; }
.choose-card { padding: 28rpx; }
.choose-title { margin-bottom: 14rpx; color: $text-main; font-size: 26rpx; font-weight: 600; }
.empty-inline { padding: 24rpx 0; color: $text-muted; font-size: 23rpx; }
.knowledge-row { min-height: 82rpx; display: flex; align-items: center; justify-content: space-between; gap: 14rpx; border-bottom: 1rpx solid $border-light; }
.knowledge-row:last-child { border-bottom: 0; }
.knowledge-name { flex: 1; color: $text-secondary; font-size: 24rpx; line-height: 1.5; }
.topic-line { padding: 12rpx 4rpx; display: flex; flex-direction: column; gap: 4rpx; }
.topic-label { color: $text-muted; font-size: 20rpx; }
.topic-row { display: flex; align-items: center; gap: 16rpx; }
.topic-title { flex: 1; color: $text-main; font-size: 27rpx; font-weight: 600; }
.topic-action { color: $primary; font-size: 22rpx; }
.conversation { height: 58vh; padding: 8rpx 0; box-sizing: border-box; }
.coach-opening { max-width: 88%; padding: 22rpx; border-radius: 22rpx; background: #eef2ff; color: #1e1b4b; font-size: 24rpx; line-height: 1.65; }
.message-row { display: flex; flex-direction: column; align-items: flex-start; margin: 22rpx 0; }
.message-row.from-user { align-items: flex-end; }
.speaker { margin: 0 10rpx 6rpx; color: $text-muted; font-size: 19rpx; }
.message-bubble { max-width: 88%; padding: 20rpx 22rpx; border-radius: 22rpx; background: $bg-card; color: $text-main; font-size: 24rpx; line-height: 1.65; white-space: pre-wrap; box-shadow: 0 4rpx 12rpx rgba(15, 23, 42, .05); }
.from-user .message-bubble { background: $primary; color: #fff; }
.composer { padding: 18rpx; }
.message-input { width: 100%; min-height: 80rpx; max-height: 220rpx; padding: 14rpx; box-sizing: border-box; color: $text-main; font-size: 24rpx; }
.send-btn { min-width: 140rpx; margin: 12rpx 0 0 auto; }
.session-tip { text-align: center; color: $text-muted; font-size: 20rpx; line-height: 1.5; }
</style>
