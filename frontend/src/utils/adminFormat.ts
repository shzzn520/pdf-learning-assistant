/**
 * 管理后台展示元信息：把后端原始枚举值映射为「中文文案 + 语义色」。
 *
 * 背景：后台原先直接渲染后端字段（uploaded / parsed / pending / exam…），
 * 中英混排且没有颜色语义，扫读时无法快速定位异常项。这里集中维护映射，
 * 保证同一状态在列表、详情、筛选条里长得完全一致。
 */

export type AdminTone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'accent'

export interface AdminMeta {
  text: string
  tone: AdminTone
  icon?: string
}

/** 文档解析状态。 */
const DOC_STATUS: Record<string, AdminMeta> = {
  uploaded: { text: '待解析', tone: 'neutral', icon: 'time' },
  parsing: { text: '解析中', tone: 'primary', icon: 'refresh' },
  parsed: { text: '已解析', tone: 'success', icon: 'check-circle' },
  failed: { text: '解析失败', tone: 'danger', icon: 'error-circle' }
}

/** 好友关系状态。 */
const FRIEND_STATUS: Record<string, AdminMeta> = {
  pending: { text: '待确认', tone: 'warning' },
  accepted: { text: '已生效', tone: 'success' }
}

/** 题目来源。 */
const SOURCE_TYPE: Record<string, AdminMeta> = {
  ai: { text: 'AI 生成', tone: 'accent' },
  exam: { text: '真题题库', tone: 'warning' }
}

/** 文档格式。 */
const FILE_FORMAT: Record<string, AdminMeta> = {
  pdf: { text: 'PDF', tone: 'neutral', icon: 'file-pdf' },
  docx: { text: 'Word', tone: 'neutral', icon: 'file-word' },
  md: { text: 'Markdown', tone: 'neutral', icon: 'file' },
  image: { text: '图片', tone: 'neutral', icon: 'file-image' },
  text: { text: '纯文本', tone: 'neutral', icon: 'file-paste' }
}

/** 消息审核状态。 */
const MODERATION_STATE: Record<string, AdminMeta> = {
  normal: { text: '正常', tone: 'neutral' },
  flagged: { text: '已标记', tone: 'warning' },
  hidden: { text: '已隐藏', tone: 'danger' },
  deleted: { text: '已删除', tone: 'neutral' }
}

/** 处理记录动作。 */
const AUDIT_ACTION: Record<string, AdminMeta> = {
  'chat.message.flag': { text: '标记违规', tone: 'warning' },
  'chat.message.hide': { text: '隐藏消息', tone: 'danger' },
  'chat.message.restore': { text: '恢复消息', tone: 'success' },
  'chat.message.delete': { text: '删除消息', tone: 'danger' },
  'chat.user.restrict': { text: '限制互动', tone: 'danger' },
  'chat.user.unrestrict': { text: '解除限制', tone: 'success' },
  'chat.friendship.remove': { text: '解除好友', tone: 'warning' }
}

/** 题目难度。 */
const DIFFICULTY: Record<string, AdminMeta> = {
  easy: { text: '简单', tone: 'success' },
  medium: { text: '中等', tone: 'primary' },
  hard: { text: '困难', tone: 'warning' }
}

function pick(map: Record<string, AdminMeta>, key?: string | null, fallbackText?: string): AdminMeta {
  if (key && map[key]) return map[key]
  return { text: fallbackText || (key ? String(key) : '—'), tone: 'neutral' }
}

export function docStatusMeta(status?: string | null): AdminMeta {
  return pick(DOC_STATUS, status)
}

export function friendStatusMeta(status?: string | null): AdminMeta {
  return pick(FRIEND_STATUS, status)
}

export function sourceMeta(source?: string | null): AdminMeta {
  return pick(SOURCE_TYPE, source)
}

export function fileFormatMeta(format?: string | null): AdminMeta {
  return pick(FILE_FORMAT, format, 'PDF')
}

export function difficultyMeta(value?: string | null): AdminMeta {
  return pick(DIFFICULTY, value)
}

export function moderationMeta(state?: string | null): AdminMeta {
  return pick(MODERATION_STATE, state, '正常')
}

export function auditActionMeta(action?: string | null): AdminMeta {
  return pick(AUDIT_ACTION, action, action || '操作')
}

/**
 * 千分位计数：后台数字普遍较大，12345 远不如 12,345 容易读。
 * 不依赖 Intl（部分小程序运行时不含完整 Intl 实现）。
 */
export function formatCount(value?: number | null): string {
  const num = Number(value) || 0
  const negative = num < 0
  const digits = String(Math.abs(Math.trunc(num)))
  let out = ''
  for (let i = 0; i < digits.length; i += 1) {
    if (i > 0 && (digits.length - i) % 3 === 0) out += ','
    out += digits[i]
  }
  return negative ? `-${out}` : out
}
