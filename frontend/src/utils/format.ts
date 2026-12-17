/**
 * 展示层格式化工具。
 * 后端时间戳统一为带时区标识 Z 的 UTC 字符串（如 2026-12-16T08:14:11Z）；
 * 为兼容历史数据/旧接口，不带时区的字符串 parseUTC 会自动补 Z 再本地化，
 * 否则东八区会整体偏移 8 小时。
 */

/** 解析后端 UTC 时间字符串为 Date；空值返回 null。 */
export function parseUTC(value?: string | null): Date | null {
  if (!value) return null
  const text = String(value)
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(text)
  const date = new Date(hasZone ? text : `${text}Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

function pad(n: number): string {
  return n < 10 ? `0${n}` : String(n)
}

/** 本地化的 YYYY-MM-DD HH:mm。 */
export function formatDateTime(value?: string | null): string {
  const date = parseUTC(value)
  if (!date) return ''
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** 本地化的 HH:mm:ss（打卡等需要精确到分秒的场景）。 */
export function formatClock(value?: string | null): string {
  const date = parseUTC(value)
  if (!date) return ''
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

/** 本地化的 YYYY-MM-DD。 */
export function formatDate(value?: string | null): string {
  const date = parseUTC(value)
  if (!date) return ''
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** 相对时间：刚刚 / N 分钟前 / N 小时前 / N 天前 / 日期。 */
export function fromNow(value?: string | null): string {
  const date = parseUTC(value)
  if (!date) return ''
  const diff = Date.now() - date.getTime()
  if (diff < 0) return formatDate(value)
  const minute = 60 * 1000
  const hour = 60 * minute
  const day = 24 * hour
  if (diff < minute) return '刚刚'
  if (diff < hour) return `${Math.floor(diff / minute)} 分钟前`
  if (diff < day) return `${Math.floor(diff / hour)} 小时前`
  if (diff < 7 * day) return `${Math.floor(diff / day)} 天前`
  return formatDate(value)
}

/** 复习到期文案：已逾期 N 天 / 今天到期 / 具体日期。 */
export function dueText(value?: string | null, overdue = false): string {
  const date = parseUTC(value)
  if (!date) return ''
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const startOfDue = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const days = Math.round((startOfToday.getTime() - startOfDue.getTime()) / (24 * 3600 * 1000))
  if (days > 0 || overdue) return `已逾期 ${Math.max(days, 1)} 天`
  if (days === 0) return '今天到期'
  return formatDate(value)
}

/** 文件大小：B / KB / MB。 */
export function fileSize(bytes?: number | null): string {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

/**
 * 页码/章节/图/段落范围：第 3 页 / 第 3-5 页 / 第 2 节 / 第 1 图 / 第 4 段。
 * unit 由文档格式决定：PDF 用「页」，Word/Markdown 用「节」，图片用「图」，粘贴文本用「段」。
 */
export function pageRange(start?: number | null, end?: number | null, unit: string = '页'): string {
  if (!start) return ''
  if (!end || end === start) return `第 ${start} ${unit}`
  return `第 ${start}-${end} ${unit}`
}

/** 来源格式 → 知识点来源单位。与后端 document_service._UNIT_BY_FORMAT 保持一致。 */
export const UNIT_BY_FORMAT: Record<string, string> = {
  pdf: '页',
  docx: '节',
  md: '节',
  image: '图',
  text: '段'
}

/** 取来源单位；未知格式按「节」兜底。 */
export function unitOfFormat(fileFormat?: string | null): string {
  return UNIT_BY_FORMAT[fileFormat || 'pdf'] || '节'
}

/** 正确率百分比（后端给 0~1 小数）。 */
export function percent(rate?: number | null): string {
  const value = Number(rate) || 0
  return `${Math.round(value * 100)}%`
}

export const QUESTION_TYPE_TEXT: Record<string, string> = {
  single: '单选题',
  multiple: '多选题',
  boolean: '判断题',
  fill: '填空题',
  essay: '简答题'
}

export const DIFFICULTY_TEXT: Record<string, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难'
}

export const DOC_STATUS_TEXT: Record<string, string> = {
  uploaded: '待解析',
  parsing: '解析中',
  parsed: '已解析',
  failed: '解析失败'
}

export function typeText(type?: string | null): string {
  return (type && QUESTION_TYPE_TEXT[type]) || type || ''
}

export function difficultyText(value?: string | null): string {
  return (value && DIFFICULTY_TEXT[value]) || value || ''
}

/** 选项字母：0 → A。 */
export function letter(index: number): string {
  return 'ABCDEFGH'[index] || ''
}
