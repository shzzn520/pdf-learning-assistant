<!--
  全站管理员后台（仅路由访问，不放入口）。
  独立于用户体系：使用 X-Admin-Key 密钥鉴权，密钥只保存在页面内存，不写入本地缓存。
  数据跨所有用户，可查看全站概览并管理用户、课程、文档。
-->
<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { goBackFrom } from '../../utils/nav'
import { typeText, difficultyText, fromNow } from '../../utils/format'
import type {
  AdminOverview,
  AdminUser,
  AdminCourse,
  AdminDocument,
  AdminKnowledgePoint,
  AdminQuestion,
  AdminAnswer,
  AdminCheckin,
  AdminFriendship,
  AdminPage
} from '../../types/api'

type TabKey =
  | 'users'
  | 'courses'
  | 'documents'
  | 'knowledge'
  | 'questions'
  | 'answers'
  | 'checkins'
  | 'friendships'

/** 概览卡点击目标：跳到对应明细 Tab 查看完整列表。 */
interface StatCard {
  label: string
  value: number
  tone: string
  tab: TabKey
}

const from = ref('')
/** 管理员密钥：仅内存态，刷新/离开页面即失效，不落本地缓存。 */
const key = ref('')
const keyInput = ref('')
const authed = ref(false)
const verifying = ref(false)

const tab = ref<TabKey>('users')
const tabs: Array<{ key: TabKey; label: string }> = [
  { key: 'users', label: '用户' },
  { key: 'courses', label: '课程' },
  { key: 'documents', label: '文档' },
  { key: 'knowledge', label: '知识点' },
  { key: 'questions', label: '题目' },
  { key: 'answers', label: '答题记录' },
  { key: 'checkins', label: '打卡' },
  { key: 'friendships', label: '好友' }
]

/** 今日过滤：由「今日」指标卡下钻时打开，可手动清除。 */
const todayOnly = ref(false)

const overview = ref<AdminOverview | null>(null)
const users = ref<AdminPage<AdminUser>>({ items: [], total: 0, page: 1, size: 20 })
const courses = ref<AdminPage<AdminCourse>>({ items: [], total: 0, page: 1, size: 20 })
const documents = ref<AdminPage<AdminDocument>>({ items: [], total: 0, page: 1, size: 20 })
const knowledge = ref<AdminPage<AdminKnowledgePoint>>({ items: [], total: 0, page: 1, size: 20 })
const questions = ref<AdminPage<AdminQuestion>>({ items: [], total: 0, page: 1, size: 20 })
const answers = ref<AdminPage<AdminAnswer>>({ items: [], total: 0, page: 1, size: 20 })
const checkins = ref<AdminPage<AdminCheckin>>({ items: [], total: 0, page: 1, size: 20 })
const friendships = ref<AdminPage<AdminFriendship>>({ items: [], total: 0, page: 1, size: 20 })

const keyword = ref('')
const loading = ref(false)

const pageMap = computed(() => ({
  users: users.value,
  courses: courses.value,
  documents: documents.value,
  knowledge: knowledge.value,
  questions: questions.value,
  answers: answers.value,
  checkins: checkins.value,
  friendships: friendships.value
}))
const currentPage = computed(() => pageMap.value[tab.value])
const totalPages = computed(() => Math.max(1, Math.ceil(currentPage.value.total / currentPage.value.size)))
const hasPrev = computed(() => currentPage.value.page > 1)
const hasNext = computed(() => currentPage.value.page < totalPages.value)

const statCards = computed<StatCard[]>(() => {
  const o = overview.value
  if (!o) return []
  return [
    { label: '注册用户', value: o.users, tone: '', tab: 'users' },
    { label: '课程总数', value: o.courses, tone: 'is-accent', tab: 'courses' },
    { label: '文档总数', value: o.documents, tone: 'is-success', tab: 'documents' },
    { label: '知识点', value: o.knowledge_points, tone: 'is-warning', tab: 'knowledge' },
    { label: '题目总数', value: o.questions, tone: '', tab: 'questions' },
    { label: '答题记录', value: o.answer_records, tone: 'is-accent', tab: 'answers' },
    { label: '累计打卡', value: o.checkins, tone: 'is-success', tab: 'checkins' },
    { label: '好友关系', value: o.friendships, tone: 'is-warning', tab: 'friendships' }
  ]
})

const todayCards = computed(() => {
  const o = overview.value
  if (!o) return []
  return [
    { label: '今日新增用户', value: o.new_users_today, tab: 'users' as TabKey, today: true },
    { label: '今日答题', value: o.answers_today, tab: 'answers' as TabKey, today: true },
    { label: '今日打卡', value: o.checkins_today, tab: 'checkins' as TabKey, today: true },
    { label: '总正确率', value: `${Math.round(o.correct_rate * 100)}%`, tab: 'answers' as TabKey, today: false }
  ]
})

async function verify(): Promise<void> {
  const value = keyInput.value.trim()
  if (!value) {
    uni.showToast({ title: '请输入管理员密钥', icon: 'none' })
    return
  }
  verifying.value = true
  try {
    await adminApi.overview(value)
    key.value = value
    authed.value = true
    await loadAll()
  } catch (e) {
    /* 请求层已提示：管理员密钥无效 */
  } finally {
    verifying.value = false
  }
}

function logout(): void {
  key.value = ''
  keyInput.value = ''
  authed.value = false
  overview.value = null
}

async function loadAll(): Promise<void> {
  if (!authed.value) return
  loading.value = true
  try {
    overview.value = await adminApi.overview(key.value)
    await Promise.all([loadList('users'), loadList('courses'), loadList('documents')])
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

/** 按 Tab 加载对应明细；今日过滤只对用户/答题/打卡生效。 */
async function loadList(kind: TabKey): Promise<void> {
  const today = todayOnly.value
  try {
    if (kind === 'users') users.value = await adminApi.users(key.value, keyword.value, users.value.page, today)
    else if (kind === 'courses') courses.value = await adminApi.courses(key.value, keyword.value, courses.value.page)
    else if (kind === 'documents') documents.value = await adminApi.documents(key.value, keyword.value, documents.value.page)
    else if (kind === 'knowledge') knowledge.value = await adminApi.knowledgePoints(key.value, keyword.value, knowledge.value.page)
    else if (kind === 'questions') questions.value = await adminApi.questions(key.value, keyword.value, questions.value.page)
    else if (kind === 'answers') answers.value = await adminApi.answers(key.value, keyword.value, answers.value.page, today)
    else if (kind === 'checkins') checkins.value = await adminApi.checkins(key.value, keyword.value, checkins.value.page, today)
    else friendships.value = await adminApi.friendships(key.value, keyword.value, friendships.value.page)
  } catch (e) {
    /* 请求层已提示 */
  }
}

function reloadCurrent(): void {
  void loadList(tab.value)
}

function resetPages(): void {
  users.value.page = 1
  courses.value.page = 1
  documents.value.page = 1
  knowledge.value.page = 1
  questions.value.page = 1
  answers.value.page = 1
  checkins.value.page = 1
  friendships.value.page = 1
}

function search(): void {
  resetPages()
  reloadCurrent()
}

function clearSearch(): void {
  keyword.value = ''
  search()
}

function switchTab(next: TabKey): void {
  if (tab.value === next) return
  tab.value = next
  todayOnly.value = false
  keyword.value = ''
  pageMap.value[next].page = 1
  reloadCurrent()
}

/** 明细区定位滚动：点击概览卡后把列表带到视口内。 */
function scrollToList(): void {
  const query = uni.createSelectorQuery()
  query.select('#admin-list').boundingClientRect()
  query.selectViewport().scrollOffset()
  query.exec((res: Array<{ top?: number; scrollTop?: number }>) => {
    const rect = res && res[0]
    const viewport = res && res[1]
    if (!rect || !viewport || typeof rect.top !== 'number') return
    uni.pageScrollTo({ scrollTop: Math.max(0, rect.top + (viewport.scrollTop || 0) - 12), duration: 240 })
  })
}

/** 概览卡 / 今日指标卡：切到对应明细 Tab 并加载。 */
async function openList(next: TabKey, today = false): Promise<void> {
  const alreadyThere = tab.value === next && todayOnly.value === today && !keyword.value
  tab.value = next
  todayOnly.value = today
  keyword.value = ''
  pageMap.value[next].page = 1
  await nextTick()
  scrollToList()
  if (!alreadyThere) void loadList(next)
}

function clearToday(): void {
  todayOnly.value = false
  pageMap.value[tab.value].page = 1
  reloadCurrent()
}

function prevPage(): void {
  if (!hasPrev.value) return
  currentPage.value.page -= 1
  reloadCurrent()
}
function nextPage(): void {
  if (!hasNext.value) return
  currentPage.value.page += 1
  reloadCurrent()
}

function confirmDelete(kind: 'user' | 'course' | 'document', id: number, name: string): void {
  const labels = { user: '用户', course: '课程', document: '文档' }
  const extra = kind === 'user' ? '该用户的所有课程、文档与学习记录' : kind === 'course' ? '该课程下的所有文档与知识点' : '该文档及其知识点与题目'
  uni.showModal({
    title: `删除${labels[kind]}`,
    content: `确认删除「${name}」？${extra}将一并清除，无法恢复。`,
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        if (kind === 'user') await adminApi.removeUser(key.value, id)
        else if (kind === 'course') await adminApi.removeCourse(key.value, id)
        else await adminApi.removeDocument(key.value, id)
        uni.showToast({ title: '已删除', icon: 'success' })
        await loadAll()
      } catch (e) {
        /* 请求层已提示 */
      }
    }
  })
}

function back(): void {
  goBackFrom(from.value, 'pages/index/index')
}

onLoad((options: Record<string, string>) => {
  from.value = options.from || ''
})
</script>

<template>
  <view class="page stack">
    <!-- 未认证：密钥登录 -->
    <view v-if="!authed" class="card auth-card">
      <view class="auth-icon">🔐</view>
      <view class="t-h2 t-main">全站管理员后台</view>
      <view class="t-caption t-muted">请输入管理员密钥以访问全站数据</view>
      <input
        v-model="keyInput"
        class="field auth-field"
        type="text"
        password
        maxlength="64"
        placeholder="管理员密钥"
        placeholder-class="field-ph"
        confirm-type="done"
        @confirm="verify"
      />
      <button class="btn btn-primary btn-block" :disabled="verifying" @tap="verify">
        {{ verifying ? '验证中…' : '进入后台' }}
      </button>
      <text class="section-action auth-back" @tap="back">‹ 返回</text>
    </view>

    <!-- 已认证：管理面板 -->
    <template v-else>
      <view class="head row between">
        <text class="section-action" @tap="back">‹ 返回</text>
        <text class="title">全站管理员后台</text>
        <text class="section-action" @tap="logout">退出</text>
      </view>

      <view class="card">
        <view class="section-head">
          <text class="section-title">全站概览</text>
          <text class="t-caption t-muted">跨所有用户实时统计</text>
        </view>
        <view class="grid-2">
          <view
            v-for="card in statCards"
            :key="card.label"
            class="stat-card is-link"
            :class="[card.tone, { selected: tab === card.tab && !todayOnly }]"
            @tap="openList(card.tab)"
          >
            <text class="stat-num">{{ card.value }}</text>
            <text class="stat-label">{{ card.label }}</text>
          </view>
        </view>
        <view class="today-box">
          <view
            v-for="item in todayCards"
            :key="item.label"
            class="today-item is-link"
            :class="{ selected: tab === item.tab && todayOnly === item.today }"
            @tap="openList(item.tab, item.today)"
          >
            <text class="today-num">{{ item.value }}</text>
            <text class="t-caption t-muted">{{ item.label }}</text>
          </view>
        </view>
      </view>

      <view id="admin-list" class="card">
        <scroll-view class="tabs" scroll-x :show-scrollbar="false">
          <view
            v-for="item in tabs"
            :key="item.key"
            class="tab"
            :class="{ active: tab === item.key }"
            @tap="switchTab(item.key)"
          >{{ item.label }}</view>
        </scroll-view>

        <view class="search-bar">
          <view v-if="todayOnly" class="today-chip" @tap="clearToday">
            <text>今日</text>
            <text class="today-chip-x">×</text>
          </view>
          <input
            v-model="keyword"
            class="field search-field"
            placeholder="搜索昵称 / 名称 / 文件名"
            placeholder-class="field-ph"
            confirm-type="search"
            @confirm="search"
          />
          <text class="btn btn-sm btn-primary" @tap="search">搜索</text>
          <text v-if="keyword" class="btn btn-sm btn-ghost" @tap="clearSearch">清除</text>
        </view>

        <view v-if="loading" class="t-caption t-muted">正在加载…</view>
        <view v-else class="t-caption t-muted">
          共 {{ currentPage.total }} 条 · 第 {{ currentPage.page }}/{{ totalPages }} 页
          <text v-if="todayOnly" class="muted-extra">（仅今日）</text>
        </view>

        <!-- 用户列表 -->
        <view v-if="tab === 'users'" class="list">
          <view v-if="!users.items.length" class="empty">暂无用户</view>
          <view v-for="u in users.items" :key="u.id" class="row-item">
            <view class="li-main">
              <view class="name">#{{ u.id }} {{ u.nickname }}
                <text v-if="u.has_openid" class="tag">微信</text>
              </view>
              <view class="t-caption t-muted">
                {{ u.courses }} 课程 · {{ u.documents }} 文档 · {{ u.answers }} 答题 · {{ u.points }} 积分
              </view>
            </view>
            <text class="section-action danger" @tap="confirmDelete('user', u.id, u.nickname)">删除</text>
          </view>
        </view>

        <!-- 课程列表 -->
        <view v-if="tab === 'courses'" class="list">
          <view v-if="!courses.items.length" class="empty">暂无课程</view>
          <view v-for="c in courses.items" :key="c.id" class="row-item">
            <view class="li-main">
              <view class="name">#{{ c.id }} {{ c.name }} <text v-if="c.deleted" class="tag">已删</text></view>
              <view class="t-caption t-muted">{{ c.owner }} · {{ c.documents }} 文档</view>
            </view>
            <text class="section-action danger" @tap="confirmDelete('course', c.id, c.name)">删除</text>
          </view>
        </view>

        <!-- 文档列表 -->
        <view v-if="tab === 'documents'" class="list">
          <view v-if="!documents.items.length" class="empty">暂无文档</view>
          <view v-for="d in documents.items" :key="d.id" class="row-item">
            <view class="li-main">
              <view class="name ellipsis">#{{ d.id }} {{ d.filename }}</view>
              <view class="t-caption t-muted">{{ d.owner }} / {{ d.course_name }} · {{ d.status }}</view>
            </view>
            <text class="section-action danger" @tap="confirmDelete('document', d.id, d.filename)">删除</text>
          </view>
        </view>

        <!-- 知识点列表 -->
        <view v-if="tab === 'knowledge'" class="list">
          <view v-if="!knowledge.items.length" class="empty">暂无知识点</view>
          <view v-for="k in knowledge.items" :key="k.id" class="row-item">
            <view class="li-main">
              <view class="name ellipsis">#{{ k.id }} {{ k.title }}</view>
              <view class="t-caption t-muted ellipsis">{{ k.owner }} / {{ k.course_name }} / {{ k.filename }}</view>
              <view class="t-caption t-muted">第 {{ k.page_start }}-{{ k.page_end }} 页</view>
            </view>
            <text class="tag">{{ k.questions }} 题</text>
          </view>
        </view>

        <!-- 题目列表 -->
        <view v-if="tab === 'questions'" class="list">
          <view v-if="!questions.items.length" class="empty">暂无题目</view>
          <view v-for="q in questions.items" :key="q.id" class="row-item">
            <view class="li-main">
              <view class="name ellipsis">#{{ q.id }} {{ q.question_text }}</view>
              <view class="t-caption t-muted ellipsis">
                {{ typeText(q.question_type) }} · {{ difficultyText(q.difficulty) }} · {{ q.source_type }}
              </view>
              <view class="t-caption t-muted ellipsis">{{ q.owner }} · {{ q.knowledge_point }}</view>
            </view>
          </view>
        </view>

        <!-- 答题记录 -->
        <view v-if="tab === 'answers'" class="list">
          <view v-if="!answers.items.length" class="empty">暂无答题记录</view>
          <view v-for="a in answers.items" :key="a.id" class="row-item">
            <view class="li-main">
              <view class="name ellipsis">
                #{{ a.id }} {{ a.nickname }}
                <text class="tag" :class="a.is_correct ? 'tag-ok' : 'tag-bad'">{{ a.is_correct ? '正确' : '错误' }}</text>
              </view>
              <view class="t-caption t-muted ellipsis">{{ a.question_text }}</view>
              <view class="t-caption t-muted ellipsis">
                {{ typeText(a.question_type) }} · {{ a.knowledge_point }} · {{ fromNow(a.answered_at) }}
              </view>
            </view>
          </view>
        </view>

        <!-- 打卡记录 -->
        <view v-if="tab === 'checkins'" class="list">
          <view v-if="!checkins.items.length" class="empty">暂无打卡记录</view>
          <view v-for="c in checkins.items" :key="c.id" class="row-item">
            <view class="li-main">
              <view class="name">#{{ c.id }} {{ c.nickname }}</view>
              <view class="t-caption t-muted">{{ c.checkin_date }} · {{ fromNow(c.created_at) }}</view>
            </view>
          </view>
        </view>

        <!-- 好友关系 -->
        <view v-if="tab === 'friendships'" class="list">
          <view v-if="!friendships.items.length" class="empty">暂无好友关系</view>
          <view v-for="f in friendships.items" :key="f.id" class="row-item">
            <view class="li-main">
              <view class="name ellipsis">#{{ f.id }} {{ f.user }} ↔ {{ f.friend }}</view>
              <view class="t-caption t-muted">{{ f.status }} · {{ fromNow(f.created_at) }}</view>
            </view>
          </view>
        </view>

        <view class="pager row between">
          <text class="btn btn-sm btn-ghost" :class="{ disabled: !hasPrev }" @tap="prevPage">‹ 上一页</text>
          <text class="btn btn-sm btn-ghost" :class="{ disabled: !hasNext }" @tap="nextPage">下一页 ›</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.auth-card { display: flex; flex-direction: column; align-items: center; gap: $sp-3; padding: $sp-6 $sp-4; }
.auth-icon { font-size: 72rpx; line-height: 1; }
.t-main { color: $text-main; }
.auth-field { width: 100%; margin: $sp-2 0; text-align: center; }
.auth-back { margin-top: $sp-2; }

.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }

/* 概览卡可点击：悬停描边 + 按压缩放 + 当前明细选中态 */
.stat-card.is-link {
  cursor: pointer;
  transition: border-color $dur-fast $ease-out, box-shadow $dur-fast $ease-out, transform $dur-instant $ease-out;
}
.stat-card.is-link:hover { border-color: $primary-light; box-shadow: $shadow-float; }
.stat-card.is-link:active { transform: scale(0.97); background: $bg-muted; }
.stat-card.is-link.selected { border-color: $primary; }

.today-box { display: flex; gap: $sp-2; margin-top: $sp-3; padding-top: $sp-3; border-top: 1rpx solid $border-light; }
.today-item { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4rpx; }
.today-num { font-size: $fs-h2; font-weight: 700; color: $primary; font-variant-numeric: tabular-nums; }
.today-item.is-link {
  cursor: pointer;
  padding: 6rpx 0;
  border-radius: $radius-sm;
  transition: background $dur-fast $ease-out, transform $dur-instant $ease-out;
}
.today-item.is-link:hover { background: $bg-muted; }
.today-item.is-link:active { transform: scale(0.96); }
.today-item.is-link.selected .today-num { color: $primary-strong; }

.tabs { white-space: nowrap; border-bottom: 1rpx solid $border-light; margin-bottom: $sp-3; }
.tabs::-webkit-scrollbar { display: none; width: 0; height: 0; }
.tab {
  display: inline-block;
  padding: $sp-2 $sp-2;
  margin-right: $sp-3;
  font-size: $fs-small;
  color: $text-muted;
  position: relative;
}
.tab.active { color: $primary; font-weight: 600; }
.tab.active::after { content: ''; position: absolute; bottom: -1rpx; left: 0; right: 0; height: 4rpx; background: $primary; border-radius: $radius-pill; }

.today-chip {
  display: flex;
  align-items: center;
  gap: 6rpx;
  padding: 6rpx 14rpx;
  border-radius: $radius-pill;
  background: $primary-lighter;
  color: $primary;
  font-size: $fs-caption;
}
.today-chip-x { color: $primary; opacity: 0.7; }
.muted-extra { color: $text-faint; }

.search-bar { display: flex; align-items: center; gap: $sp-2; }
.search-field { flex: 1; min-width: 0; }

.list { margin-top: $sp-2; }
.empty { padding: $sp-5 0; text-align: center; color: $text-faint; font-size: $fs-small; }
.name { font-size: $fs-small; color: $text-main; font-weight: 500; }
.tag { margin-left: 8rpx; padding: 2rpx 10rpx; border-radius: $radius-pill; background: $primary-lighter; color: $primary; font-size: $fs-caption; }
.tag-ok { background: $success-light; color: $success; }
.tag-bad { background: $danger-light; color: $danger; }
.danger { color: $danger; }

.pager { margin-top: $sp-3; padding-top: $sp-3; border-top: 1rpx solid $border-light; }
.btn.disabled { opacity: 0.4; }
</style>
