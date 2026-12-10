/**
 * 统一请求层：状态码、业务码、登录失效、网络异常集中处理（AGENTS 前端规范）。
 * 页面只拿到 data，失败拿到带 message 的 Error，不再各自判断 code。
 */
import { BASE_URL, ERR } from './config'
import { currentPath, LOGIN_PAGE } from '../utils/nav'

/** 登录态存储键，与 stores/user.ts 共用同一份约定。 */
const TOKEN_KEY = 'token'

/** 跳登录页的进行中标记：并发 401 时只跳一次 */
let redirecting = false

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'

interface RequestOptions {
  method?: Method
  data?: unknown
  header?: Record<string, string>
  /** true 时不弹业务错误提示，由页面自行展示（如上传失败原因） */
  silent?: boolean
  /** 单次请求超时（毫秒）。AI 出题等慢接口由调用方放宽，默认 20s */
  timeout?: number
}

interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
  ai_mode?: string
  degraded?: boolean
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

function notifyAiMode(body: ApiEnvelope<unknown>): void {
  if (body.degraded || body.ai_mode === 'mock-fallback') {
    toast('AI 服务暂不可用，本次使用了本地或关键词兜底')
  } else if (body.ai_mode === 'mock') {
    toast('当前为本地 Mock 演示模式，结果不来自真实模型')
  }
}

/** 登录态失效：清缓存并回登录页，避免无限 401 循环。 */
function redirectToLogin(): void {
  try {
    uni.removeStorageSync(TOKEN_KEY)
    uni.removeStorageSync('nickname')
  } catch (e) {
    /* 缓存异常不阻断跳转 */
  }
  // 并发请求同时 401 时只跳一次，否则会连续 reLaunch 把登录页刷掉
  if (redirecting) return
  const path = currentPath()
  if (path.indexOf(LOGIN_PAGE) === 0) return
  redirecting = true
  // 带上当前页地址：登录成功后回到用户本来在的那一页，而不是一律回首页
  const suffix = path ? `?redirect=${encodeURIComponent(path)}` : ''
  uni.reLaunch({ url: `${LOGIN_PAGE}${suffix}` })
  setTimeout(() => { redirecting = false }, 1000)
}

/**
 * 发起请求。
 * @param path 以 /api/v1 为基准的相对路径，如 '/courses'
 * @returns 后端 data 字段
 */
export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', data, header = {}, silent = false, timeout = 20000 } = options
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...header }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  return new Promise<T>((resolve, reject) => {
    uni.request({
      url: `${BASE_URL}${path}`,
      method,
      data: data as never,
      header: headers,
      timeout,
      success: (res) => {
        const body = (res.data || {}) as ApiEnvelope<T>
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === ERR.OK) {
          notifyAiMode(body)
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
        const isTimeout = raw.indexOf('timeout') >= 0
        const message = isTimeout
          ? (timeout > 60000 ? '生成超时，请减少题量后重试' : '请求超时，请检查网络')
          : '网络异常，请稍后重试'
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
 * H5 端传入原生 File 对象，走 XHR + FormData，以保留原始文件名（后端按扩展名识别格式）。
 * @param filePath chooseMessageFile 返回的临时路径（小程序分支使用）
 * @param formData 附加字段（course_id）
 * @param nativeFile H5 原生文件选择得到的 File 对象（可选，仅在 H5 分支传入）
 */
export function upload<T>(
  path: string,
  filePath: string,
  formData: Record<string, string> = {},
  nativeFile?: File
): Promise<T> {
  const token = getToken()
  // H5：uni.uploadFile 会从 blob URL 重新生成文件名，丢失扩展名导致后端拒绝；
  // 因此直接用 FormData 追加原生 File，name 保持用户选择时的原始文件名。
  if (nativeFile) return uploadNativeFile<T>(path, nativeFile, formData, token)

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
          notifyAiMode(body)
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

/**
 * H5 原生文件上传：FormData 直接追加 File，保留 name；
 * 响应码处理与 uni.uploadFile 分支保持一致（成功 / 登录失效 / 业务错误）。
 */
function uploadNativeFile<T>(
  path: string,
  file: File,
  formData: Record<string, string>,
  token: string
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const form = new FormData()
    Object.keys(formData).forEach((key) => form.append(key, formData[key]))
    form.append('file', file, file.name)

    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${BASE_URL}${path}`)
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    // 与小程序分支一致：20MB 文件同步解析可能较慢，放宽到 60 秒
    xhr.timeout = 60000

    xhr.onload = () => {
      let body: ApiEnvelope<T>
      try {
        body = JSON.parse(xhr.responseText || '{}') as ApiEnvelope<T>
      } catch (e) {
        reject(new ApiError('服务端返回格式异常'))
        return
      }
      if (xhr.status >= 200 && xhr.status < 300 && body.code === ERR.OK) {
        notifyAiMode(body)
        resolve(body.data)
        return
      }
      if (body.code === ERR.AUTH) {
        redirectToLogin()
        reject(new ApiError('登录已过期', body.code, xhr.status))
        return
      }
      reject(new ApiError(body.message || '上传失败', body.code, xhr.status))
    }
    xhr.onerror = () => reject(new ApiError('上传中断，请检查网络后重试'))
    xhr.ontimeout = () => reject(new ApiError('上传超时，请重试'))
    xhr.send(form)
  })
}
