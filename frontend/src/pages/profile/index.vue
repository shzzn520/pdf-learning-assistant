<!-- 个人中心（spec 3）：累计学习天数、连续打卡、收藏数量，以及课程/文档/错题入口。 -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { onLoad, onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { statsApi, notificationApi, socialApi, authApi } from '../../api'
import { navigateWithSource } from '../../utils/nav'
import { ensureLogin } from '../../utils/guard'
import { useUserStore } from '../../stores/user'
import type { StatsSummary, NotifyStatus } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import ToggleSwitch from '../../components/animate/ToggleSwitch.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'
import StateBlock from '../../components/State/State.vue'

/* 入场动效：纯本地偏好 */
const motionOn = ref(uni.getStorageSync('pref_motion') !== false)

watch(motionOn, (v) => {
  uni.setStorageSync('pref_motion', v)
  if (!v) uni.showToast({ title: '已关闭入场动效', icon: 'none' })
})

/* 复习提醒：接微信订阅消息，开关状态以服务端的剩余额度为准 */
const notify = ref<NotifyStatus | null>(null)
const remindOn = ref(false)
const remindBusy = ref(false)

async function loadNotify() {
  try {
    notify.value = await notificationApi.status()
    remindOn.value = notify.value.enabled
  } catch {
    notify.value = null
    remindOn.value = false
  }
}

function onRemindChange(next: boolean) {
  if (remindBusy.value) return
  /* 先做乐观更新，让开关立刻响应，失败再回弹 */
  remindOn.value = next

  if (!next) {
    remindBusy.value = true
    notificationApi
      .unsubscribe()
      .then(() => {
        if (notify.value) notify.value = { ...notify.value, quota: 0, enabled: false }
      })
      .catch(() => { remindOn.value = true })
      .finally(() => { remindBusy.value = false })
    return
  }

  const st = notify.value
  if (!st || !st.reminder_ready || !st.tmpl_id) {
    remindOn.value = false
    uni.showToast({
      title: st && st.configured ? '服务端未配置订阅模板 ID' : '服务端未配置微信参数',
      icon: 'none'
    })
    return
  }

  /* 必须在点击的同步调用栈里发起，不能等接口回来再调，否则微信会拒绝 */
  // #ifdef MP-WEIXIN
  uni.requestSubscribeMessage({
    tmplIds: [st.tmpl_id],
    success: (res: Record<string, string>) => {
      if (res[st.tmpl_id] !== 'accept') {
        remindOn.value = false
        uni.showToast({ title: '未授权，提醒未开启', icon: 'none' })
        return
      }
      remindBusy.value = true
      notificationApi
        .subscribe()
        .then((ledger) => {
          remindOn.value = true
          notify.value = { ...st, quota: ledger.quota, enabled: true }
          uni.showToast({ title: `已开启，可发送 ${ledger.quota} 次`, icon: 'none' })
        })
        .catch((e: Error) => {
          remindOn.value = false
          uni.showToast({ title: e.message || '开启失败', icon: 'none' })
        })
        .finally(() => { remindBusy.value = false })
    },
    fail: () => {
      remindOn.value = false
      uni.showToast({ title: '订阅请求失败', icon: 'none' })
    }
  })
  // #endif

  // #ifndef MP-WEIXIN
  remindOn.value = false
  uni.showToast({ title: '订阅消息仅小程序端可用', icon: 'none' })
  // #endif
}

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
  points: 0,
  today_points: 0,
  courses: [],
  recommendations: []
})
const loading = ref(true)
/** 统计加载失败：失败时不再显示「已学习 0 天 · 连续打卡 0 天」这种像是数据丢了的文案 */
const loadError = ref('')
/** 待确认好友申请数：驱动「好友与排行榜」入口红点 */
const friendRequestCount = ref(0)

const accuracy = computed(() => Math.round((stats.value.correct_rate || 0) * 100))
const totalDocuments = computed(() =>
  (stats.value.courses || []).reduce((sum, item) => sum + (item.document_count || 0), 0)
)

async function load() {
  if (!ensureLogin()) return
  loadError.value = ''
  try {
    stats.value = await statsApi.summary()
  } catch (e) {
    loadError.value = '学习统计没能加载出来，可能是网络或服务暂时不可用'
  } finally {
    loading.value = false
  }
  /* 头像以服务端为准：其他设备改过头像时，本设备缓存不能一直显示旧图 */
  try {
    const fresh = await authApi.me()
    if (fresh && fresh.user) {
      user.setAvatar(fresh.user.avatar_url || '')
      user.setNickname(fresh.user.nickname || '')
    }
  } catch (e) {
    /* 同步失败时沿用本地缓存，不打断页面 */
  }

  /* 红点数独立加载：失败不影响主统计 */
  try {
    const requests = await socialApi.friendRequests()
    friendRequestCount.value = (requests || []).length
  } catch (e) {
    /* 申请数获取失败时保留原值，不打断页面 */
  }
}

/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)

onLoad(() => {
  // tabBar 首屏同步挡一下未登录，避免先渲染空数据再跳登录
  ensureLogin()
})

onShow(() => {
  pageTick.value++
  load()
  loadNotify()
})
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
    stats.value.points = data.points_total
    stats.value.today_points += data.points_earned
    uni.showToast({
      title: data.already_checked_in
        ? `今天已打卡，连续 ${data.streak_days} 天`
        : `打卡成功 +${data.points_earned} 积分，连续 ${data.streak_days} 天`,
      icon: 'none'
    })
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
function goSocial() {
  uni.navigateTo({ url: '/pages/social/index' })
}
function goAccount() {
  uni.navigateTo({ url: '/pages/profile/account' })
}
function goSaved() {
  uni.navigateTo({ url: '/pages/knowledge/saved?tab=favorites' })
}
function goStudyTools() {
  uni.navigateTo({ url: '/pages/study-tools/index' })
}
function goReport() {
  uni.navigateTo({ url: '/pages/study-tools/report' })
}

/** 累计学习天数 / 连续打卡天数卡：进入学习日历，携带来源以便返回个人中心。 */
const activeStatCard = ref<'study' | 'streak' | ''>('')
function goCalendarCard(kind: 'study' | 'streak'): void {
  activeStatCard.value = kind
  navigateWithSource('/pages/stats/calendar')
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
    <FadeIn :trigger="pageTick">
      <!-- 用户信息 -->
      <view class="card user-card">
        <view class="row">
          <view class="avatar-lg avatar-clickable" @tap="goAccount">
            <image v-if="user.avatarSrc" class="avatar-img" :src="user.avatarSrc" mode="aspectFill" />
            <text v-else>{{ user.initial }}</text>
          </view>
          <view class="flex-1 user-main">
            <view class="user-name">{{ user.nickname || '同学' }}</view>
            <view class="user-sub">
              <template v-if="loadError">学习数据暂时没取到，点下方重试</template>
              <template v-else>已学习 {{ stats.study_days }} 天 · 连续打卡 {{ stats.streak_days }} 天</template>
            </view>
            <view class="user-points">
              <PointsBadge :value="stats.points" :delta="0" label="累计积分" />
            </view>
          </view>
          <view class="checkin" :class="{ done: stats.checked_in_today }" @tap="doCheckin">
            {{ stats.checked_in_today ? '已打卡' : '打卡' }}
          </view>
        </view>
      </view>
    </FadeIn>

    <StateBlock
      v-if="loadError"
      state="error"
      title="学习数据加载失败"
      :desc="loadError"
      action-text="重新加载"
      @action="load()"
    />

    <FadeIn v-if="!loadError" :trigger="pageTick" :delay="140">
      <!-- 核心数据 -->
      <view class="grid-2">
        <view
          class="stat-card is-tappable"
          :class="{ selected: activeStatCard === 'study' }"
          hover-class="stat-hover"
          @tap="goCalendarCard('study')"
        >
          <view class="stat-num"><CountUp :to="stats.study_days" :duration="2" :trigger="pageTick" /></view>
          <view class="stat-label">累计学习天数<text class="stat-go">›</text></view>
        </view>
        <view
          class="stat-card is-accent is-tappable"
          :class="{ selected: activeStatCard === 'streak' }"
          hover-class="stat-hover"
          @tap="goCalendarCard('streak')"
        >
          <view class="stat-num"><CountUp :to="stats.streak_days" :duration="2" :trigger="pageTick" /></view>
          <view class="stat-label">连续打卡天数<text class="stat-go">›</text></view>
        </view>
        <view class="stat-card is-tap" @tap="goSaved">
          <view class="stat-num"><CountUp :to="stats.favorite_count" :duration="2" :trigger="pageTick" /></view>
          <view class="stat-label">收藏知识点 ›</view>
        </view>
        <view class="stat-card is-success">
          <view class="stat-num">{{ accuracy }}<text class="stat-unit">%</text></view>
          <view class="stat-label">答题正确率（共 {{ stats.total_answered }} 次）</view>
        </view>
      </view>
    </FadeIn>

    <FadeIn :trigger="pageTick" :delay="280">
      <!-- 入口 -->
      <view class="card card-flat entries">
        <view class="list-item" hover-class="list-item-hover" @tap="goHome">
          <view class="icon-box"><wd-icon name="books" size="32rpx" color="#4f46e5" /></view>
          <view class="li-main">
            <view class="entry-name">我的课程</view>
            <view class="entry-sub">{{ (stats.courses || []).length }} 门课程 · {{ totalDocuments }} 个文档</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goReview">
          <view class="icon-box icon-box-success"><wd-icon name="calendar" size="32rpx" color="#047857" /></view>
          <view class="li-main">
            <view class="entry-name">今日复习</view>
            <view class="entry-sub">待复习 {{ stats.today_review_count || 0 }} 项</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goMistakes">
          <view class="icon-box icon-box-warning"><wd-icon name="list" size="30rpx" color="#b45309" /></view>
          <view class="li-main">
            <view class="entry-name">错题本</view>
            <view class="entry-sub">按题型筛选，支持重练与移除</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goSaved">
          <view class="icon-box icon-box-warning"><wd-icon name="star" size="32rpx" color="#d97706" /></view>
          <view class="li-main">
            <view class="entry-name">收藏与知识检索</view>
            <view class="entry-sub">已收藏 {{ stats.favorite_count || 0 }} 个知识点 · 支持跨课程搜索</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goStudyTools">
          <view class="icon-box"><wd-icon name="edit" size="32rpx" color="#4f46e5" /></view>
          <view class="li-main">
            <view class="entry-name">学习工具箱</view>
            <view class="entry-sub">记忆卡片 · 思维导图 · 模拟考 · 专注计时</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goReport">
          <view class="icon-box icon-box-success"><wd-icon name="chart" size="32rpx" color="#047857" /></view>
          <view class="li-main">
            <view class="entry-name">学情报告</view>
            <view class="entry-sub">查看正确率趋势、薄弱知识点与复习统计</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goSocial">
          <view class="icon-box icon-box-accent"><wd-icon name="user" size="32rpx" color="#7c3aed" /></view>
          <view class="li-main">
            <view class="entry-name">
              好友与排行榜
              <text v-if="friendRequestCount > 0" class="entry-badge">{{ friendRequestCount }}</text>
            </view>
            <view class="entry-sub">
              {{ friendRequestCount > 0 ? `${friendRequestCount} 条好友申请待处理 · ${stats.points} 积分` : `${stats.points} 积分 · 添加好友一起比排名` }}
            </view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

        <view class="list-item" hover-class="list-item-hover" @tap="goAccount">
          <view class="icon-box"><wd-icon name="setting" size="32rpx" color="#4f46e5" /></view>
          <view class="li-main">
            <view class="entry-name">账号设置</view>
            <view class="entry-sub">更换头像 · 修改密码</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>

      </view>
    </FadeIn>

    <!-- 偏好设置（本地） -->
    <FadeIn :trigger="pageTick" :delay="340">
      <view class="section-head">
        <text class="section-title">偏好设置</text>
      </view>
      <view class="card card-flat prefs">
        <view class="pref-row">
          <view class="pref-main">
            <view class="pref-name">复习提醒</view>
            <view class="pref-sub">
              {{ remindOn ? `已开启，剩余 ${(notify && notify.quota) || 0} 次` : '一次性订阅，每次提醒需重新授权' }}
            </view>
          </view>
          <ToggleSwitch :model-value="remindOn" :disabled="remindBusy" @change="onRemindChange" />
        </view>
        <view class="pref-row">
          <view class="pref-main">
            <view class="pref-name">入场动效</view>
            <view class="pref-sub">关闭后内容直接呈现，不做渐入</view>
          </view>
          <ToggleSwitch v-model="motionOn" />
        </view>
      </view>
    </FadeIn>

    <!-- 课程进度 -->
    <template v-if="(stats.courses || []).length">
      <view class="section-head">
        <text class="section-title">课程进度</text>
      </view>
      <view class="card card-flat entries">
        <view
          v-for="item in stats.courses"
          :key="item.course_id"
          class="list-item"
          hover-class="list-item-hover"
          @tap="goCourse(item.course_id)"
        >
          <view class="li-main">
            <view class="entry-name ellipsis">{{ item.name }}</view>
            <view class="entry-sub">{{ item.document_count }} 个文档 · {{ item.knowledge_count }} 个知识点</view>
          </view>
          <wd-icon name="chevron-right" size="28rpx" color="#9ca3af" />
        </view>
      </view>
    </template>

    <button class="btn btn-ghost btn-block" @tap="logout">退出登录</button>
    <view class="foot">PDF 智能学习助手 · 数据仅属于当前账号</view>
  </view>
</template>

<style scoped lang="scss">
/* ---------- 用户卡 ---------- */
.user-card {
  padding: $sp-4;
}
.stat-card.is-tap:active {
  transform: scale(0.985);
  background: $bg-muted;
}
/* 可点击统计卡：悬停/点击/选中三级反馈 */
.stat-card.is-tappable { cursor: pointer; }
.stat-go { margin-left: 6rpx; color: $text-faint; font-size: $fs-caption; }
.stat-card.is-tappable.selected {
  border-color: $primary;
  background: $primary-lighter;
  box-shadow: 0 8rpx 22rpx rgba(79, 70, 229, 0.16);
}
.stat-card.is-tappable.selected::after {
  content: '✓'; position: absolute; top: 10rpx; right: 12rpx;
  width: 30rpx; height: 30rpx; line-height: 30rpx; text-align: center;
  border-radius: 999rpx; background: $primary; color: $text-inverse;
  font-size: 20rpx; font-weight: 700;
}
.stat-hover { transform: scale(0.97); opacity: 0.92; }
@media (hover: hover) and (pointer: fine) {
  .stat-card.is-tappable:hover { border-color: $primary; transform: translateY(-4rpx); box-shadow: $shadow-float; }
  .stat-card.is-tappable:hover .stat-go { color: $primary; }
}
@media (prefers-reduced-motion: reduce) {
  .stat-card.is-tappable:hover, .stat-hover { transform: none; }
}
.avatar-lg {
  width: 112rpx;
  height: 112rpx;
  border-radius: $radius-pill;
  overflow: hidden;
  background: linear-gradient(135deg, $primary, $primary-strong);
  color: $text-inverse;
  font-size: $fs-h1;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 0 0 6rpx $primary-lighter, 0 8rpx 20rpx rgba(79, 70, 229, 0.26);
}
.avatar-clickable { cursor: pointer; }
.avatar-img { width: 100%; height: 100%; display: block; }
.user-main {
  margin-left: $sp-3;
  min-width: 0;
}
.user-name {
  font-size: $fs-h2;
  font-weight: 700;
  color: $text-main;
  letter-spacing: -0.5rpx;
}
.user-sub {
  margin-top: 6rpx;
  font-size: $fs-caption;
  color: $text-muted;
}
.user-points { margin-top: $sp-2; }
.checkin {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 $sp-3;
  height: 68rpx;
  border-radius: $radius-pill;
  background: $primary;
  color: $text-inverse;
  font-size: $fs-small;
  font-weight: 600;
  box-shadow: 0 6rpx 16rpx rgba(79, 70, 229, 0.26);
  transition: transform $dur-instant $ease-out, background-color $dur-fast $ease-out;
}
.checkin:active { transform: scale(0.95); }
.checkin.done {
  background: $primary-light;
  color: $primary;
  box-shadow: none;
}
.stat-unit {
  font-size: $fs-title;
  font-weight: 600;
  margin-left: 2rpx;
}

/* ---------- 入口列表 ---------- */
.entries {
  padding: $sp-1 $sp-4;
}
.entry-name {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
}
/* 好友申请红点：数字角标 */
.entry-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 32rpx; height: 32rpx; padding: 0 8rpx; margin-left: 10rpx;
  border-radius: 999rpx; background: $danger; color: $text-inverse;
  font-size: 20rpx; font-weight: 700; vertical-align: middle;
  box-shadow: 0 2rpx 8rpx rgba(220, 38, 38, 0.28);
}
.entry-sub {
  margin-top: 4rpx;
  font-size: $fs-caption;
  color: $text-muted;
}

/* ---------- 偏好设置：两行开关 ---------- */
.prefs {
  padding: $sp-1 $sp-4;
}
.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: $sp-3 0;
  border-bottom: 1rpx solid $border-light;
}
.pref-row:last-child {
  border-bottom: none;
}
.pref-main {
  flex: 1;
  min-width: 0;
  padding-right: $sp-3;
}
.pref-name {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
  margin-bottom: 4rpx;
}
.pref-sub {
  font-size: $fs-caption;
  color: $text-muted;
  line-height: 1.5;
}

.foot {
  text-align: center;
  font-size: $fs-caption;
  color: $text-faint;
  padding: $sp-1 0 $sp-3;
}

@media (prefers-reduced-motion: reduce) {
  .checkin { transition-duration: 1ms; }
  .checkin:active { transform: none; }
}
</style>
