// API 地址集中配置：页面不直接拼装服务端地址（AGENTS 前端规范）。
// 真机预览时把 BASE_URL 改成局域网 IP 或已备案 HTTPS 域名（PRD 风险：小程序网络限制）。
export const BASE_URL = 'http://localhost:8000/api/v1'

// 业务错误码（与后端 errors.py 对齐）
export const ERR = {
  AUTH: 1000,
  NOT_FOUND_COURSE: 1001,
  NOT_FOUND_DOCUMENT: 1002,
  NOT_FOUND_KNOWLEDGE: 1003,
  NOT_FOUND_QUESTION: 1004,
  NOT_FOUND_TASK: 1005,
  FORBIDDEN: 1006,
  VALIDATION: 1007,
  PDF: 1008,
  AI: 1009
}
