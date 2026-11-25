import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useUserStore = defineStore('user', () => {
  const token = ref('')
  const nickname = ref('')

  function restore() {
    try {
      token.value = uni.getStorageSync('token') || ''
      nickname.value = uni.getStorageSync('nickname') || ''
    } catch (e) { /* 忽略缓存读取异常 */ }
  }

  function save(loginData) {
    token.value = loginData.token
    nickname.value = loginData.user.nickname
    uni.setStorageSync('token', token.value)
    uni.setStorageSync('nickname', nickname.value)
  }

  function clear() {
    token.value = ''
    nickname.value = ''
    try {
      uni.removeStorageSync('token')
      uni.removeStorageSync('nickname')
    } catch (e) { /* 忽略 */ }
  }

  const isLogin = () => !!token.value

  return { token, nickname, restore, save, clear, isLogin }
})
