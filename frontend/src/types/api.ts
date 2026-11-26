/**
 * 接口数据契约（与 backend/app/models.py 的 to_dict 和 services 返回值一一对应）。
 * 页面与请求层都从这里取类型，避免字段名口口相传。
 */

export type DocStatus = 'uploaded' | 'parsing' | 'parsed' | 'failed'
export type QuestionType = 'single' | 'multiple' | 'boolean' | 'fill'
export type Difficulty = 'easy' | 'medium' | 'hard'
export type ReviewResult = 'know' | 'unknown'

export interface User {
  id: number
  nickname: string
  avatar_url: string | null
  created_at: string
}

/** POST /auth/test-login、/auth/wechat-login */
export interface LoginData {
  token: string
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
  page_count: number
  summary: string | null
  error_message: string | null
  created_at: string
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

/** POST /documents/upload：解析失败也是 200，需按 status 判断 */
export interface UploadResult {
  document_id: number
  status: DocStatus
  error_message: string | null
  knowledge_count: number
}

export interface Question {
  id: number
  knowledge_point_id: number
  question_type: QuestionType
  difficulty: Difficulty
  question_text: string
  options: string[]
}

export interface GenerateResult {
  knowledge_point_id: number
  count: number
  questions: Question[]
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
}

export interface Mistake {
  record_id: number
  question_id: number
  question_text: string
  question_type: QuestionType
  options: string[]
  knowledge_point_id: number
  knowledge_title: string
  wrong_count: number
  last_answered_at: string
}

export interface FavoriteResult {
  knowledge_point_id: number
  favorited: boolean
}

export interface AskSource {
  page_start: number
  page_end: number
}

export interface AskResult {
  answer: string
  sources: AskSource[]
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
  courses: CourseProgress[]
}

export interface CheckinResult {
  checked_in_today: boolean
  checkin_date: string
  streak_days: number
  study_days: number
}
