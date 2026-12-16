/**
 * 接口地址与业务错误码（AGENTS 前端规范：页面不直接拼装服务端地址）。
 *
 * 基地址按「环境变量优先 + 本地兜底」取值，避免为真机调试反复改源码再改回来：
 *   1) 构建期环境变量 VITE_API_BASE —— 写在 frontend/.env.local（已被 git 忽略，不会带到仓库）
 *   2) 兜底 http://localhost:8000/api/v1 —— 仅适用于电脑上的开发者工具模拟器
 *
 * 注意：手机真机运行时 localhost 指向手机自己，必须换成电脑的局域网 IP
 * 或已备案的 HTTPS 域名，否则请求会直接失败（PRD 风险：小程序网络限制）。
 */
const FALLBACK_BASE_URL = 'http://localhost:8000/api/v1'

/** vite 在构建阶段把 import.meta.env.* 静态替换成字面量，此处仅做宽松取值以兼容 tsc。 */
const ENV_BASE_URL = (import.meta as unknown as { env?: Record<string, string | undefined> }).env?.VITE_API_BASE

/** 去掉误留的尾部斜杠，避免拼出 //api/v1//courses 这类地址。 */
function normalize(url: string): string {
  return url.trim().replace(/\/+$/, '')
}

/** 最终生效的接口基地址（不含结尾斜杠）。 */
export const BASE_URL: string = normalize(ENV_BASE_URL || '') || FALLBACK_BASE_URL

/**
 * 接口所在域名（去掉 /api/v1 后缀）。
 * 头像等资源的 URL 由后端以相对路径返回，<image> 在小程序端不会按站点根解析，
 * 需要显式拼成绝对地址；H5 下拼绝对地址同样有效。
 */
export const API_ORIGIN: string = BASE_URL.replace(/\/api\/v1$/, '')

/** 与 backend/app/errors.py 的 ErrorCode 一一对应，新增错误码必须同步。 */
export const ERR = {
  OK: 0,
  AUTH: 1000,
  COURSE_NOT_FOUND: 1001,
  DOCUMENT_NOT_FOUND: 1002,
  KNOWLEDGE_NOT_FOUND: 1003,
  QUESTION_NOT_FOUND: 1004,
  TASK_NOT_FOUND: 1005,
  FORBIDDEN: 1006,
  VALIDATION: 1007,
  PDF_INVALID: 1008,
  AI_FAILED: 1009,
  FILE_TOO_LARGE: 1010,
  RECORD_NOT_FOUND: 1011,
  FRIEND_NOT_FOUND: 1012,
  ALREADY_FRIEND: 1013,
  CHAT_NOT_FOUND: 1014,
  NOT_FRIENDS: 1015,
  IMAGE_REJECTED: 1016,
  BAD_CREDENTIALS: 1017,
  USERNAME_TAKEN: 1018,
  INTERNAL: 1500
} as const

/** 上传体积上限，与后端 MAX_CONTENT_LENGTH（20MB）保持一致。 */
export const MAX_UPLOAD_MB: number = 20
