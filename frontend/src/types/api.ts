/**
 * 接口数据契约（与 backend/app/models.py 的 to_dict 和 services 返回值一一对应）。
 * 页面与请求层都从这里取类型，避免字段名口口相传。
 */

export type DocStatus = 'uploaded' | 'parsing' | 'parsed' | 'failed'
export type QuestionType = 'single' | 'multiple' | 'boolean' | 'fill' | 'essay'
export type Difficulty = 'easy' | 'medium' | 'hard'
export type ReviewResult = 'know' | 'unknown'

export interface User {
  id: number
  nickname: string
  avatar_url: string | null
  created_at: string
}

/** POST /auth/login、/auth/register、/auth/wechat-login */
export interface LoginData {
  token: string
  user: User
}

/** POST /auth/avatar 上传成功后返回的头像地址（可能是相对路径） */
export interface AvatarResult {
  avatar_url: string
}

/** POST /auth/change-password：当前 token 仍有效，返回最新用户资料 */
export interface ChangePasswordResult {
  user: User
}

export interface Course {
  id: number
  name: string
  description: string | null
  document_count: number
  updated_at: string
}

export interface DocumentItem {
  id: number
  course_id: number
  filename: string
  file_size: number
  status: DocStatus
  /** PDF 为真实页数；docx/md 为章节数；image 为图片数；text 为段落数 */
  page_count: number
  /** 来源格式：pdf / docx / md / text / image */
  file_format?: 'pdf' | 'docx' | 'md' | 'text' | 'image' | string
  summary: string | null
  error_message: string | null
  created_at: string
  /** 仅图片文档返回：带短时签名的原图地址，可直接作为 <image src> 使用 */
  preview_url?: string
}

export interface CourseDetail extends Course {
  documents: DocumentItem[]
}

export interface KnowledgePoint {
  id: number
  document_id: number
  title: string
  summary: string | null
  page_start: number
  page_end: number
  section_title: string | null
  favorited: boolean
}

export interface DocumentDetail extends DocumentItem {
  knowledge_points: KnowledgePoint[]
}

/** GET /documents/{id}/parse-status：异步解析轮询结果 */
export interface ParseStatus {
  document_id: number
  status: DocStatus
  error_message: string | null
  knowledge_count: number
  page_count: number
  task_status?: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled' | null
  task_attempts?: number
  task_max_attempts?: number
  task_error?: string | null
}

/** POST /documents/upload：解析失败也是 200，需按 status 判断 */
export interface UploadResult {
  document_id: number
  status: DocStatus
  error_message: string | null
  knowledge_count: number
}

/** 真题来源信息：仅 source_type=exam 时下发 */
export interface QuestionSource {
  exam_type: 'kaoyan' | 'guokao' | 'shengkao' | 'sample'
  subject: string
  year: number | null
  region: string | null
  paper: string | null
  question_no: string | null
  label: string
  license: string | null
  verified: boolean
}

export interface Question {
  id: number
  knowledge_point_id: number
  question_type: QuestionType
  difficulty: Difficulty
  question_text: string
  options: string[]
  /** ai=模型生成，exam=真题题库 */
  source_type?: 'ai' | 'exam'
  source?: QuestionSource
  /** 当前用户作答状态（题目列表接口下发，用于退出后继续练习） */
  answered?: boolean
  answer_count?: number
  last_is_correct?: boolean | null
}

export interface GenerateResult {
  knowledge_point_id: number
  count: number
  questions: Question[]
  /** 本次出题的来源构成，用于页面提示“真题 N + AI M” */
  source_breakdown?: { exam: number; ai: number }
}

export interface AnswerResult {
  is_correct: boolean
  correct_answer: string
  explanation: string
}

export interface ReviewTask {
  id: number
  knowledge_point_id: number
  title: string
  summary: string | null
  page_start: number | null
  page_end: number | null
  /** 来源文档格式：pdf 用「页」，docx/md 用「节」 */
  file_format: string | null
  due_at: string
  status: string
  review_count: number
  ease_factor: number
  overdue: boolean
}

export interface ReviewToday {
  today: ReviewTask[]
  overdue: ReviewTask[]
  upcoming: ReviewTask[]
  total: number
}

export interface ReviewCompleteResult {
  task_id: number
  status: string
  next_due_at: string
  interval_days: number
  /** 本次获得的积分（同一任务重复完成为 0） */
  points_earned: number
  points_total: number
  reason_label: string
}

export interface Mistake {
  record_id: number
  question_id: number
  question_text: string
  question_type: QuestionType
  options: string[]
  difficulty: Difficulty
  knowledge_point_id: number
  knowledge_title: string
  /** 最近一次答错时提交的答案 */
  user_answer: string
  /** 可读的正确答案（选择题含选项全文） */
  correct_answer: string
  /** 题目解析 */
  explanation: string
  source_type: 'ai' | 'exam'
  source?: { label: string } | null
  wrong_count: number
  last_answered_at: string
}

/** 错题讲解：错因归类 + 一步式提示，来源绑定原文页码 */
export interface MistakeExplanation {
  question_id: number
  category: string
  explanation: string
  sources: Array<{
    page_start: number
    page_end: number
    knowledge_point_id: number
    title: string
  }>
}

export interface FavoriteResult {
  knowledge_point_id: number
  favorited: boolean
}

export interface AskSource {
  page_start: number
  page_end: number
  knowledge_point_id?: number
  title?: string
  section_title?: string | null
  source_label?: string
  excerpt?: string
  score?: number
}

export interface AskResult {
  answer: string
  sources: AskSource[]
  retrieval_mode?: 'keyword' | 'hybrid'
}

export interface CourseProgress {
  course_id: number
  name: string
  document_count: number
  knowledge_count: number
}

export interface StatsSummary {
  today_review_count: number
  overdue_count: number
  checked_in_today: boolean
  study_days: number
  streak_days: number
  answered_today: number
  total_answered: number
  correct_rate: number
  favorite_count: number
  /** 累计积分与今日新增积分 */
  points: number
  today_points: number
  courses: CourseProgress[]
  recommendations: LearningRecommendation[]
}

export interface LearningRecommendation {
  knowledge_point_id: number
  document_id: number
  document_name: string
  course_id: number
  course_name: string
  title: string
  summary: string | null
  page_start: number
  page_end: number
  file_format: string
  mastery_score: number
  attempts: number
  correct_count: number
  last_result: 'correct' | 'wrong' | null
  last_rating: FlashcardRating | null
  last_studied_at: string | null
  reason: string
}

/** 学习日历：已学习（打卡）日期，供统计卡跳转的日历视图使用 */
export interface CheckinDates {
  dates: string[]
  total: number
  streak_days: number
}

/** 指定日期答题明细 */
export interface AnswerDetails {
  date: string
  total: number
  correct: number
  correct_rate: number
  items: Array<{
    id: number
    answered_at: string | null
    is_correct: boolean
    user_answer: string
    question_text: string
    knowledge_title: string
    course_name: string
  }>
}

/** 总正确率分解：整体 / 按课程 / 按知识点 */
export interface AccuracyDetail {
  total: number
  correct: number
  correct_rate: number
  by_course: Array<{ id: number; name: string; answered: number; correct: number; correct_rate: number }>
  by_knowledge: Array<{ id: number; name: string; answered: number; correct: number; correct_rate: number }>
}

/** 全站管理员后台：密钥鉴权，跨所有用户统计与管理。 */
export interface AdminOverview {
  users: number
  courses: number
  documents: number
  knowledge_points: number
  questions: number
  answer_records: number
  review_tasks: number
  checkins: number
  /** 打过卡的人数：打卡列表按用户聚合，实体条数用它才对得上 */
  checkin_users: number
  favorites: number
  friendships: number
  chat_conversations: number
  chat_messages: number
  chat_flagged: number
  chat_hidden: number
  restricted_users: number
  audit_logs: number
  tutor_sessions: number
  mock_exams: number
  total_points: number
  new_users_today: number
  answers_today: number
  checkins_today: number
  correct_rate: number
}

export interface AdminUser {
  id: number
  nickname: string
  has_openid: boolean
  points: number
  courses: number
  documents: number
  answers: number
  checkins: number
  restricted: boolean
  created_at: string | null
}

export interface AdminCourse {
  id: number
  name: string
  owner: string
  user_id: number
  documents: number
  deleted: boolean
  created_at: string | null
}

export interface AdminDocument {
  id: number
  filename: string
  course_id: number
  course_name: string
  owner: string
  status: string
  file_format: string
  page_count: number
  deleted: boolean
  created_at: string | null
}

export interface AdminKnowledgePoint {
  id: number
  title: string
  document_id: number
  filename: string
  course_name: string
  owner: string
  questions: number
  page_start: number
  page_end: number
}

export interface AdminQuestion {
  id: number
  question_type: string
  difficulty: string
  question_text: string
  knowledge_point: string
  filename: string
  owner: string
  source_type: string
}

export interface AdminAnswer {
  id: number
  user_id: number
  nickname: string
  question_id: number
  question_type: string
  question_text: string
  knowledge_point: string
  user_answer: string | null
  is_correct: boolean
  answered_at: string | null
}

/** 文档详情：知识点列表带各自的题量与答题量。 */
export interface AdminDocumentDetail {
  id: number
  filename: string
  course_id: number
  course_name: string
  owner: string
  owner_id: number
  status: string
  file_format: string
  file_size: number
  page_count: number
  summary: string | null
  error_message: string | null
  deleted: boolean
  created_at: string | null
  /** 图片类文档的短时签名原图地址（相对路径，其它格式为空串） */
  preview_url: string
  knowledge_points: Array<{
    id: number
    title: string
    page_start: number
    page_end: number
    questions: number
    answers: number
  }>
  question_total: number
  answer_total: number
}

/** 课程详情：归属用户 + 文档清单（各带知识点/题目/作答量）+ 全课程汇总。 */
export interface AdminCourseDetail {
  id: number
  name: string
  description: string | null
  deleted: boolean
  created_at: string | null
  owner: string
  owner_id: number
  documents: Array<{
    id: number
    filename: string
    status: string
    file_format: string
    page_count: number
    deleted: boolean
    created_at: string | null
    knowledge_points: number
    questions: number
    answers: number
  }>
  stats: {
    documents: number
    knowledge_points: number
    questions: number
    answers: number
    mock_exams: number
  }
}

/** 知识点详情：正文/摘要/来源位置 + 归属链路 + 旗下题目与作答统计。 */
export interface AdminKnowledgePointDetail {
  id: number
  title: string
  section_title: string | null
  summary: string | null
  content: string
  /** 正文超长时后端只下发前若干字符 */
  content_truncated: boolean
  page_start: number
  page_end: number
  created_at: string | null
  document: { id: number; filename: string; file_format: string; page_count: number }
  course: { id: number; name: string }
  owner: string
  owner_id: number
  questions: Array<{
    id: number
    question_type: string
    difficulty: string
    source_type: string
    question_text: string
    answers: number
    correct: number
  }>
  stats: {
    questions: number
    answers: number
    correct: number
    wrong: number
    accuracy: number
    users: number
    favorites: number
    flashcards: number
    review_tasks: number
    tutor_sessions: number
  }
}

/** 题目详情：完整题干/选项/答案解析 + 归属 + 作答统计。 */
export interface AdminQuestionDetail {
  id: number
  question_type: string
  difficulty: string
  question_text: string
  options: string[]
  answer_text: string | null
  explanation: string | null
  source_type: string
  knowledge_point: { id: number; title: string; page_start: number; page_end: number }
  document: { id: number; filename: string }
  course: { id: number; name: string }
  owner: string
  stats: { answers: number; correct: number; wrong: number; accuracy: number; users: number }
}

/** 某题的单条作答记录（后台核对用）。 */
export interface AdminQuestionAnswer {
  id: number
  user_id: number
  nickname: string
  user_answer: string | null
  is_correct: boolean
  answered_at: string | null
}

export interface AdminQuestionAnswersPage extends AdminPage<AdminQuestionAnswer> {
  correct: string
}

export interface AdminCheckin {
  id: number
  user_id: number
  nickname: string
  checkin_date: string | null
  created_at: string | null
  /** 该用户累计打卡天数（按用户全量记录算，不受筛选影响） */
  checkin_days: number
  /** 该用户当前连续打卡天数（今天未打卡则从昨天往前数） */
  streak: number
  /** 该用户首次打卡日期 */
  first_date: string | null
}

/** 打卡详情：最近 N 天逐日状态 + 累计/连续/本月统计 */
export interface AdminCheckinDetail {
  user_id: number
  nickname: string
  avatar_url: string | null
  total: number
  streak: number
  month_count: number
  first_date: string | null
  last_date: string | null
  window: { start: string | null; end: string | null; days: number }
  /** 最近 10 次打卡的具体时刻（UTC，前端本地化展示） */
  records: Array<{ date: string | null; checkin_at: string | null }>
  today_at: string | null
  recent: Array<{ date: string | null; checked: boolean; is_today: boolean }>
}

export interface AdminFriendship {
  id: number
  user_id: number
  user: string
  friend_id: number
  friend: string
  status: string
  /** 该好友对在库里的记录条数：2 表示双向互认（列表已合并为一行），1 表示只有单边 */
  records: number
  conversation_id: number
  created_at: string | null
}

/** 互动审核：会话列表行 */
export interface AdminChatConversation {
  id: number
  user_id: number
  user: string
  peer_id: number
  peer: string
  last_message: string
  last_message_at: string | null
  created_at: string | null
  messages: number
  flagged: number
  hidden: number
  owner_restricted: boolean
  peer_restricted: boolean
}

/** 互动审核：消息列表行 / 详情中的单条消息 */
export interface AdminChatMessage {
  id: number
  conversation_id?: number
  sender_id: number
  sender: string
  participants?: string
  content: string
  created_at: string | null
  state: string
  reason?: string
  operator?: string
}

/** 互动审核：会话详情 */
export interface AdminConversationDetail {
  id: number
  user_id: number
  user: string
  peer_id: number
  peer: string
  created_at: string | null
  last_message_at: string | null
  messages: AdminChatMessage[]
  stats: { total: number; flagged: number; hidden: number }
  participants: Array<{ user_id: number; nickname: string; restricted: boolean }>
  audit_logs: AdminAuditLog[]
}

/** 互动审核：用户互动限制 */
export interface AdminRestriction {
  id: number
  user_id: number
  nickname: string
  active: boolean
  reason: string
  operator: string
  key_hint: string
  updated_at: string | null
}

/** 互动审核：操作留痕 */
export interface AdminAuditLog {
  id: number
  action: string
  target_type: string
  target_id: number | null
  target_label: string
  conversation_id: number | null
  reason: string
  detail: string
  operator: string
  key_hint: string
  created_at: string | null
}

export interface AdminPage<T> {
  items: T[]
  total: number
  page: number
  size: number
}

/** 打卡列表按用户聚合：total 是用户数，checkin_records 才是打卡次数 */
export interface AdminCheckinPage extends AdminPage<AdminCheckin> {
  checkin_records?: number
}

/** 阶段学情报告：纯本地聚合，无云端个性化推荐 */
export interface StudyReport {
  days: number
  range: { start: string; end: string }
  total_answered: number
  total_correct: number
  correct_rate: number
  daily: Array<{ date: string; answered: number; correct: number; correct_rate: number }>
  weak_points: Array<{
    knowledge_point_id: number
    title: string
    wrong_count: number
    answered: number
    correct_rate: number
  }>
  review: {
    total: number
    completed: number
    pending: number
    skipped: number
    completion_rate: number
  }
  focus_minutes: number
  checkin_days: number
}

export interface CheckinResult {
  checked_in_today: boolean
  /** 今天是否已打过卡（重复调用为 true，不再加分） */
  already_checked_in: boolean
  checkin_date: string
  streak_days: number
  study_days: number
  points_earned: number
  points_total: number
  reason_label: string
}

/** GET /points */
export interface PointRecord {
  id: number
  amount: number
  reason: string
  reason_label: string
  balance_after: number
  created_at: string
}

export interface PointsSummary {
  points: number
  today_points: number
  records: PointRecord[]
}

/** GET /friends */
export interface Friend {
  user_id: number
  nickname: string
  avatar_url: string | null
  points: number
  study_days: number
  added_at: string | null
}

/** GET /friends/search（后端搜索结果不下发积分） */
export interface FriendCandidate {
  user_id: number
  nickname: string
  avatar_url: string | null
  points?: number
  is_friend: boolean
}

/** GET /friends/requests：待确认的好友申请 */
export interface FriendRequest {
  user_id: number
  nickname: string
  avatar_url: string | null
  created_at: string
}

export interface FriendAddResult {
  user_id: number
  nickname: string
  avatar_url: string | null
  points: number
  study_days: number
}

/** GET /leaderboard */
export interface LeaderboardRow {
  rank: number
  user_id: number
  nickname: string
  avatar_url: string | null
  points: number
  study_days: number
  is_self: boolean
  /** 是否为当前用户的已确认好友（自己那行恒为 false） */
  is_friend: boolean
}

export interface Leaderboard {
  rows: LeaderboardRow[]
  me: LeaderboardRow | null
  friend_count: number
  total: number
}

export type FlashcardRating = 'again' | 'hard' | 'good' | 'easy'

export interface Flashcard {
  id: number
  knowledge_point_id: number
  title: string
  front: string
  back: string
  page_start: number
  page_end: number
  file_format: string
  due_at: string
  due: boolean
  repetitions: number
  interval_days: number
  last_rating: FlashcardRating | null
}

export interface FlashcardList {
  course_id: number
  total: number
  due_count: number
  cards: Flashcard[]
}

export interface LearningGraphNode {
  id: string
  type: 'course' | 'document' | 'section' | 'knowledge'
  label: string
  document_id?: number
  knowledge_point_id?: number
  page_start?: number
  page_end?: number
}

export interface LearningGraph {
  course_id: number
  nodes: LearningGraphNode[]
  edges: Array<{ source: string; target: string; type: 'contains' }>
}

/** 思维导图根节点：只含课程→文档→章节→知识点的可验证归属 */
export interface MindMapNode extends LearningGraphNode {
  children: MindMapNode[]
}

export interface MindMapResult {
  course_id: number
  root: MindMapNode
}

export interface MockExamQuestion extends Question {
  exam_item_id: number
  user_answer: string | null
  is_correct: boolean | null
  answer_text?: string
  explanation?: string
}

export interface MockExam {
  id: number
  course_id: number
  status: 'in_progress' | 'submitted' | 'timed_out'
  duration_minutes: number
  started_at: string
  finished_at: string | null
  total_count: number
  correct_count: number | null
  score: number | null
  questions: MockExamQuestion[]
}

export interface TutorMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

export interface TutorSession {
  id: number
  knowledge_point_id: number
  knowledge_title: string
  created_at: string
  messages: TutorMessage[]
}

export interface DocumentNote {
  id: number
  document_id: number
  page_start: number
  page_end: number
  quote: string | null
  content: string
  created_at: string
  updated_at: string
}

export interface FocusSession {
  id: number
  planned_minutes: number
  duration_seconds: number
  points: number
  status: 'active' | 'completed' | 'stopped'
  started_at: string
  finished_at: string | null
}

export interface FocusSummary {
  /** 统一积分账本余额，与 GET /points 一致 */
  points: number
  /** 专注会话累计积分（非账本余额），页面「专注积分」展示用 */
  session_points: number
  /** 与 points 同义，明确账本余额口径 */
  points_total: number
  total_minutes: number
  completed_sessions: number
  active_session: FocusSession | null
  badges: Array<{ id: string; name: string }>
  recent_sessions: FocusSession[]
}

/** 订阅消息状态（GET /notifications/status） */
export interface NotifyStatus {
  /** 服务端是否配置了 AppID/AppSecret */
  configured: boolean
  /** 是否连模板 ID 都配好了，可以真正下发 */
  reminder_ready: boolean
  tmpl_id: string
  /** 剩余可下发次数，一次性订阅每授权一次 +1 */
  quota: number
  enabled: boolean
  last_sent_at: string | null
  pending_review: number
  pending_overdue: number
}

/** 订阅登记结果 */
export interface NotifyLedger {
  tmpl_id: string
  quota: number
  last_subscribed_at: string | null
  last_sent_at: string | null
}

/** 关闭提醒结果 */
export interface NotifyOffResult {
  quota: number
  enabled: boolean
}

/** 立即下发结果 */
export interface NotifySendResult {
  sent: boolean
  quota: number
  pending_review: number
  pending_overdue: number
}

/* ---------------- 好友聊天 ---------------- */

/** 聊天会话中的对方（只给必要字段，不含积分） */
export interface ChatPeer {
  user_id: number
  nickname: string
  avatar_url: string | null
}

/** GET /chat/conversations：会话列表 */
export interface ChatConversation {
  conversation_id: number
  peer: ChatPeer
  last_message: string
  last_message_at: string | null
  unread: number
}

/** POST /chat/start：会话信息 */
export interface ChatStartResult {
  conversation_id: number
  peer: ChatPeer
}

/** 会话中的一条消息 */
export interface ChatMessage {
  id: number
  conversation_id: number
  sender_id: number
  content: string
  is_mine: boolean
  /** 自己发出的消息：对方是否已读；旧后端可能不返回 */
  is_read?: boolean
  created_at: string | null
}

/** GET /chat/messages/{id} */
export interface ChatHistory {
  conversation_id: number
  messages: ChatMessage[]
}

/* ---------------- 新增增强：收藏/检索、导出讲义、错题变式 ---------------- */

export interface SavedKnowledgePoint extends KnowledgePoint {
  course_id: number
  course_name: string
  document_name: string
  file_format: string
}

export interface DocumentExportResult {
  document_id: number
  filename: string
  markdown: string
}

export interface MistakeVariantResult {
  source_question_id: number
  knowledge_point_id: number
  question: Question
}
