<!-- 复习页（spec 3 复习页）：今日待复习与逾期任务，支持开始复习、完成或跳过。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { reviewApi, socialApi } from '../../api'
import { dueText, pageRange, unitOfFormat } from '../../utils/format'
import { ensureLogin } from '../../utils/guard'
import type { ReviewResult, ReviewTask } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'
import CountUp from '../../components/animate/CountUp.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'
import StateBlock from '../../components/State/State.vue'

const today = ref<ReviewTask[]>([])
const overdue = ref<ReviewTask[]>([])
const upcoming = ref<ReviewTask[]>([])
const loading = ref(true)
/** 复习计划加载失败：与「今天真的没有任务」区分开，避免误报「已完成」 */
const loadError = ref('')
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
  loadError.value = ''
  try {
    const data = await reviewApi.today()
    today.value = data.today || []
    overdue.value = data.overdue || []
    upcoming.value = data.upcoming || []
  } catch (e) {
    // 失败时保留旧数据，但要比「今天没有任务」说得更清楚
    loadError.value = '复习计划没能取到，可能是网络或服务暂时不可用'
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

onLoad(() => {
  // tabBar 首屏同步挡一下未登录，避免先渲染空态再跳登录
  ensureLogin()
})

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
    <view v-if="!loadError || total" class="hero">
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

    <StateBlock
      v-else-if="loadError && !total && !upcoming.length"
      state="error"
      title="复习计划加载失败"
      :desc="loadError"
      action-text="重新加载"
      @action="load()"
    />

    <view v-else-if="!total && !upcoming.length" class="card empty">
      <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
      <text class="empty-title">还没有复习计划</text>
      <text>去文档里生成题目并答一次题，系统就会自动排期</text>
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
      <view class="card card-flat upcoming">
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
/* ---------- Hero：与首页主卡同一套视觉语言，保证跨页一致 ---------- */
.hero {
  display: flex;
  align-items: center;
  gap: $sp-3;
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  border-radius: $radius-lg;
  padding: $sp-4;
  color: $text-inverse;
  box-shadow: 0 16rpx 40rpx rgba(79, 70, 229, 0.28);
}
.hero-main {
  flex: 1;
  min-width: 0;
}
.hero-label {
  font-size: $fs-small;
  color: rgba(255, 255, 255, 0.82);
}
.hero-num {
  margin-top: 4rpx;
  font-size: $fs-hero;
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -1rpx;
  font-variant-numeric: tabular-nums;
}
.hero-unit {
  font-size: $fs-body-sm;
  font-weight: 500;
  margin-left: $sp-1;
  color: rgba(255, 255, 255, 0.82);
}
.hero-sub {
  margin-top: $sp-1;
  font-size: $fs-caption;
  color: rgba(255, 255, 255, 0.75);
  line-height: 1.5;
}
.hero-points { margin-top: $sp-2; }
.hero-warn {
  color: #fde68a;
  font-weight: 600;
}
.hero-cta {
  flex-shrink: 0;
  padding: 0 $sp-4;
  height: 80rpx;
  line-height: 80rpx;
  border-radius: $radius-pill;
  background: $bg-card;
  color: $primary;
  font-size: $fs-body-sm;
  font-weight: 700;
  box-shadow: 0 6rpx 16rpx rgba(30, 27, 75, 0.16);
}

/* ---------- 任务卡 ---------- */
.task {
  padding: $sp-3 $sp-4;
}
/* 逾期：左侧红色细条 + 极浅红底，一眼可辨但不刺眼 */
.task-overdue {
  border-color: #fecaca;
  background: #fffafa;
  box-shadow: inset 6rpx 0 0 $danger, $shadow-card;
}
.task-head {
  display: flex;
  align-items: flex-start;
  gap: $sp-2;
}
.task-title {
  flex: 1;
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
  line-height: 1.5;
}
.task-due {
  flex-shrink: 0;
  font-size: $fs-caption;
  font-weight: 600;
  color: $danger;
  padding-top: 6rpx;
}
.task-due-normal {
  color: $primary;
}
.task-summary {
  margin-top: $sp-1;
  font-size: $fs-small;
  color: $text-muted;
  line-height: 1.65;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.task-meta {
  margin-top: $sp-2;
  font-size: $fs-caption;
  color: $text-muted;
  display: flex;
  align-items: center;
  gap: 6rpx;
}
.dot {
  color: $border;
}
.task-actions {
  margin-top: $sp-3;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
  display: flex;
  gap: $sp-2;
  justify-content: flex-end;
}
.act {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 $sp-3;
  height: 68rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  color: $text-secondary;
  font-size: $fs-caption;
  font-weight: 600;
  transition: transform $dur-instant $ease-out, opacity $dur-instant ease,
    background-color $dur-fast $ease-out;
}
.act-primary {
  background: $primary-light;
  color: $primary;
}
.act-ok {
  background: $success;
  color: $text-inverse;
}

/* ---------- 骨架屏 ---------- */
.skeleton-line {
  height: 30rpx;
  border-radius: $radius-sm;
  background: $bg-muted;
  margin-bottom: $sp-3;
}
.w70 { width: 70%; }
.w90 { width: 90%; }

/* ---------- 今日无到期任务 ---------- */
.zero-card {
  background: $primary-lighter;
  border: 1rpx solid $primary-light;
  box-shadow: none;
  padding: $sp-4;
}
.zero-title {
  font-size: $fs-title;
  font-weight: 700;
  color: $primary;
}
.zero-sub {
  margin-top: $sp-1;
  font-size: $fs-small;
  color: $text-secondary;
  line-height: 1.65;
}

/* ---------- 即将到期 ---------- */
.upcoming {
  padding: $sp-1 $sp-4;
}
.up-row {
  display: flex;
  align-items: center;
  gap: $sp-2;
  padding: $sp-3 0;
  border-bottom: 1rpx solid $border-light;
}
.up-row:last-child {
  border-bottom: none;
}
.up-main {
  flex: 1;
  min-width: 0;
}
.up-title {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
}
.up-meta {
  margin-top: 6rpx;
  font-size: $fs-caption;
  color: $text-muted;
}
.up-go {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 $sp-3;
  height: 60rpx;
  border-radius: $radius-pill;
  background: $primary-light;
  color: $primary;
  font-size: $fs-caption;
  font-weight: 600;
}

/* 复习操作按钮：加按压反馈（原先点下去毫无回应，触感偏「假」） */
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
