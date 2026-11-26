/**
 * 接口调用集中出口：页面只调用方法，不拼路径、不关心请求细节。
 * 每个方法的返回即后端 data 字段，具体结构见 docs/API.md。
 */
import { get, post, put, del, upload } from './request'

export const authApi = {
  /** 测试登录：nickname → { token, user } */
  testLogin: (nickname) => post('/auth/test-login', { nickname }),
  /** 微信登录：code → { token, user } */
  wechatLogin: (code, nickname, avatarUrl) =>
    post('/auth/wechat-login', { code, nickname, avatar_url: avatarUrl })
}

export const courseApi = {
  list: () => get('/courses'),
  create: (data) => post('/courses', data),
  detail: (id) => get(`/courses/${id}`),
  update: (id, data) => put(`/courses/${id}`, data),
  remove: (id) => del(`/courses/${id}`)
}

export const documentApi = {
  /**
   * 上传并解析 PDF。
   * 注意：解析失败时后端返回 200 + status='failed' + error_message，
   * 页面要按 status 展示，而不是等 HTTP 报错。
   */
  upload: (courseId, filePath) =>
    upload('/documents/upload', filePath, { course_id: String(courseId) }),
  detail: (id) => get(`/documents/${id}`),
  remove: (id) => del(`/documents/${id}`)
}

export const knowledgeApi = {
  list: (documentId) => get(`/documents/${documentId}/knowledge`),
  /** 收藏/取消收藏为同一接口，返回值 { knowledge_point_id, favorited } */
  toggleFavorite: (id) => post(`/knowledge/${id}/favorite`),
  /** 提问 → { answer, sources: [{ page_start, page_end }] } */
  ask: (id, question) => post(`/knowledge/${id}/ask`, { question })
}

export const questionApi = {
  /** 生成题目 → { knowledge_point_id, count, questions }，questions 不含答案 */
  generate: (knowledgeId, data) =>
    post(`/knowledge/${knowledgeId}/generate-questions`, { knowledge_point_id: Number(knowledgeId), ...data }),
  list: (knowledgeId) => get(`/questions/${knowledgeId}`),
  /** 提交答案 → { is_correct, correct_answer, explanation } */
  answer: (questionId, answer) => post(`/questions/${questionId}/answer`, { answer })
}

export const reviewApi = {
  /** 今日任务 → { today, overdue, total } */
  today: () => get('/review/today'),
  /**
   * 完成复习。result 只能是 know / unknown：
   * know 记完成并按艾宾浩斯延长，unknown 记跳过并安排次日。
   */
  complete: (taskId, result = 'know') => post(`/review/${taskId}/complete`, { result }),
  mistakes: (params) => get('/mistakes', params),
  removeMistake: (recordId) => del(`/mistakes/${recordId}`)
}

export const statsApi = {
  summary: () => get('/statistics/summary'),
  checkin: () => post('/checkin')
}
