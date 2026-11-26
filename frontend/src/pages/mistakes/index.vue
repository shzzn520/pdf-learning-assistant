<!-- 错题本（spec 3 错题本）：展示错题、题型、知识点与错误次数，支持筛选、重新练习与移除。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { reviewApi } from '../../api'
import { fromNow, typeText } from '../../utils/format'
import type { Mistake } from '../../types/api'

const list = ref<Mistake[]>([])
const loading = ref(true)
const typeFilter = ref('all')
const kpFilter = ref(0)
const kpFilterTitle = ref('')

const typeTabs = [
  { value: 'all', label: '全部' },
  { value: 'single', label: '单选' },
  { value: 'multiple', label: '多选' },
  { value: 'boolean', label: '判断' },
  { value: 'fill', label: '填空' }
]

const filtered = computed(() => {
  if (typeFilter.value === 'all') return list.value
  return list.value.filter((item) => item.question_type === typeFilter.value)
})

async function load(): Promise<void> {
  try {
    const params = kpFilter.value ? { knowledge_point_id: kpFilter.value } : {}
    list.value = await reviewApi.mistakes(params)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onShow(() => {
  // 从文档详情/练习页跳转过来时，缓存里带着筛选条件
  try {
    const filter = uni.getStorageSync('mistakes_filter')
    if (filter && filter.knowledge_point_id) {
      kpFilter.value = Number(filter.knowledge_point_id)
      kpFilterTitle.value = filter.title || '当前知识点'
      uni.removeStorageSync('mistakes_filter')
    }
  } catch (e) {
    /* 忽略缓存异常 */
  }
  load()
})

onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

function clearKpFilter() {
  kpFilter.value = 0
  kpFilterTitle.value = ''
  load()
}

function redo(item: Mistake): void {
  const title = encodeURIComponent(item.knowledge_title || '错题重练')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.knowledge_point_id}&title=${title}` })
}

function remove(item: Mistake): void {
  uni.showModal({
    title: '移出错题本',
    content: '移除后本条错题不再显示，答题记录仍保留用于统计。',
    confirmText: '移除',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await reviewApi.removeMistake(item.record_id)
        list.value = list.value.filter((row) => row.record_id !== item.record_id)
        uni.showToast({ title: '已移除', icon: 'success' })
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}
</script>

<template>
  <view class="page stack">
    <view class="tabs">
      <view
        v-for="tab in typeTabs"
        :key="tab.value"
        class="tab"
        :class="{ active: typeFilter === tab.value }"
        @tap="typeFilter = tab.value"
      >{{ tab.label }}</view>
    </view>

    <view v-if="kpFilter" class="filter-tip">
      <text class="ellipsis">仅显示「{{ kpFilterTitle }}」的错题</text>
      <text class="filter-clear" @tap="clearKpFilter">查看全部</text>
    </view>

    <view v-if="loading && !list.length" class="card skeleton">
      <view class="skeleton-line w80" />
      <view class="skeleton-line w60" />
      <view class="skeleton-line w90" />
    </view>

    <view v-else-if="!filtered.length" class="card empty">
      <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
      <text>{{ list.length ? '该题型下暂无错题' : '还没有错题，继续保持' }}</text>
      <button class="btn btn-ghost btn-sm" @tap="clearKpFilter" v-if="kpFilter">查看全部错题</button>
    </view>

    <view v-else class="stack">
      <view v-for="item in filtered" :key="item.record_id" class="card mistake">
        <view class="m-head">
          <text class="badge">{{ typeText(item.question_type) }}</text>
          <text class="badge badge-danger">错 {{ item.wrong_count }} 次</text>
          <text class="m-time">{{ fromNow(item.last_answered_at) }}</text>
        </view>

        <view class="m-stem">{{ item.question_text }}</view>

        <view class="m-kp">
          <wd-icon name="file" size="24rpx" color="#94a3b8" />
          <text class="m-kp-text ellipsis">{{ item.knowledge_title || '知识点已删除' }}</text>
        </view>

        <view class="m-foot">
          <view class="m-btn m-btn-primary" @tap="redo(item)">重新练习</view>
          <view class="m-btn" @tap="remove(item)">移除</view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 12rpx;
  overflow-x: auto;
  padding: 4rpx 2rpx;
}
.tab {
  flex-shrink: 0;
  padding: 0 28rpx;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 999rpx;
  background: #ffffff;
  border: 2rpx solid #e2eceb;
  color: #64748b;
  font-size: 24rpx;
  font-weight: 600;
}
.tab.active {
  background: #0f766e;
  border-color: #0f766e;
  color: #ffffff;
}

.filter-tip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16rpx 22rpx;
  border-radius: 14rpx;
  background: #f0fdfa;
  border: 1rpx solid #ccfbf1;
  font-size: 22rpx;
  color: #0f766e;
}
.filter-clear {
  font-weight: 700;
}

.mistake {
  padding: 24rpx 28rpx;
}
.m-head {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.m-time {
  margin-left: auto;
  font-size: 21rpx;
  color: #b6c4c3;
}
.m-stem {
  margin-top: 16rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #134e4a;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.m-kp {
  margin-top: 14rpx;
  display: flex;
  align-items: center;
  gap: 8rpx;
  min-width: 0;
}
.m-kp-text {
  font-size: 22rpx;
  color: #94a3b8;
  max-width: 520rpx;
}
.m-foot {
  margin-top: 20rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid #edf2f2;
  display: flex;
  gap: 16rpx;
  justify-content: flex-end;
}
.m-btn {
  padding: 0 28rpx;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 999rpx;
  background: #f2f7f6;
  color: #475569;
  font-size: 23rpx;
  font-weight: 600;
}
.m-btn-primary {
  background: #e6f7f3;
  color: #0f766e;
}

.skeleton-line {
  height: 30rpx;
  border-radius: 8rpx;
  background: #eef4f3;
  margin-bottom: 18rpx;
}
.w80 { width: 80%; }
.w60 { width: 60%; }
.w90 { width: 90%; }
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 88rpx 24rpx;
  color: #94a3b8;
  font-size: 26rpx;
  text-align: center;
}
</style>
