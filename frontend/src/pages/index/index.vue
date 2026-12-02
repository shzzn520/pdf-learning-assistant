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
import FlipNumber from '../../components/animate/FlipNumber.vue'
import TapRipple from '../../components/animate/TapRipple.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'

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
  points: 0,
  today_points: 0,
  courses: []
})
const courses = ref<Course[]>([])
const loading = ref(true)
/** 打卡请求进行中：避免连点重复提交 */
const checking = ref(false)
/** 打卡/复习获得的积分，传给积分徽标做「+N」上浮提示 */
const pointsDelta = ref(0)
const pointsTick = ref(0)
/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)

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

/** 正确率百分比（后端给 0~1 小数），夹在 0~100 防止异常值把进度条撑破 */
const accuracyPct = computed(() => {
  const raw = Math.round((stats.value.correct_rate || 0) * 100)
  return Math.max(0, Math.min(100, raw))
})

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

onShow(() => {
  pageTick.value++
  load(true)
})
onPullDownRefresh(async () => {
  await load(true)
  uni.stopPullDownRefresh()
})

async function doCheckin(): Promise<void> {
  if (stats.value.checked_in_today) {
    uni.showToast({ title: '今天已经打过卡了', icon: 'none' })
    return
  }
  if (checking.value) return
  checking.value = true
  try {
    const data = await statsApi.checkin()
    stats.value.checked_in_today = true
    stats.value.streak_days = data.streak_days
    stats.value.study_days = data.study_days
    stats.value.points = data.points_total
    stats.value.today_points += data.points_earned
    pointsDelta.value = data.points_earned
    pointsTick.value++
    uni.showToast({
      title: data.already_checked_in
        ? `今天已打卡，连续 ${data.streak_days} 天`
        : `打卡成功 +${data.points_earned} 积分，连续 ${data.streak_days} 天`,
      icon: 'none'
    })
  } catch (e) {
    /* 已提示 */
  } finally {
    checking.value = false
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
function goStudyTools() {
  uni.navigateTo({ url: '/pages/study-tools/index' })
}
function goSocial() {
  uni.navigateTo({ url: '/pages/social/index' })
}
</script>

<template>
  <view class="page stack">
    <!-- 问候 -->
    <FadeIn :trigger="pageTick">
    <view class="greet row between">
      <view class="flex-1">
        <view class="greet-hi">{{ greeting }}，{{ user.nickname || '同学' }}</view>
        <view class="greet-sub">
          累计 {{ stats.total_answered }} 次练习 · 正确率 {{ Math.round((stats.correct_rate || 0) * 100) }}%
        </view>
      </view>
      <view class="avatar">{{ user.initial }}</view>
    </view>
    </FadeIn>

    <!-- 今日复习 + 打卡 -->
    <FadeIn :trigger="pageTick" :delay="130">
    <view class="hero-card">
      <view class="hero-top row between">
        <view>
          <view class="hero-label">今日待复习</view>
          <view class="hero-num">
            <CountUp :to="stats.today_review_count" :duration="2" :trigger="pageTick" />
            <text class="hero-unit">项</text>
          </view>
        </view>
        <view class="hero-right">
          <view v-if="stats.overdue_count" class="hero-overdue" @tap="goReview">
            逾期 {{ stats.overdue_count }} 项
          </view>
          <view class="hero-streak">
            <text>连续打卡</text>
            <FlipNumber
              :value="stats.streak_days"
              :trigger="pageTick"
              variant="plain"
              :gap="2"
              :stagger="70"
            />
            <text>天</text>
          </view>
          <view class="hero-points">
            <PointsBadge :value="stats.points" :delta="pointsDelta" :trigger="pointsTick" variant="dark" />
          </view>
        </view>
      </view>

      <view class="hero-actions">
        <TapRipple
          v-if="!stats.checked_in_today"
          class="hero-spark"
          radius="999rpx"
          color="rgba(15, 118, 110, 0.26)"
          :disabled="checking"
        >
          <view class="hero-btn hero-btn-light" @tap="doCheckin">
            <wd-icon name="calendar" size="28rpx" color="#0f766e" />
            <text>今日打卡</text>
            <view class="sheen" />
          </view>
        </TapRipple>
        <view v-else class="hero-btn hero-btn-done">
          <wd-icon name="check-circle-filled" size="30rpx" color="#0f766e" />
          <text>今日已打卡</text>
        </view>
        <view class="hero-btn hero-btn-ghost" @tap="goReview">去复习</view>
      </view>
    </view>
    </FadeIn>

    <!-- 数据概览 -->
    <FadeIn :trigger="pageTick" :delay="260">
    <view class="grid-2">
      <view class="stat-card is-accent">
        <view class="stat-head">
          <text class="stat-label">今日答题</text>
          <wd-icon name="list" size="28rpx" color="#ea580c" />
        </view>
        <text class="stat-num">{{ stats.answered_today }}</text>
      </view>
      <view class="stat-card is-success">
        <view class="stat-head">
          <text class="stat-label">总正确率</text>
          <wd-icon name="check-circle" size="28rpx" color="#059669" />
        </view>
        <text class="stat-num">{{ accuracyPct }}<text class="stat-unit">%</text></text>
        <view class="stat-track">
          <view class="stat-track-fill" :style="{ width: accuracyPct + '%' }" />
        </view>
      </view>
      <view class="stat-card">
        <view class="stat-head">
          <text class="stat-label">累计学习天数</text>
          <wd-icon name="calendar" size="28rpx" color="#0f766e" />
        </view>
        <text class="stat-num">{{ stats.study_days }}</text>
      </view>
      <view class="stat-card" hover-class="none" @tap="goMistakes">
        <view class="stat-head">
          <text class="stat-label">已上传文档</text>
          <wd-icon name="file" size="28rpx" color="#0f766e" />
        </view>
        <text class="stat-num">{{ totalDocuments }}</text>
      </view>
    </view>
    </FadeIn>

    <FadeIn :trigger="pageTick" :delay="320">
    <view class="tools-entry" @tap="goStudyTools">
      <view class="tools-entry-icon"><wd-icon name="edit" size="38rpx" color="#0f766e" /></view>
      <view class="tools-entry-main">
        <view class="tools-entry-title">学习工具箱</view>
        <view class="tools-entry-copy">记忆卡片 · 模拟考 · 专注计时等 6 项工具</view>
      </view>
      <text class="tools-entry-arrow">›</text>
    </view>
    </FadeIn>

    <FadeIn :trigger="pageTick" :delay="350">
    <view class="tools-entry" @tap="goSocial">
      <view class="tools-entry-icon"><wd-icon name="user" size="38rpx" color="#0f766e" /></view>
      <view class="tools-entry-main">
        <view class="tools-entry-title">好友与排行榜</view>
        <view class="tools-entry-copy">打卡得积分，和好友一起比一比</view>
      </view>
      <text class="tools-entry-arrow">›</text>
    </view>
    </FadeIn>

    <!-- 课程 -->
    <FadeIn :trigger="pageTick" :delay="380">
    <view class="section-head">
      <text class="section-title">我的课程</text>
      <text class="section-action" @tap="openCreate">+ 新建课程</text>
    </view>
    </FadeIn>

    <FadeIn v-if="loading && !courses.length" :trigger="pageTick" :delay="480">
    <view class="card skeleton-list">
      <view class="skeleton-row" v-for="n in 3" :key="n" />
    </view>
    </FadeIn>

    <FadeIn v-else-if="!courses.length" :trigger="pageTick" :delay="480">
    <view class="card empty">
      <wd-icon name="books" size="72rpx" color="#c3d2d1" />
      <text>还没有课程，先建一门课再上传文档吧</text>
      <TapRipple>
        <view class="btn btn-primary btn-sm" @tap="openCreate">新建第一门课程</view>
      </TapRipple>
    </view>
    </FadeIn>

    <FadeIn v-else :trigger="pageTick" :delay="480">
    <view class="card course-list">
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
    </FadeIn>

    <!-- 新建课程弹层 -->
    <view v-if="creating" class="mask" @tap="creating = false">
      <FadeIn>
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

<style scoped lang="scss">
.greet {
  padding: 8rpx 4rpx 0;
}
.greet-hi {
  font-size: 40rpx;
  font-weight: 700;
  color: $text-main;
  letter-spacing: -0.5rpx;
}
.greet-sub {
  margin-top: 8rpx;
  font-size: 24rpx;
  color: $text-muted;
}
.avatar {
  width: 92rpx;
  height: 92rpx;
  border-radius: 999rpx;
  background: $primary;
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
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #0f766e 0%, #115e59 100%);
  border-radius: $radius-lg;
  padding: 36rpx 32rpx 32rpx;
  color: #fff;
  box-shadow: 0 12rpx 28rpx rgba(15, 118, 110, 0.22);
}
/* 右上角柔光：静态装饰，不用无限动画（规范：循环动画只用于加载指示器） */
.hero-card::after {
  content: '';
  position: absolute;
  right: -70rpx;
  top: -90rpx;
  width: 300rpx;
  height: 300rpx;
  border-radius: 999rpx;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0) 68%);
  pointer-events: none;
}
.hero-card > view {
  position: relative;
  z-index: 1;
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
.hero-points { margin-top: 2rpx; }
.hero-streak {
  display: flex;
  align-items: baseline;
  gap: 6rpx;
  font-size: 22rpx;
  color: rgba(255, 255, 255, 0.75);
}
.hero-actions {
  display: flex;
  gap: 16rpx;
  margin-top: 32rpx;
}
/* 打卡按钮外层：让按钮撑满剩余宽度，火花以按钮中心为原点 */
.hero-spark {
  flex: 1;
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
  transition: transform $dur-instant $ease-out, opacity $dur-instant ease;
}
.hero-btn:active { transform: scale(0.97); opacity: 0.9; }
.hero-btn-light {
  position: relative;
  overflow: hidden;
  color: $primary;
  background: $bg-card;
  width: 100%;
}
/* 光泽扫过：仅在入场时播放 2 次，作为「可打卡」的注意力提示，不无限循环 */
.sheen {
  position: absolute;
  top: 0;
  left: -60%;
  width: 45%;
  height: 100%;
  background: linear-gradient(
    100deg,
    rgba(255, 255, 255, 0) 0%,
    rgba(255, 255, 255, 0.85) 50%,
    rgba(255, 255, 255, 0) 100%
  );
  transform: skewX(-18deg);
  animation: sheen-sweep 1.4s $ease-out 0.6s 2;
  pointer-events: none;
}
@keyframes sheen-sweep {
  0% { left: -60%; }
  100% { left: 120%; }
}
.hero-btn-done {
  background: rgba(255, 255, 255, 0.92);
  color: $primary;
}
.hero-btn-ghost {
  background: rgba(255, 255, 255, 0.16);
  color: #fff;
  border: 2rpx solid rgba(255, 255, 255, 0.3);
}

.tools-entry {
  display: flex;
  align-items: center;
  gap: 18rpx;
  padding: 22rpx 24rpx;
  border: 1rpx solid #99f6e4;
  border-radius: $radius-lg;
  background: #ecfdf5;
}
.tools-entry-icon {
  width: 68rpx;
  height: 68rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 20rpx;
  background: #ccfbf1;
}
.tools-entry-main { flex: 1; min-width: 0; }
.tools-entry-title { color: #134e4a; font-size: 27rpx; font-weight: 700; }
.tools-entry-copy { margin-top: 5rpx; color: #475569; font-size: 21rpx; line-height: 1.4; }
.tools-entry-arrow { color: $primary; font-size: 42rpx; line-height: 1; }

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
  color: $text-main;
}
.course-meta {
  margin-top: 6rpx;
  font-size: 23rpx;
  color: $text-muted;
}
.course-time {
  font-size: 21rpx;
  color: #b6c4c3;
  flex-shrink: 0;
}
.list-item-hover {
  background: $primary-lighter;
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
  background: linear-gradient(90deg, #eef4f3 25%, $primary-lighter 37%, #eef4f3 63%);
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
  background: rgba(19, 78, 74, 0.45);
  display: flex;
  align-items: flex-end;
  z-index: 99;
  animation: mask-in 220ms $ease-out both;
}
.sheet {
  width: 100%;
  background: $bg-card;
  border-radius: $radius-lg $radius-lg 0 0;
  padding: 32rpx 32rpx calc(32rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
  animation: sheet-up 340ms $ease-out both;
}
@keyframes mask-in {
  0% { opacity: 0; }
  100% { opacity: 1; }
}
@keyframes sheet-up {
  0% { transform: translateY(100%); }
  100% { transform: translateY(0); }
}
@media (prefers-reduced-motion: reduce) {
  .mask, .sheet {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
}
.sheet-title {
  font-size: 34rpx;
  font-weight: 700;
  color: $text-main;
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
  color: $text-secondary;
  margin-bottom: 12rpx;
}
.label.mt {
  margin-top: 24rpx;
}
.field {
  width: 100%;
  height: 92rpx;
  padding: 0 24rpx;
  border-radius: $radius-md;
  background: $primary-lighter;
  border: 2rpx solid $border;
  font-size: 28rpx;
  color: $text-main;
  box-sizing: border-box;
}
.field.textarea {
  height: 160rpx;
  padding: 20rpx 24rpx;
  line-height: 1.5;
}
.field-ph {
  color: $text-muted;
}
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 72rpx 24rpx;
  color: $text-muted;
  font-size: 26rpx;
  text-align: center;
}

/* 减动效：关闭光泽扫过与骨架屏脉动，避免前庭敏感用户不适 */
@media (prefers-reduced-motion: reduce) {
  .sheen { display: none; }
  .skeleton-row { animation: none; }
  .hero-btn { transition-duration: 1ms; }
  .hero-btn:active { transform: none; }
}
</style>
