<!-- 登录页：账号密码登录 / 注册为主，微信环境额外提供微信登录入口。 -->
<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { authApi } from '../../api'
import { useUserStore } from '../../stores/user'
import RevealText from '../../components/animate/RevealText.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import TapRipple from '../../components/animate/TapRipple.vue'
import type { LoginData } from '../../types/api'

const user = useUserStore()
type Mode = 'login' | 'register'
const mode = ref<Mode>('login')
const nickname = ref('')
const password = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const wechatEnabled = ref(false)
/** 每次 onShow 递增，驱动入场动画重播 */
const pageTick = ref(0)
/** 登录失效或守卫跳来时的原页面：登录成功后回到这里，而不是一律回首页 */
const redirect = ref('')

const tabs: Array<{ key: Mode; label: string }> = [
  { key: 'login', label: '账号登录' },
  { key: 'register', label: '注册账号' }
]

/** 只接受站内绝对路径，防止被外部参数带到任意地址 */
function readRedirect(value?: string): string {
  const path = value ? decodeURIComponent(value) : ''
  return path.indexOf('/pages/') === 0 ? path : ''
}

onLoad((options: Record<string, string>) => {
  redirect.value = readRedirect(options?.redirect)
})

onShow(() => {
  pageTick.value++
  user.restore()
  // 已登录直接进目标页，避免每次冷启动都停在登录页
  if (user.isLogin) {
    enterApp()
    return
  }
  // #ifdef MP-WEIXIN
  wechatEnabled.value = true
  // #endif
})

/** 登录成功（或已登录）后的落点：有回跳地址去回跳，否则回首页。 */
function enterApp(): void {
  const target = redirect.value
  redirect.value = ''
  // reLaunch 同时支持 tabBar 页与普通页，避免 switchTab 不能带 query 的问题
  uni.reLaunch({ url: target || '/pages/index/index' })
}

/** 切换模式时清空密码，避免账号/注册间串值 */
function switchMode(next: Mode): void {
  mode.value = next
  password.value = ''
  confirmPassword.value = ''
}

/** 登录成功后统一落到目标页（reLaunch 清空页面栈，防止返回登录页）。 */
function afterLogin(data: LoginData): void {
  user.save(data)
  enterApp()
}

function checkNickname(name: string): boolean {
  if (!name) {
    uni.showToast({ title: '请输入昵称', icon: 'none' })
    return false
  }
  if (name.length > 32) {
    uni.showToast({ title: '昵称不超过 32 个字', icon: 'none' })
    return false
  }
  return true
}

/** 账号登录 / 注册统一提交入口。 */
async function submit(): Promise<void> {
  const name = nickname.value.trim()
  if (!checkNickname(name)) return
  const pwd = password.value
  if (!pwd) {
    uni.showToast({ title: '请输入密码', icon: 'none' })
    return
  }
  if (mode.value === 'register') {
    if (pwd.length < 6) {
      uni.showToast({ title: '密码至少 6 位', icon: 'none' })
      return
    }
    if (pwd !== confirmPassword.value) {
      uni.showToast({ title: '两次密码不一致', icon: 'none' })
      return
    }
  }
  loading.value = true
  try {
    const data = mode.value === 'register'
      ? await authApi.register(name, pwd)
      : await authApi.login(name, pwd)
    afterLogin(data)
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
      uni.showToast({ title: '微信授权失败，可先用账号密码登录', icon: 'none' })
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
        <RevealText text="PDF 智能学习助手" :delay="110" :trigger="pageTick" />
      </view>
      <view class="brand-sub">上传 PDF / Word / Markdown，自动生成知识点、题目与复习计划</view>
    </view>

    <FadeIn :delay="220" :trigger="pageTick">
      <view class="card login-card">
        <view class="mode-tabs">
          <view
            v-for="tab in tabs"
            :key="tab.key"
            class="mode-tab"
            :class="{ 'mode-tab-active': mode === tab.key }"
            @tap="switchMode(tab.key)"
          >{{ tab.label }}</view>
        </view>

        <view class="label">昵称</view>
        <input
          v-model="nickname"
          class="field"
          type="text"
          maxlength="32"
          placeholder="输入昵称，作为登录账号"
          placeholder-class="field-ph"
          confirm-type="next"
        />

        <view class="label label-gap">密码</view>
        <input
          v-model="password"
          class="field"
          :password="true"
          maxlength="64"
          placeholder="输入密码"
          placeholder-class="field-ph"
          :confirm-type="mode === 'register' ? 'next' : 'done'"
          @confirm="mode === 'login' && submit()"
        />

        <block v-if="mode === 'register'">
          <view class="label label-gap">确认密码</view>
          <input
            v-model="confirmPassword"
            class="field"
            :password="true"
            maxlength="64"
            placeholder="再次输入密码"
            placeholder-class="field-ph"
            confirm-type="done"
            @confirm="submit"
          />
        </block>

        <view v-if="mode === 'login'" class="hint-row">
          <text class="hint-text">历史测试账号初始密码：123456</text>
        </view>

        <TapRipple class="login-spark">
          <button class="btn btn-primary btn-block login-btn" :disabled="loading" @tap="submit">
            {{ loading ? '处理中…' : (mode === 'register' ? '注册并登录' : '登录') }}
          </button>
        </TapRipple>

        <view v-if="wechatEnabled" class="wechat-wrap">
          <view class="divider-row"><text>或</text></view>
          <button class="btn btn-outline btn-block" :disabled="loading" @tap="handleWechatLogin">
            微信一键登录
          </button>
        </view>
      </view>
    </FadeIn>

    <view class="login-foot">
      <text class="t-caption t-muted">账号数据保存在本机与服务端，重启后仍可使用</text>
      <text class="t-caption t-muted">登录凭证仅保存在本机，服务端密钥不会下发到小程序</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.login-page {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 0 40rpx 80rpx;
  background: linear-gradient(180deg, $primary-lighter 0%, $bg-page 55%, $primary-lighter 100%);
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
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  /* 双层阴影：近层投影 + 远层柔光，营造浮起感且无需额外元素 */
  box-shadow: 0 12rpx 32rpx rgba(15, 118, 110, 0.28),
    0 0 0 14rpx rgba(15, 118, 110, 0.06),
    0 0 0 28rpx rgba(15, 118, 110, 0.03);
  position: relative;
}
.brand-title {
  margin-top: 32rpx;
  font-size: 44rpx;
  font-weight: 700;
  color: $text-main;
  letter-spacing: -0.5rpx;
}
.brand-sub {
  margin-top: 12rpx;
  font-size: 26rpx;
  color: $text-muted;
  text-align: center;
  line-height: 1.6;
  padding: 0 24rpx;
}

.login-card {
  padding: 36rpx 32rpx 32rpx;
}
.mode-tabs {
  display: flex;
  align-items: center;
  gap: 8rpx;
  padding: 6rpx;
  margin-bottom: 32rpx;
  background: $primary-lighter;
  border-radius: 18rpx;
}
.mode-tab {
  flex: 1;
  text-align: center;
  padding: 16rpx 0;
  font-size: 26rpx;
  color: $text-muted;
  border-radius: 14rpx;
  transition: all 0.18s ease;
}
.mode-tab-active {
  color: #ffffff;
  font-weight: 600;
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  box-shadow: 0 6rpx 16rpx rgba(15, 118, 110, 0.22);
}
.label {
  font-size: 26rpx;
  font-weight: 600;
  color: $text-secondary;
  margin-bottom: 12rpx;
}
.label-gap {
  margin-top: 24rpx;
}
.field {
  height: 96rpx;
  padding: 0 24rpx;
  border-radius: 16rpx;
  background: $primary-lighter;
  border: 2rpx solid $border;
  font-size: 30rpx;
  color: $text-main;
  box-sizing: border-box;
}
.field-ph {
  color: $text-muted;
  font-size: 28rpx;
}
.hint-row {
  margin-top: 16rpx;
}
.hint-text {
  font-size: 22rpx;
  color: $text-muted;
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
  color: $text-muted;
  font-size: 22rpx;
  margin-bottom: 24rpx;
}
.divider-row::before,
.divider-row::after {
  content: '';
  flex: 1;
  height: 1rpx;
  background: #eef0f7;
}

.login-foot {
  margin-top: 48rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
}

/* 登录按钮的火花层需要撑满卡片宽度 */
.login-spark { display: flex; width: 100%; }
</style>
