/**
 * 登录态：只保存 token 与展示用的昵称/头像，权限判定一律以后端为准。
 * token 存本地缓存，冷启动时由 restore() 恢复（App.vue onLaunch 调用）。
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { API_ORIGIN } from '../api/config'
import type { LoginData } from '../types/api'

const TOKEN_KEY = 'token'
const NICKNAME_KEY = 'nickname'
const AVATAR_KEY = 'avatar_url'

export const useUserStore = defineStore('user', () => {
  const token = ref<string>('')
  const nickname = ref<string>('')
  const avatarUrl = ref<string>('')

  const isLogin = computed(() => !!token.value)
  /** 无头像时用昵称首字做占位，避免列表里出现空头像。 */
  const initial = computed(() => (nickname.value || '同学').slice(0, 1))
  /** 后端返回相对路径（如 /api/v1/avatars/1?v=...），小程序端需拼绝对地址。 */
  const avatarSrc = computed(() => {
    const url = avatarUrl.value
    if (!url) return ''
    if (/^https?:\/\//i.test(url)) return url
    return `${API_ORIGIN}${url.startsWith('/') ? '' : '/'}${url}`
  })

  function restore(): void {
    try {
      token.value = uni.getStorageSync(TOKEN_KEY) || ''
      nickname.value = uni.getStorageSync(NICKNAME_KEY) || ''
      avatarUrl.value = uni.getStorageSync(AVATAR_KEY) || ''
    } catch (e) {
      /* 缓存不可用时按未登录处理 */
    }
  }

  /** 登录成功后写入 */
  function save(loginData: LoginData): void {
    token.value = loginData.token || ''
    nickname.value = (loginData.user && loginData.user.nickname) || '同学'
    avatarUrl.value = (loginData.user && loginData.user.avatar_url) || ''
    try {
      uni.setStorageSync(TOKEN_KEY, token.value)
      uni.setStorageSync(NICKNAME_KEY, nickname.value)
      uni.setStorageSync(AVATAR_KEY, avatarUrl.value)
    } catch (e) {
      /* 写入失败不阻断登录，本次会话仍可用 */
    }
  }

  /** 头像更新后即时生效：不重新登录，直接覆盖本地缓存。 */
  function setAvatar(url: string): void {
    avatarUrl.value = url || ''
    try {
      uni.setStorageSync(AVATAR_KEY, avatarUrl.value)
    } catch (e) {
      /* 写入失败不阻断本次展示 */
    }
  }

  /** 昵称更新后即时生效：与头像同样持久化，避免刷新后回退旧昵称。 */
  function setNickname(name: string): void {
    nickname.value = name || '同学'
    try {
      uni.setStorageSync(NICKNAME_KEY, nickname.value)
    } catch (e) {
      /* 写入失败不阻断本次展示 */
    }
  }

  function clear(): void {
    token.value = ''
    nickname.value = ''
    avatarUrl.value = ''
    try {
      uni.removeStorageSync(TOKEN_KEY)
      uni.removeStorageSync(NICKNAME_KEY)
      uni.removeStorageSync(AVATAR_KEY)
    } catch (e) {
      /* 忽略 */
    }
  }

  return { token, nickname, avatarUrl, avatarSrc, isLogin, initial, restore, save, setAvatar, setNickname, clear }
})
