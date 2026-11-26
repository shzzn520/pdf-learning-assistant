<!-- 首页（spec 3 首页）：今日复习、打卡状态、最近课程、累计答题与正确率。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { courseApi, statsApi } from '../../api'
import { useUserStore } from '../../stores/user'
import { fromNow } from '../../utils/format'
import type { Course, StatsSummary } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import StarBorder from '../../components/animate/StarBorder.vue'

const user = useUserStore()
const stats = ref<StatsSummary>({
  today_review_count: 0,
  overdue_count: 0,
  checked_in_today: false,
  study_days: 0,
  streak_days: 0,
  answered_today: 0,
  total_answered: 0,
  correct_rate: 0,
  favorite_count: 0,
  courses: []
})
const courses = ref<Course[]>([])
const loading = ref(true)

// 新建课程弹层
const creating = ref(false)
const form = ref<{ name: string; description: string }>({ name: '', description: '' })
const submitting = ref(false)

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const totalDocuments = computed(() =>
  courses.value.reduce((sum, item) => sum + (item.document_count || 0), 0)
)

function ensureLogin() {
  user.restore()
  if (!user.isLogin) {
    uni.reLaunch({ url: '/pages/login/index' })
    return false
  }
  return true
}

async function load(silent = false): Promise<void> {
  if (!ensureLogin()) return
  if (!silent) loading.value = true
  try {
    const [summary, list] = await Promise.all([statsApi.summary(), courseApi.list()])
    stats.value = summary || stats.value
    courses.value = list || []
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onShow(() => load(true))
onPullDownRefresh(async () => {
  await load(true)
  uni.stopPullDownRefresh()
})

async function doCheckin(): Promise<void> {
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

function openCreate(): void {
  form.value = { name: '', description: '' }
  creating.value = true
}

async function submitCreate(): Promise<void> {
  const name = form.value.name.trim()
  if (!name) {
    uni.showToast({ title: '请输入课程名称', icon: 'none' })
    return
  }
  submitting.value = true
  try {
    await courseApi.create({ name, description: form.value.description.trim() })
    creating.value = false
    uni.showToast({ title: '课程已创建', icon: 'success' })
    load(true)
  } catch (e) {
    /* 已提示 */
  } finally {
    submitting.value = false
  }
}

function goCourse(id: number): void {
  uni.navigateTo({ url: `/pages/course/detail?id=${id}` })
}
function goReview() {
  uni.switchTab({ url: '/pages/review/index' })
}
function goMistakes() {
  uni.switchTab({ url: '/pages/mistakes/index' })
}
</script>

<template>
  <view class="page stack">
    <!-- 问候 -->
    <view class="greet row between">
      <view class="flex-1">
        <view class="greet-hi">{{ greeting }}，{{ user.nickname || '同学' }}</view>
        <view class="greet-sub">
          累计 {{ stats.total_answered }} 次练习 · 正确率 {{ Math.round((stats.correct_rate || 0) * 100) }}%
        </view>
      </view>
      <view class="avatar">{{ user.initial }}</view>
    </view>

    <!-- 今日复习 + 打卡 -->
    <view class="hero-card">
      <view class="hero-top row between">
        <view>
          <view class="hero-label">今日待复习</view>
          <view class="hero-num">
            <CountUp :to="stats.today_review_count" :duration="1.1" />
            <text class="hero-unit">项</text>
          </view>
        </view>
        <view class="hero-right">
          <view v-if="stats.overdue_count" class="hero-overdue" @tap="goReview">
            逾期 {{ stats.overdue_count }} 项
          </view>
          <view class="hero-streak">连续打卡 {{ stats.streak_days }} 天</view>
        </view>
      </view>

      <view class="hero-actions">
        <StarBorder
          v-if="!stats.checked_in_today"
          :duration="4"
          :thickness="2"
          :radius="999"
          surface="#ffffff"
          color="#fbbf24"
          glow-color="#f59e0b"
          track="rgba(255,255,255,0.35)"
          @tap="doCheckin"
        >
          <view class="hero-btn hero-btn-light">今日打卡</view>
        </StarBorder>
        <view v-else class="hero-btn hero-btn-done">
          <wd-icon name="check-circle-filled" size="30rpx" color="#0f766e" />
          <text>今日已打卡</text>
        </view>
        <view class="hero-btn hero-btn-ghost" @tap="goReview">去复习</view>
      </view>
    </view>

    <!-- 数据概览 -->
    <view class="grid-2">
      <view class="stat-card">
        <view class="stat-num">{{ stats.answered_today }}</view>
        <view class="stat-label">今日答题</view>
      </view>
      <view class="stat-card">
        <view class="stat-num">{{ Math.round((stats.correct_rate || 0) * 100) }}<text class="stat-unit">%</text></view>
        <view class="stat-label">总正确率</view>
      </view>
      <view class="stat-card">
        <view class="stat-num">{{ stats.study_days }}</view>
        <view class="stat-label">累计学习天数</view>
      </view>
      <view class="stat-card" @tap="goMistakes">
        <view class="stat-num">{{ totalDocuments }}</view>
        <view class="stat-label">已上传文档</view>
      </view>
    </view>

    <!-- 课程 -->
    <view class="section-head">
      <text class="section-title">我的课程</text>
      <text class="section-action" @tap="openCreate">+ 新建课程</text>
    </view>

    <view v-if="loading && !courses.length" class="card skeleton-list">
      <view class="skeleton-row" v-for="n in 3" :key="n" />
    </view>

    <view v-else-if="!courses.length" class="card empty">
      <wd-icon name="books" size="72rpx" color="#c3d2d1" />
      <text>还没有课程，先建一门课再上传 PDF 吧</text>
      <button class="btn btn-primary btn-sm" @tap="openCreate">新建第一门课程</button>
    </view>

    <view v-else class="card course-list">
      <view
        v-for="item in courses"
        :key="item.id"
        class="list-item"
        hover-class="list-item-hover"
        @tap="goCourse(item.id)"
      >
        <view class="icon-box"><wd-icon name="books" size="34rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="course-name ellipsis">{{ item.name }}</view>
          <view class="course-meta ellipsis">
            {{ item.document_count || 0 }} 个文档 · {{ item.description || '暂无简介' }}
          </view>
        </view>
        <text class="course-time">{{ fromNow(item.updated_at) }}</text>
        <wd-icon name="chevron-right" size="30rpx" color="#b6c4c3" />
      </view>
    </view>

    <!-- 新建课程弹层 -->
    <view v-if="creating" class="mask" @tap="creating = false">
      <FadeIn :distance="16">
        <view class="sheet" @tap.stop>
          <view class="sheet-title">新建课程</view>
          <view class="label">课程名称</view>
          <input v-model="form.name" class="field" maxlength="30" placeholder="如：数据结构与算法" placeholder-class="field-ph" />
          <view class="label mt">课程简介（可选）</view>
          <textarea
            v-model="form.description"
            class="field textarea"
            maxlength="200"
            placeholder="一句话说明这门课学什么"
            placeholder-class="field-ph"
          />
          <view class="sheet-actions">
            <button class="btn btn-ghost flex-1" @tap="creating = false">取消</button>
            <button class="btn btn-primary flex-1" :disabled="submitting" @tap="submitCreate">
              {{ submitting ? '创建中…' : '创建' }}
            </button>
          </view>
        </view>
      </FadeIn>
    </view>
  </view>
</template>

<style scoped>
.greet {
  padding: 8rpx 4rpx 0;
}
.greet-hi {
  font-size: 40rpx;
  font-weight: 700;
  color: #134e4a;
  letter-spacing: -0.5rpx;
}
.greet-sub {
  margin-top: 8rpx;
  font-size: 24rpx;
  color: #64748b;
}
.avatar {
  width: 92rpx;
  height: 92rpx;
  border-radius: 999rpx;
  background: #0f766e;
  color: #fff;
  font-size: 36rpx;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

/* 主卡片 */
.hero-card {
  background: linear-gradient(135deg, #0f766e 0%, #115e59 100%);
  border-radius: 24rpx;
  padding: 36rpx 32rpx 32rpx;
  color: #fff;
  box-shadow: 0 12rpx 28rpx rgba(15, 118, 110, 0.22);
}
.hero-label {
  font-size: 24rpx;
  color: rgba(255, 255, 255, 0.78);
}
.hero-num {
  margin-top: 6rpx;
  font-size: 72rpx;
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -1rpx;
  display: flex;
  align-items: baseline;
  gap: 8rpx;
}
.hero-unit {
  font-size: 26rpx;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.8);
}
.hero-right {
  text-align: right;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10rpx;
}
.hero-overdue {
  padding: 6rpx 18rpx;
  border-radius: 999rpx;
  background: rgba(251, 191, 36, 0.22);
  color: #fde68a;
  font-size: 22rpx;
  font-weight: 600;
}
.hero-streak {
  font-size: 22rpx;
  color: rgba(255, 255, 255, 0.75);
}
.hero-actions {
  display: flex;
  gap: 16rpx;
  margin-top: 32rpx;
}
.hero-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8rpx;
  height: 76rpx;
  padding: 0 40rpx;
  border-radius: 999rpx;
  font-size: 27rpx;
  font-weight: 600;
}
.hero-btn-light {
  color: #0f766e;
  background: #fff;
  width: 100%;
}
.hero-btn-done {
  background: rgba(255, 255, 255, 0.92);
  color: #0f766e;
}
.hero-btn-ghost {
  background: rgba(255, 255, 255, 0.16);
  color: #fff;
  border: 2rpx solid rgba(255, 255, 255, 0.3);
}

.stat-unit {
  font-size: 28rpx;
  font-weight: 600;
  margin-left: 2rpx;
}

/* 课程列表 */
.course-list {
  padding: 4rpx 28rpx;
}
.course-name {
  font-size: 30rpx;
  font-weight: 600;
  color: #134e4a;
}
.course-meta {
  margin-top: 6rpx;
  font-size: 23rpx;
  color: #94a3b8;
}
.course-time {
  font-size: 21rpx;
  color: #b6c4c3;
  flex-shrink: 0;
}
.list-item-hover {
  background: #f5faf9;
}

/* 骨架屏 */
.skeleton-list {
  display: flex;
  flex-direction: column;
  gap: 20rpx;
}
.skeleton-row {
  height: 72rpx;
  border-radius: 12rpx;
  background: linear-gradient(90deg, #eef4f3 25%, #f7fbfa 37%, #eef4f3 63%);
  background-size: 400% 100%;
  animation: skeleton 1.2s ease infinite;
}
@keyframes skeleton {
  0% { background-position: 100% 50%; }
  100% { background-position: 0 50%; }
}

/* 弹层 */
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.42);
  display: flex;
  align-items: flex-end;
  z-index: 99;
}
.sheet {
  width: 100%;
  background: #fff;
  border-radius: 28rpx 28rpx 0 0;
  padding: 32rpx 32rpx calc(32rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.sheet-title {
  font-size: 34rpx;
  font-weight: 700;
  color: #134e4a;
  margin-bottom: 24rpx;
}
.sheet-actions {
  display: flex;
  gap: 16rpx;
  margin-top: 32rpx;
}
.label {
  font-size: 26rpx;
  font-weight: 600;
  color: #475569;
  margin-bottom: 12rpx;
}
.label.mt {
  margin-top: 24rpx;
}
.field {
  width: 100%;
  height: 92rpx;
  padding: 0 24rpx;
  border-radius: 16rpx;
  background: #f5faf9;
  border: 2rpx solid #d7e5e4;
  font-size: 28rpx;
  color: #134e4a;
  box-sizing: border-box;
}
.field.textarea {
  height: 160rpx;
  padding: 20rpx 24rpx;
  line-height: 1.5;
}
.field-ph {
  color: #94a3b8;
}
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 72rpx 24rpx;
  color: #94a3b8;
  font-size: 26rpx;
  text-align: center;
}
</style>
