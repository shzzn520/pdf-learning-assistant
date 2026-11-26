/**
 * 接口地址与业务错误码（AGENTS 前端规范：页面不直接拼装服务端地址）。
 *
 * BASE_URL 默认指向本机后端；真机预览必须改成局域网 IP 或已备案 HTTPS 域名，
 * 否则手机请求的是手机自己（PRD 风险：小程序网络限制）。
 */
export const BASE_URL: string = 'http://localhost:8000/api/v1'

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
  INTERNAL: 1500
} as const

/** 上传体积上限，与后端 MAX_CONTENT_LENGTH（20MB）保持一致。 */
export const MAX_UPLOAD_MB: number = 20
