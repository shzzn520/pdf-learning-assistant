<!--
  全站管理员后台（仅路由访问，不放入口）。

  鉴权：X-Admin-Key 密钥，验证通过后只保存在页面内存，不写本地缓存、不进 URL。
  数据：跨所有用户，可查看全站概览并管理用户、课程、文档。

  信息架构（本次重构）
  --------------------
  一级域：概览 / 用户 / 内容 / 学习 / 互动 —— 粘性主导航，永远可见。
  二级实体：内容 → 课程·文档·知识点·题目；学习 → 答题记录·打卡；
            互动 → 好友·会话·消息·互动限制·处理记录。
  工作区：实体条 → 工具条（搜索 + 用户/会话 ID + 筛选）→ 已生效筛选条 → 结果统计 → 列表 → 分页。

  交互约定
  --------
  · 概览卡下钻 = 切到对应实体并带上筛选，同时把页面滚回顶部；
  · 列表分页/搜索后把列表带回视口，避免「点了没反应」的错觉；
  · 破坏性操作统一走 AdminConfirm，列出级联影响，删除用户需二次勾选；
  · 加载中用骨架屏，出错给重试，空数据区分「本来没有」与「筛选太窄」。
-->
<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { onLoad, onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { setAdminKey, clearAdminKey } from '../../utils/adminSession'
import { saveAdminViewState, loadAdminViewState, clearAdminViewState } from '../../utils/adminViewState'
import { typeText, fromNow, pageRange, unitOfFormat, formatClock } from '../../utils/format'
import {
  docStatusMeta,
  friendStatusMeta,
  moderationMeta,
  auditActionMeta,
  sourceMeta,
  fileFormatMeta,
  difficultyMeta,
  formatCount
} from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminPager from '../../components/AdminPager/AdminPager.vue'
import AdminConfirm from '../../components/AdminConfirm/AdminConfirm.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import type {
  AdminOverview,
  AdminUser,
  AdminCourse,
  AdminDocument,
  AdminKnowledgePoint,
  AdminQuestion,
  AdminAnswer,
  AdminAuditLog,
  AdminChatConversation,
  AdminChatMessage,
  AdminCheckin,
  AdminCheckinPage,
  AdminCheckinDetail,
  AdminFriendship,
  AdminPage,
  AdminRestriction
} from '../../types/api'

type DomainKey = 'overview' | 'users' | 'content' | 'learning' | 'social'
type EntityKey =
  | 'users'
  | 'courses'
  | 'documents'
  | 'knowledge'
  | 'questions'
  | 'answers'
  | 'checkins'
  | 'friendships'
  | 'chatConversations'
  | 'chatMessages'
  | 'restrictions'
  | 'auditLogs'
type DeleteKind = 'user' | 'course' | 'document' | 'knowledge'
type ActionKind = DeleteKind | 'logout' | 'restrict' | 'unrestrict' | 'friendship'

interface DomainDef {
  key: DomainKey
  label: string
  icon: string
}

interface EntityDef {
  key: EntityKey
  domain: Exclude<DomainKey, 'overview'>
  label: string
  icon: string
  /** 搜索框占位文案：按实体能搜到的字段定制，避免「搜了没结果」的误解 */
  placeholder: string
  supportsToday: boolean
  supportsCorrect: boolean
  /** 整行可点进入的详情页；空串表示不可下钻 */
  drill: '' | 'course' | 'document' | 'knowledge' | 'question' | 'conversation'
  deletable: '' | DeleteKind
  /** 互动审核：支持时间范围 / 审核状态 / 用户·会话 ID 精确检索 */
  supportsRange: boolean
  supportsStatus: boolean
  supportsIds: boolean
  /** 是否额外显示「会话 ID」精确检索（打卡等实体只有用户维度，不需要） */
  supportsConvId?: boolean
}

const DOMAINS: DomainDef[] = [
  { key: 'overview', label: '概览', icon: 'dashboard' },
  { key: 'users', label: '用户', icon: 'user' },
  { key: 'content', label: '内容', icon: 'folder' },
  { key: 'learning', label: '学习', icon: 'chart' },
  { key: 'social', label: '互动', icon: 'usergroup' }
]

const ENTITIES: EntityDef[] = [
  {
    key: 'users',
    domain: 'users',
    label: '用户',
    icon: 'user',
    placeholder: '搜索昵称或用户 ID',
    supportsToday: true,
    supportsCorrect: false,
    drill: '',
    deletable: 'user',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'courses',
    domain: 'content',
    label: '课程',
    icon: 'books',
    placeholder: '搜索课程名或所属用户',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'course',
    deletable: 'course',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'documents',
    domain: 'content',
    label: '文档',
    icon: 'file',
    placeholder: '搜索文件名、课程或用户',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'document',
    deletable: 'document',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'knowledge',
    domain: 'content',
    label: '知识点',
    icon: 'note',
    placeholder: '搜索知识点、文档、课程或用户',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'knowledge',
    deletable: 'knowledge',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'questions',
    domain: 'content',
    label: '题目',
    icon: 'evaluation',
    placeholder: '搜索题干、知识点、文档或用户',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'question',
    deletable: '',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'answers',
    domain: 'learning',
    label: '答题记录',
    icon: 'order-ascending',
    placeholder: '搜索用户、题干或知识点',
    supportsToday: true,
    supportsCorrect: true,
    drill: 'question',
    deletable: '',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'checkins',
    domain: 'learning',
    label: '打卡',
    icon: 'calendar',
    placeholder: '搜索用户昵称',
    supportsToday: false,
    supportsCorrect: false,
    drill: '',
    deletable: '',
    supportsRange: true,
    supportsStatus: false,
    // 打卡只按昵称 + 时间范围检索：用户 ID 这类精确检索留给会话/消息
    supportsIds: false
  },
  {
    key: 'friendships',
    domain: 'social',
    label: '好友',
    icon: 'usergroup',
    placeholder: '搜索双方昵称',
    supportsToday: false,
    supportsCorrect: false,
    drill: '',
    deletable: '',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'chatConversations',
    domain: 'social',
    label: '会话',
    icon: 'chat',
    placeholder: '搜索昵称、会话号或聊天内容',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'conversation',
    deletable: '',
    supportsRange: true,
    supportsStatus: false,
    supportsIds: true,
    supportsConvId: true
  },
  {
    key: 'chatMessages',
    domain: 'social',
    label: '消息',
    icon: 'view-list',
    placeholder: '搜索发言用户、会话号或消息内容',
    supportsToday: false,
    supportsCorrect: false,
    drill: 'conversation',
    deletable: '',
    supportsRange: true,
    supportsStatus: true,
    supportsIds: true,
    supportsConvId: true
  },
  {
    key: 'restrictions',
    domain: 'social',
    label: '互动限制',
    icon: 'lock-on',
    placeholder: '搜索被限制用户昵称或 ID',
    supportsToday: false,
    supportsCorrect: false,
    drill: '',
    deletable: '',
    supportsRange: false,
    supportsStatus: false,
    supportsIds: false
  },
  {
    key: 'auditLogs',
    domain: 'social',
    label: '处理记录',
    icon: 'flag',
    placeholder: '搜索对象、操作人、原因或密钥指纹',
    supportsToday: false,
    supportsCorrect: false,
    drill: '',
    deletable: '',
    supportsRange: true,
    supportsStatus: false,
    supportsIds: false
  }
]

const EMPTY_PAGE = { items: [], total: 0, page: 1, size: 20 }

/** 管理员密钥：仅内存态，刷新/离开页面即失效，不落本地缓存。 */
const key = ref('')
const keyInput = ref('')
const authed = ref(false)
const verifying = ref(false)
const authError = ref('')

const domain = ref<DomainKey>('overview')
const entity = ref<EntityKey>('users')
const keyword = ref('')
const todayOnly = ref(false)
const answerFilter = ref<'' | '1' | '0'>('')
/** 互动审核筛选：时间范围、审核状态、精确用户/会话 ID */
const rangeFilter = ref('')
const statusFilter = ref('')
const userIdFilter = ref('')
const convIdFilter = ref('')

const overview = ref<AdminOverview | null>(null)
const overviewLoading = ref(false)
const overviewError = ref('')

const users = ref<AdminPage<AdminUser>>({ ...EMPTY_PAGE })
const courses = ref<AdminPage<AdminCourse>>({ ...EMPTY_PAGE })
const documents = ref<AdminPage<AdminDocument>>({ ...EMPTY_PAGE })
const knowledge = ref<AdminPage<AdminKnowledgePoint>>({ ...EMPTY_PAGE })
const questions = ref<AdminPage<AdminQuestion>>({ ...EMPTY_PAGE })
const answers = ref<AdminPage<AdminAnswer>>({ ...EMPTY_PAGE })
const checkins = ref<AdminCheckinPage>({ ...EMPTY_PAGE })
const friendships = ref<AdminPage<AdminFriendship>>({ ...EMPTY_PAGE })
const chatConversations = ref<AdminPage<AdminChatConversation>>({ ...EMPTY_PAGE })
const chatMessages = ref<AdminPage<AdminChatMessage>>({ ...EMPTY_PAGE })
const restrictions = ref<AdminPage<AdminRestriction>>({ ...EMPTY_PAGE })
const auditLogs = ref<AdminPage<AdminAuditLog>>({ ...EMPTY_PAGE })

const listLoading = ref(false)
const listError = ref('')
const refreshing = ref(false)
/** 每页条数：20/50/100，后端上限 100；切换后列表回到第 1 页 */
const PAGE_SIZE_OPTIONS = [20, 50, 100]
const pageSize = ref(20)

/** 打卡详情：点行内展开，按用户 ID 懒加载最近 30 天逐日状态 */
const checkinDetail = ref<AdminCheckinDetail | null>(null)
const checkinDetailLoading = ref(false)
/** 面板锚点：同一用户可能有多天的打卡记录，面板只挂在被点的那一行下方 */
const checkinAnchor = ref<AdminCheckin | null>(null)

/** 危险确认抽屉状态：删除、互动限制、解除好友共用同一套确认流程。 */
const confirmState = ref<{
  visible: boolean
  kind: ActionKind
  id: number
  name: string
  title: string
  impacts: string[]
  acknowledge: boolean
  reasonRequired: boolean
  confirmText: string
}>({
  visible: false,
  kind: 'document',
  id: 0,
  name: '',
  title: '',
  impacts: [],
  acknowledge: false,
  reasonRequired: false,
  confirmText: '确认删除'
})
const submitting = ref(false)

const pageMap = computed<Record<EntityKey, AdminPage<unknown>>>(() => ({
  users: users.value,
  courses: courses.value,
  documents: documents.value,
  knowledge: knowledge.value,
  questions: questions.value,
  answers: answers.value,
  checkins: checkins.value,
  friendships: friendships.value,
  chatConversations: chatConversations.value,
  chatMessages: chatMessages.value,
  restrictions: restrictions.value,
  auditLogs: auditLogs.value
}))

const entityDef = computed<EntityDef>(
  () => ENTITIES.find((item) => item.key === entity.value) || ENTITIES[0]
)
const domainEntities = computed(() => ENTITIES.filter((item) => item.domain === domain.value))
const currentPage = computed(() => pageMap.value[entity.value])
const totalPages = computed(() => Math.max(1, Math.ceil(currentPage.value.total / currentPage.value.size)))

/** 列表区是否显示骨架屏：有旧数据时保留旧行，避免翻页时版式反复跳动。 */
const showSkeleton = computed(() => listLoading.value && !currentPage.value.items.length)
const hasFilters = computed(() =>
  !!keyword.value || todayOnly.value || !!answerFilter.value ||
  !!rangeFilter.value || !!statusFilter.value || !!userIdFilter.value || !!convIdFilter.value
)

const RANGE_TEXT: Record<string, string> = {
  today: '今日', '7d': '近 7 天', '30d': '近 30 天'
}
const RANGE_CHIPS = [
  { value: '', label: '全部' },
  { value: 'today', label: '今日' },
  { value: '7d', label: '近 7 天' },
  { value: '30d', label: '近 30 天' }
]

const filterSummary = computed(() => {
  const parts: string[] = []
  if (keyword.value) parts.push(`关键词「${keyword.value}」`)
  if (todayOnly.value) parts.push('今日')
  if (answerFilter.value) parts.push(answerFilter.value === '1' ? '答对' : '答错')
  if (rangeFilter.value) parts.push(RANGE_TEXT[rangeFilter.value] || rangeFilter.value)
  if (statusFilter.value) parts.push(moderationMeta(statusFilter.value).text)
  if (userIdFilter.value) parts.push(`用户 #${userIdFilter.value}`)
  if (convIdFilter.value) parts.push(`会话 #${convIdFilter.value}`)
  return parts.join(' · ')
})

const entityCounts = computed<Record<EntityKey, number>>(() => {
  const o = overview.value
  return {
    users: o?.users || 0,
    courses: o?.courses || 0,
    documents: o?.documents || 0,
    knowledge: o?.knowledge_points || 0,
    questions: o?.questions || 0,
    answers: o?.answer_records || 0,
    checkins: o?.checkin_users || 0,
    friendships: o?.friendships || 0,
    chatConversations: o?.chat_conversations || 0,
    chatMessages: o?.chat_messages || 0,
    restrictions: o?.restricted_users || 0,
    auditLogs: o?.audit_logs || 0
  }
})

/** 概览：全站规模卡（可下钻到对应实体）。 */
const scaleCards = computed(() => [
  { key: 'users' as EntityKey, label: '注册用户', value: entityCounts.value.users, tone: '' },
  { key: 'courses' as EntityKey, label: '课程总数', value: entityCounts.value.courses, tone: 'is-accent' },
  { key: 'documents' as EntityKey, label: '文档总数', value: entityCounts.value.documents, tone: 'is-success' },
  { key: 'knowledge' as EntityKey, label: '知识点', value: entityCounts.value.knowledge, tone: 'is-warning' },
  { key: 'questions' as EntityKey, label: '题目总数', value: entityCounts.value.questions, tone: '' },
  { key: 'answers' as EntityKey, label: '答题记录', value: entityCounts.value.answers, tone: 'is-accent' },
  { key: 'checkins' as EntityKey, label: '累计打卡', value: entityCounts.value.checkins, tone: 'is-success' },
  { key: 'friendships' as EntityKey, label: '好友关系', value: entityCounts.value.friendships, tone: 'is-warning' },
  { key: 'chatConversations' as EntityKey, label: '聊天会话', value: entityCounts.value.chatConversations, tone: '' },
  { key: 'chatMessages' as EntityKey, label: '对话消息', value: entityCounts.value.chatMessages, tone: 'is-accent' }
])

/** 概览：今日动态（可下钻并自动带上「今日」筛选）。 */
const todayCards = computed(() => [
  { key: 'users' as EntityKey, label: '今日新增用户', value: overview.value?.new_users_today || 0 },
  { key: 'answers' as EntityKey, label: '今日答题', value: overview.value?.answers_today || 0 },
  { key: 'checkins' as EntityKey, label: '今日打卡', value: overview.value?.checkins_today || 0 }
])

/** 概览：扩展能力指标（后端已返回但此前未展示，只读、不下钻）。 */
const plainStats = computed(() => {
  const o = overview.value
  return [
    { label: '复习任务', value: o?.review_tasks || 0 },
    { label: '知识点收藏', value: o?.favorites || 0 },
    { label: '模拟考', value: o?.mock_exams || 0 },
    { label: '辅导会话', value: o?.tutor_sessions || 0 },
    // 「问答会话」与上方 KPI 的「聊天会话」取的是同一张 chat_conversations 表，
    // 并列展示会让人以为是两个不同指标，这里只保留可下钻的 KPI 那一份
    { label: '标记违规', value: o?.chat_flagged || 0 },
    { label: '已隐藏消息', value: o?.chat_hidden || 0 },
    { label: '限制中用户', value: o?.restricted_users || 0 },
    { label: '处理记录', value: o?.audit_logs || 0 },
    { label: '累计积分', value: o?.total_points || 0 }
  ]
})

const correctRate = computed(() => Math.round((overview.value?.correct_rate || 0) * 100))

/* ------------------------------------------------------------------ 鉴权 */

async function verify(): Promise<void> {
  const value = keyInput.value.trim()
  if (!value) {
    authError.value = '请输入管理员密钥'
    return
  }
  verifying.value = true
  authError.value = ''
  try {
    const data = await adminApi.overview(value)
    key.value = value
    authed.value = true
    overview.value = data
    // 同步到内存会话，供文档/题目详情页复用，避免密钥出现在 URL 上
    setAdminKey(value)
    restoreViewState()
    // 概览已在验证时取回，这里只补当前实体的列表，避免重复请求
    await loadList(entity.value)
  } catch (e) {
    authError.value = '密钥无效或后台未启用，请核对后重试'
  } finally {
    verifying.value = false
  }
}

function askLogout(): void {
  confirmState.value = {
    visible: true,
    kind: 'logout',
    id: 0,
    name: '',
    title: '退出全站后台',
    impacts: ['当前密钥会从内存中清除', '再次进入需要重新输入密钥'],
    acknowledge: false,
    reasonRequired: false,
    confirmText: '退出'
  }
}

function doLogout(): void {
  key.value = ''
  keyInput.value = ''
  authed.value = false
  overview.value = null
  authError.value = ''
  clearAdminKey()
  clearAdminViewState()
  closeConfirm()
  uni.showToast({ title: '已退出', icon: 'none' })
}

/* ------------------------------------------------------------------ 数据 */

async function loadOverview(): Promise<void> {
  if (!authed.value) return
  overviewLoading.value = true
  overviewError.value = ''
  try {
    overview.value = await adminApi.overview(key.value)
  } catch (e) {
    overviewError.value = '概览加载失败'
  } finally {
    overviewLoading.value = false
  }
}

/** 列表请求序号：弱网下先发的请求可能后返回，用序号丢弃过期响应，避免旧结果覆盖新筛选。 */
let listRequestSeq = 0

async function loadList(kind: EntityKey): Promise<void> {
  if (!authed.value) return
  const seq = ++listRequestSeq
  const today = todayOnly.value
  listLoading.value = true
  listError.value = ''
  try {
    const size = pageSize.value
    // 先把结果取到局部变量，确认仍是最新请求后再写入 ref，防止中途被覆盖。
    let next: unknown
    if (kind === 'users') next = await adminApi.users(key.value, keyword.value, users.value.page, today, size)
    else if (kind === 'courses') next = await adminApi.courses(key.value, keyword.value, courses.value.page, size)
    else if (kind === 'documents') next = await adminApi.documents(key.value, keyword.value, documents.value.page, size)
    else if (kind === 'knowledge') next = await adminApi.knowledgePoints(key.value, keyword.value, knowledge.value.page, size)
    else if (kind === 'questions') next = await adminApi.questions(key.value, keyword.value, questions.value.page, size)
    else if (kind === 'answers') next = await adminApi.answers(key.value, keyword.value, answers.value.page, today, answerFilter.value, size)
    else if (kind === 'checkins') {
      // 打卡只按昵称 + 时间范围，不再传用户 ID（该输入已移除，避免残留值误过滤）
      next = await adminApi.checkins(
        key.value, keyword.value, checkins.value.page, today,
        '', rangeFilter.value, size
      )
    }
    else if (kind === 'friendships') next = await adminApi.friendships(key.value, keyword.value, friendships.value.page, size)
    else if (kind === 'chatConversations') {
      next = await adminApi.chatConversations(
        key.value, keyword.value, chatConversations.value.page,
        userIdFilter.value, convIdFilter.value, rangeFilter.value, size
      )
    } else if (kind === 'chatMessages') {
      next = await adminApi.chatMessages(
        key.value, keyword.value, chatMessages.value.page,
        userIdFilter.value, convIdFilter.value, rangeFilter.value, statusFilter.value, size
      )
    } else if (kind === 'restrictions') {
      next = await adminApi.chatRestrictions(key.value, keyword.value, restrictions.value.page, size)
    } else {
      next = await adminApi.auditLogs(
        key.value, keyword.value, auditLogs.value.page, '', rangeFilter.value, size
      )
    }
    // 过期响应直接丢弃：不写数据，也不改 loading（由最新请求负责收尾）。
    if (seq !== listRequestSeq) return
    if (kind === 'users') users.value = next as typeof users.value
    else if (kind === 'courses') courses.value = next as typeof courses.value
    else if (kind === 'documents') documents.value = next as typeof documents.value
    else if (kind === 'knowledge') knowledge.value = next as typeof knowledge.value
    else if (kind === 'questions') questions.value = next as typeof questions.value
    else if (kind === 'answers') answers.value = next as typeof answers.value
    else if (kind === 'checkins') checkins.value = next as typeof checkins.value
    else if (kind === 'friendships') friendships.value = next as typeof friendships.value
    else if (kind === 'chatConversations') chatConversations.value = next as typeof chatConversations.value
    else if (kind === 'chatMessages') chatMessages.value = next as typeof chatMessages.value
    else if (kind === 'restrictions') restrictions.value = next as typeof restrictions.value
    else auditLogs.value = next as typeof auditLogs.value
  } catch (e) {
    if (seq === listRequestSeq) listError.value = '列表加载失败，请重试'
  } finally {
    if (seq === listRequestSeq) listLoading.value = false
  }
}

/** 打卡格子文案：默认只显示日号，每月 1 号带上月份，跨月的 30 天窗口不至于混淆。 */
function checkinCellText(value?: string | null): string {
  const text = value || ''
  if (text.length < 10) return ''
  const day = text.slice(8)
  return day === '01' ? `${Number(text.slice(5, 7))}/01` : day
}

/** 展开 / 收起某条打卡记录的用户详情：展开时懒加载，列表接口不带重字段。
 *
 * 锚点是「这一条记录」而不是「这个用户」：同一用户一天一条，列表里往往连续
 * 出现好几行，按用户渲染面板会在每行下面重复同一块内容。
 */
async function toggleCheckinDetail(item: AdminCheckin): Promise<void> {
  if (checkinAnchor.value?.id === item.id) {
    checkinAnchor.value = null
    checkinDetail.value = null
    return
  }
  const sameUser = checkinDetail.value?.user_id === item.user_id
  checkinAnchor.value = item
  // 同一用户换一行看：面板跟着换位置，已加载的 30 天数据直接复用
  if (sameUser) return
  checkinDetail.value = null
  checkinDetailLoading.value = true
  try {
    checkinDetail.value = await adminApi.userCheckins(key.value, item.user_id)
  } catch (e) {
    // 加载失败就收起面板，避免面板挂在锚点上却拿不到数据
    checkinAnchor.value = null
    uni.showToast({ title: '打卡详情加载失败', icon: 'none' })
  } finally {
    checkinDetailLoading.value = false
  }
}

/** 整站刷新：概览 + 当前列表（下拉刷新与顶栏刷新共用）。 */
async function refreshAll(): Promise<void> {
  if (!authed.value) {
    uni.stopPullDownRefresh()
    return
  }
  refreshing.value = true
  try {
    await Promise.all([loadOverview(), loadList(entity.value)])
  } finally {
    refreshing.value = false
    uni.stopPullDownRefresh()
  }
}

/* ------------------------------------------------------------------ 导航 */

function persistView(): void {
  saveAdminViewState({
    domain: domain.value,
    entity: entity.value,
    keyword: keyword.value,
    today: todayOnly.value,
    correct: answerFilter.value,
    range: rangeFilter.value,
    status: statusFilter.value,
    userId: userIdFilter.value,
    conversationId: convIdFilter.value,
    page: currentPage.value.page,
    size: pageSize.value
  })
}

/** 恢复上次的工作位置（H5 刷新 / 冷启动进入时）。 */
function restoreViewState(): void {
  const saved = loadAdminViewState()
  if (!saved) return
  const def = ENTITIES.find((item) => item.key === saved.entity)
  if (!def) return
  domain.value = def.domain
  entity.value = def.key
  keyword.value = saved.keyword || ''
  todayOnly.value = !!saved.today && def.supportsToday
  answerFilter.value = def.supportsCorrect ? ((saved.correct as '' | '1' | '0') || '') : ''
  rangeFilter.value = def.supportsRange ? (saved.range || '') : ''
  statusFilter.value = def.supportsStatus ? (saved.status || '') : ''
  userIdFilter.value = def.supportsIds ? (saved.userId || '') : ''
  convIdFilter.value = def.supportsConvId ? (saved.conversationId || '') : ''
  // 每页条数与页码必须一起恢复：只恢复页码不恢复条数，会取到不同数据段。
  const savedSize = Number(saved.size)
  if (PAGE_SIZE_OPTIONS.includes(savedSize)) pageSize.value = savedSize
  pageMap.value[def.key].page = Math.max(1, Number(saved.page) || 1)
}

function resetFilters(): void {
  keyword.value = ''
  todayOnly.value = false
  answerFilter.value = ''
  rangeFilter.value = ''
  statusFilter.value = ''
  userIdFilter.value = ''
  convIdFilter.value = ''
  checkinDetail.value = null
  checkinAnchor.value = null
}

function selectDomain(next: DomainKey): void {
  if (domain.value === next) return
  domain.value = next
  if (next === 'overview') {
    persistView()
    return
  }
  const first = ENTITIES.find((item) => item.domain === next)
  if (first) switchEntity(first.key, true)
}

/** 切换二级实体：清空筛选并回到第 1 页。 */
function switchEntity(next: EntityKey, force = false): void {
  if (!force && entity.value === next && domain.value !== 'overview') return
  const def = ENTITIES.find((item) => item.key === next) || ENTITIES[0]
  domain.value = def.domain
  entity.value = def.key
  resetFilters()
  pageMap.value[next].page = 1
  persistView()
  void loadList(next)
}

/** 概览卡下钻：切到实体 + 带上筛选 + 回到页面顶部。 */
async function drillTo(next: EntityKey, today = false): Promise<void> {
  const def = ENTITIES.find((item) => item.key === next) || ENTITIES[0]
  const sameContext =
    domain.value === def.domain && entity.value === next && todayOnly.value === today && !keyword.value
  domain.value = def.domain
  entity.value = next
  resetFilters()
  todayOnly.value = today && def.supportsToday
  // 只支持时间范围的实体（如打卡）用 range=today 承接「今日」语义，
  // 否则从「今日打卡」下钻会看到全站记录，与概览数字口径不一致。
  if (today && def.supportsRange) rangeFilter.value = 'today'
  pageMap.value[next].page = 1
  persistView()
  await nextTick()
  uni.pageScrollTo({ scrollTop: 0, duration: 200 })
  if (!sameContext) void loadList(next)
}

/* ------------------------------------------------------------------ 筛选 */

function search(): void {
  pageMap.value[entity.value].page = 1
  persistView()
  scrollToList()
  void loadList(entity.value)
}

function clearKeyword(): void {
  if (!keyword.value) return
  keyword.value = ''
  search()
}

function toggleToday(): void {
  todayOnly.value = !todayOnly.value
  pageMap.value[entity.value].page = 1
  persistView()
  void loadList(entity.value)
}

function setAnswerFilter(next: '' | '1' | '0'): void {
  if (answerFilter.value === next) return
  answerFilter.value = next
  answers.value.page = 1
  persistView()
  void loadList('answers')
}

/** 互动审核时间范围：全部 / 今日 / 近 7 天 / 近 30 天。 */
function setRangeFilter(next: string): void {
  if (rangeFilter.value === next) return
  rangeFilter.value = next
  pageMap.value[entity.value].page = 1
  persistView()
  void loadList(entity.value)
}

/** 消息审核状态：全部 / 正常 / 已标记 / 已隐藏。 */
function setStatusFilter(next: string): void {
  if (statusFilter.value === next) return
  statusFilter.value = next
  chatMessages.value.page = 1
  persistView()
  void loadList('chatMessages')
}

function clearFilters(): void {
  resetFilters()
  pageMap.value[entity.value].page = 1
  persistView()
  void loadList(entity.value)
}

/* ------------------------------------------------------------------ 分页 */

function scrollToList(): void {
  const query = uni.createSelectorQuery()
  query.select('#adm-list').boundingClientRect()
  query.selectViewport().scrollOffset()
  query.exec((res: Array<{ top?: number; scrollTop?: number }>) => {
    const rect = res && res[0]
    const viewport = res && res[1]
    if (!rect || !viewport || typeof rect.top !== 'number') return
    uni.pageScrollTo({ scrollTop: Math.max(0, rect.top + (viewport.scrollTop || 0) - 12), duration: 240 })
  })
}

function prevPage(): void {
  if (currentPage.value.page <= 1 || listLoading.value) return
  currentPage.value.page -= 1
  persistView()
  scrollToList()
  void loadList(entity.value)
}

function nextPage(): void {
  if (currentPage.value.page >= totalPages.value || listLoading.value) return
  currentPage.value.page += 1
  persistView()
  scrollToList()
  void loadList(entity.value)
}

/** 换每页条数：原页码在新档位下几乎必然失效，统一回到第 1 页再取 */
function changePageSize(next: number): void {
  if (next === pageSize.value || listLoading.value) return
  pageSize.value = next
  currentPage.value.page = 1
  persistView()
  void loadList(entity.value)
}

/** 跳页：输入已由分页条校验范围，这里再兜一层 */
function gotoPage(target: number): void {
  if (listLoading.value || target < 1 || target > totalPages.value) return
  if (target === currentPage.value.page) return
  currentPage.value.page = target
  persistView()
  scrollToList()
  void loadList(entity.value)
}

/* ------------------------------------------------------------------ 详情 */

function openDocument(id: number): void {
  uni.navigateTo({ url: `/pages/admin/document?id=${id}` })
}

function openCourse(id: number): void {
  uni.navigateTo({ url: `/pages/admin/course?id=${id}` })
}

function openKnowledge(id: number): void {
  uni.navigateTo({ url: `/pages/admin/knowledge?id=${id}` })
}

function openQuestion(id: number): void {
  uni.navigateTo({ url: `/pages/admin/question?id=${id}` })
}

/** 会话详情：密钥只在内存会话里，ID 走 URL，不暴露密钥。 */
function openConversation(id: number): void {
  if (!id) {
    uni.showToast({ title: '该好友还没有聊天会话', icon: 'none' })
    return
  }
  uni.navigateTo({ url: `/pages/admin/conversation?id=${id}` })
}

/* ------------------------------------------------------------------ 删除 */

const DELETE_TEXT: Record<DeleteKind, { title: string; impacts: string[]; acknowledge: boolean }> = {
  user: {
    title: '删除用户',
    impacts: [
      '该用户的全部课程与文档（含已上传文件）',
      '知识点、题目与全部答题记录',
      '复习任务、打卡、积分与好友关系',
      '此操作不可恢复'
    ],
    acknowledge: true
  },
  course: {
    title: '删除课程',
    impacts: ['课程下的所有文档', '文档关联的知识点、题目与答题记录', '此操作不可恢复'],
    acknowledge: false
  },
  document: {
    title: '删除文档',
    impacts: ['文档本身及其上传文件', '解析出的知识点、题目与作答记录', '此操作不可恢复'],
    acknowledge: false
  },
  knowledge: {
    title: '删除知识点',
    impacts: [
      '该知识点本身及其正文内容',
      '旗下全部题目与对应的答题记录',
      '关联的复习任务、收藏、记忆卡片与辅导会话',
      '此操作不可恢复'
    ],
    acknowledge: false
  }
}

function askDelete(kind: DeleteKind, id: number, name: string): void {
  const meta = DELETE_TEXT[kind]
  confirmState.value = {
    visible: true,
    kind,
    id,
    name,
    title: meta.title,
    impacts: meta.impacts,
    acknowledge: meta.acknowledge,
    reasonRequired: false,
    confirmText: '确认删除'
  }
}

/** 限制 / 解除用户互动：必须填写原因，写入后台处理记录。 */
function askRestriction(id: number, name: string, active: boolean): void {
  confirmState.value = {
    visible: true,
    kind: active ? 'restrict' : 'unrestrict',
    id,
    name,
    title: active ? '限制用户互动' : '解除互动限制',
    impacts: active
      ? ['该用户将无法发起新会话或发送消息', '已产生的聊天记录保留，管理员仍可审核', '处理原因将写入后台处理记录']
      : ['该用户可恢复发起会话与发送消息', '原限制原因与解除原因均保留在处理记录中'],
    acknowledge: false,
    reasonRequired: true,
    confirmText: active ? '确认限制' : '确认解除'
  }
}

/** 解除好友关系：列表按 A↔B 去重，这里一次解除双向记录。 */
function askDissolveFriendship(id: number, name: string): void {
  confirmState.value = {
    visible: true,
    kind: 'friendship',
    id,
    name,
    title: '解除好友关系',
    impacts: [
      '双向好友关系立即失效（一次解除双方记录）',
      '历史聊天记录与审核状态保留',
      '双方需重新申请好友才能继续互动'
    ],
    acknowledge: false,
    reasonRequired: true,
    confirmText: '确认解除'
  }
}

function closeConfirm(): void {
  confirmState.value.visible = false
  submitting.value = false
}

async function submitConfirm(reason = ''): Promise<void> {
  const state = confirmState.value
  if (state.kind === 'logout') {
    doLogout()
    return
  }
  if (state.reasonRequired && !reason.trim()) {
    uni.showToast({ title: '请填写处理原因', icon: 'none' })
    return
  }
  submitting.value = true
  try {
    if (state.kind === 'user') await adminApi.removeUser(key.value, state.id)
    else if (state.kind === 'course') await adminApi.removeCourse(key.value, state.id)
    else if (state.kind === 'document') await adminApi.removeDocument(key.value, state.id)
    else if (state.kind === 'knowledge') await adminApi.removeKnowledgePoint(key.value, state.id)
    else if (state.kind === 'restrict') await adminApi.restrictUser(key.value, state.id, reason)
    else if (state.kind === 'unrestrict') await adminApi.unrestrictUser(key.value, state.id, reason)
    else if (state.kind === 'friendship') await adminApi.removeFriendship(key.value, state.id, reason)
    closeConfirm()
    const toast = state.kind === 'restrict' ? '已限制互动' :
      state.kind === 'unrestrict' ? '已解除限制' :
      state.kind === 'friendship' ? '已解除好友' : '已删除'
    uni.showToast({ title: toast, icon: 'success' })
    await afterDelete()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    submitting.value = false
  }
}

/**
 * 删除成功后的统一刷新：
 * 1) 当前页码回 1 —— 删除可能让总页数变小，避免停留在越界的空页；
 * 2) 概览必须刷新，统计数字与列表保持一致。
 */
async function afterDelete(): Promise<void> {
  currentPage.value.page = 1
  persistView()
  await Promise.all([loadOverview(), loadList(entity.value)])
}

/* ------------------------------------------------------------------ 生命周期 */

onLoad(() => {
  // 密钥只存内存：页面重建后一律回到密钥输入态
  authed.value = false
  keyInput.value = ''
})

onPullDownRefresh(() => {
  void refreshAll()
})

/**
 * 从详情子页（课程/文档/知识点/题目/会话）返回时刷新：
 * 详情页里可能执行过删除，返回后列表与概览数字必须立刻对上。
 */
onShow(() => {
  if (!authed.value || !key.value) return
  void refreshAll()
})
</script>

<template>
  <admin-shell title="全站管理后台" :subtitle="authed ? '跨所有用户 · 密钥鉴权' : '需要管理员密钥'">
    <!-- 顶栏动作：刷新 + 退出（仅认证后）
         注意：#actions 必须保持「单一根节点」。
         小程序编译器会给多根节点的具名插槽自动包一层块级 view，
         这层包裹塞进 .adm-bar-actions 的 flex 行后会把两个按钮挤成上下两行；
         H5 没有这层包裹，所以同一份代码两端表现不一致。
         统一包成 .adm-bar-act-group（自身也是 flex 行）即可两端对齐。 -->
    <template v-if="authed" #actions>
      <view class="adm-bar-act-group">
        <view class="adm-bar-btn" :class="{ 'is-disabled': refreshing }" @tap="!refreshing && refreshAll()">
          <wd-icon name="refresh" size="32rpx" />
        </view>
        <view class="adm-bar-btn is-danger" @tap="askLogout">
          <wd-icon name="logout" size="30rpx" />
          <text>退出</text>
        </view>
      </view>
    </template>

    <!-- 功能区已迁移至正文左侧（见下方 .adm-console），顶栏仅保留标题与全局动作 -->

    <!-- ============================ 未认证：密钥登录 ============================ -->
    <view v-if="!authed" class="adm-auth">
      <view class="adm-auth-icon">
        <wd-icon name="lock-on" size="56rpx" />
      </view>
      <text class="t-h2">输入管理员密钥</text>
      <text class="adm-auth-hint">密钥仅保存在当前页面内存中，刷新或退出后需重新输入</text>
      <input
        v-model="keyInput"
        class="field adm-auth-field"
        type="text"
        password
        maxlength="64"
        placeholder="管理员密钥"
        placeholder-class="field-ph"
        confirm-type="done"
        @confirm="verify"
      />
      <text v-if="authError" class="adm-form-error">{{ authError }}</text>
      <button class="btn btn-primary btn-block" :disabled="verifying" @tap="verify">
        {{ verifying ? '验证中…' : '进入后台' }}
      </button>
    </view>

    <!-- ================= 认证后：左侧功能菜单 + 右侧主要内容 =================
         交互完全复用 selectDomain / switchEntity / drillTo，仅调整 DOM 归属：
         · 左侧 .adm-sidebar 承载一级域 + 二级实体，替代原顶部导航；
         · 右侧 .adm-content 承载概览与工作区，逻辑分支保持不变。 -->
    <view v-else class="adm-console">
      <view class="adm-sidebar">
        <view class="adm-sidebar-head">
          <wd-icon name="view-list" size="32rpx" />
          <text>功能菜单</text>
        </view>
        <!-- 一级域：概览 / 用户 / 内容 / 学习 / 互动 -->
        <view class="adm-domain-list">
          <view
            v-for="item in DOMAINS"
            :key="item.key"
            class="adm-domain"
            :class="{ 'is-active': domain === item.key }"
            @tap="selectDomain(item.key)"
          >
            <wd-icon :name="item.icon" size="30rpx" />
            <text class="adm-domain-text">{{ item.label }}</text>
            <wd-icon v-if="domain === item.key" name="arrow-right" size="22rpx" class="adm-domain-arrow" />
          </view>
        </view>
        <!-- 二级实体：所选域下的数据条目，竖向列表替代原横向滚动条 -->
        <view v-if="domain !== 'overview'" class="adm-entity-side">
          <view class="adm-side-label">数据条目</view>
          <view
            v-for="item in domainEntities"
            :key="item.key"
            class="adm-entity-side-item"
            :class="{ 'is-active': entity === item.key }"
            @tap="switchEntity(item.key)"
          >
            <wd-icon :name="item.icon" size="26rpx" />
            <text class="adm-entity-side-text">{{ item.label }}</text>
            <text class="adm-entity-side-count">{{ formatCount(entityCounts[item.key]) }}</text>
          </view>
        </view>
      </view>

      <view class="adm-content">
    <!-- ============================ 概览 ============================ -->
    <template v-if="domain === 'overview'">
      <admin-state
        v-if="overviewError && !overview"
        state="error"
        title="概览加载失败"
        desc="请检查网络或密钥是否仍然有效"
        action-text="重试"
        @action="loadOverview"
      />

      <template v-else>
        <admin-section title="全站规模" :sub="overviewLoading ? '更新中…' : '点击卡片查看明细'">
          <view class="grid-2">
            <view
              v-for="card in scaleCards"
              :key="card.key"
              class="stat-card adm-drill"
              :class="card.tone"
              @tap="drillTo(card.key)"
            >
              <text class="stat-num">{{ formatCount(card.value) }}</text>
              <text class="stat-label">{{ card.label }}</text>
              <view class="adm-drill-foot">
                <text>查看明细</text>
                <wd-icon name="arrow-right" size="22rpx" />
              </view>
            </view>
          </view>
        </admin-section>

        <admin-section title="今日动态" sub="按本地自然日统计">
          <view class="adm-today">
            <view
              v-for="item in todayCards"
              :key="item.key"
              class="adm-today-item"
              @tap="drillTo(item.key, true)"
            >
              <text class="adm-today-num">{{ formatCount(item.value) }}</text>
              <text class="t-caption t-muted">{{ item.label }}</text>
            </view>
          </view>
          <view class="stat-track">
            <view class="stat-track-fill" :style="{ width: `${correctRate}%` }" />
          </view>
          <view class="adm-result">
            <text>全站答题正确率</text>
            <text class="t-semi t-primary">{{ correctRate }}%</text>
          </view>
        </admin-section>

        <admin-section title="扩展能力" sub="只读指标">
          <view class="adm-plain-grid">
            <view v-for="item in plainStats" :key="item.label" class="adm-plain">
              <text class="adm-plain-num">{{ formatCount(item.value) }}</text>
              <text class="adm-plain-label">{{ item.label }}</text>
            </view>
          </view>
        </admin-section>
      </template>
    </template>

    <!-- ============================ 工作区：实体列表 ============================ -->
    <template v-else>
      <view id="adm-list">
        <admin-section :title="entityDef.label" :count="formatCount(currentPage.total)">
          <!-- 工具条 -->
          <view class="adm-toolbar">
            <view class="adm-search">
              <wd-icon name="search" size="28rpx" color="#9ca3af" />
              <input
                v-model="keyword"
                class="adm-search-input"
                :placeholder="entityDef.placeholder"
                placeholder-class="adm-search-ph"
                confirm-type="search"
                @confirm="search"
              />
              <wd-icon
                v-if="keyword"
                name="close-circle-filled"
                size="28rpx"
                color="#9ca3af"
                @tap="clearKeyword"
              />
            </view>
            <view class="btn btn-sm btn-primary" @tap="search">搜索</view>
          </view>

          <!-- 精确检索：会话/消息看用户 ID + 会话 ID，打卡只看用户 ID -->
          <view v-if="entityDef.supportsIds || entityDef.supportsConvId" class="adm-id-filters">
            <input
              v-if="entityDef.supportsIds"
              v-model="userIdFilter"
              class="field adm-id-input"
              type="number"
              placeholder="用户 ID（精确）"
              placeholder-class="field-ph"
              confirm-type="search"
              @confirm="search"
            />
            <input
              v-if="entityDef.supportsConvId"
              v-model="convIdFilter"
              class="field adm-id-input"
              type="number"
              placeholder="会话 ID（精确）"
              placeholder-class="field-ph"
              confirm-type="search"
              @confirm="search"
            />
          </view>

          <!-- 筛选 -->
          <view v-if="entityDef.supportsToday || entityDef.supportsCorrect || entityDef.supportsRange || entityDef.supportsStatus" class="adm-filters">
            <view
              v-if="entityDef.supportsToday"
              class="adm-chip"
              :class="{ 'is-active': todayOnly }"
              @tap="toggleToday"
            >
              <wd-icon name="calendar" size="22rpx" />
              <text>仅看今日</text>
            </view>
            <template v-if="entityDef.supportsCorrect">
              <view class="adm-chip" :class="{ 'is-active': answerFilter === '' }" @tap="setAnswerFilter('')">全部</view>
              <view class="adm-chip is-ok" :class="{ 'is-active': answerFilter === '1' }" @tap="setAnswerFilter('1')">答对</view>
              <view class="adm-chip is-bad" :class="{ 'is-active': answerFilter === '0' }" @tap="setAnswerFilter('0')">答错</view>
            </template>
            <template v-if="entityDef.supportsRange">
              <view
                v-for="item in RANGE_CHIPS"
                :key="item.value"
                class="adm-chip"
                :class="{ 'is-active': rangeFilter === item.value }"
                @tap="setRangeFilter(item.value)"
              >{{ item.label }}</view>
            </template>
            <template v-if="entityDef.supportsStatus">
              <view class="adm-chip" :class="{ 'is-active': statusFilter === '' }" @tap="setStatusFilter('')">全部</view>
              <view class="adm-chip" :class="{ 'is-active': statusFilter === 'normal' }" @tap="setStatusFilter('normal')">正常</view>
              <view class="adm-chip is-bad" :class="{ 'is-active': statusFilter === 'flagged' }" @tap="setStatusFilter('flagged')">已标记</view>
              <view class="adm-chip is-bad" :class="{ 'is-active': statusFilter === 'hidden' }" @tap="setStatusFilter('hidden')">已隐藏</view>
            </template>
          </view>

          <!-- 已生效的筛选条件 -->
          <view v-if="hasFilters" class="adm-active-bar">
            <text>已筛选：{{ filterSummary }}</text>
            <text class="adm-active-clear" @tap="clearFilters">清除筛选</text>
          </view>

          <view class="adm-result">
            <!-- 打卡按用户聚合，条数口径是「人」，另附打卡总次数避免与上方累计数字对不上 -->
            <text v-if="entity === 'checkins'">共 {{ formatCount(currentPage.total) }} 人 · {{ formatCount(checkins.checkin_records || 0) }} 次打卡</text>
            <text v-else>共 {{ formatCount(currentPage.total) }} 条</text>
            <text v-if="listLoading && currentPage.items.length">加载中…</text>
            <text v-else>第 {{ currentPage.page }} / {{ totalPages }} 页</text>
          </view>

          <!-- 状态：骨架 / 错误 / 空 -->
          <admin-state v-if="showSkeleton" state="loading" :rows="5" />
          <admin-state
            v-else-if="listError"
            state="error"
            title="列表加载失败"
            desc="网络或服务异常，重试即可恢复"
            action-text="重试"
            @action="loadList(entity)"
          />
          <admin-state
            v-else-if="!currentPage.items.length"
            state="empty"
            :title="hasFilters ? '没有符合条件的数据' : `暂无${entityDef.label}`"
            :desc="hasFilters ? '可以放宽关键词或清除筛选条件' : '全站还没有产生这类数据'"
            :action-text="hasFilters ? '清除筛选' : ''"
            @action="clearFilters"
          />

          <!-- 用户 -->
          <view v-else-if="entity === 'users'" class="adm-rows">
            <view v-for="u in users.items" :key="u.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ u.nickname }}</text>
                  <text class="adm-row-id">#{{ u.id }}</text>
                  <admin-tag v-if="u.has_openid" text="微信" tone="success" />
                  <admin-tag v-if="u.restricted" text="互动受限" tone="danger" />
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric"><text class="adm-metric-num">{{ u.courses }}</text>课程</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ u.documents }}</text>文档</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ u.answers }}</text>答题</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ u.checkins }}</text>打卡</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ formatCount(u.points) }}</text>积分</text>
                </view>
                <text class="adm-row-sub">注册于 {{ fromNow(u.created_at) || '—' }}</text>
              </view>
              <view class="adm-row-side">
                <view
                  class="adm-act"
                  :class="u.restricted ? 'is-ok' : 'is-warn'"
                  @tap="askRestriction(u.id, u.nickname, !u.restricted)"
                >
                  <wd-icon :name="u.restricted ? 'lock-off' : 'lock-on'" size="30rpx" />
                </view>
                <view class="adm-act is-danger" @tap="askDelete('user', u.id, u.nickname)">
                  <wd-icon name="delete" size="30rpx" />
                </view>
              </view>
            </view>
          </view>

          <!-- 课程 -->
          <view v-else-if="entity === 'courses'" class="adm-rows">
            <view
              v-for="c in courses.items"
              :key="c.id"
              class="adm-row is-tappable"
              @tap="openCourse(c.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ c.name }}</text>
                  <text class="adm-row-id">#{{ c.id }}</text>
                  <admin-tag v-if="c.deleted" text="已删除" tone="danger" />
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric">所属用户 <text class="adm-metric-num">{{ c.owner }}</text></text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ c.documents }}</text>文档</text>
                </view>
                <text class="adm-row-sub">创建于 {{ fromNow(c.created_at) || '—' }}</text>
              </view>
              <view class="adm-row-side">
                <view class="adm-act is-danger" @tap.stop="askDelete('course', c.id, c.name)">
                  <wd-icon name="delete" size="30rpx" />
                </view>
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 文档 -->
          <view v-else-if="entity === 'documents'" class="adm-rows">
            <view
              v-for="d in documents.items"
              :key="d.id"
              class="adm-row is-tappable"
              @tap="openDocument(d.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ d.filename }}</text>
                  <text class="adm-row-id">#{{ d.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag :text="docStatusMeta(d.status).text" :tone="docStatusMeta(d.status).tone" />
                  <admin-tag :text="fileFormatMeta(d.file_format).text" tone="neutral" />
                  <admin-tag v-if="d.deleted" text="已删除" tone="danger" />
                </view>
                <text class="adm-row-sub">{{ d.owner }} / {{ d.course_name }} · {{ d.page_count || 0 }} {{ unitOfFormat(d.file_format) }}</text>
              </view>
              <view class="adm-row-side">
                <view class="adm-act is-danger" @tap.stop="askDelete('document', d.id, d.filename)">
                  <wd-icon name="delete" size="30rpx" />
                </view>
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 知识点 -->
          <view v-else-if="entity === 'knowledge'" class="adm-rows">
            <view
              v-for="k in knowledge.items"
              :key="k.id"
              class="adm-row is-tappable"
              @tap="openKnowledge(k.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ k.title }}</text>
                  <text class="adm-row-id">#{{ k.id }}</text>
                </view>
                <text class="adm-row-sub">{{ k.owner }} / {{ k.course_name }} / {{ k.filename }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ pageRange(k.page_start, k.page_end) || '—' }}</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ k.questions }}</text>题</text>
                </view>
              </view>
              <view class="adm-row-side">
                <view class="adm-act is-danger" @tap.stop="askDelete('knowledge', k.id, k.title)">
                  <wd-icon name="delete" size="30rpx" />
                </view>
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 题目 -->
          <view v-else-if="entity === 'questions'" class="adm-rows">
            <view
              v-for="q in questions.items"
              :key="q.id"
              class="adm-row is-tappable"
              @tap="openQuestion(q.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ q.question_text }}</text>
                  <text class="adm-row-id">#{{ q.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag :text="typeText(q.question_type)" tone="primary" />
                  <admin-tag :text="difficultyMeta(q.difficulty).text" :tone="difficultyMeta(q.difficulty).tone" />
                  <admin-tag :text="sourceMeta(q.source_type).text" :tone="sourceMeta(q.source_type).tone" />
                </view>
                <text class="adm-row-sub">{{ q.owner }} · {{ q.knowledge_point }}</text>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 答题记录 -->
          <view v-else-if="entity === 'answers'" class="adm-rows">
            <view
              v-for="a in answers.items"
              :key="a.id"
              class="adm-row is-tappable"
              @tap="openQuestion(a.question_id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ a.nickname }}</text>
                  <admin-tag :text="a.is_correct ? '答对' : '答错'" :tone="a.is_correct ? 'success' : 'danger'" />
                  <text class="adm-row-id">#{{ a.id }}</text>
                </view>
                <text class="adm-row-sub">{{ a.question_text }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ typeText(a.question_type) }}</text>
                  <text class="adm-metric">{{ a.knowledge_point }}</text>
                  <text class="adm-metric">{{ fromNow(a.answered_at) }}</text>
                </view>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 打卡：行内可展开该用户最近 30 天的具体打卡情况 -->
          <view v-else-if="entity === 'checkins'" class="adm-rows">
            <template v-for="c in checkins.items" :key="c.id">
              <view
                class="adm-row is-tappable"
                :class="{ 'is-open': checkinAnchor?.id === c.id }"
                @tap="toggleCheckinDetail(c)"
              >
                <view class="adm-row-main">
                  <view class="adm-row-title">
                    <text class="adm-row-title-text">{{ c.nickname }}</text>
                    <text class="adm-row-id">#{{ c.user_id }}</text>
                    <admin-tag
                      v-if="c.streak >= 2"
                      :text="`连续 ${c.streak} 天`"
                      tone="success"
                    />
                  </view>
                  <view class="adm-row-metrics">
                    <text class="adm-metric">打卡日期 <text class="adm-metric-num">{{ c.checkin_date || '—' }}</text></text>
                    <text class="adm-metric">累计 <text class="adm-metric-num">{{ c.checkin_days }}</text> 天</text>
                  </view>
                  <text v-if="c.first_date" class="adm-row-sub">首次打卡 {{ c.first_date }}</text>
                </view>
                <view class="adm-row-side">
                  <wd-icon
                    class="adm-chev"
                    :name="checkinAnchor?.id === c.id ? 'arrow-up' : 'arrow-down'"
                    size="26rpx"
                  />
                </view>
              </view>

              <!-- 展开：最近 30 天逐日状态 + 累计/连续/本月 -->
              <view v-if="checkinAnchor?.id === c.id" class="adm-checkin-panel">
                <view v-if="checkinDetailLoading" class="adm-checkin-loading">打卡详情加载中…</view>
                <template v-else>
                  <view class="adm-checkin-stats">
                    <view class="adm-checkin-stat">
                      <text class="adm-checkin-num">{{ checkinDetail.total }}</text>
                      <text class="adm-checkin-label">累计天数</text>
                    </view>
                    <view class="adm-checkin-stat">
                      <text class="adm-checkin-num">{{ checkinDetail.streak }}</text>
                      <text class="adm-checkin-label">连续天数</text>
                    </view>
                    <view class="adm-checkin-stat">
                      <text class="adm-checkin-num">{{ checkinDetail.month_count }}</text>
                      <text class="adm-checkin-label">本月打卡</text>
                    </view>
                  </view>
                  <view class="adm-checkin-meta">
                    <text>首次 {{ checkinDetail.first_date || '—' }}</text>
                    <text>最近 {{ checkinDetail.last_date || '—' }}</text>
                    <text>{{ (checkinDetail.window.start || '').slice(5) }} ~ {{ (checkinDetail.window.end || '').slice(5) }}</text>
                  </view>

                  <!-- 本条记录的具体打卡时刻：列表行只给了相对时间，这里补上精确时间 -->
                  <view class="adm-checkin-now">
                    <wd-icon name="time" size="24rpx" />
                    <text class="adm-checkin-now-text">打卡于 {{ formatClock(c.created_at) || '—' }}</text>
                    <text class="adm-checkin-now-date">{{ c.checkin_date }}</text>
                  </view>
                  <view class="adm-checkin-grid">
                    <view
                      v-for="day in checkinDetail.recent"
                      :key="day.date || ''"
                      class="adm-checkin-cell"
                      :class="{ 'is-checked': day.checked, 'is-today': day.is_today }"
                    >
                      <text
                        class="adm-checkin-cell-text"
                        :class="{ 'is-month-first': (day.date || '').slice(8) === '01' }"
                      >{{ checkinCellText(day.date) }}</text>
                    </view>
                  </view>

                  <!-- 最近 10 次打卡时刻：核对「几点打卡 / 是否补卡」用；只有一条时上面那行已说明，不重复列 -->
                  <view v-if="(checkinDetail.records || []).length > 1" class="adm-checkin-times">
                    <view class="adm-checkin-times-head">
                      <text class="adm-checkin-times-title">最近打卡时间</text>
                      <text class="adm-checkin-times-sub">共 {{ checkinDetail.records.length }} 次</text>
                    </view>
                    <view
                      v-for="(r, idx) in checkinDetail.records"
                      :key="r.date || idx"
                      class="adm-checkin-time-row"
                    >
                      <text class="adm-checkin-time-date">{{ r.date }}</text>
                      <text class="adm-checkin-time-clock">{{ formatClock(r.checkin_at) || '—' }}</text>
                    </view>
                  </view>
                  <text class="adm-checkin-hint">色块为已打卡，边框标记今天；点击行展开或关闭详情</text>
                </template>
              </view>
            </template>
          </view>

          <!-- 好友关系：可下钻到会话、可解除关系 -->
          <view v-else-if="entity === 'friendships'" class="adm-rows">
            <view v-for="f in friendships.items" :key="f.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ f.user }} ↔ {{ f.friend }}</text>
                  <text class="adm-row-id">#{{ f.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag :text="friendStatusMeta(f.status).text" :tone="friendStatusMeta(f.status).tone" />
                  <!-- 双向关系在库里是两条记录，列表已合并为一行，这里点明避免误以为漏数据 -->
                  <admin-tag v-if="f.records > 1" text="双向" tone="neutral" />
                </view>
                <text class="adm-row-sub">建立于 {{ fromNow(f.created_at) || '—' }}</text>
              </view>
              <view class="adm-row-side">
                <view class="adm-act" @tap="openConversation(f.conversation_id)">
                  <wd-icon name="chat" size="30rpx" />
                </view>
                <view class="adm-act is-danger" @tap="askDissolveFriendship(f.id, `${f.user} ↔ ${f.friend}`)">
                  <wd-icon name="usergroup-clear" size="30rpx" />
                </view>
              </view>
            </view>
          </view>

          <!-- 会话记录 -->
          <view v-else-if="entity === 'chatConversations'" class="adm-rows">
            <view
              v-for="c in chatConversations.items"
              :key="c.id"
              class="adm-row is-tappable"
              @tap="openConversation(c.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ c.user }} ↔ {{ c.peer }}</text>
                  <text class="adm-row-id">#{{ c.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag v-if="c.flagged" :text="`标记 ${c.flagged}`" tone="warning" />
                  <admin-tag v-if="c.hidden" :text="`隐藏 ${c.hidden}`" tone="danger" />
                  <admin-tag v-if="c.owner_restricted" text="发起方受限" tone="danger" />
                  <admin-tag v-if="c.peer_restricted" text="对方受限" tone="danger" />
                </view>
                <text class="adm-row-sub">{{ c.last_message || '暂无消息' }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric"><text class="adm-metric-num">{{ c.messages }}</text>条消息</text>
                  <text class="adm-metric">{{ fromNow(c.last_message_at) || '—' }}</text>
                </view>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 对话消息：直接查看原文与审核状态，点击进会话详情处置 -->
          <view v-else-if="entity === 'chatMessages'" class="adm-rows">
            <view
              v-for="m in chatMessages.items"
              :key="m.id"
              class="adm-row is-tappable"
              @tap="openConversation(m.conversation_id || 0)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ m.sender }}</text>
                  <text class="adm-row-id">#{{ m.id }}</text>
                  <admin-tag :text="moderationMeta(m.state).text" :tone="moderationMeta(m.state).tone" />
                </view>
                <view class="adm-msg-quote">{{ m.content }}</view>
                <text class="adm-row-sub">{{ m.participants }} · {{ fromNow(m.created_at) || '—' }}</text>
                <text v-if="m.reason" class="adm-row-sub">处理原因：{{ m.reason }}</text>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 互动限制 -->
          <view v-else-if="entity === 'restrictions'" class="adm-rows">
            <view v-for="r in restrictions.items" :key="r.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ r.nickname }}</text>
                  <text class="adm-row-id">#{{ r.user_id }}</text>
                  <admin-tag :text="r.active ? '限制中' : '已解除'" :tone="r.active ? 'danger' : 'success'" />
                </view>
                <text class="adm-row-sub">原因：{{ r.reason }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ r.operator }}</text>
                  <text class="adm-metric">指纹 {{ r.key_hint }}</text>
                  <text class="adm-metric">{{ fromNow(r.updated_at) || '—' }}</text>
                </view>
              </view>
              <view v-if="r.active" class="adm-row-side">
                <view class="adm-act is-ok" @tap="askRestriction(r.user_id, r.nickname, false)">
                  <wd-icon name="lock-off" size="30rpx" />
                </view>
              </view>
            </view>
          </view>

          <!-- 处理记录：每次审核操作都留痕，含操作人与密钥指纹 -->
          <view v-else class="adm-rows">
            <view v-for="log in auditLogs.items" :key="log.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <admin-tag
                    :text="auditActionMeta(log.action).text"
                    :tone="auditActionMeta(log.action).tone"
                  />
                  <text class="adm-row-id">#{{ log.id }}</text>
                </view>
                <text class="adm-row-sub">{{ log.target_label }}</text>
                <text class="adm-row-sub">原因：{{ log.reason || '—' }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ log.operator }}</text>
                  <text class="adm-metric">指纹 {{ log.key_hint }}</text>
                  <text class="adm-metric">{{ fromNow(log.created_at) || '—' }}</text>
                </view>
              </view>
            </view>
          </view>

          <admin-pager
            :page="currentPage.page"
            :total-pages="totalPages"
            :total="currentPage.total"
            :size="pageSize"
            :loading="listLoading"
            @prev="prevPage"
            @next="nextPage"
            @size="changePageSize"
            @goto="gotoPage"
          />
        </admin-section>
      </view>
    </template>
      </view><!-- /adm-content -->
    </view><!-- /adm-console -->

    <!-- 危险操作确认 -->
    <admin-confirm
      :visible="confirmState.visible"
      :title="confirmState.title"
      :target="confirmState.name"
      :impacts="confirmState.impacts"
      :acknowledge="confirmState.acknowledge"
      :reason-required="confirmState.reasonRequired"
      :tone="confirmState.kind === 'logout' ? 'primary' : 'danger'"
      :confirm-text="confirmState.confirmText"
      :loading="submitting"
      @cancel="closeConfirm"
      @confirm="submitConfirm"
    />
  </admin-shell>
</template>

