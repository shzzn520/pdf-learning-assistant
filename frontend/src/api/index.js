// 页面统一从本模块调用 API，不直接拼地址。
import { get, post, put, del } from './request'
import { BASE_URL } from './config'

export const authApi = {
  testLogin: (nickname) => post('/auth/test-login', { nickname }),
  wechatLogin: (code) => post('/auth/wechat-login', { code })
}

export const courseApi = {
  list: () => get('/courses'),
  create: (data) => post('/courses', data),
  detail: (id) => get(`/courses/${id}`),
  update: (id, data) => put(`/courses/${id}`, data),
  remove: (id) => del(`/courses/${id}`)
}

export const documentApi = {
  // file：小程序端为 chooseMessageFile 返回的本地路径；H5 端为原生 File 对象
  upload: (courseId, file) => {
    const token = uni.getStorageSync('token') || ''
    const ok = (body) => {
      if (body.code === 0) return body.data
      uni.showToast({ title: body.message || '上传失败', icon: 'none' })
      throw new Error(body.message || '上传失败')
    }
    // #ifdef H5
    // H5：uni.uploadFile 不接受原生 File，直接用 fetch + FormData（后端字段 file / course_id 不变）
    const form = new FormData()
    form.append('file', file)
    form.append('course_id', String(courseId))
    // then 的第二个参数只捕获 fetch/解析阶段的网络错误，不会误吞业务错误
    return fetch(BASE_URL + '/documents/upload', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form
    }).then(r => r.json()).then(ok, () => {
      uni.showToast({ title: '网络异常', icon: 'none' })
      throw new Error('网络异常')
    })
    // #endif
    // #ifndef H5
    return new Promise((resolve, reject) => {
      uni.uploadFile({
        url: BASE_URL + '/documents/upload',
        filePath: file,
        name: 'file',
        formData: { course_id: String(courseId) },
        header: { Authorization: `Bearer ${token}` },
        success: (res) => {
          try {
            const body = JSON.parse(res.data || '{}')
            if (res.statusCode >= 200 && res.statusCode < 300) resolve(ok(body))
            else { uni.showToast({ title: body.message || '上传失败', icon: 'none' }); reject(new Error(body.message)) }
          } catch (e) { reject(e) }
        },
        fail: () => { uni.showToast({ title: '网络异常', icon: 'none' }); reject(new Error('网络异常')) }
      })
    })
    // #endif
  },
  detail: (id) => get(`/documents/${id}`),
  remove: (id) => del(`/documents/${id}`)
}

export const knowledgeApi = {
  list: (documentId) => get(`/documents/${documentId}/knowledge`),
  favorite: (id, favorited) => post(`/knowledge/${id}/favorite`, { favorited }),
  ask: (id, question) => post(`/knowledge/${id}/ask`, { question })
}

export const questionApi = {
  generate: (knowledgeId, data) => post(`/knowledge/${knowledgeId}/generate-questions`, data),
  list: (knowledgeId) => get(`/questions/${knowledgeId}`),
  answer: (questionId, answer) => post(`/questions/${questionId}/answer`, { answer })
}

export const reviewApi = {
  today: () => get('/review/today'),
  complete: (taskId, isCorrect) => post(`/review/${taskId}/complete`, { is_correct: isCorrect }),
  mistakes: (params) => get('/mistakes', params),
  removeMistake: (recordId) => del(`/mistakes/${recordId}`)
}

export const statsApi = {
  summary: () => get('/statistics/summary'),
  checkin: () => post('/checkin', {})
}
