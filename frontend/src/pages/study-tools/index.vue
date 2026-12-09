<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { courseApi } from '../../api'
import { navigateWithSource } from '../../utils/nav'
import type { Course } from '../../types/api'

const courses = ref<Course[]>([])
const selectedCourseId = ref(0)
const loading = ref(true)

async function load(): Promise<void> {
  try {
    courses.value = await courseApi.list()
    if (!courses.value.some((item) => item.id === selectedCourseId.value)) {
      selectedCourseId.value = courses.value[0]?.id || 0
    }
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onLoad((options: Record<string, string>) => {
  selectedCourseId.value = Number(options.courseId) || 0
  load()
})
onShow(() => {
  if (courses.value.length) load()
})

function openCourseTool(path: string): void {
  if (!selectedCourseId.value) {
    uni.showToast({ title: '请先创建并选择一门课程', icon: 'none' })
    return
  }
  uni.navigateTo({ url: `${path}?courseId=${selectedCourseId.value}` })
}

/** 辅导页需要来源信息：返回时回到工具箱，而不是统一跳回首页。 */
function openTutor(): void {
  if (!selectedCourseId.value) {
    uni.showToast({ title: '请先创建并选择一门课程', icon: 'none' })
    return
  }
  navigateWithSource('/pages/study-tools/tutor', { courseId: String(selectedCourseId.value) })
}

function openNotes(): void {
  if (!selectedCourseId.value) {
    uni.showToast({ title: '请先创建并选择一门课程', icon: 'none' })
    return
  }
  uni.navigateTo({ url: `/pages/study-tools/notes?courseId=${selectedCourseId.value}` })
}

function goHome(): void {
  uni.switchTab({ url: '/pages/index/index' })
}

function goFocus(): void {
  uni.navigateTo({ url: '/pages/study-tools/focus' })
}

/** 学情报告不依赖具体课程，直接从个人中心/工具箱进入。 */
function goReport(): void {
  uni.navigateTo({ url: '/pages/study-tools/report' })
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="intro-title">学习工具箱</view>
      <view class="intro-copy">把理解、记忆与专注，变成每天都能完成的小步骤。</view>
    </view>

    <view class="section-head">
      <text class="section-title">选择课程</text>
      <text v-if="courses.length" class="course-count">{{ courses.length }} 门课程</text>
    </view>
    <view v-if="loading" class="card empty">正在加载课程…</view>
    <view v-else-if="!courses.length" class="card empty">
      <text>还没有课程，创建课程并上传文档后即可使用学习工具。</text>
      <button class="btn btn-primary btn-sm mt16" @tap="goHome">返回首页</button>
    </view>
    <scroll-view v-else scroll-x class="course-scroll" :show-scrollbar="false">
      <view class="course-options">
        <view
          v-for="course in courses"
          :key="course.id"
          class="course-chip"
          :class="{ active: selectedCourseId === course.id }"
          @tap="selectedCourseId = course.id"
        >{{ course.name }}</view>
      </view>
    </scroll-view>

    <view class="section-head tools-head">
      <text class="section-title">练习与理解</text>
    </view>
    <view class="tool-list">
      <view class="tool-row" @tap="openCourseTool('/pages/study-tools/flashcards')">
        <view class="tool-mark mint"><wd-icon name="edit" size="38rpx" color="#4f46e5" /></view>
        <view class="tool-main">
          <view class="tool-title">记忆卡片</view>
          <view class="tool-copy">主动回想知识点，安排间隔复习</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="openCourseTool('/pages/study-tools/graph')">
        <view class="tool-mark blue"><wd-icon name="share" size="38rpx" color="#2563eb" /></view>
        <view class="tool-main">
          <view class="tool-title">知识图谱</view>
          <view class="tool-copy">沿课程、文档和章节浏览知识结构</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="openCourseTool('/pages/study-tools/mindmap')">
        <view class="tool-mark violet"><wd-icon name="share" size="38rpx" color="#7c3aed" /></view>
        <view class="tool-main">
          <view class="tool-title">思维导图</view>
          <view class="tool-copy">按课程层级展开知识点，逐层查看归属</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="openCourseTool('/pages/study-tools/exam')">
        <view class="tool-mark amber"><wd-icon name="clock" size="38rpx" color="#b45309" /></view>
        <view class="tool-main">
          <view class="tool-title">限时模拟考</view>
          <view class="tool-copy">按时完成试题，查看得分与解析</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="openTutor">
        <view class="tool-mark violet"><wd-icon name="chat" size="38rpx" color="#7c3aed" /></view>
        <view class="tool-main">
          <view class="tool-title">苏格拉底辅导</view>
          <view class="tool-copy">通过提示和追问，一步步厘清概念</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="openNotes">
        <view class="tool-mark rose"><wd-icon name="file" size="38rpx" color="#be123c" /></view>
        <view class="tool-main">
          <view class="tool-title">文档笔记</view>
          <view class="tool-copy">按页码保存摘录与自己的理解</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row" @tap="goFocus">
        <view class="tool-mark green"><wd-icon name="time" size="38rpx" color="#15803d" /></view>
        <view class="tool-main">
          <view class="tool-title">专注计时</view>
          <view class="tool-copy">记录专注时间，累积个人学习积分</view>
        </view>
        <text class="chevron">›</text>
      </view>
      <view class="tool-row last" @tap="goReport">
        <view class="tool-mark mint"><wd-icon name="chart" size="38rpx" color="#4f46e5" /></view>
        <view class="tool-main">
          <view class="tool-title">学情报告</view>
          <view class="tool-copy">查看正确率趋势、薄弱知识点与复习完成率</view>
        </view>
        <text class="chevron">›</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 4rpx; }
.intro-title { color: $text-main; font-size: 42rpx; font-weight: 700; letter-spacing: -0.5rpx; }
.intro-copy { margin-top: 10rpx; color: $text-secondary; font-size: 25rpx; line-height: 1.55; }
.course-count { color: $text-muted; font-size: 23rpx; }
.course-scroll { width: 100%; white-space: nowrap; }
.course-options { display: inline-flex; gap: 14rpx; padding: 2rpx 2rpx 8rpx; }
.course-chip {
  min-height: 64rpx; display: inline-flex; align-items: center; padding: 0 24rpx;
  border: 1rpx solid $border-light; border-radius: 999rpx; background: $bg-card;
  color: $text-secondary; font-size: 24rpx;
}
.course-chip.active { color: $primary; background: $primary-light; border-color: $primary; font-weight: 600; }
.tools-head { margin: 8rpx 0 0; }
.tool-list { padding: 0 24rpx; border: 1rpx solid $border-light; border-radius: $radius-lg; background: $bg-card; box-shadow: $shadow-card; }
.tool-row { min-height: 124rpx; display: flex; align-items: center; gap: 20rpx; border-bottom: 1rpx solid $border-light; }
.tool-row.last { border-bottom: 0; }
.tool-mark { width: 76rpx; height: 76rpx; display: flex; align-items: center; justify-content: center; border-radius: 22rpx; flex-shrink: 0; }
.mint { background: #e0e7ff; }
.blue { background: #dbeafe; }
.amber { background: #fef3c7; }
.violet { background: #ede9fe; }
.rose { background: #ffe4e6; }
.green { background: #dcfce7; }
.tool-main { flex: 1; min-width: 0; }
.tool-title { color: $text-main; font-size: 28rpx; font-weight: 600; }
.tool-copy { margin-top: 6rpx; color: $text-muted; font-size: 22rpx; line-height: 1.45; }
.chevron { color: #94a3b8; font-size: 42rpx; line-height: 1; }
</style>
