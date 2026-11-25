<script setup>
import { ref, onMounted } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { statsApi, reviewApi } from '../../api'
import { useUserStore } from '../../stores/user'
import CountUp from '../../components/animate/CountUp.vue'
import RevealText from '../../components/animate/RevealText.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import StarBorder from '../../components/animate/StarBorder.vue'

const user = useUserStore()
const stats = ref({ today_review_count: 0, today_checked: false, total_answers: 0, accuracy: 0, recent_courses: [] })
const overdue = ref(0)

function ensureLogin() {
  if (!user.isLogin()) uni.reLaunch({ url: '/pages/login/index' })
}

async function load() {
  ensureLogin()
  try {
    const [s, r] = await Promise.all([statsApi.summary(), reviewApi.today()])
    stats.value = s
    overdue.value = r.overdue_count || 0
  } catch (e) { /* 请求层已提示 */ }
}

onMounted(load)
onShow(() => { if (user.isLogin()) load() })

async function doCheckin() {
  if (stats.value.today_checked) {
    uni.showToast({ title: '今日已打卡', icon: 'none' })
    return
  }
  try {
    const r = await statsApi.checkin()
    stats.value.today_checked = true
    uni.showToast({ title: `打卡成功，连续 ${r.continuous_days} 天`, icon: 'none' })
  } catch (e) { /* 已提示 */ }
}

function goCourse(id) { uni.navigateTo({ url: `/pages/course/detail?id=${id}` }) }
function goReview() { uni.switchTab({ url: '/pages/review/index' }) }
function goProfile() { uni.switchTab({ url: '/pages/profile/index' }) }
</script>

<template>
  <view class="page stack">
    <!-- 问候 + 打卡 -->
    <view class="hero">
      <view class="row between">
        <view class="flex-1">
          <view class="hero-greet"><RevealText :text="`你好，${user.nickname || '同学'}`" :delay="45" /></view>
          <view class="hero-sub">坚持学习，每天进步一点点</view>
        </view>
        <StarBorder v-if="!stats.today_checked" :duration="4" :radius="999" :thickness="2"
                    surface="#ffffff" color="#fbbf24" glow-color="#f59e0b" track="rgba(15,118,110,0.12)"
                    class="checkin-wrap" @tap="doCheckin">
          <view class="checkin-btn">
            <wd-icon name="calendar" size="30rpx" color="#0f766e" />
            <text class="checkin-text">打卡</text>
          </view>
        </StarBorder>
        <view v-else class="checkin-btn done" @tap="doCheckin">
          <wd-icon name="check-circle-filled" size="30rpx" color="#ffffff" />
          <text class="checkin-text">已打卡</text>
        </view>
      </view>
    </view>

    <!-- 关键指标：数字用 CountUp 滚动，卡片用 FadeIn 交错入场 -->
    <view class="grid-2">
      <FadeIn :delay="60">
        <view class="stat-card">
          <view class="row between">
            <text class="stat-label">今日待复习</text>
            <wd-icon name="clock" size="32rpx" color="#0f766e" />
          </view>
          <CountUp :to="stats.today_review_count || 0" class="stat-num" />
        </view>
      </FadeIn>
      <FadeIn :delay="140">
        <view class="stat-card">
          <view class="row between">
            <text class="stat-label">累计答题</text>
            <wd-icon name="list" size="32rpx" color="#0f766e" />
          </view>
          <CountUp :to="stats.total_answers || 0" class="stat-num" />
        </view>
      </FadeIn>
      <FadeIn :delay="220">
        <view class="stat-card">
          <view class="row between">
            <text class="stat-label">正确率</text>
            <wd-icon name="check-circle" size="32rpx" color="#059669" />
          </view>
          <view class="stat-num t-success"><CountUp :to="stats.accuracy || 0" /><text class="stat-unit">%</text></view>
        </view>
      </FadeIn>
      <FadeIn :delay="300">
        <view class="stat-card" @tap="goReview">
          <view class="row between">
            <text class="stat-label">逾期任务</text>
            <wd-icon name="flag" size="32rpx" color="#dc2626" />
          </view>
          <CountUp :to="overdue" class="stat-num t-danger" />
        </view>
      </FadeIn>
    </view>

    <!-- 最近课程 -->
    <view class="card-flat">
      <view class="section-head" style="padding-top: 20rpx">
        <text class="section-title">最近课程</text>
        <text class="section-action" @tap="goProfile">全部</text>
      </view>
      <FadeIn v-for="(c, i) in stats.recent_courses" :key="c.id" :delay="360 + i * 70">
        <view class="list-item" @tap="goCourse(c.id)">
          <view class="icon-box"><wd-icon name="books" size="34rpx" color="#0f766e" /></view>
          <view class="li-main"><text class="t-title ellipsis">{{ c.name }}</text></view>
          <wd-icon name="chevron-right" size="32rpx" color="#b6c4c3" />
        </view>
      </FadeIn>
      <view v-if="!stats.recent_courses?.length" class="empty" style="padding: 56rpx 24rpx">
        <wd-icon name="books" size="72rpx" color="#c3d2d1" />
        <text>还没有课程，去「我的」创建一门吧</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.hero {
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  border-radius: $radius-lg;
  padding: 36rpx 32rpx;
  box-shadow: $shadow-card;
}
.hero-greet { font-size: $fs-h2; font-weight: 700; color: $text-inverse; margin-bottom: 8rpx; }
.hero-sub { font-size: $fs-small; color: rgba(255, 255, 255, 0.82); }
.checkin-btn {
  display: flex;
  align-items: center;
  gap: 8rpx;
  height: 72rpx;
  padding: 0 26rpx;
  border-radius: $radius-pill;
  background: #ffffff;
  margin-left: 16rpx;
  transition: opacity 0.15s ease;
}
.checkin-wrap { display: inline-flex; margin-left: 16rpx; }
.checkin-wrap .checkin-btn { margin-left: 0; }
.checkin-btn:active { opacity: 0.85; }
.checkin-btn.done { background: rgba(255, 255, 255, 0.18); }
.checkin-text { font-size: $fs-small; font-weight: 600; color: $primary; }
.checkin-btn.done .checkin-text { color: #ffffff; }
.stat-unit { font-size: $fs-title; font-weight: 600; }
</style>
