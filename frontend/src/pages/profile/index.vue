<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { statsApi, courseApi } from '../../api'
import { useUserStore } from '../../stores/user'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'

const user = useUserStore()
const stats = ref({ total_learning_days: 0, continuous_days: 0, favorite_count: 0, course_progress: [] })
const courses = ref([])
const showCreate = ref(false)
const newName = ref('')
const newDesc = ref('')

onShow(() => {
  if (!user.isLogin()) { uni.reLaunch({ url: '/pages/login/index' }); return }
  load()
})

async function load() {
  try {
    const [s, c] = await Promise.all([statsApi.summary(), courseApi.list()])
    stats.value = s
    courses.value = c.courses || []
  } catch (e) { /* 已提示 */ }
}

async function createCourse() {
  if (!newName.value.trim()) return
  try {
    await courseApi.create({ name: newName.value.trim(), description: newDesc.value })
    newName.value = ''; newDesc.value = ''; showCreate.value = false
    uni.showToast({ title: '课程已创建', icon: 'success' })
    load()
  } catch (e) { /* 已提示 */ }
}

function goCourse(id) { uni.navigateTo({ url: `/pages/course/detail?id=${id}` }) }
function goMistakes() { uni.navigateTo({ url: '/pages/mistakes/index' }) }
function logout() {
  uni.showModal({
    title: '退出登录', content: '确定退出当前账号吗？',
    success: (r) => { if (r.confirm) { user.clear(); uni.reLaunch({ url: '/pages/login/index' }) } }
  })
}
</script>

<template>
  <view class="page stack">
    <!-- 个人资料 -->
    <view class="profile-hero">
      <view class="avatar">{{ (user.nickname || '学')[0] }}</view>
      <view class="flex-1">
        <view class="profile-name">{{ user.nickname || '同学' }}</view>
        <view class="profile-sub">坚持学习，厚积薄发</view>
      </view>
      <view class="logout-btn" @tap="logout">
        <wd-icon name="lock-off" size="28rpx" color="#ffffff" />
      </view>
    </view>

    <!-- 学习数据 -->
    <view class="grid-2">
      <view class="stat-card">
        <view class="row between">
          <text class="stat-label">累计学习天数</text>
          <wd-icon name="calendar" size="30rpx" color="#0f766e" />
        </view>
        <CountUp :to="stats.total_learning_days || 0" class="stat-num" />
      </view>
      <view class="stat-card">
        <view class="row between">
          <text class="stat-label">连续打卡</text>
          <wd-icon name="check-circle-filled" size="30rpx" color="#059669" />
        </view>
        <CountUp :to="stats.continuous_days || 0" class="stat-num t-success" />
      </view>
      <view class="stat-card" @tap="goMistakes">
        <view class="row between">
          <text class="stat-label">收藏知识点</text>
          <wd-icon name="star-on" size="30rpx" color="#d97706" />
        </view>
        <CountUp :to="stats.favorite_count || 0" class="stat-num" />
      </view>
      <view class="stat-card">
        <view class="row between">
          <text class="stat-label">课程数</text>
          <wd-icon name="books" size="30rpx" color="#0f766e" />
        </view>
        <CountUp :to="courses.length" class="stat-num" />
      </view>
    </view>

    <!-- 我的课程 -->
    <view class="card-flat">
      <view class="section-head" style="padding-top: 20rpx">
        <text class="section-title">我的课程</text>
        <view class="row" style="gap: 6rpx" @tap="showCreate = !showCreate">
          <wd-icon name="add-circle" size="28rpx" color="#0f766e" />
          <text class="section-action" style="padding: 0">新建课程</text>
        </view>
      </view>

      <view v-if="showCreate" class="create-box">
        <wd-input v-model="newName" placeholder="课程名称，例如：操作系统" clearable />
        <wd-input v-model="newDesc" placeholder="课程简介（选填）" clearable />
        <button class="btn btn-primary btn-block" style="margin-top: 20rpx" @tap="createCourse">保存课程</button>
      </view>

      <FadeIn v-for="(c, i) in courses" :key="c.id" :delay="i * 70">
        <view class="list-item" @tap="goCourse(c.id)">
          <view class="icon-box"><wd-icon name="books" size="34rpx" color="#0f766e" /></view>
          <view class="li-main">
            <text class="t-title ellipsis">{{ c.name }}</text>
            <view class="t-caption t-muted" style="margin-top: 4rpx">
              {{ c.document_count }} 个文档 · {{ c.parsed_count }} 个已解析
            </view>
          </view>
          <wd-icon name="chevron-right" size="32rpx" color="#b6c4c3" />
        </view>
      </FadeIn>

      <view v-if="!courses.length" class="empty" style="padding: 56rpx 24rpx">
        <wd-icon name="folder-add" size="72rpx" color="#c3d2d1" />
        <text>还没有课程，点击上方「新建课程」开始</text>
      </view>
    </view>

    <button class="btn btn-danger btn-block" style="margin-top: 8rpx" @tap="logout">退出登录</button>
  </view>
</template>

<style scoped lang="scss">
.profile-hero {
  display: flex;
  align-items: center;
  gap: 24rpx;
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  border-radius: $radius-lg;
  padding: 36rpx 32rpx;
  box-shadow: $shadow-card;
}
.profile-hero .avatar { background: rgba(255, 255, 255, 0.22); color: #ffffff; }
.profile-name { font-size: $fs-h2; font-weight: 700; color: #ffffff; }
.profile-sub { font-size: $fs-small; color: rgba(255, 255, 255, 0.82); margin-top: 6rpx; }
.logout-btn {
  width: 64rpx;
  height: 64rpx;
  border-radius: $radius-pill;
  background: rgba(255, 255, 255, 0.18);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.create-box {
  background: $bg-muted;
  border-radius: $radius-md;
  padding: 24rpx;
  margin-bottom: 12rpx;
}
</style>
