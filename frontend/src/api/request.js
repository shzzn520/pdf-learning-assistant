// 统一请求层：处理状态码、网络错误、登录过期（AGENTS 前端规范）。
import { BASE_URL, ERR } from './config'
import { useUserStore } from '../stores/user'

function toast(msg) {
  uni.showToast({ title: msg, icon: 'none', duration: 2000 })
}

function getToken() {
  try {
    return uni.getStorageSync('token') || ''
  } catch (e) {
    return ''
  }
}

/**
 * 通用请求。返回后端 data 字段；失败抛 Error（已统一提示）。
 * @param {string} path 相对 /api/v1 的路径，如 '/courses'
 * @param {object} options { method, data, header, isForm }
 */
export function request(path, options = {}) {
  const { method = 'GET', data, header = {}, isForm = false } = options
  const headers = { ...header }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (!isForm) headers['Content-Type'] = 'application/json'

  return new Promise((resolve, reject) => {
    uni.request({
      url: `${BASE_URL}${path}`,
      method,
      data,
      header: headers,
      success: (res) => {
        const body = res.data || {}
        if (res.statusCode >= 200 && res.statusCode < 300 && body.code === 0) {
          resolve(body.data)
          return
        }
        // 登录过期 / 无效凭证：清登录态并跳登录页
        if (body.code === ERR.AUTH) {
          try {
            const user = useUserStore()
            user.clear()
          } catch (e) { /* store 未初始化时忽略 */ }
          uni.reLaunch({ url: '/pages/login/index' })
        }
        const msg = body.message || `请求失败(${res.statusCode})`
        toast(msg)
        reject(new Error(msg))
      },
      fail: () => {
        toast('网络异常，请稍后重试')
        reject(new Error('网络异常'))
      }
    })
  })
}

export const get = (path, data) => request(path, { method: 'GET', data })
export const post = (path, data) => request(path, { method: 'POST', data })
export const put = (path, data) => request(path, { method: 'PUT', data })
export const del = (path) => request(path, { method: 'DELETE' })
export const upload = (path, formData) => request(path, { method: 'POST', data: formData, isForm: true })
