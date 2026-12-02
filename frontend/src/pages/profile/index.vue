<!-- 个人中心（spec 3）：累计学习天数、连续打卡、收藏数量，以及课程/文档/错题入口。 -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { statsApi, notificationApi } from '../../api'
import { useUserStore } from '../../stores/user'
import type { StatsSummary, NotifyStatus } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import ToggleSwitch from '../../components/animate/ToggleSwitch.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'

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

/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)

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
        <view class="avatar-lg">{{ user.initial }}</view>
        <view class="flex-1 user-main">
          <view class="user-name">{{ user.nickname || '同学' }}</view>
          <view class="user-sub">已学习 {{ stats.study_days }} 天 · 连续打卡 {{ stats.streak_days }} 天</view>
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

    <FadeIn :trigger="pageTick" :delay="140">
    <!-- 核心数据 -->
    <view class="grid-2">
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.study_days" :duration="2" :trigger="pageTick" /></view>
        <view class="stat-label">累计学习天数</view>
      </view>
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.streak_days" :duration="2" :trigger="pageTick" /></view>
        <view class="stat-label">连续打卡天数</view>
      </view>
      <view class="stat-card">
        <view class="stat-num"><CountUp :to="stats.favorite_count" :duration="2" :trigger="pageTick" /></view>
        <view class="stat-label">收藏知识点</view>
      </view>
      <view class="stat-card">
        <view class="stat-num">{{ accuracy }}<text class="stat-unit">%</text></view>
        <view class="stat-label">答题正确率（共 {{ stats.total_answered }} 次）</view>
      </view>
    </view>
    </FadeIn>

    <FadeIn :trigger="pageTick" :delay="280">
    <!-- 入口 -->
    <view class="card entries">
      <view class="list-item" hover-class="list-item-hover" @tap="goHome">
        <view class="icon-box"><wd-icon name="books" size="32rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="entry-name">我的课程</view>
          <view class="entry-sub">{{ (stats.courses || []).length }} 门课程 · {{ totalDocuments }} 个文档</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>

      <view class="list-item" hover-class="list-item-hover" @tap="goReview">
        <view class="icon-box"><wd-icon name="calendar" size="32rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="entry-name">今日复习</view>
          <view class="entry-sub">待复习 {{ stats.today_review_count || 0 }} 项</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>

      <view class="list-item" hover-class="list-item-hover" @tap="goMistakes">
        <view class="icon-box icon-box-accent"><wd-icon name="list" size="30rpx" color="#ea580c" /></view>
        <view class="li-main">
          <view class="entry-name">错题本</view>
          <view class="entry-sub">按题型筛选，支持重练与移除</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>

      <view class="list-item" hover-class="list-item-hover" @tap="goSocial">
        <view class="icon-box"><wd-icon name="user" size="32rpx" color="#0f766e" /></view>
        <view class="li-main">
          <view class="entry-name">好友与排行榜</view>
          <view class="entry-sub">{{ stats.points }} 积分 · 添加好友一起比排名</view>
        </view>
        <wd-icon name="chevron-right" size="28rpx" color="#b6c4c3" />
      </view>
    </view>
    </FadeIn>

    <!-- 偏好设置（本地） -->
    <FadeIn :trigger="pageTick" :delay="340">
    <view class="card prefs">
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

<style scoped lang="scss">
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
.user-points { margin-top: 12rpx; }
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

/* 偏好设置：两行开关 */
.prefs {
  padding: 8rpx 28rpx;
}
.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 22rpx 0;
  border-bottom: 1rpx solid $border;
}
.pref-row:last-child {
  border-bottom: none;
}
.pref-main {
  flex: 1;
  min-width: 0;
  padding-right: 20rpx;
}
.pref-name {
  font-size: 28rpx;
  font-weight: 600;
  color: $text-main;
  margin-bottom: 4rpx;
}
.pref-sub {
  font-size: 22rpx;
  color: $text-muted;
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
