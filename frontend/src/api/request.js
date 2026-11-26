/**
 * 统一请求层：状态码、业务码、登录失效、网络异常集中处理（AGENTS 前端规范）。
 * 页面只拿到 data，失败拿到带 message 的 Error，不再各自判断 code。
 */
import { BASE_URL, ERR } from './config'

/** 登录态存储键，与 stores/user.js 共用同一份约定。 */
const TOKEN_KEY = 'token'

function getToken() {
  try {
    return uni.getStorageSync(TOKEN_KEY) || ''
  } catch (e) {
    return ''
  }
}

function toast(message, icon = 'none') {
  uni.showToast({ title: message, icon, duration: 2000 })
}

/** 登录态失效：清缓存并回登录页，避免无限 401 循环。 */
function redirectToLogin() {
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
 * @param {string} path 以 /api/v1 为基准的相对路径，如 '/courses'
 * @param {object} options { method, data, header, silent }
 *   silent=true 时业务错误不弹 toast，由页面自行展示（如上传失败原因）
 * @returns {Promise<any>} 后端 data 字段
 */
export function request(path, options = {}) {
  const { method = 'GET', data, header = {}, silent = false } = options
  const headers = { 'Content-Type': 'application/json', ...header }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  return new Promise((resolve, reject) => {
    uni.request({
      url: `${BASE_URL}${path}`,
      method,
      data,
      header: headers,
      timeout: 20000,
      success: (res) => {
        const body = res.data || {}
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === ERR.OK) {
          resolve(body.data)
          return
        }
        if (body.code === ERR.AUTH) {
          redirectToLogin()
          reject(new Error(body.message || '登录已过期'))
          return
        }
        const message = body.message || `请求失败（${res.statusCode}）`
        if (!silent) toast(message)
        reject(Object.assign(new Error(message), { code: body.code, status: res.statusCode }))
      },
      fail: (err) => {
        const message = (err && err.errMsg && err.errMsg.indexOf('timeout') >= 0)
          ? '请求超时，请检查网络'
          : '网络异常，请稍后重试'
        if (!silent) toast(message)
        reject(new Error(message))
      }
    })
  })
}

export const get = (path, data, options) => request(path, { method: 'GET', data, ...options })
export const post = (path, data, options) => request(path, { method: 'POST', data, ...options })
export const put = (path, data, options) => request(path, { method: 'PUT', data, ...options })
export const del = (path, data, options) => request(path, { method: 'DELETE', data, ...options })

/**
 * 文件上传（multipart）。
 * 不走 uni.request，因为小程序只能用 uni.uploadFile 传本地文件。
 * @param {string} path 相对路径
 * @param {string} filePath 本地临时路径
 * @param {object} formData 附加字段（course_id）
 * @returns {Promise<any>} 后端 data 字段（含 status / error_message / knowledge_count）
 */
export function upload(path, filePath, formData = {}) {
  const token = getToken()
  return new Promise((resolve, reject) => {
    uni.uploadFile({
      url: `${BASE_URL}${path}`,
      filePath,
      name: 'file',
      formData,
      header: token ? { Authorization: `Bearer ${token}` } : {},
      success: (res) => {
        let body = {}
        try {
          body = JSON.parse(res.data || '{}')
        } catch (e) {
          reject(new Error('服务端返回格式异常'))
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === ERR.OK) {
          resolve(body.data)
          return
        }
        if (body.code === ERR.AUTH) {
          redirectToLogin()
          reject(new Error('登录已过期'))
          return
        }
        reject(Object.assign(new Error(body.message || '上传失败'), { code: body.code }))
      },
      fail: () => reject(new Error('上传中断，请检查网络后重试'))
    })
  })
}
