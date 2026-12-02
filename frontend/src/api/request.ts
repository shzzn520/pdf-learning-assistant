/**
 * 统一请求层：状态码、业务码、登录失效、网络异常集中处理（AGENTS 前端规范）。
 * 页面只拿到 data，失败拿到带 message 的 Error，不再各自判断 code。
 */
import { BASE_URL, ERR } from './config'

/** 登录态存储键，与 stores/user.ts 共用同一份约定。 */
const TOKEN_KEY = 'token'

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'

interface RequestOptions {
  method?: Method
  data?: unknown
  header?: Record<string, string>
  /** true 时不弹业务错误提示，由页面自行展示（如上传失败原因） */
  silent?: boolean
}

interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
}

/** 带业务码的请求错误，页面可按 code 分支处理。 */
export class ApiError extends Error {
  code: number
  status: number

  constructor(message: string, code = -1, status = 0) {
    super(message)
    this.code = code
    this.status = status
  }
}

function getToken(): string {
  try {
    return uni.getStorageSync(TOKEN_KEY) || ''
  } catch (e) {
    return ''
  }
}

function toast(message: string, icon: 'none' | 'success' = 'none'): void {
  uni.showToast({ title: message, icon, duration: 2000 })
}

/** 登录态失效：清缓存并回登录页，避免无限 401 循环。 */
function redirectToLogin(): void {
  try {
    uni.removeStorageSync(TOKEN_KEY)
    uni.removeStorageSync('nickname')
  } catch (e) {
    /* 缓存异常不阻断跳转 */
  }
  const pages = getCurrentPages()
  const current = pages.length ? pages[pages.length - 1].route : ''
  if (current === 'pages/login/index') return
  uni.reLaunch({ url: '/pages/login/index' })
}

/**
 * 发起请求。
 * @param path 以 /api/v1 为基准的相对路径，如 '/courses'
 * @returns 后端 data 字段
 */
export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', data, header = {}, silent = false } = options
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...header }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  return new Promise<T>((resolve, reject) => {
    uni.request({
      url: `${BASE_URL}${path}`,
      method,
      data: data as never,
      header: headers,
      timeout: 20000,
      success: (res) => {
        const body = (res.data || {}) as ApiEnvelope<T>
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === ERR.OK) {
          resolve(body.data)
          return
        }
        if (body.code === ERR.AUTH) {
          redirectToLogin()
          reject(new ApiError(body.message || '登录已过期', body.code, res.statusCode))
          return
        }
        const message = body.message || `请求失败（${res.statusCode}）`
        if (!silent) toast(message)
        reject(new ApiError(message, body.code, res.statusCode))
      },
      fail: (err) => {
        const raw = (err && err.errMsg) || ''
        const message = raw.indexOf('timeout') >= 0 ? '请求超时，请检查网络' : '网络异常，请稍后重试'
        if (!silent) toast(message)
        reject(new ApiError(message))
      }
    })
  })
}

export const get = <T>(path: string, data?: unknown, options: RequestOptions = {}): Promise<T> =>
  request<T>(path, { method: 'GET', data, ...options })

export const post = <T>(path: string, data?: unknown, options: RequestOptions = {}): Promise<T> =>
  request<T>(path, { method: 'POST', data, ...options })

export const put = <T>(path: string, data?: unknown, options: RequestOptions = {}): Promise<T> =>
  request<T>(path, { method: 'PUT', data, ...options })

export const del = <T>(path: string, data?: unknown, options: RequestOptions = {}): Promise<T> =>
  request<T>(path, { method: 'DELETE', data, ...options })

/**
 * 文件上传（multipart）：小程序只能用 uni.uploadFile 传本地文件，不能走 uni.request。
 * @param filePath chooseMessageFile 返回的临时路径
 * @param formData 附加字段（course_id）
 */
export function upload<T>(path: string, filePath: string, formData: Record<string, string> = {}): Promise<T> {
  const token = getToken()
  return new Promise<T>((resolve, reject) => {
    uni.uploadFile({
      url: `${BASE_URL}${path}`,
      filePath,
      name: 'file',
      formData,
      // 上传单独放宽到 60s：20MB PDF 走局域网 + 服务端同步解析，20s 容易误判超时
      timeout: 60000,
      header: token ? { Authorization: `Bearer ${token}` } : {},
      success: (res) => {
        let body: ApiEnvelope<T>
        try {
          body = JSON.parse(res.data || '{}') as ApiEnvelope<T>
        } catch (e) {
          reject(new ApiError('服务端返回格式异常'))
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === ERR.OK) {
          resolve(body.data)
          return
        }
        if (body.code === ERR.AUTH) {
          redirectToLogin()
          reject(new ApiError('登录已过期', body.code, res.statusCode))
          return
        }
        reject(new ApiError(body.message || '上传失败', body.code, res.statusCode))
      },
      fail: () => reject(new ApiError('上传中断，请检查网络后重试'))
    })
  })
}
