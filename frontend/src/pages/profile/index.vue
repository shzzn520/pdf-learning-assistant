<!-- 个人中心（spec 3）：累计学习天数、连续打卡、收藏数量，以及课程/文档/错题入口。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { statsApi } from '../../api'
import { useUserStore } from '../../stores/user'
import type { StatsSummary } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'

const user = useUserStore()
const stats = ref<StatsSummary>({
  today_review_count: 0,
  overdue_count: 0,
  study_days: 0,
  streak_days: 0,
  favorite_count: 0,
  total_answered: 0,
  answered_today: 0,
  correct_rate: 0,
  checked_in_today: false,
  courses: []
})
const loading = ref(true)

const accuracy = computed(() => Math.round((stats.value.correct_rate || 0) * 100))
const totalDocuments = computed(() =>
  (stats.value.courses || []).reduce((sum, item) => sum + (item.document_count || 0), 0)
)

async function load() {
  user.restore()
  if (!user.isLogin) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  try {
    stats.value = await statsApi.summary()
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

onShow(load)
onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

async function doCheckin() {
  if (stats.value.checked_in_today) {
    uni.showToast({ title: '今天已经打过卡了', icon: 'none' })
    return
  }
  try {
    const data = await statsApi.checkin()
    stats.value.checked_in_today = true
    stats.value.streak_days = data.streak_days
    stats.value.study_days = data.study_days
    uni.showToast({ title: `打卡成功，连续 ${data.streak_days} 天`, icon: 'none' })
  } catch (e) {
    /* 已提示 */
  }
}

function goCourse(id) {
  uni.navigateTo({ url: `/pages/course/detail?id=${id}` })
}
function goHome() {
  uni.switchTab({ url: '/pages/index/index' })
}
function goReview() {
  uni.switchTab({ url: '/pages/review/index' })
}
function goMistakes() {
  uni.switchTab({ url: '/pages/mistakes/index' })
}

function logout() {
  uni.showModal({
    title: '退出登录',
    content: '退出后本机登录凭证会被清除，学习数据仍保存在服务端。',
    confirmText: '退出',
    success: (res) => {
      if (!res.confirm) return
      user.clear()
      uni.reLaunch({ url: '/pages/login/index' })
    }
  })
}
</script>

<template>
  <view class="page stack">
    <!-- 用户信息 -->
    <view class="card user-card">
      <view class="row">
        <view class="avatar-lg">{{ user.initial }}</view>
        <view class="flex-1 user-main">
          <view class="user-name">{{ user.nickname || '同学' }}</view>
          <view class="user-sub">已学习 {{ stats.study_days }} 天 · 连续打卡 {{ stats.streak_days }} 天</view>
        </view>
        <view class="checkin" :class="{ done: stats.checked_in_today }" @tap="doCheckin">
          {{ stats.checked_in_today ? '已打卡' : '打卡' }}
        </view>
      </view>
    </view>

    <!-- 核心数据 -->
    <view class="grid-2">
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.study_days" :duration="1" /></view>
        <view class="stat-label">累计学习天数</view>
      </view>
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.streak_days" :duration="1" /></view>
        <view class="stat-label">连续打卡天数</view>
      </view>
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.favorite_count" :duration="1" /></view>
        <view class="stat-label">收藏知识点</view>
      </view>
      <view class="stat-card">
        <view class="stat-num">{{ accuracy }}<text class="stat-unit">%</text></view>
        <view class="stat-label">答题正确率（共 {{ stats.total_answered }} 次）</view>
      </view>
    </view>

    <!-- 入口 -->
    <view class="card entries">
      <view class="list-item" @tap="goHome">
        <view class="icon-box"><wd-icon name="books" size="32rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="entry-name">我的课程</view>
          <view class="entry-sub">{{ (stats.courses || []).length }} 门课程 · {{ totalDocuments }} 个文档</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>

      <view class="list-item" @tap="goReview">
        <view class="icon-box"><wd-icon name="calendar" size="32rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="entry-name">今日复习</view>
          <view class="entry-sub">待复习 {{ stats.today_review_count || 0 }} 项</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>

      <view class="list-item" @tap="goMistakes">
        <view class="icon-box icon-box-accent"><wd-icon name="list" size="30rpx" color="#ea580c" /></view>
        <view class="li-main">
          <view class="entry-name">错题本</view>
          <view class="entry-sub">按题型筛选，支持重练与移除</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>
    </view>

    <!-- 课程进度 -->
    <template v-if="(stats.courses || []).length">
      <view class="section-head">
        <text class="section-title">课程进度</text>
      </view>
      <view class="card entries">
        <view
          v-for="item in stats.courses"
          :key="item.course_id"
          class="list-item"
          @tap="goCourse(item.course_id)"
        >
          <view class="li-main">
            <view class="entry-name ellipsis">{{ item.name }}</view>
            <view class="entry-sub">{{ item.document_count }} 个文档 · {{ item.knowledge_count }} 个知识点</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
        </view>
      </view>
    </template>

    <button class="btn btn-ghost btn-block" @tap="logout">退出登录</button>
    <view class="foot">PDF 智能学习助手 · 数据仅属于当前账号</view>
  </view>
</template>

<style scoped>
.user-card {
  padding: 30rpx 28rpx;
}
.avatar-lg {
  width: 112rpx;
  height: 112rpx;
  border-radius: 999rpx;
  background: linear-gradient(135deg, #0f766e, #115e59);
  color: #fff;
  font-size: 44rpx;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.user-main {
  margin-left: 20rpx;
  min-width: 0;
}
.user-name {
  font-size: 36rpx;
  font-weight: 700;
  color: #134e4a;
}
.user-sub {
  margin-top: 8rpx;
  font-size: 23rpx;
  color: #64748b;
}
.checkin {
  flex-shrink: 0;
  padding: 0 28rpx;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 999rpx;
  background: #0f766e;
  color: #fff;
  font-size: 24rpx;
  font-weight: 600;
}
.checkin.done {
  background: #e6f7f3;
  color: #0f766e;
}
.stat-unit {
  font-size: 26rpx;
  font-weight: 600;
  margin-left: 2rpx;
}
.entries {
  padding: 4rpx 28rpx;
}
.entry-name {
  font-size: 28rpx;
  font-weight: 600;
  color: #134e4a;
}
.entry-sub {
  margin-top: 4rpx;
  font-size: 21rpx;
  color: #94a3b8;
}
.foot {
  text-align: center;
  font-size: 20rpx;
  color: #b6c4c3;
  padding: 8rpx 0 24rpx;
}
</style>
