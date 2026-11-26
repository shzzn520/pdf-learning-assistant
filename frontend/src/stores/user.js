/**
 * 登录态：只保存 token 与展示用的昵称/头像，权限判定一律以后端为准。
 * token 存本地缓存，冷启动时由 restore() 恢复（App.vue onLaunch 调用）。
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const TOKEN_KEY = 'token'
const NICKNAME_KEY = 'nickname'
const AVATAR_KEY = 'avatar_url'

export const useUserStore = defineStore('user', () => {
  const token = ref('')
  const nickname = ref('')
  const avatarUrl = ref('')

  const isLogin = computed(() => !!token.value)
  /** 无头像时用昵称首字做占位，避免列表里出现空头像。 */
  const initial = computed(() => (nickname.value || '同学').slice(0, 1))

  function restore() {
    try {
      token.value = uni.getStorageSync(TOKEN_KEY) || ''
      nickname.value = uni.getStorageSync(NICKNAME_KEY) || ''
      avatarUrl.value = uni.getStorageSync(AVATAR_KEY) || ''
    } catch (e) {
      /* 缓存不可用时按未登录处理 */
    }
  }

  /** 登录成功后写入；loginData 为 { token, user } */
  function save(loginData) {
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

  function clear() {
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

  return { token, nickname, avatarUrl, isLogin, initial, restore, save, clear }
})
