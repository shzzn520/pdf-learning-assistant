/**
 * 接口调用集中出口：页面只调用方法，不拼路径、不关心请求细节。
 * 每个方法的返回即后端 data 字段，类型见 src/types/api.ts。
 */
import { get, post, put, del, upload } from './request'
import type {
  AccuracyDetail,
  AdminAnswer,
  AdminAuditLog,
  AdminChatConversation,
  AdminChatMessage,
  AdminCheckin,
  AdminCheckinPage,
  AdminCheckinDetail,
  AdminCourse,
  AdminCourseDetail,
  AdminDocument,
  AdminDocumentDetail,
  AdminFriendship,
  AdminKnowledgePoint,
  AdminKnowledgePointDetail,
  AdminOverview,
  AdminPage,
  AdminQuestion,
  AdminQuestionAnswersPage,
  AdminQuestionDetail,
  AdminConversationDetail,
  AdminRestriction,
  AdminUser,
  AnswerDetails,
  AnswerResult,
  AvatarResult,
  ChangePasswordResult,
  AskResult,
  CheckinDates,
  ChatConversation,
  ChatHistory,
  ChatMessage,
  ChatStartResult,
  CheckinResult,
  Course,
  CourseDetail,
  Difficulty,
  DocumentDetail,
  DocumentExportResult,
  DocumentNote,
  FavoriteResult,
  Flashcard,
  Friend,
  FriendAddResult,
  FriendCandidate,
  FriendRequest,
  Leaderboard,
  FlashcardList,
  FlashcardRating,
  FocusSummary,
  GenerateResult,
  LearningGraph,
  MindMapResult,
  KnowledgePoint,
  LoginData,
  MockExam,
  Mistake,
  MistakeExplanation,
  MistakeVariantResult,
  NotifyLedger,
  ParseStatus,
  NotifyOffResult,
  NotifySendResult,
  NotifyStatus,
  PointsSummary,
  Question,
  QuestionType,
  ReviewCompleteResult,
  ReviewResult,
  ReviewToday,
  SavedKnowledgePoint,
  StatsSummary,
  StudyReport,
  TutorSession,
  UploadResult,
  User
} from '../types/api'

/**
 * 全站管理员后台：独立于登录态的 X-Admin-Key 鉴权。
 * 密钥由使用者在后台页面输入，不写入源码或本地缓存。
 */
export const adminApi = {
  overview: (key: string) =>
    get<AdminOverview>('/admin/overview', undefined, { header: { 'X-Admin-Key': key } }),
  /** size 为每页条数（后端上限 100），默认 20，与旧调用保持一致 */
  users: (key: string, keyword = '', page = 1, today = false, size = 20) =>
    get<AdminPage<AdminUser>>('/admin/users', { keyword, page, today, size }, { header: { 'X-Admin-Key': key } }),
  courses: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminCourse>>('/admin/courses', { keyword, page, size }, { header: { 'X-Admin-Key': key } }),
  documents: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminDocument>>('/admin/documents', { keyword, page, size }, { header: { 'X-Admin-Key': key } }),
  knowledgePoints: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminKnowledgePoint>>('/admin/knowledge-points', { keyword, page, size }, { header: { 'X-Admin-Key': key } }),
  questions: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminQuestion>>('/admin/questions', { keyword, page, size }, { header: { 'X-Admin-Key': key } }),
  answers: (key: string, keyword = '', page = 1, today = false, correct = '', size = 20) =>
    get<AdminPage<AdminAnswer>>('/admin/answers', { keyword, page, today, correct, size }, { header: { 'X-Admin-Key': key } }),
  /** 文档详情：知识点列表 + 题量/答题量汇总 */
  documentDetail: (key: string, id: number) =>
    get<AdminDocumentDetail>(`/admin/documents/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  /** 课程详情：文档清单 + 知识点/题目/作答量汇总 */
  courseDetail: (key: string, id: number) =>
    get<AdminCourseDetail>(`/admin/courses/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  /** 知识点详情：正文/摘要 + 归属链路 + 旗下题目与作答统计 */
  knowledgePointDetail: (key: string, id: number) =>
    get<AdminKnowledgePointDetail>(`/admin/knowledge-points/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  /** 题目详情：完整题干/选项/答案解析与作答统计 */
  questionDetail: (key: string, id: number) =>
    get<AdminQuestionDetail>(`/admin/questions/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  /** 某题的作答记录，correct='1'|'0' 只看答对/答错 */
  questionAnswers: (key: string, id: number, page = 1, correct = '') =>
    get<AdminQuestionAnswersPage>(`/admin/questions/${id}/answers`, { page, correct }, {
      header: { 'X-Admin-Key': key }
    }),
  checkins: (key: string, keyword = '', page = 1, today = false, userId = '', range = '', size = 20) =>
    get<AdminCheckinPage>('/admin/checkins',
      { keyword, page, today, user_id: userId, range, size }, { header: { 'X-Admin-Key': key } }),
  userCheckins: (key: string, userId: number) =>
    get<AdminCheckinDetail>(`/admin/users/${userId}/checkins`, undefined,
      { header: { 'X-Admin-Key': key } }),
  friendships: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminFriendship>>('/admin/friendships', { keyword, page, size }, { header: { 'X-Admin-Key': key } }),

  /* ---------------- 互动审核：会话 / 消息 / 限制 / 留痕 ---------------- */
  chatConversations: (key: string, keyword = '', page = 1,
    userId = '', conversationId = '', range = '', size = 20) =>
    get<AdminPage<AdminChatConversation>>('/admin/chat/conversations',
      { keyword, page, user_id: userId, conversation_id: conversationId, range, size },
      { header: { 'X-Admin-Key': key } }),
  chatConversationDetail: (key: string, id: number) =>
    get<AdminConversationDetail>(`/admin/chat/conversations/${id}`, undefined,
      { header: { 'X-Admin-Key': key } }),
  chatMessages: (key: string, keyword = '', page = 1,
    userId = '', conversationId = '', range = '', status = '', size = 20) =>
    get<AdminPage<AdminChatMessage>>('/admin/chat/messages',
      { keyword, page, user_id: userId, conversation_id: conversationId, range, status, size },
      { header: { 'X-Admin-Key': key } }),
  moderateMessage: (key: string, id: number, action: 'flag' | 'hide' | 'restore', reason: string) =>
    post<{ id: number; state: string; reason: string }>(`/admin/chat/messages/${id}/moderate`,
      { action, reason }, { header: { 'X-Admin-Key': key } }),
  deleteChatMessage: (key: string, id: number, reason: string) =>
    del<{ id: number; deleted: boolean }>(`/admin/chat/messages/${id}`, { reason },
      { header: { 'X-Admin-Key': key } }),
  chatRestrictions: (key: string, keyword = '', page = 1, size = 20) =>
    get<AdminPage<AdminRestriction>>('/admin/chat/restrictions', { keyword, page, size },
      { header: { 'X-Admin-Key': key } }),
  restrictUser: (key: string, id: number, reason: string) =>
    post<{ user_id: number; active: boolean; reason: string }>(`/admin/chat/users/${id}/restrict`,
      { reason }, { header: { 'X-Admin-Key': key } }),
  unrestrictUser: (key: string, id: number, reason: string) =>
    del<{ user_id: number; active: boolean; reason: string }>(`/admin/chat/users/${id}/restrict`,
      { reason }, { header: { 'X-Admin-Key': key } }),
  removeFriendship: (key: string, id: number, reason: string) =>
    del<{ id: number; removed: number; bidirectional: boolean }>(`/admin/chat/friendships/${id}`,
      { reason }, { header: { 'X-Admin-Key': key } }),
  auditLogs: (key: string, keyword = '', page = 1, action = '', range = '', size = 20) =>
    get<AdminPage<AdminAuditLog>>('/admin/audit-logs', { keyword, page, action, range, size },
      { header: { 'X-Admin-Key': key } }),

  removeUser: (key: string, id: number) =>
    del<{ deleted: boolean; id: number }>(`/admin/users/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  removeCourse: (key: string, id: number) =>
    del<{ deleted: boolean; id: number }>(`/admin/courses/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  removeDocument: (key: string, id: number) =>
    del<{ deleted: boolean; id: number }>(`/admin/documents/${id}`, undefined, { header: { 'X-Admin-Key': key } }),
  removeKnowledgePoint: (key: string, id: number) =>
    del<{ deleted: boolean; id: number; questions: number }>(`/admin/knowledge-points/${id}`, undefined,
      { header: { 'X-Admin-Key': key } })
}

export const authApi = {
  /** 账号注册：nickname + password → { token, user } */
  register: (nickname: string, password: string) =>
    post<LoginData>('/auth/register', { nickname, password }),
  /** 密码登录：nickname + password → { token, user } */
  login: (nickname: string, password: string) =>
    post<LoginData>('/auth/login', { nickname, password }),
  /** 微信登录：code → { token, user } */
  wechatLogin: (code: string, nickname?: string, avatarUrl?: string) =>
    post<LoginData>('/auth/wechat-login', { code, nickname, avatar_url: avatarUrl }),
  /** 当前用户资料：个人中心 onShow 同步头像等，避免本地缓存陈旧 */
  me: () => get<{ user: User }>('/auth/me'),
  /** 修改密码：验旧改新，当前 token 保持有效 */
  changePassword: (oldPassword: string, newPassword: string) =>
    post<ChangePasswordResult>('/auth/change-password', {
      old_password: oldPassword,
      new_password: newPassword
    }),
  /** 上传头像：H5 传原生 File，小程序传 chooseImage 的临时路径 */
  uploadAvatar: (filePath: string, nativeFile?: File) =>
    upload<AvatarResult>('/auth/avatar', filePath, {}, nativeFile),
  /** 修改昵称：昵称同时是本地账号登录标识，改后旧昵称不能登录 */
  updateNickname: (nickname: string) =>
    post<{ user: User }>('/auth/nickname', { nickname })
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
   * 上传并解析文档（PDF / Word / Markdown / 纯文本 / 图片）。
   * 注意：解析失败时后端返回 200 + status='failed' + error_message，
   * 页面要按 status 展示，而不是等 HTTP 报错。
   */
  /** @param nativeFile H5 原生文件选择得到的 File；小程序端不传 */
  upload: (courseId: number, filePath: string, nativeFile?: File) =>
    upload<UploadResult>('/documents/upload', filePath, { course_id: String(courseId) }, nativeFile),
  /** 粘贴纯文本直接建档并抽取知识点（不落盘文件） */
  createFromText: (courseId: number, content: string) =>
    post<UploadResult>('/documents/text', { course_id: courseId, content }),
  detail: (id: number) => get<DocumentDetail>(`/documents/${id}`),
  ask: (id: number, question: string) =>
    post<AskResult>(`/documents/${id}/ask`, { question }),
  /** 异步解析状态：上传返回 parsing 后按 1s 间隔轮询至终态 */
  parseStatus: (id: number) => get<ParseStatus>(`/documents/${id}/parse-status`),
  retryParse: (id: number) =>
    post<{ document_id: number; status: string; task_status: string; task_attempts: number }>(
      `/documents/${id}/retry-parse`
    ),
  /** 导出 Markdown 复习讲义 */
  exportMarkdown: (id: number) => get<DocumentExportResult>(`/documents/${id}/export`),
  notes: (id: number) => get<DocumentNote[]>(`/documents/${id}/notes`),
  createNote: (id: number, data: { content: string; page_start: number; page_end?: number; quote?: string }) =>
    post<DocumentNote>(`/documents/${id}/notes`, data),
  updateNote: (
    documentId: number,
    noteId: number,
    data: { content: string; page_start: number; page_end?: number; quote?: string }
  ) => put<DocumentNote>(`/documents/${documentId}/notes/${noteId}`, data),
  removeNote: (documentId: number, noteId: number) =>
    del<{ id: number; deleted: boolean }>(`/documents/${documentId}/notes/${noteId}`),
  remove: (id: number) => del<{ id: number; deleted: boolean }>(`/documents/${id}`)
}

export const knowledgeApi = {
  list: (documentId: number) => get<KnowledgePoint[]>(`/documents/${documentId}/knowledge`),
  /** 收藏/取消收藏为同一接口，返回值即最终状态 */
  toggleFavorite: (id: number) => post<FavoriteResult>(`/knowledge/${id}/favorite`),
  /** 提问 → { answer, sources: [{ page_start, page_end }] } */
  ask: (id: number, question: string) => post<AskResult>(`/knowledge/${id}/ask`, { question }),
  /** 跨课程收藏知识点列表 */
  favorites: () => get<SavedKnowledgePoint[]>('/knowledge/favorites'),
  /** 跨课程检索知识点 */
  search: (q: string) => get<SavedKnowledgePoint[]>('/knowledge/search', { q })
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
    }, { timeout: 120000 }), // 真实模型出题：20 题实测约 36s，不能用默认 20s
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
    del<{ record_id: number; removed: boolean }>(`/mistakes/${recordId}`),
  /** 错题针对性讲解：错因归类与一步式提示 */
  explainMistake: (questionId: number) =>
    post<MistakeExplanation>(`/mistakes/${questionId}/explain`),
  /** 错题举一反三：生成 1 道同类巩固变式题（不含答案） */
  variantMistake: (questionId: number) =>
    post<MistakeVariantResult>(`/mistakes/${questionId}/variant`)
}

export const statsApi = {
  summary: () => get<StatsSummary>('/statistics/summary'),
  /** 阶段学情报告，默认近 7 天 */
  report: (days = 7) => get<StudyReport>(`/statistics/report?days=${days}`),
  /** 学习日历：已学习日期列表 */
  checkinDates: () => get<CheckinDates>('/statistics/checkins'),
  /** 指定日期答题明细，默认今天 */
  answerDetails: (date?: string) => get<AnswerDetails>('/statistics/answers', date ? { date } : undefined),
  /** 总正确率详情：按课程、知识点分解 */
  accuracyDetail: () => get<AccuracyDetail>('/statistics/accuracy'),
  checkin: () => post<CheckinResult>('/checkin')
}

export const studyApi = {
  flashcards: (courseId: number) => get<FlashcardList>(`/courses/${courseId}/flashcards`),
  reviewFlashcard: (cardId: number, rating: FlashcardRating) =>
    post<Flashcard>(`/flashcards/${cardId}/review`, { rating }),
  graph: (courseId: number) =>
    get<LearningGraph>(`/courses/${courseId}/learning-graph`),
  /** 思维导图：只含可验证归属层级，不推断先修关系 */
  mindmap: (courseId: number) =>
    get<MindMapResult>(`/courses/${courseId}/mindmap`),
  createExam: (
    courseId: number,
    data: { count: number; duration_minutes: number; difficulty: Difficulty; types: QuestionType[] }
  ) => post<MockExam>(`/courses/${courseId}/mock-exams`, { course_id: courseId, ...data }),
  exam: (examId: number) => get<MockExam>(`/mock-exams/${examId}`),
  submitExam: (examId: number, answers: Array<{ question_id: number; answer: string }>) =>
    post<MockExam>(`/mock-exams/${examId}/submit`, { answers }),
  /** 创建/恢复辅导会话：默认复用该知识点最近一次会话，forceNew 时强制新建。 */
  createTutorSession: (knowledgeId: number, opts: { forceNew?: boolean } = {}) =>
    post<TutorSession>(
      `/knowledge/${knowledgeId}/tutor-sessions${opts.forceNew ? '?new=1' : ''}`,
      { knowledge_point_id: knowledgeId }
    ),
  tutorSession: (sessionId: number) => get<TutorSession>(`/tutor-sessions/${sessionId}`),
  sendTutorMessage: (sessionId: number, message: string) =>
    post<{ user_message: string; reply: string; session: TutorSession }>(
      `/tutor-sessions/${sessionId}/messages`,
      { message }
    ),
  focusSummary: () => get<FocusSummary>('/focus'),
  startFocus: (plannedMinutes: 15 | 25 | 45) =>
    post<FocusSummary>('/focus', { planned_minutes: plannedMinutes }),
  finishFocus: (sessionId: number) =>
    post<FocusSummary>(`/focus/${sessionId}/finish`)
}

/** 学习与社交激励：积分流水、好友管理、排行榜 */
export const socialApi = {
  /** silent=true 时积分接口失败不弹提示，调用方自行兜底（老环境可能缺 /points） */
  points: (silent = false) => get<PointsSummary>('/points', undefined, { silent }),
  friends: () => get<Friend[]>('/friends'),
  /** 待确认的好友申请 */
  friendRequests: () => get<FriendRequest[]>('/friends/requests'),
  addFriend: (data: { friend_id?: number; nickname?: string }) =>
    post<FriendAddResult>('/friends', data),
  acceptFriend: (friendId: number) =>
    post<FriendAddResult>(`/friends/${friendId}/accept`),
  rejectFriend: (friendId: number) =>
    post<{ user_id: number; removed: number }>(`/friends/${friendId}/reject`),
  removeFriend: (friendId: number) =>
    del<{ friend_id: number; removed: number }>(`/friends/${friendId}`),
  searchUsers: (keyword: string) =>
    get<FriendCandidate[]>('/friends/search', { keyword }),
  leaderboard: () => get<Leaderboard>('/leaderboard')
}

/** 订阅消息：状态、开启、关闭、立即下发（联调） */
export const notificationApi = {
  status: () => get<NotifyStatus>('/notifications/status'),
  subscribe: () => post<NotifyLedger>('/notifications/subscribe'),
  unsubscribe: () => post<NotifyOffResult>('/notifications/unsubscribe'),
  sendNow: () => post<NotifySendResult>('/notifications/send-now')
}

/** 好友聊天：会话列表、发起会话、收发消息 */
export const chatApi = {
  /** 我的会话列表（含未读数） */
  conversations: () => get<ChatConversation[]>('/chat/conversations'),
  /** 确保与某好友的会话存在，返回会话 ID */
  start: (peerId: number) => post<ChatStartResult>('/chat/start', { peer_id: peerId }),
  /** 发送一条消息 */
  send: (peerId: number, content: string) =>
    post<ChatMessage>('/chat/messages', { peer_id: peerId, content }),
  /** 拉取历史消息（读取后自动标记已读） */
  history: (conversationId: number, limit = 50) =>
    get<ChatHistory>(`/chat/messages/${conversationId}`, { limit }),
  /** 我的总未读数 */
  unread: () => get<{ unread: number }>('/chat/unread')
}
