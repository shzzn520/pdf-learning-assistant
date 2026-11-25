<script setup>
import { ref } from 'vue'
import { authApi } from '../../api'
import { useUserStore } from '../../stores/user'
import RevealText from '../../components/animate/RevealText.vue'
import FadeIn from '../../components/animate/FadeIn.vue'

const user = useUserStore()
const nickname = ref('测试学生')
const loading = ref(false)

async function doTestLogin() {
  if (!nickname.value.trim()) {
    uni.showToast({ title: '请输入昵称', icon: 'none' })
    return
  }
  loading.value = true
  try {
    const data = await authApi.testLogin(nickname.value.trim())
    user.save(data)
    uni.reLaunch({ url: '/pages/index/index' })
  } finally {
    loading.value = false
  }
}

function doWechatLogin() {
  // #ifdef MP-WEIXIN
  uni.login({
    provider: 'weixin',
    success: async (res) => {
      if (!res.code) return
      uni.showLoading({ title: '登录中' })
      try {
        const data = await authApi.wechatLogin(res.code)
        user.save(data)
        uni.reLaunch({ url: '/pages/index/index' })
      } finally {
        uni.hideLoading()
      }
    }
  })
  // #endif
  // #ifndef MP-WEIXIN
  uni.showToast({ title: '请在微信小程序内使用微信登录', icon: 'none' })
  // #endif
}
</script>

<template>
  <view class="login-page">
    <view class="brand">
      <view class="brand-logo">
        <wd-icon name="books" size="44rpx" color="#ffffff" />
      </view>
      <view class="t-h1 brand-title"><RevealText text="PDF 智能学习助手" :delay="70" :duration="620" /></view>
      <view class="t-small t-muted">上传资料，自动生成知识点与练习</view>
    </view>

    <FadeIn :delay="280" :distance="36">
    <view class="card form-card">
      <view class="t-title" style="margin-bottom: 8rpx">开始学习</view>
      <view class="t-small t-muted" style="margin-bottom: 28rpx">输入昵称即可体验完整流程</view>

      <wd-input v-model="nickname" label="昵称" placeholder="例如：小明" clearable />

      <button class="btn btn-primary btn-block" style="margin-top: 32rpx" :disabled="loading" @tap="doTestLogin">
        {{ loading ? '登录中…' : '进入学习' }}
      </button>

      <view class="divider" style="margin: 28rpx 0" />

      <button class="btn btn-outline btn-block" @tap="doWechatLogin">
        <wd-icon name="chat" size="34rpx" color="#0f766e" style="margin-right: 12rpx" />
        微信一键登录
      </button>

      <view class="t-caption t-muted tip">
        微信登录需在小程序环境且服务端已配置登录凭证；答辩演示可直接使用上方测试登录。
      </view>
    </view>
    </FadeIn>

    <view class="t-caption footer">仅接受文字型 PDF · 单文件不超过 20MB</view>
  </view>
</template>

<style scoped lang="scss">
.login-page {
  min-height: 100vh;
  padding: 96rpx 40rpx 48rpx;
  box-sizing: border-box;
  background: linear-gradient(180deg, $primary-lighter 0%, $bg-page 42%, $bg-page 100%);
}
.brand {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  margin-bottom: 56rpx;
}
.brand-logo {
  width: 128rpx;
  height: 128rpx;
  border-radius: $radius-lg;
  background: $primary;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 28rpx;
  box-shadow: $shadow-card;
}
.brand-title { margin-bottom: 10rpx; }
.form-card { padding: 32rpx 28rpx; }
.tip { margin-top: 20rpx; line-height: 1.6; }
.footer { text-align: center; margin-top: 40rpx; color: $text-muted; }
</style>
