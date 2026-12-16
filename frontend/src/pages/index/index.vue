<!-- 首页（spec 3 首页）：今日复习、打卡状态、最近课程、累计答题与正确率。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { authApi, courseApi, statsApi } from '../../api'
import { useUserStore } from '../../stores/user'
import { fromNow } from '../../utils/format'
import { navigateWithSource } from '../../utils/nav'
import { ensureLogin } from '../../utils/guard'
import type { Course, StatsSummary } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import FlipNumber from '../../components/animate/FlipNumber.vue'
import TapRipple from '../../components/animate/TapRipple.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'
import StateBlock from '../../components/State/State.vue'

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
  courses: [],
  recommendations: []
})
const courses = ref<Course[]>([])
const loading = ref(true)
/** 首页数据是否加载失败：失败时不再把 0 当成真实值展示 */
const loadError = ref('')
/** 「已上传文档」下钻时高亮的课程，2.4s 后自动淡出 */
const highlightId = ref(0)
let highlightTimer: ReturnType<typeof setTimeout> | undefined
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

async function load(silent = false): Promise<void> {
  if (!ensureLogin()) return
  if (!silent) loading.value = true
  loadError.value = ''
  // 头像以服务端为准：其他设备/个人中心改过头像后，主页进入时同步最新图片。
  // 独立 try：同步失败沿用本地缓存，不影响统计与课程加载。
  try {
    const fresh = await authApi.me()
    if (fresh && fresh.user) {
      user.setAvatar(fresh.user.avatar_url || '')
      user.setNickname(fresh.user.nickname || '')
    }
  } catch (e) {
    /* 同步失败时保留缓存头像 */
  }
  try {
    const [summary, list] = await Promise.all([statsApi.summary(), courseApi.list()])
    stats.value = summary || stats.value
    courses.value = list || []
  } catch (e) {
    // 接口失败与「真的是 0」必须区分：否则用户看到的是「累计 0 次练习」
    loadError.value = '数据没能加载出来，可能是网络或服务暂时不可用'
  } finally {
    loading.value = false
  }
}

onLoad(() => {
  // tabBar 首屏同步挡一下未登录，避免先渲染一屏空数据再跳登录
  ensureLogin()
})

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
function goRecommendation(item: StatsSummary['recommendations'][number]): void {
  uni.navigateTo({
    url: `/pages/document/detail?id=${item.document_id}&knowledgeId=${item.knowledge_point_id}`
  })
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
function goSaved(tab: 'favorites' | 'search' = 'search') {
  uni.navigateTo({ url: `/pages/knowledge/saved?tab=${tab}` })
}
/** 统计卡统一携带来源，详情页返回时回到本页而不是固定首页。 */
function goCalendar() {
  navigateWithSource('/pages/stats/calendar')
}
function goTodayAnswers() {
  navigateWithSource('/pages/stats/answers')
}
function goAccuracy() {
  navigateWithSource('/pages/stats/accuracy')
}
/**
 * 「已上传文档」不再替用户挑一门课跳过去（多课程时等于随机），
 * 改为滚到「我的课程」并高亮有文档的课程，由用户自己选。
 */
function goDocuments() {
  if (!totalDocuments.value) {
    uni.showToast({ title: '还没有文档，先上传一份资料', icon: 'none' })
    return
  }
  const query = uni.createSelectorQuery()
  query.select('#course-anchor').boundingClientRect()
  query.selectViewport().scrollOffset()
  query.exec((res: unknown[]) => {
    const rect = res && (res[0] as { top?: number })
    const viewport = res && (res[1] as { scrollTop?: number })
    if (!rect || typeof rect.top !== 'number' || !viewport) return
    uni.pageScrollTo({
      scrollTop: rect.top + (viewport.scrollTop || 0) - 12,
      duration: 300
    })
  })

  const first = courses.value.find((item) => (item.document_count || 0) > 0)
  if (!first) return
  highlightId.value = first.id
  if (highlightTimer) clearTimeout(highlightTimer)
  highlightTimer = setTimeout(() => {
    highlightId.value = 0
  }, 2400)
}
</script>

<template>
  <view class="page stack">
    <!-- 问候 + 快捷知识检索 -->
    <FadeIn :trigger="pageTick">
      <view class="greet row between">
        <view class="flex-1">
          <view class="greet-hi">{{ greeting }}，{{ user.nickname || '同学' }}</view>
          <view class="greet-sub">
            <template v-if="loadError">数据暂时没取到，下拉或点下方重试</template>
            <template v-else>累计 {{ stats.total_answered }} 次练习 · 正确率 {{ Math.round((stats.correct_rate || 0) * 100) }}%</template>
          </view>
        </view>
        <view class="avatar greet-avatar">
          <!-- 与个人中心共用 user.avatarSrc：有头像显示图片，无头像回退昵称首字 -->
          <image v-if="user.avatarSrc" class="greet-avatar-img" :src="user.avatarSrc" mode="aspectFill" />
          <text v-else>{{ user.initial }}</text>
        </view>
      </view>
      <view class="home-search" @tap="goSaved('search')">
        <wd-icon name="search" size="28rpx" color="#9ca3af" />
        <text class="home-search-ph">搜索课程知识点、摘要或收藏考点…</text>
      </view>
    </FadeIn>

    <!-- 加载失败：显式区分「取不到」与「真的是 0」，避免像数据被清空 -->
    <StateBlock
      v-if="loadError"
      state="error"
      title="首页数据加载失败"
      :desc="loadError"
      action-text="重新加载"
      @action="load(false)"
    />

    <!-- 今日复习 + 打卡 -->
    <FadeIn v-if="!loadError" :trigger="pageTick" :delay="130">
      <view class="hero-card">
        <view class="hero-top row between">
          <text class="hero-label">今日待复习</text>
          <view v-if="stats.overdue_count" class="hero-overdue" @tap="goReview">
            逾期 {{ stats.overdue_count }} 项
          </view>
        </view>

        <view class="hero-num">
          <CountUp :to="stats.today_review_count" :duration="2" :trigger="pageTick" />
          <text class="hero-unit">项</text>
        </view>

        <view class="hero-meta">
          <view class="hero-meta-item">
            <text class="hero-meta-label">连续打卡</text>
            <view class="hero-meta-val">
              <FlipNumber
                :value="stats.streak_days"
                :trigger="pageTick"
                variant="plain"
                :gap="2"
                :stagger="70"
              />
              <text class="hero-meta-unit">天</text>
            </view>
          </view>
          <view class="hero-meta-divider" />
          <view class="hero-meta-item">
            <PointsBadge :value="stats.points" :delta="pointsDelta" :trigger="pointsTick" variant="dark" />
          </view>
        </view>

        <view class="hero-actions">
          <TapRipple
            v-if="!stats.checked_in_today"
            class="hero-spark"
            radius="999rpx"
            color="rgba(79, 70, 229, 0.26)"
            :disabled="checking"
          >
            <view class="hero-btn hero-btn-light" @tap="doCheckin">
              <wd-icon name="calendar" size="28rpx" color="#4f46e5" />
              <text>今日打卡</text>
              <view class="sheen" />
            </view>
          </TapRipple>
          <view v-else class="hero-btn hero-btn-done">
            <wd-icon name="check-circle-filled" size="30rpx" color="#4f46e5" />
            <text>今日已打卡</text>
          </view>
          <view class="hero-btn hero-btn-ghost" @tap="goReview">去复习</view>
        </view>
      </view>
    </FadeIn>

    <!-- 数据概览 -->
    <FadeIn v-if="!loadError" :trigger="pageTick" :delay="260">
      <view class="grid-2">
        <view class="stat-card is-accent" @tap="goTodayAnswers">
          <view class="stat-head">
            <text class="stat-label">今日答题</text>
            <view class="stat-icon is-accent"><wd-icon name="list" size="26rpx" color="#7c3aed" /></view>
          </view>
          <text class="stat-num">{{ stats.answered_today }}</text>
        </view>
        <view class="stat-card is-success" @tap="goAccuracy">
          <view class="stat-head">
            <text class="stat-label">总正确率</text>
            <view class="stat-icon is-success"><wd-icon name="check-circle" size="26rpx" color="#047857" /></view>
          </view>
          <text class="stat-num">{{ accuracyPct }}<text class="stat-unit">%</text></text>
          <view class="stat-track">
            <view class="stat-track-fill" :style="{ width: accuracyPct + '%' }" />
          </view>
        </view>
        <view class="stat-card" @tap="goCalendar">
          <view class="stat-head">
            <text class="stat-label">累计学习天数</text>
            <view class="stat-icon"><wd-icon name="calendar" size="26rpx" color="#4f46e5" /></view>
          </view>
          <text class="stat-num">{{ stats.study_days }}</text>
        </view>
        <view class="stat-card" @tap="goDocuments">
          <view class="stat-head">
            <text class="stat-label">已上传文档</text>
            <view class="stat-icon"><wd-icon name="file" size="26rpx" color="#4f46e5" /></view>
          </view>
          <text class="stat-num">{{ totalDocuments }}</text>
        </view>
      </view>
    </FadeIn>

    <view v-if="stats.recommendations.length && !loadError" class="stack">
      <view class="section-head">
        <text class="section-title">建议优先巩固</text>
        <text class="section-action" @tap="goReview">查看复习计划 ›</text>
      </view>
      <view class="card card-flat recommendation-list">
        <view
          v-for="item in stats.recommendations"
          :key="item.knowledge_point_id"
          class="list-item recommendation-item"
          hover-class="list-item-hover"
          @tap="goRecommendation(item)"
        >
          <view class="icon-box icon-box-accent">
            <wd-icon name="edit" size="32rpx" color="#7c3aed" />
          </view>
          <view class="li-main">
            <view class="recommendation-title ellipsis">{{ item.title }}</view>
            <view class="recommendation-reason">{{ item.reason }}</view>
          </view>
          <view class="mastery-score">
            <text>{{ Math.round(item.mastery_score * 100) }}%</text>
            <text class="mastery-label">掌握估计</text>
          </view>
        </view>
      </view>
    </view>

    <!-- 快捷入口：合并为一张卡的两行，减少零散块面 -->
    <FadeIn :trigger="pageTick" :delay="320">
      <view class="card card-flat">
        <view class="list-item" hover-class="list-item-hover" @tap="goStudyTools">
          <view class="icon-box"><wd-icon name="edit" size="34rpx" color="#4f46e5" /></view>
          <view class="li-main">
            <view class="entry-title">学习工具箱</view>
            <view class="entry-copy">记忆卡片 · 思维导图 · 学情报告等 8 项工具</view>
          </view>
          <wd-icon name="chevron-right" size="30rpx" color="#9ca3af" />
        </view>
        <view class="list-item" hover-class="list-item-hover" @tap="goSocial">
          <view class="icon-box icon-box-accent"><wd-icon name="user" size="34rpx" color="#7c3aed" /></view>
          <view class="li-main">
            <view class="entry-title">好友与排行榜</view>
            <view class="entry-copy">打卡得积分，和好友一起比一比</view>
          </view>
          <wd-icon name="chevron-right" size="30rpx" color="#9ca3af" />
        </view>
      </view>
    </FadeIn>

    <!-- 课程：作为「已上传文档」的下钻锚点 -->
    <view id="course-anchor" class="course-anchor" />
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

    <FadeIn v-else-if="!courses.length && !loadError" :trigger="pageTick" :delay="480">
      <view class="card empty">
        <wd-icon name="books" size="72rpx" color="#dfe3ee" />
        <text class="empty-title">还没有课程</text>
        <text>先建一门课，再上传资料自动生成知识点</text>
        <TapRipple>
          <view class="btn btn-primary btn-sm" @tap="openCreate">新建第一门课程</view>
        </TapRipple>
      </view>
    </FadeIn>

    <FadeIn v-else-if="courses.length" :trigger="pageTick" :delay="480">
      <view class="card card-flat course-list">
        <view
          v-for="item in courses"
          :key="item.id"
          class="list-item"
          :class="{ 'is-highlight': highlightId === item.id }"
          hover-class="list-item-hover"
          @tap="goCourse(item.id)"
        >
          <view class="icon-box"><wd-icon name="books" size="34rpx" color="#4f46e5" /></view>
          <view class="li-main">
            <view class="course-name ellipsis">{{ item.name }}</view>
            <view class="course-meta ellipsis">
              {{ item.document_count || 0 }} 个文档 · {{ item.description || '暂无简介' }}
            </view>
          </view>
          <text class="course-time">{{ fromNow(item.updated_at) }}</text>
          <wd-icon name="chevron-right" size="30rpx" color="#9ca3af" />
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
          <view class="label mt-3">课程简介（可选）</view>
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
/* ---------- 问候 ---------- */
.greet {
  padding: $sp-1 4rpx 0;
}
.greet-hi {
  font-size: $fs-h1;
  font-weight: 700;
  color: $text-main;
  letter-spacing: -0.5rpx;
  line-height: 1.25;
}
.greet-sub {
  margin-top: $sp-1;
  font-size: $fs-small;
  color: $text-muted;
}
.greet-avatar {
  width: 92rpx;
  height: 92rpx;
  font-size: $fs-h2;
  overflow: hidden; /* 裁掉方形图片四角，贴合圆形头像 */
  /* 外圈留白：让头像从背景中分离出来，不与主卡片抢注意力 */
  box-shadow: 0 0 0 6rpx $bg-card, 0 6rpx 16rpx rgba(79, 70, 229, 0.24);
}
.greet-avatar-img {
  width: 100%;
  height: 100%;
  display: block;
}
.home-search {
  margin-top: $sp-3;
  height: 76rpx;
  padding: 0 $sp-3;
  border-radius: $radius-lg;
  background: $bg-card;
  border: 1rpx solid $border-light;
  box-shadow: $shadow-card;
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.home-search:active {
  background: $bg-muted;
}
.home-search-ph {
  font-size: $fs-small;
  color: $text-muted;
}

/* ---------- 主卡片 ---------- */
.hero-card {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #4f46e5 0%, #3730a3 100%);
  border-radius: $radius-lg;
  padding: $sp-4 $sp-4 $sp-4;
  color: $text-inverse;
  box-shadow: 0 16rpx 40rpx rgba(79, 70, 229, 0.28);
}
/* 右上角柔光：静态装饰，不用无限动画（规范：循环动画只用于加载指示器） */
.hero-card::after {
  content: '';
  position: absolute;
  right: -80rpx;
  top: -100rpx;
  width: 320rpx;
  height: 320rpx;
  border-radius: 999rpx;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.18) 0%, rgba(255, 255, 255, 0) 68%);
  pointer-events: none;
}
.hero-card > view {
  position: relative;
  z-index: 1;
}
.hero-top {
  min-height: 40rpx;
}
.hero-label {
  font-size: $fs-small;
  color: rgba(255, 255, 255, 0.82);
  letter-spacing: 0.5rpx;
}
.hero-overdue {
  padding: 6rpx $sp-2;
  border-radius: $radius-pill;
  background: rgba(251, 191, 36, 0.22);
  color: #fde68a;
  font-size: $fs-caption;
  font-weight: 600;
}
.hero-num {
  margin-top: $sp-1;
  font-size: $fs-hero;
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -1rpx;
  display: flex;
  align-items: baseline;
  gap: $sp-1;
  font-variant-numeric: tabular-nums;
}
.hero-unit {
  font-size: $fs-body-sm;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.82);
}

/* 连续打卡与积分：并排一行，用竖线分隔，比原来的右列堆叠更易扫读 */
.hero-meta {
  display: flex;
  align-items: center;
  gap: $sp-3;
  margin-top: $sp-3;
  padding-top: $sp-3;
  border-top: 1rpx solid rgba(255, 255, 255, 0.16);
}
.hero-meta-item {
  display: flex;
  align-items: center;
  gap: $sp-1;
}
.hero-meta-divider {
  width: 1rpx;
  height: 32rpx;
  background: rgba(255, 255, 255, 0.2);
}
.hero-meta-label {
  font-size: $fs-caption;
  color: rgba(255, 255, 255, 0.75);
}
.hero-meta-val {
  display: flex;
  align-items: baseline;
  gap: 4rpx;
  font-size: $fs-title;
  font-weight: 700;
  color: $text-inverse;
  font-variant-numeric: tabular-nums;
}
.hero-meta-unit {
  font-size: $fs-caption;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.8);
}

.hero-actions {
  display: flex;
  gap: $sp-2;
  margin-top: $sp-4;
}
/* 打卡按钮外层：让按钮撑满剩余宽度，火花以按钮中心为原点 */
.hero-spark {
  flex: 1;
}
.hero-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: $sp-1;
  height: 80rpx;
  padding: 0 $sp-5;
  border-radius: $radius-pill;
  font-size: $fs-body-sm;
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
  background: rgba(255, 255, 255, 0.94);
  color: $primary;
  flex: 1;
}
.hero-btn-ghost {
  background: rgba(255, 255, 255, 0.16);
  color: $text-inverse;
  border: 2rpx solid rgba(255, 255, 255, 0.32);
}

/* ---------- 统计卡图标 ---------- */
.stat-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 48rpx;
  height: 48rpx;
  border-radius: 14rpx;
  background: $primary-lighter;
  flex-shrink: 0;
}
.stat-icon.is-accent { background: $accent-light; }
.stat-icon.is-success { background: $success-light; }
.stat-unit {
  font-size: $fs-title;
  font-weight: 600;
  margin-left: 2rpx;
}

/* ---------- 快捷入口 ---------- */
.entry-title {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
}
.entry-copy {
  margin-top: 4rpx;
  font-size: $fs-caption;
  color: $text-muted;
  line-height: 1.45;
}

/* ---------- 课程列表 ---------- */
/* 下钻锚点：零高度占位，只为 pageScrollTo 取坐标，不参与布局 */
.course-anchor {
  height: 1rpx;
}
/* 「已上传文档」下钻高亮：左侧主色细条 + 浅底，2.4s 后自动褪去 */
.list-item.is-highlight {
  background: $primary-lighter;
  box-shadow: inset 6rpx 0 0 $primary;
  animation: course-highlight 2.4s $ease-out;
}
@keyframes course-highlight {
  0% { background: $primary-light; }
  100% { background: $primary-lighter; }
}
.course-list {
  padding: $sp-1 $sp-4;
}
.course-name {
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
}
.course-meta {
  margin-top: 6rpx;
  font-size: $fs-caption;
  color: $text-muted;
}
.course-time {
  font-size: $fs-caption;
  color: $text-faint;
  flex-shrink: 0;
}
.recommendation-list { overflow: hidden; }
.recommendation-item { align-items: flex-start; }
.recommendation-title {
  color: $text-main;
  font-size: $fs-body;
  font-weight: 650;
}
.recommendation-reason {
  margin-top: 6rpx;
  color: $text-muted;
  font-size: $fs-caption;
  line-height: 1.45;
}
.mastery-score {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  color: $primary;
  font-size: $fs-small;
  font-weight: 700;
  white-space: nowrap;
}
.mastery-label {
  color: $text-muted;
  font-size: $fs-caption;
  font-weight: 400;
}

/* ---------- 骨架屏 ---------- */
.skeleton-list {
  display: flex;
  flex-direction: column;
  gap: $sp-3;
}
.skeleton-row {
  height: 72rpx;
  border-radius: $radius-sm;
  background: linear-gradient(90deg, $bg-muted 25%, $primary-lighter 37%, $bg-muted 63%);
  background-size: 400% 100%;
  animation: skeleton 1.2s ease infinite;
}
@keyframes skeleton {
  0% { background-position: 100% 50%; }
  100% { background-position: 0 50%; }
}

/* ---------- 弹层 ---------- */
.sheet-title {
  font-size: $fs-h2;
  font-weight: 700;
  color: $text-main;
  margin-bottom: $sp-3;
}
.sheet-actions {
  display: flex;
  gap: $sp-2;
  margin-top: $sp-4;
}

/* 减动效：关闭光泽扫过与骨架屏脉动，避免前庭敏感用户不适 */
@media (prefers-reduced-motion: reduce) {
  .sheen { display: none; }
  .skeleton-row { animation: none; }
  .hero-btn { transition-duration: 1ms; }
  .hero-btn:active { transform: none; }
}
</style>
