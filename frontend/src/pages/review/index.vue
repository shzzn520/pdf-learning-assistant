<!-- 复习页（spec 3 复习页）：今日待复习与逾期任务，支持开始复习、完成或跳过。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { reviewApi, socialApi } from '../../api'
import { dueText, pageRange, unitOfFormat } from '../../utils/format'
import type { ReviewResult, ReviewTask } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'
import CountUp from '../../components/animate/CountUp.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'

const today = ref<ReviewTask[]>([])
const overdue = ref<ReviewTask[]>([])
const upcoming = ref<ReviewTask[]>([])
const loading = ref(true)
const busyId = ref(0)
/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)
const pointsTotal = ref(0)
const pointsDelta = ref(0)
const pointsTick = ref(0)

const total = computed(() => today.value.length + overdue.value.length)
const firstTask = computed(() => overdue.value[0] || today.value[0] || null)
/** 今天没有到期任务时，用最近一项的到期日做解释文案。 */
const nextDueText = computed(() => (upcoming.value.length ? dueText(upcoming.value[0].due_at) : ''))
/** 来源单位：PDF 用「页」，Word/Markdown 用「节」，图片用「图」，粘贴文本用「段」。 */
function unitOf(task: ReviewTask): string {
  return unitOfFormat(task.file_format)
}
const upcomingViews = computed(() =>
  upcoming.value.map((task) => ({
    id: task.id,
    title: task.title,
    summary: task.summary,
    reviewCount: task.review_count,
    dueLabel: dueText(task.due_at),
    pageLabel: pageRange(task.page_start, task.page_end, unitOf(task)),
    knowledgePointId: task.knowledge_point_id
  }))
)

async function load(): Promise<void> {
  /* 复习列表是主体：先独立加载，避免被附加接口拖垮 */
  try {
    const data = await reviewApi.today()
    today.value = data.today || []
    overdue.value = data.overdue || []
    upcoming.value = data.upcoming || []
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
  /* 积分仅作展示：老环境缺 /points 时静默降级，不打扰复习流程 */
  try {
    const p = await socialApi.points(true)
    pointsTotal.value = p.points
  } catch (e) {
    pointsTotal.value = 0
  }
}

onShow(() => {
  pageTick.value++
  load()
})
onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

/**
 * 完成或跳过：result=know 记完成并按间隔延长，unknown 记跳过并安排次日。
 * 成功后立即从列表移出，避免重复点击造成多条任务链。
 */
async function complete(task: ReviewTask, result: ReviewResult): Promise<void> {
  if (busyId.value) return
  busyId.value = task.id
  try {
    const data = await reviewApi.complete(task.id, result)
    today.value = today.value.filter((row) => row.id !== task.id)
    overdue.value = overdue.value.filter((row) => row.id !== task.id)
    pointsTotal.value = data.points_total
    pointsDelta.value = data.points_earned
    pointsTick.value++
    const tip = result === 'know'
      ? `已掌握 +${data.points_earned} 积分，${data.interval_days} 天后再复习`
      : `已标记 +${data.points_earned} 积分，明天再复习`
    uni.showToast({ title: tip, icon: 'none' })
  } catch (e) {
    /* 已提示 */
  } finally {
    busyId.value = 0
  }
}

function practice(task: ReviewTask | { knowledge_point_id: number; title: string }): void {
  const title = encodeURIComponent(task.title || '复习')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${task.knowledge_point_id}&title=${title}` })
}

function startReview() {
  if (!firstTask.value) {
    uni.showToast({ title: '今天没有待复习任务', icon: 'none' })
    return
  }
  practice(firstTask.value)
}

function goHome() {
  uni.switchTab({ url: '/pages/index/index' })
}
</script>

<template>
  <view class="page stack">
    <view class="hero">
      <view class="hero-main">
        <view class="hero-label">今日待复习</view>
        <view class="hero-num"><CountUp :to="total" :duration="1.8" :trigger="pageTick" /><text class="hero-unit">项</text></view>
        <view class="hero-sub">
          <text v-if="overdue.length" class="hero-warn">逾期 {{ overdue.length }} 项 · </text>
          <text>按 1/2/4/7/15/30 天间隔排期</text>
        </view>
        <view class="hero-points">
          <PointsBadge :value="pointsTotal" :delta="pointsDelta" :trigger="pointsTick" variant="dark" />
        </view>
      </view>
      <view class="hero-cta" @tap="startReview">开始复习</view>
    </view>

    <view v-if="loading && !total" class="card skeleton">
      <view class="skeleton-line w70" />
      <view class="skeleton-line w90" />
    </view>

    <view v-else-if="!total && !upcoming.length" class="card empty">
      <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
      <text>还没有复习计划，去文档里生成题目并答一次题就会自动排期</text>
      <button class="btn btn-ghost btn-sm" @tap="goHome">回到首页</button>
    </view>

    <view v-else-if="!total" class="card zero-card">
      <view class="zero-title">今天没有到期任务</view>
      <view class="zero-sub">
        刚学过的知识点已按 1/2/4/7/15/30 天序列排好，最近一项安排在{{ nextDueText }}
      </view>
    </view>

    <!-- 逾期优先展示 -->
    <template v-if="overdue.length">
      <view class="section-head">
        <text class="section-title">逾期任务</text>
        <text class="badge badge-danger">{{ overdue.length }} 项</text>
      </view>
      <FadeIn :trigger="pageTick" :delay="220">
        <view class="stack">
          <view v-for="task in overdue" :key="task.id" class="card task task-overdue">
            <view class="task-head">
              <text class="task-title">{{ task.title }}</text>
              <text class="task-due">{{ dueText(task.due_at, true) }}</text>
            </view>
            <view v-if="task.summary" class="task-summary">{{ task.summary }}</view>
            <view class="task-meta">
              <text>{{ pageRange(task.page_start, task.page_end, unitOf(task)) }}</text>
              <text class="dot">·</text>
              <text>已复习 {{ task.review_count }} 次</text>
            </view>
            <view class="task-actions">
              <view class="act act-primary" @tap="practice(task)">去练习</view>
              <view class="act" @tap="complete(task, 'unknown')">再看看</view>
              <view class="act act-ok" @tap="complete(task, 'know')">记住了</view>
            </view>
          </view>
        </view>
      </FadeIn>
    </template>

    <!-- 今日任务 -->
    <template v-if="today.length">
      <view class="section-head">
        <text class="section-title">今日任务</text>
        <text class="badge">{{ today.length }} 项</text>
      </view>
      <view class="stack">
        <view v-for="task in today" :key="task.id" class="card task">
          <view class="task-head">
            <text class="task-title">{{ task.title }}</text>
            <text class="task-due task-due-normal">{{ dueText(task.due_at) }}</text>
          </view>
          <view v-if="task.summary" class="task-summary">{{ task.summary }}</view>
          <view class="task-meta">
            <text>{{ pageRange(task.page_start, task.page_end, unitOf(task)) }}</text>
            <text class="dot">·</text>
            <text>已复习 {{ task.review_count }} 次</text>
          </view>
          <view class="task-actions">
            <view class="act act-primary" @tap="practice(task)">去练习</view>
            <view class="act" @tap="complete(task, 'unknown')">再看看</view>
            <view class="act act-ok" @tap="complete(task, 'know')">记住了</view>
          </view>
        </view>
      </view>
    </template>
    <!-- 即将到期：只读展示，说明复习算法已排期 -->
    <template v-if="upcomingViews.length">
      <view class="section-head">
        <text class="section-title">即将到期</text>
        <text class="badge badge-neutral">未来 7 天</text>
      </view>
      <view class="card upcoming">
        <view v-for="item in upcomingViews" :key="item.id" class="up-row">
          <view class="up-main">
            <view class="up-title ellipsis">{{ item.title }}</view>
            <view class="up-meta">{{ item.dueLabel }} · {{ item.pageLabel }} · 已复习 {{ item.reviewCount }} 次</view>
          </view>
          <text class="up-go" @tap="practice({ knowledge_point_id: item.knowledgePointId, title: item.title })">先练</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.hero {
  display: flex;
  align-items: center;
  gap: 20rpx;
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  border-radius: 24rpx;
  padding: 32rpx;
  color: #fff;
  box-shadow: 0 12rpx 28rpx rgba(15, 118, 110, 0.2);
}
.hero-main {
  flex: 1;
  min-width: 0;
}
.hero-label {
  font-size: 23rpx;
  color: rgba(255, 255, 255, 0.78);
}
.hero-num {
  margin-top: 4rpx;
  font-size: 68rpx;
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -1rpx;
}
.hero-unit {
  font-size: 24rpx;
  font-weight: 500;
  margin-left: 8rpx;
  color: rgba(255, 255, 255, 0.82);
}
.hero-sub {
  margin-top: 10rpx;
  font-size: 21rpx;
  color: rgba(255, 255, 255, 0.72);
  line-height: 1.5;
}
.hero-points { margin-top: 16rpx; }
.hero-warn {
  color: #fde68a;
  font-weight: 600;
}
.hero-cta {
  flex-shrink: 0;
  padding: 0 32rpx;
  height: 76rpx;
  line-height: 76rpx;
  border-radius: 999rpx;
  background: $bg-card;
  color: $primary;
  font-size: 26rpx;
  font-weight: 700;
}

.task {
  padding: 24rpx 28rpx;
}
.task-overdue {
  border-color: $danger-light;
  background: #fffbfb;
}
.task-head {
  display: flex;
  align-items: flex-start;
  gap: 16rpx;
}
.task-title {
  flex: 1;
  font-size: 29rpx;
  font-weight: 600;
  color: $text-main;
  line-height: 1.5;
}
.task-due {
  flex-shrink: 0;
  font-size: 21rpx;
  font-weight: 600;
  color: #dc2626;
  padding-top: 4rpx;
}
.task-due-normal {
  color: $primary;
}
.task-summary {
  margin-top: 10rpx;
  font-size: 24rpx;
  color: $text-muted;
  line-height: 1.65;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.task-meta {
  margin-top: 12rpx;
  font-size: 21rpx;
  color: $text-muted;
  display: flex;
  align-items: center;
  gap: 8rpx;
}
.dot {
  color: #cbd5e1;
}
.task-actions {
  margin-top: 20rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid #edf2f2;
  display: flex;
  gap: 14rpx;
  justify-content: flex-end;
}
.act {
  padding: 0 26rpx;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 999rpx;
  background: $bg-muted;
  color: $text-secondary;
  font-size: 23rpx;
  font-weight: 600;
}
.act-primary {
  background: #e6f7f3;
  color: $primary;
}
.act-ok {
  background: #0f766e;
  color: #fff;
}

.skeleton-line {
  height: 30rpx;
  border-radius: 8rpx;
  background: #eef4f3;
  margin-bottom: 18rpx;
}
.w70 { width: 70%; }
.w90 { width: 90%; }

/* 今日无到期任务 */
.zero-card {
  background: #f0fdfa;
  border: 1rpx solid #ccfbf1;
  padding: 28rpx;
}
.zero-title {
  font-size: 29rpx;
  font-weight: 700;
  color: $primary;
}
.zero-sub {
  margin-top: 10rpx;
  font-size: 24rpx;
  color: $text-secondary;
  line-height: 1.65;
}

/* 即将到期 */
.upcoming {
  padding: 4rpx 28rpx;
}
.up-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
  padding: 20rpx 0;
  border-bottom: 1rpx solid #edf2f2;
}
.up-row:last-child {
  border-bottom: none;
}
.up-main {
  flex: 1;
  min-width: 0;
}
.up-title {
  font-size: 27rpx;
  font-weight: 600;
  color: $text-main;
}
.up-meta {
  margin-top: 6rpx;
  font-size: 21rpx;
  color: $text-muted;
}
.up-go {
  flex-shrink: 0;
  padding: 0 22rpx;
  height: 56rpx;
  line-height: 56rpx;
  border-radius: 999rpx;
  background: $bg-muted;
  color: $primary;
  font-size: 22rpx;
  font-weight: 600;
}

.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 88rpx 24rpx;
  color: $text-muted;
  font-size: 26rpx;
  text-align: center;
}

/* 复习操作按钮：加按压反馈（原先点下去毫无回应，触感偏「假」） */
.act,
.hero-cta {
  transition: transform $dur-instant $ease-out, opacity $dur-instant ease,
    background-color $dur-fast $ease-out;
}
.act:active,
.hero-cta:active {
  transform: scale(0.95);
  opacity: 0.85;
}

@media (prefers-reduced-motion: reduce) {
  .act,
  .hero-cta { transition-duration: 1ms; }
  .act:active,
  .hero-cta:active { transform: none; }
}
</style>
