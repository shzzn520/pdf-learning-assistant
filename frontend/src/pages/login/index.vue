<!-- 登录页（spec 3 登录页）：首版测试登录为主，微信环境额外提供微信登录入口。 -->
<script setup lang="ts">
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { authApi } from '../../api'
import { useUserStore } from '../../stores/user'
import RevealText from '../../components/animate/RevealText.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import type { LoginData } from '../../types/api'

const user = useUserStore()
const nickname = ref('')
const loading = ref(false)
const wechatEnabled = ref(false)

onShow(() => {
  user.restore()
  // 已登录直接进首页，避免每次冷启动都停在登录页
  if (user.isLogin) {
    uni.reLaunch({ url: '/pages/index/index' })
    return
  }
  // #ifdef MP-WEIXIN
  wechatEnabled.value = true
  // #endif
})

/** 登录成功后统一跳首页（reLaunch 清空页面栈，防止返回登录页）。 */
function afterLogin(data: LoginData): void {
  user.save(data)
  uni.reLaunch({ url: '/pages/index/index' })
}

async function handleTestLogin(): Promise<void> {
  const name = nickname.value.trim()
  if (!name) {
    uni.showToast({ title: '请输入昵称', icon: 'none' })
    return
  }
  if (name.length > 20) {
    uni.showToast({ title: '昵称不超过 20 个字', icon: 'none' })
    return
  }
  loading.value = true
  try {
    afterLogin(await authApi.testLogin(name))
  } catch (e) {
    /* 请求层已统一提示 */
  } finally {
    loading.value = false
  }
}

function handleWechatLogin(): void {
  loading.value = true
  uni.login({
    provider: 'weixin',
    success: async (res) => {
      try {
        afterLogin(await authApi.wechatLogin(res.code, nickname.value.trim() || undefined))
      } catch (e) {
        /* 已提示 */
      } finally {
        loading.value = false
      }
    },
    fail: () => {
      loading.value = false
      uni.showToast({ title: '微信授权失败，可先用测试登录', icon: 'none' })
    }
  })
}
</script>

<template>
  <view class="page login-page">
    <view class="brand">
      <view class="brand-mark">
        <wd-icon name="books" size="56rpx" color="#ffffff" />
      </view>
      <view class="brand-title">
        <RevealText text="PDF 智能学习助手" :delay="50" />
      </view>
      <view class="brand-sub">上传 PDF，自动生成知识点、题目与复习计划</view>
    </view>

    <FadeIn :delay="120">
      <view class="card login-card">
        <view class="label">昵称</view>
        <input
          v-model="nickname"
          class="field"
          type="text"
          maxlength="20"
          placeholder="输入昵称，用于区分账号"
          placeholder-class="field-ph"
          confirm-type="done"
          @confirm="handleTestLogin"
        />
        <button class="btn btn-primary btn-block login-btn" :disabled="loading" @tap="handleTestLogin">
          {{ loading ? '登录中…' : '测试登录' }}
        </button>

        <view v-if="wechatEnabled" class="wechat-wrap">
          <view class="divider-row"><text>或</text></view>
          <button class="btn btn-outline btn-block" :disabled="loading" @tap="handleWechatLogin">
            微信一键登录
          </button>
        </view>
      </view>
    </FadeIn>

    <view class="login-foot">
      <text class="t-caption t-muted">测试登录按昵称复用账号，便于连续演示</text>
      <text class="t-caption t-muted">登录凭证仅保存在本机，服务端密钥不会下发到小程序</text>
    </view>
  </view>
</template>

<style scoped>
.login-page {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 0 40rpx 80rpx;
  background: linear-gradient(180deg, #f0fdfa 0%, #e8f6f4 55%, #f0fdfa 100%);
}

.brand {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-bottom: 64rpx;
}
.brand-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 128rpx;
  height: 128rpx;
  border-radius: 36rpx;
  background: linear-gradient(135deg, #0f766e 0%, #115e59 100%);
  box-shadow: 0 12rpx 32rpx rgba(15, 118, 110, 0.28);
}
.brand-title {
  margin-top: 32rpx;
  font-size: 44rpx;
  font-weight: 700;
  color: #134e4a;
  letter-spacing: -0.5rpx;
}
.brand-sub {
  margin-top: 12rpx;
  font-size: 26rpx;
  color: #64748b;
  text-align: center;
  line-height: 1.6;
  padding: 0 24rpx;
}

.login-card {
  padding: 36rpx 32rpx 32rpx;
}
.label {
  font-size: 26rpx;
  font-weight: 600;
  color: #475569;
  margin-bottom: 12rpx;
}
.field {
  height: 96rpx;
  padding: 0 24rpx;
  border-radius: 16rpx;
  background: #f5faf9;
  border: 2rpx solid #d7e5e4;
  font-size: 30rpx;
  color: #134e4a;
  box-sizing: border-box;
}
.field-ph {
  color: #94a3b8;
  font-size: 28rpx;
}
.login-btn {
  margin-top: 28rpx;
}
.wechat-wrap {
  margin-top: 24rpx;
}
.divider-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
  color: #94a3b8;
  font-size: 22rpx;
  margin-bottom: 24rpx;
}
.divider-row::before,
.divider-row::after {
  content: '';
  flex: 1;
  height: 1rpx;
  background: #e2eceb;
}

.login-foot {
  margin-top: 48rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
}
</style>
