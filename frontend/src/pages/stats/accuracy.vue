<!-- 总正确率详情：从首页「总正确率」统计卡进入，展示整体与分课程/知识点正确率。 -->
<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { statsApi } from '../../api'
import { goBackFrom } from '../../utils/nav'
import type { AccuracyDetail } from '../../types/api'

const from = ref('')
const data = ref<AccuracyDetail | null>(null)
const loading = ref(true)

const pct = (value: number) => `${Math.round((value || 0) * 100)}%`

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await statsApi.accuracyDetail()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

function back(): void {
  goBackFrom(from.value)
}

onLoad((options: Record<string, string>) => {
  from.value = options.from || ''
  load()
})
</script>

<template>
  <view class="page stack">
    <view class="head row between">
      <text class="section-action" @tap="back">‹ 返回</text>
      <text class="title">正确率详情</text>
      <text class="t-caption t-muted">{{ data?.total || 0 }} 次作答</text>
    </view>

    <view class="card overall">
      <text class="t-caption t-muted">累计答对 {{ data?.correct || 0 }} / {{ data?.total || 0 }}</text>
      <text class="num">{{ pct(data?.correct_rate || 0) }}</text>
      <view class="stat-track">
        <view class="stat-track-fill" :style="{ width: pct(data?.correct_rate || 0) }" />
      </view>
    </view>

    <view v-if="loading" class="card empty">正在汇总正确率…</view>
    <template v-else-if="data">
      <view class="card">
        <view class="section-head"><text class="section-title">按课程</text></view>
        <view v-if="!data.by_course.length" class="t-caption t-muted">暂无答题数据</view>
        <view v-for="item in data.by_course" :key="item.id" class="row-item">
          <view class="li-main">
            <view class="name ellipsis">{{ item.name }}</view>
            <view class="t-caption t-muted">{{ item.correct }} / {{ item.answered }} 正确</view>
          </view>
          <text class="rate">{{ pct(item.correct_rate) }}</text>
        </view>
      </view>

      <view class="card">
        <view class="section-head"><text class="section-title">高频知识点</text></view>
        <view v-if="!data.by_knowledge.length" class="t-caption t-muted">暂无知识点数据</view>
        <view v-for="item in data.by_knowledge" :key="item.id" class="row-item">
          <view class="li-main">
            <view class="name ellipsis">{{ item.name }}</view>
            <view class="t-caption t-muted">{{ item.correct }} / {{ item.answered }} 正确</view>
          </view>
          <text class="rate">{{ pct(item.correct_rate) }}</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }
.overall { display: flex; flex-direction: column; gap: 8rpx; }
.num { font-size: $fs-display; font-weight: 700; color: $success; }
.row-item { display: flex; align-items: center; gap: $sp-2; padding: $sp-2 0; border-bottom: 1rpx solid $border-light; }
.row-item:last-child { border-bottom: 0; }
/* 主区可收缩，否则 ellipsis 的 nowrap 文本会把右侧正确率挤出屏幕 */
.li-main { flex: 1; min-width: 0; }
.name { font-size: $fs-small; color: $text-main; }
.rate { flex-shrink: 0; font-size: $fs-body; font-weight: 600; color: $primary; }
</style>
