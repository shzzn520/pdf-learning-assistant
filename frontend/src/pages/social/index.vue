<!-- 好友与排行：好友管理（搜索/添加/移除）+ 积分排行榜 + 最近积分流水。 -->
<script setup lang="ts">
import { ref, computed, onBeforeUnmount } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { socialApi } from '../../api'
import { chatApi } from '../../api'
import type { Friend, FriendCandidate, FriendRequest, Leaderboard, PointsSummary } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'
import PointsBadge from '../../components/animate/PointsBadge.vue'
import TapRipple from '../../components/animate/TapRipple.vue'

const tabs = ['我的好友', '积分排行']
const tab = ref<'friends' | 'rank'>('friends')
const activeIndex = computed(() => (tab.value === 'friends' ? 0 : 1))

const points = ref<PointsSummary>({ points: 0, today_points: 0, records: [] })
const friends = ref<Friend[]>([])
const friendRequests = ref<FriendRequest[]>([])
const board = ref<Leaderboard>({ rows: [], me: null, friend_count: 0, total: 0 })
const loading = ref(true)
const pageTick = ref(0)

const keyword = ref('')
const candidates = ref<FriendCandidate[]>([])
const addingId = ref(0)
const requestBusyId = ref(0)
/** 每个好友的未读消息数：peer_id -> unread */
const unreadByPeer = ref<Record<number, number>>({})
let searchTimer: ReturnType<typeof setTimeout> | null = null

const myRankText = computed(() => (board.value.me ? `第 ${board.value.me.rank} 名` : '暂无排名'))
const recentRecords = computed(() => points.value.records.slice(0, 6))

async function load(): Promise<void> {
  try {
    // 会话列表失败不能影响好友/积分/排行榜，因此单独 catch 并置空角标
    const [p, f, b, convs] = await Promise.all([
      socialApi.points(),
      socialApi.friends(),
      socialApi.leaderboard(),
      chatApi.conversations().catch(() => [])
    ])
    points.value = p || points.value
    friends.value = f || []
    board.value = b || board.value
    const next: Record<number, number> = {}
    for (const conv of convs || []) {
      next[conv.peer.user_id] = conv.unread
    }
    unreadByPeer.value = next
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
  /* 待确认请求独立加载：失败不牵连好友、积分与排行榜 */
  try {
    friendRequests.value = (await socialApi.friendRequests()) || []
  } catch (e) {
    /* 请求层已提示，保留已有列表 */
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
onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})

function switchTab(index: number): void {
  tab.value = index === 0 ? 'friends' : 'rank'
}

function onSearchInput(e: { detail: { value: string } }): void {
  keyword.value = (e && e.detail && e.detail.value) || ''
  if (searchTimer) clearTimeout(searchTimer)
  if (!keyword.value.trim()) {
    candidates.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    try {
      candidates.value = await socialApi.searchUsers(keyword.value.trim())
    } catch (e) {
      candidates.value = []
    }
  }, 300)
}

async function addFriend(item: FriendCandidate): Promise<void> {
  if (addingId.value) return
  addingId.value = item.user_id
  try {
    await socialApi.addFriend({ friend_id: item.user_id })
    uni.showToast({ title: '已发送请求，等待对方确认', icon: 'none' })
    candidates.value = candidates.value.filter((row) => row.user_id !== item.user_id)
    await load()
  } catch (e) {
    /* 请求层已提示重复添加等原因 */
  } finally {
    addingId.value = 0
  }
}

function removeFriend(item: Friend): void {
  uni.showModal({
    title: '移除好友',
    content: `确定移除「${item.nickname}」吗？双方的好友关系都会解除。`,
    confirmText: '移除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await socialApi.removeFriend(item.user_id)
        uni.showToast({ title: '已移除好友', icon: 'none' })
        await load()
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}

async function acceptRequest(item: FriendRequest): Promise<void> {
  if (requestBusyId.value) return
  requestBusyId.value = item.user_id
  try {
    await socialApi.acceptFriend(item.user_id)
    uni.showToast({ title: '已成为好友', icon: 'none' })
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    requestBusyId.value = 0
  }
}

async function rejectRequest(item: FriendRequest): Promise<void> {
  if (requestBusyId.value) return
  requestBusyId.value = item.user_id
  try {
    await socialApi.rejectFriend(item.user_id)
    uni.showToast({ title: '已拒绝请求', icon: 'none' })
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    requestBusyId.value = 0
  }
}

/** 进入与某好友的聊天页；会话由聊天页调 /chat/start 幂等创建 */
function openChat(item: Friend): void {
  // 只传 peerId：昵称由聊天页从 /chat/start 返回后设置标题，
  // 避免中文昵称在 URL 里被 uni.navigateTo 二次编码
  uni.navigateTo({
    url: `/pages/chat/index?peerId=${item.user_id}`
  })
}
</script>

<template>
  <view class="page stack">
    <FadeIn :trigger="pageTick">
      <view class="hero-card">
        <view class="hero-label">我的积分</view>
        <view class="hero-row">
          <PointsBadge :value="points.points" variant="dark" label="累计积分" />
          <view class="hero-side">
            <view class="hero-rank">{{ myRankText }}</view>
            <view class="hero-sub">好友 {{ board.friend_count }} 人 · 今日 +{{ points.today_points }}</view>
          </view>
        </view>
      </view>
    </FadeIn>

    <FadeIn :trigger="pageTick" :delay="130">
      <view class="tabs">
        <view
          class="tab-ind"
          :style="{
            width: `calc((100% - 12rpx) / ${tabs.length})`,
            transform: `translateX(${activeIndex * 100}%)`
          }"
        />
        <view
          v-for="(name, index) in tabs"
          :key="name"
          class="tab"
          :class="{ active: tab === (index === 0 ? 'friends' : 'rank') }"
          @tap="switchTab(index)"
        >
          {{ name }}
          <text v-if="index === 0 && friendRequests.length" class="tab-badge">{{ friendRequests.length }}</text>
        </view>
      </view>
    </FadeIn>

    <!-- 好友列表 -->
    <template v-if="tab === 'friends'">
      <FadeIn :trigger="pageTick" :delay="220">
        <view class="card search-card">
          <view class="search-box">
            <wd-icon name="search" size="30rpx" color="#94a3b8" />
            <input
              class="search-input"
              :value="keyword"
              placeholder="输入昵称或用户 ID 搜索"
              placeholder-class="ph"
              confirm-type="search"
              @input="onSearchInput"
            />
          </view>
          <view v-if="candidates.length" class="candidate-list">
            <view v-for="item in candidates" :key="item.user_id" class="candidate">
              <view class="avatar avatar-sm">{{ (item.nickname || '?').slice(0, 1) }}</view>
              <view class="li-main">
                <view class="entry-name ellipsis">{{ item.nickname }}</view>
                <view class="entry-sub">ID {{ item.user_id }}</view>
              </view>
              <TapRipple radius="999rpx">
                <view
                  class="add-btn"
                  :class="{ disabled: addingId === item.user_id }"
                  @tap="addFriend(item)"
                >{{ addingId === item.user_id ? '添加中' : '添加' }}</view>
              </TapRipple>
            </view>
          </view>
          <view v-else-if="keyword.trim()" class="search-tip">没有找到可添加的用户</view>
        </view>
      </FadeIn>

      <!-- 待确认的好友请求 -->
      <FadeIn :trigger="pageTick" :delay="260">
        <view v-if="friendRequests.length" class="request-section">
          <view class="section-head">
            <text class="section-title">
              待确认请求
              <text class="request-badge">{{ friendRequests.length }}</text>
            </text>
            <text class="section-action">请及时处理</text>
          </view>
          <view class="card request-list">
            <view v-for="item in friendRequests" :key="item.user_id" class="request-row">
              <view class="avatar avatar-sm">{{ (item.nickname || '?').slice(0, 1) }}</view>
              <view class="li-main">
                <view class="entry-name ellipsis">{{ item.nickname }}</view>
                <view class="entry-sub">请求添加你为好友</view>
              </view>
              <view class="req-actions">
                <view
                  class="req-btn accept"
                  :class="{ disabled: requestBusyId === item.user_id }"
                  @tap="acceptRequest(item)"
                >接受</view>
                <view
                  class="req-btn reject"
                  :class="{ disabled: requestBusyId === item.user_id }"
                  @tap="rejectRequest(item)"
                >拒绝</view>
              </view>
            </view>
          </view>
        </view>
      </FadeIn>

      <FadeIn :trigger="pageTick" :delay="300">
        <view v-if="loading && !friends.length" class="card skeleton">
          <view class="skeleton-line w70" />
          <view class="skeleton-line w90" />
        </view>
        <view v-else-if="!friends.length" class="card empty">
          <wd-icon name="user" size="72rpx" color="#dfe3ee" />
          <text>还没有好友，搜昵称或用户 ID 添加一位吧</text>
        </view>
        <view v-else class="card friend-list">
          <view
            v-for="item in friends"
            :key="item.user_id"
            class="friend-row"
            @tap="openChat(item)"
          >
            <view class="avatar avatar-sm">{{ (item.nickname || '?').slice(0, 1) }}</view>
            <view class="li-main">
              <view class="entry-name ellipsis">{{ item.nickname }}</view>
              <view class="entry-sub">{{ item.points }} 积分 · 学习 {{ item.study_days }} 天</view>
            </view>
            <!-- 未读角标：0 不显示，>99 折叠为 99+ -->
            <view v-if="unreadByPeer[item.user_id] > 0" class="unread-badge">
              {{ unreadByPeer[item.user_id] > 99 ? '99+' : unreadByPeer[item.user_id] }}
            </view>
            <view class="friend-actions" @tap.stop>
              <view class="chat-btn" @tap="openChat(item)">聊一聊</view>
              <text class="remove-btn" @tap="removeFriend(item)">移除</text>
            </view>
          </view>
        </view>
      </FadeIn>
    </template>

    <!-- 排行榜：我的名次 + 全站完整榜单 -->
    <template v-else>
      <FadeIn :trigger="pageTick" :delay="220">
        <view v-if="!board.rows.length" class="card empty">
          <wd-icon name="chart-bar" size="72rpx" color="#dfe3ee" />
          <text>暂无排名</text>
        </view>
        <template v-else>
          <view class="card rank-card">
            <view class="rank-card-hero">
              <view class="rank-card-rank">{{ myRankText }}</view>
              <view class="rank-card-sub">共 {{ board.total }} 人参与 · 好友 {{ board.friend_count }} 人</view>
            </view>
            <view class="rank-card-points">
              <text>我的积分</text>
              <text class="rank-card-num">{{ points.points }} 分</text>
            </view>
          </view>

          <!-- 全站榜单：按积分降序，自己的行高亮，好友带标记 -->
          <view class="card rank-board">
            <view class="rank-board-head">
              <text class="rank-board-title">全站积分榜</text>
              <text class="rank-board-sub">实时更新</text>
            </view>
            <view
              v-for="row in board.rows"
              :key="row.user_id"
              class="rank-row"
              :class="{ 'rank-row-self': row.is_self }"
            >
              <view class="rank-no" :class="'rank-no-' + row.rank">{{ row.rank }}</view>
              <view class="avatar avatar-sm rank-avatar">{{ (row.nickname || '?').slice(0, 1) }}</view>
              <view class="rank-person">
                <view class="rank-name">
                  {{ row.nickname }}
                  <text v-if="row.is_self" class="rank-tag rank-tag-self">我</text>
                  <text v-else-if="row.is_friend" class="rank-tag rank-tag-friend">好友</text>
                </view>
                <view class="rank-meta">学习 {{ row.study_days }} 天</view>
              </view>
              <text class="rank-row-points">{{ row.points }}<text class="rank-unit"> 分</text></text>
            </view>
          </view>
        </template>
      </FadeIn>
    </template>

    <!-- 最近积分变化 -->
    <FadeIn :trigger="pageTick" :delay="380">
      <view v-if="points.records.length" class="section-head">
        <text class="section-title">最近积分</text>
        <text class="section-action">今日 +{{ points.today_points }}</text>
      </view>
      <view v-if="points.records.length" class="card record-list">
        <view v-for="row in recentRecords" :key="row.id" class="record-row">
          <view class="li-main">
            <view class="entry-name">{{ row.reason_label }}</view>
            <view class="entry-sub">余额 {{ row.balance_after }}</view>
          </view>
          <text class="record-amount">+{{ row.amount }}</text>
        </view>
      </view>
    </FadeIn>
  </view>
</template>

<style scoped lang="scss">
.hero-card {
  padding: 32rpx;
  border-radius: $radius-lg;
  background: linear-gradient(135deg, #4f46e5 0%, #3730a3 100%);
  color: #ffffff;
}
.hero-label { font-size: 24rpx; opacity: 0.8; margin-bottom: 18rpx; }
.hero-row { display: flex; align-items: center; justify-content: space-between; gap: 20rpx; }
.hero-side { text-align: right; }
.hero-rank { font-size: 34rpx; font-weight: 700; }
.hero-sub { font-size: 22rpx; opacity: 0.75; margin-top: 8rpx; }

/* 排行榜：自己的名次卡片 + 全站公开榜单 */
.rank-card { padding: 28rpx 32rpx; margin-bottom: 18rpx; }
.rank-card-hero { text-align: center; padding-bottom: 24rpx; border-bottom: 1rpx solid $border; }
.rank-card-rank { font-size: 52rpx; font-weight: 700; color: $primary; }
.rank-card-sub { margin-top: 10rpx; font-size: 24rpx; color: $text-muted; }
.rank-card-points {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 24rpx;
  font-size: 26rpx;
  color: $text-secondary;
}
.rank-card-num { font-size: 32rpx; font-weight: 700; color: $primary; }

/* 全站榜单行：名次宽度固定，昵称可省略，避免长昵称挤掉积分列 */
.rank-board { padding: 8rpx 24rpx 12rpx; }
.rank-board-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 22rpx 8rpx 18rpx; border-bottom: 1rpx solid $border-light;
}
.rank-board-title { font-size: 28rpx; font-weight: 700; color: $text-main; }
.rank-board-sub { font-size: 22rpx; color: $text-muted; }
.rank-row {
  display: flex; align-items: center; gap: 16rpx;
  padding: 18rpx 8rpx; border-bottom: 1rpx solid $border-light;
}
.rank-row:last-child { border-bottom: 0; }
.rank-row-self { background: $primary-lighter; border-radius: 12rpx; }
.rank-no {
  flex-shrink: 0; width: 48rpx; text-align: center;
  font-size: 26rpx; font-weight: 700; color: $text-faint;
}
.rank-no-1 { color: $warning; }
.rank-no-2 { color: $text-secondary; }
.rank-no-3 { color: #9a3412; }
.rank-avatar { flex-shrink: 0; }
.rank-person { flex: 1; min-width: 0; }
.rank-name {
  font-size: 26rpx; font-weight: 600; color: $text-main;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.rank-meta { margin-top: 6rpx; font-size: 21rpx; color: $text-muted; }
.rank-tag {
  display: inline-block; margin-left: 8rpx; padding: 2rpx 10rpx;
  border-radius: 999rpx; font-size: 19rpx; font-weight: 600; vertical-align: middle;
}
.rank-tag-self { background: $primary-light; color: $primary; }
.rank-tag-friend { background: $success-light; color: $success; }
.rank-row-points { flex-shrink: 0; font-size: 28rpx; font-weight: 700; color: $primary; }
.rank-unit { font-size: 20rpx; font-weight: 400; color: $text-muted; }

.tabs {
  position: relative;
  display: flex;
  padding: 6rpx;
  border-radius: 16rpx;
  background: $bg-muted;
}
.tab-ind {
  position: absolute;
  top: 6rpx;
  bottom: 6rpx;
  left: 6rpx;
  border-radius: 12rpx;
  background: $bg-card;
  box-shadow: 0 2rpx 8rpx rgba(15, 118, 110, 0.1);
  transition: transform 260ms cubic-bezier(0.22, 1, 0.36, 1);
}
.tab {
  position: relative;
  z-index: 1;
  flex: 1;
  text-align: center;
  height: 64rpx;
  line-height: 64rpx;
  font-size: 26rpx;
  font-weight: 600;
  color: $text-muted;
}
.tab.active { color: $primary; }
/* 好友申请红点：tab 角标 */
.tab-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 30rpx; height: 30rpx; padding: 0 6rpx; margin-left: 6rpx;
  border-radius: 999rpx; background: $danger; color: $text-inverse;
  font-size: 18rpx; font-weight: 700; vertical-align: middle;
}
/* 待确认请求标题角标 */
.request-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 32rpx; height: 32rpx; padding: 0 8rpx; margin-left: 10rpx;
  border-radius: 999rpx; background: $danger; color: $text-inverse;
  font-size: 20rpx; font-weight: 700; vertical-align: middle;
}

.search-card { padding: 20rpx 24rpx; }
.search-box {
  display: flex;
  align-items: center;
  gap: 12rpx;
  height: 72rpx;
  padding: 0 20rpx;
  border-radius: 14rpx;
  background: $bg-muted;
}
.search-input { flex: 1; font-size: 26rpx; color: $text-main; height: 72rpx; }
.ph { color: #94a3b8; }
.search-tip { padding: 24rpx 0 8rpx; text-align: center; font-size: 24rpx; color: $text-muted; }
.candidate-list { margin-top: 12rpx; }
.candidate {
  display: flex;
  align-items: center;
  gap: 18rpx;
  padding: 18rpx 0;
  border-bottom: 2rpx solid $border;
}
.candidate:last-child { border-bottom: none; }

.avatar {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 88rpx;
  height: 88rpx;
  border-radius: 50%;
  background: $primary;
  color: #ffffff;
  font-size: 34rpx;
  font-weight: 600;
  flex-shrink: 0;
}
.avatar-sm { width: 72rpx; height: 72rpx; font-size: 28rpx; }

.add-btn {
  padding: 10rpx 24rpx;
  border-radius: 999rpx;
  background: $primary;
  color: #ffffff;
  font-size: 24rpx;
  font-weight: 600;
}
.add-btn.disabled { opacity: 0.6; }

.friend-list, .record-list, .request-list { padding: 8rpx 24rpx; }
.friend-row, .record-row, .request-row {
  display: flex;
  align-items: center;
  gap: 18rpx;
  padding: 22rpx 0;
  border-bottom: 2rpx solid $border;
}
/* 好友行整行可点进入聊天，加一点可点击提示 */
.friend-row:active { background: rgba(15, 118, 110, 0.04); }
.friend-row:last-child, .record-row:last-child, .request-row:last-child { border-bottom: none; }
.li-main { flex: 1; min-width: 0; }
.entry-name { font-size: 28rpx; font-weight: 600; color: $text-main; }
.entry-sub { font-size: 22rpx; color: $text-muted; margin-top: 6rpx; }
.remove-btn { font-size: 24rpx; color: #dc2626; padding: 8rpx 4rpx; }

/* 好友行右侧操作区：聊一聊 + 移除 */
.friend-actions {
  display: flex;
  align-items: center;
  gap: 16rpx;
  flex-shrink: 0;
}
.chat-btn {
  padding: 8rpx 20rpx;
  border-radius: $radius-pill;
  background: $primary-light;
  color: $primary;
  font-size: 22rpx;
  font-weight: 600;
  white-space: nowrap;
}
.chat-btn:active { opacity: 0.7; }

/* 未读数字角标：抖音式红色圆点 */
.unread-badge {
  min-width: 36rpx;
  height: 36rpx;
  line-height: 36rpx;
  padding: 0 8rpx;
  border-radius: 999rpx;
  background: #dc2626;
  color: #ffffff;
  font-size: 20rpx;
  font-weight: 600;
  text-align: center;
  flex-shrink: 0;
}

/* 待确认请求：接受 / 拒绝 */
.req-actions { display: flex; gap: 12rpx; flex-shrink: 0; }
.req-btn {
  padding: 10rpx 22rpx;
  border-radius: 999rpx;
  font-size: 24rpx;
  font-weight: 600;
}
.req-btn.accept { background: $primary; color: #ffffff; }
.req-btn.reject { background: $bg-muted; color: $text-secondary; }
.req-btn.disabled { opacity: 0.6; }

.record-amount { font-size: 28rpx; font-weight: 700; color: #047857; }
</style>
