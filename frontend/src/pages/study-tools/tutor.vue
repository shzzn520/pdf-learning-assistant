<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import type { LearningGraphNode, TutorSession } from '../../types/api'

const courseId = ref(0)
const knowledgeId = ref(0)
const graphNodes = ref<LearningGraphNode[]>([])
const session = ref<TutorSession | null>(null)
const draft = ref('')
const loading = ref(true)
const sending = ref(false)
const creating = ref(false)

const knowledgeNodes = computed(() => graphNodes.value.filter((node) => node.knowledge_point_id))

async function loadGraph(): Promise<void> {
  try {
    if (courseId.value) {
      const graph = await studyApi.graph(courseId.value)
      graphNodes.value = graph.nodes
    }
    if (knowledgeId.value) await createSession(knowledgeId.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  knowledgeId.value = Number(options.knowledgeId) || 0
  if (!courseId.value && !knowledgeId.value) {
    uni.showToast({ title: '请从课程中选择一个知识点', icon: 'none' })
    loading.value = false
    return
  }
  loadGraph()
})

async function createSession(id: number): Promise<void> {
  if (!id || creating.value) return
  creating.value = true
  knowledgeId.value = id
  session.value = null
  try {
    session.value = await studyApi.createTutorSession(id)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    creating.value = false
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
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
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
        <text class="topic-title">{{ session.knowledge_title }}</text>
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
.topic-title { color: $text-main; font-size: 27rpx; font-weight: 600; }
.conversation { height: 58vh; padding: 8rpx 0; box-sizing: border-box; }
.coach-opening { max-width: 88%; padding: 22rpx; border-radius: 22rpx; background: #e6fffa; color: #134e4a; font-size: 24rpx; line-height: 1.65; }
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
