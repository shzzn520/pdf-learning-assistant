/**
 * 接口调用集中出口：页面只调用方法，不拼路径、不关心请求细节。
 * 每个方法的返回即后端 data 字段，类型见 src/types/api.ts。
 */
import { get, post, put, del, upload } from './request'
import type {
  AnswerResult,
  AskResult,
  CheckinResult,
  Course,
  CourseDetail,
  Difficulty,
  DocumentDetail,
  FavoriteResult,
  GenerateResult,
  KnowledgePoint,
  LoginData,
  Mistake,
  Question,
  QuestionType,
  ReviewCompleteResult,
  ReviewResult,
  ReviewToday,
  StatsSummary,
  UploadResult
} from '../types/api'

export const authApi = {
  /** 测试登录：nickname → { token, user } */
  testLogin: (nickname: string) => post<LoginData>('/auth/test-login', { nickname }),
  /** 微信登录：code → { token, user } */
  wechatLogin: (code: string, nickname?: string, avatarUrl?: string) =>
    post<LoginData>('/auth/wechat-login', { code, nickname, avatar_url: avatarUrl })
}

export const courseApi = {
  list: () => get<Course[]>('/courses'),
  create: (data: { name: string; description?: string }) => post<Course>('/courses', data),
  detail: (id: number) => get<CourseDetail>(`/courses/${id}`),
  update: (id: number, data: { name?: string; description?: string }) =>
    put<Course>(`/courses/${id}`, data),
  remove: (id: number) => del<{ id: number; deleted_documents: number }>(`/courses/${id}`)
}

export const documentApi = {
  /**
   * 上传并解析 PDF。
   * 注意：解析失败时后端返回 200 + status='failed' + error_message，
   * 页面要按 status 展示，而不是等 HTTP 报错。
   */
  upload: (courseId: number, filePath: string) =>
    upload<UploadResult>('/documents/upload', filePath, { course_id: String(courseId) }),
  detail: (id: number) => get<DocumentDetail>(`/documents/${id}`),
  remove: (id: number) => del<{ id: number; deleted: boolean }>(`/documents/${id}`)
}

export const knowledgeApi = {
  list: (documentId: number) => get<KnowledgePoint[]>(`/documents/${documentId}/knowledge`),
  /** 收藏/取消收藏为同一接口，返回值即最终状态 */
  toggleFavorite: (id: number) => post<FavoriteResult>(`/knowledge/${id}/favorite`),
  /** 提问 → { answer, sources: [{ page_start, page_end }] } */
  ask: (id: number, question: string) => post<AskResult>(`/knowledge/${id}/ask`, { question })
}

/** 生成题目入参：题量 1~50、题型非空（spec 4） */
export interface GenerateParams {
  count: number
  difficulty: Difficulty
  types: QuestionType[]
}

export const questionApi = {
  /** 生成题目 → questions 不含答案 */
  generate: (knowledgeId: number, data: GenerateParams) =>
    post<GenerateResult>(`/knowledge/${knowledgeId}/generate-questions`, {
      knowledge_point_id: knowledgeId,
      ...data
    }),
  list: (knowledgeId: number) => get<Question[]>(`/questions/${knowledgeId}`),
  /** 提交答案 → { is_correct, correct_answer, explanation } */
  answer: (questionId: number, answer: string) =>
    post<AnswerResult>(`/questions/${questionId}/answer`, { answer })
}

export interface MistakeQuery {
  course_id?: number
  knowledge_point_id?: number
}

export const reviewApi = {
  /** 今日任务 → { today, overdue, upcoming, total } */
  today: () => get<ReviewToday>('/review/today'),
  /**
   * 完成复习。result 只能是 know / unknown：
   * know 记完成并按艾宾浩斯延长，unknown 记跳过并安排次日。
   */
  complete: (taskId: number, result: ReviewResult = 'know') =>
    post<ReviewCompleteResult>(`/review/${taskId}/complete`, { result }),
  mistakes: (params: MistakeQuery = {}) => get<Mistake[]>('/mistakes', params),
  removeMistake: (recordId: number) =>
    del<{ record_id: number; removed: boolean }>(`/mistakes/${recordId}`)
}

export const statsApi = {
  summary: () => get<StatsSummary>('/statistics/summary'),
  checkin: () => post<CheckinResult>('/checkin')
}
