<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import { onShow, onHide } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import type { FocusSummary } from '../../types/api'
import { formatDateTime } from '../../utils/format'

const summary = ref<FocusSummary | null>(null)
const selectedMinutes = ref<15 | 25 | 45>(25)
const loading = ref(true)
const starting = ref(false)
const finishing = ref(false)
const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null

const activeSession = computed(() => summary.value?.active_session || null)
const remainingSeconds = computed(() => {
  const active = activeSession.value
  if (!active) return 0
  const started = Date.parse(active.started_at.endsWith('Z') ? active.started_at : `${active.started_at}Z`)
  return Math.max(0, Math.ceil((started + active.planned_minutes * 60 * 1000 - now.value) / 1000))
})
const timeText = computed(() => {
  const mins = Math.floor(remainingSeconds.value / 60).toString().padStart(2, '0')
  const secs = (remainingSeconds.value % 60).toString().padStart(2, '0')
  return `${mins}:${secs}`
})

function stopTimer(): void {
  if (timer) clearInterval(timer)
  timer = null
}

function syncTimer(): void {
  stopTimer()
  now.value = Date.now()
  if (!activeSession.value) return
  timer = setInterval(() => {
    now.value = Date.now()
    if (remainingSeconds.value <= 0) finish(activeSession.value.id)
  }, 1000)
}

async function load(): Promise<void> {
  try {
    summary.value = await studyApi.focusSummary()
    syncTimer()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onShow(load)
onHide(stopTimer)
onUnmounted(stopTimer)

async function start(): Promise<void> {
  if (starting.value || activeSession.value) return
  starting.value = true
  try {
    summary.value = await studyApi.startFocus(selectedMinutes.value)
    syncTimer()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    starting.value = false
  }
}

async function finish(sessionId: number): Promise<void> {
  if (finishing.value) return
  finishing.value = true
  stopTimer()
  try {
    summary.value = await studyApi.finishFocus(sessionId)
    uni.showToast({ title: '专注记录已保存', icon: 'success' })
  } catch (e) {
    /* 请求层已提示 */
    syncTimer()
  } finally {
    finishing.value = false
  }
}

function stopEarly(): void {
  if (!activeSession.value) return
  uni.showModal({
    title: '结束本次专注？',
    content: '已专注的时间仍会记录，但本次不会计为完整场次。',
    confirmText: '结束并保存',
    success: (result) => {
      if (result.confirm && activeSession.value) finish(activeSession.value.id)
    }
  })
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="title">专注计时</view>
      <view class="subtitle">留一段不被打断的时间，完成后会记录专注分钟与个人积分。</view>
    </view>

    <view v-if="loading" class="card empty">正在加载专注记录…</view>
    <template v-else>
      <view v-if="activeSession" class="timer-card">
        <view class="session-label">本次专注 · {{ activeSession.planned_minutes }} 分钟</view>
        <view class="timer-value">{{ timeText }}</view>
        <view class="timer-help">保持页面开启或稍后回来，计时会按开始时间继续。</view>
        <button class="btn btn-outline btn-block stop-btn" :disabled="finishing" @tap="stopEarly">
          {{ finishing ? '保存中…' : '提前结束并保存' }}
        </button>
      </view>

      <view v-else class="card start-card">
        <view class="start-title">选择一段专注时间</view>
        <view class="duration-options">
          <view v-for="mins in [15, 25, 45]" :key="mins" class="duration-option" :class="{ active: selectedMinutes === mins }" @tap="selectedMinutes = mins">
            <text class="duration-number">{{ mins }}</text>
            <text class="duration-unit">分钟</text>
          </view>
        </view>
        <button class="btn btn-primary btn-block start-btn" :disabled="starting" @tap="start">
          {{ starting ? '开始中…' : '开始专注' }}
        </button>
      </view>

      <view class="summary-row">
        <view class="summary-cell">
          <!-- 专注模块展示本模块累计积分，避免与统一账本余额（points）混淆 -->
          <text class="summary-value">{{ summary?.session_points || 0 }}</text>
          <text class="summary-label">专注积分</text>
        </view>
        <view class="summary-cell">
          <text class="summary-value">{{ summary?.total_minutes || 0 }}</text>
          <text class="summary-label">累计分钟</text>
        </view>
        <view class="summary-cell">
          <text class="summary-value">{{ summary?.completed_sessions || 0 }}</text>
          <text class="summary-label">完整场次</text>
        </view>
      </view>

      <view v-if="summary?.badges.length" class="badge-section">
        <view class="section-head"><text class="section-title">已获得的徽章</text></view>
        <view class="badges">
          <view v-for="badge in summary.badges" :key="badge.id" class="badge-item">
            <wd-icon name="star-on" size="28rpx" color="#b45309" />
            <text>{{ badge.name }}</text>
          </view>
        </view>
      </view>

      <view class="section-head"><text class="section-title">最近记录</text></view>
      <view v-if="!summary?.recent_sessions.length" class="card empty">完成一次专注后，记录会显示在这里。</view>
      <view v-else class="card recent-list">
        <view v-for="item in summary.recent_sessions" :key="item.id" class="recent-row">
          <view class="recent-main">
            <view class="recent-title">{{ item.status === 'completed' ? '完成专注' : '提前结束' }}</view>
            <view class="recent-meta">{{ item.duration_seconds ? Math.floor(item.duration_seconds / 60) : 0 }} 分钟 · {{ formatDateTime(item.started_at) }}</view>
          </view>
          <text class="recent-points">+{{ item.points }} 分</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 4rpx; }
.title { color: $text-main; font-size: 40rpx; font-weight: 700; }
.subtitle { margin-top: 8rpx; color: $text-secondary; font-size: 23rpx; line-height: 1.55; }
.start-card { padding: 30rpx 26rpx; }
.start-title { color: $text-main; font-size: 27rpx; font-weight: 700; }
.duration-options { display: flex; gap: 14rpx; margin-top: 24rpx; }
.duration-option { flex: 1; min-height: 120rpx; display: flex; flex-direction: column; align-items: center; justify-content: center; border: 1rpx solid $border-light; border-radius: $radius-md; background: #f8fafc; }
.duration-option.active { border: 2rpx solid $primary; background: $primary-light; }
.duration-number { color: $text-main; font-size: 34rpx; font-weight: 700; }
.duration-unit { margin-top: 3rpx; color: $text-muted; font-size: 20rpx; }
.start-btn { margin-top: 24rpx; }
.timer-card { padding: 40rpx 28rpx 30rpx; text-align: center; border-radius: $radius-lg; background: #ecfdf5; border: 1rpx solid #99f6e4; }
.session-label { color: #0f766e; font-size: 23rpx; font-weight: 600; }
.timer-value { margin-top: 16rpx; color: #134e4a; font-size: 90rpx; line-height: 1.15; font-weight: 700; letter-spacing: -2rpx; }
.timer-help { margin-top: 8rpx; color: #475569; font-size: 21rpx; line-height: 1.5; }
.stop-btn { margin-top: 28rpx; border-color: #0f766e; }
.summary-row { display: flex; padding: 24rpx 8rpx; background: $bg-card; border: 1rpx solid $border-light; border-radius: $radius-lg; box-shadow: $shadow-card; }
.summary-cell { flex: 1; display: flex; flex-direction: column; align-items: center; border-right: 1rpx solid $border-light; }
.summary-cell:last-child { border-right: 0; }
.summary-value { color: $primary; font-size: 34rpx; font-weight: 700; }
.summary-label { margin-top: 5rpx; color: $text-muted; font-size: 20rpx; }
.badge-section { margin-top: 2rpx; }
.badges { display: flex; flex-wrap: wrap; gap: 10rpx; }
.badge-item { display: flex; align-items: center; gap: 8rpx; padding: 12rpx 16rpx; border-radius: 999rpx; background: #fef3c7; color: #78350f; font-size: 21rpx; }
.recent-list { padding: 4rpx 26rpx; }
.recent-row { min-height: 88rpx; display: flex; align-items: center; justify-content: space-between; gap: 12rpx; border-bottom: 1rpx solid $border-light; }
.recent-row:last-child { border-bottom: 0; }
.recent-main { min-width: 0; }
.recent-title { color: $text-main; font-size: 24rpx; font-weight: 600; }
.recent-meta { margin-top: 4rpx; color: $text-muted; font-size: 19rpx; }
.recent-points { flex-shrink: 0; color: $primary; font-size: 22rpx; font-weight: 600; }
</style>
