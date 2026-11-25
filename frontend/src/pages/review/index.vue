<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { reviewApi } from '../../api'

const tasks = ref([])
const overdue = ref(0)
const loading = ref(false)

onShow(() => load())

async function load() {
  loading.value = true
  try {
    const data = await reviewApi.today()
    tasks.value = data.tasks || []
    overdue.value = data.overdue_count || 0
  } catch (e) { /* 已提示 */ }
  loading.value = false
}

async function finish(task, correct) {
  try {
    const r = await reviewApi.complete(task.id, correct)
    uni.showToast({ title: correct ? `下次复习：${r.next_due_at?.slice(0, 10)}` : '明天再复习', icon: 'none' })
    load()
  } catch (e) { /* 已提示 */ }
}

function skip(task) {
  uni.showModal({
    title: '跳过任务', content: '跳过将把该任务推迟到明天，确定吗？',
    success: async (r) => { if (r.confirm) await finish(task, false) }
  })
}

function study(task) {
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${task.knowledge_point_id}&title=${encodeURIComponent(task.title)}` })
}
</script>

<template>
  <view class="page stack">
    <!-- 概览 -->
    <view class="review-hero">
      <view class="row between">
        <view>
          <view class="hero-label">今日待复习</view>
          <view class="hero-num">{{ tasks.length }}</view>
        </view>
        <view class="hero-side">
          <wd-icon name="clock" size="28rpx" color="rgba(255,255,255,0.85)" />
          <text class="hero-side-text">逾期 {{ overdue }} 项</text>
        </view>
      </view>
    </view>

    <view v-for="t in tasks" :key="t.id" class="task-card">
      <view class="row between">
        <text class="t-title flex-1 ellipsis">{{ t.title }}</text>
        <text v-if="t.is_overdue" class="badge badge-danger">逾期</text>
      </view>

      <text class="task-summary">{{ t.summary || '点击查看知识点' }}</text>

      <view class="row" style="gap: 8rpx; margin-top: 12rpx" v-if="t.page_start">
        <text class="badge">
          <wd-icon name="file-pdf" size="22rpx" color="#0f766e" />
          P{{ t.page_start }}<text v-if="t.page_end !== t.page_start">–{{ t.page_end }}</text>
        </text>
      </view>

      <view class="row" style="gap: 14rpx; margin-top: 24rpx">
        <button class="btn btn-primary btn-sm flex-1" @tap="study(t)">去复习</button>
        <button class="btn btn-secondary btn-sm flex-1" @tap="finish(t, true)">已掌握</button>
        <button class="btn btn-ghost btn-sm" @tap="skip(t)">跳过</button>
      </view>
    </view>

    <view v-if="!tasks.length && !loading" class="empty">
      <wd-icon name="check-circle-filled" size="80rpx" color="#a7d9c9" />
      <text>今日复习任务已完成，休息一下吧</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.review-hero {
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  border-radius: $radius-lg;
  padding: 32rpx;
  box-shadow: $shadow-card;
}
.hero-label { font-size: $fs-small; color: rgba(255, 255, 255, 0.82); }
.hero-num { font-size: 64rpx; font-weight: 700; color: #ffffff; line-height: 1.1; margin-top: 6rpx; }
.hero-side {
  display: flex;
  align-items: center;
  gap: 8rpx;
  padding: 10rpx 20rpx;
  border-radius: $radius-pill;
  background: rgba(255, 255, 255, 0.16);
}
.hero-side-text { font-size: $fs-caption; color: #ffffff; font-weight: 600; }

.task-card {
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-radius: $radius-lg;
  padding: 28rpx;
}
.task-summary {
  display: block;
  margin-top: 12rpx;
  font-size: $fs-small;
  line-height: 1.65;
  color: $text-muted;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
</style>
