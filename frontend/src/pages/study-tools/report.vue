<!-- 学情报告：按天聚合答题与复习数据，展示趋势、薄弱知识点与专注情况。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onPullDownRefresh } from '@dcloudio/uni-app'
import { statsApi } from '../../api'
import type { StudyReport } from '../../types/api'

const days = ref(7)
const report = ref<StudyReport | null>(null)
const loading = ref(true)

/** 最大日答题量，用于把柱状图高度归一到百分比。 */
const maxDaily = computed(() => Math.max(1, ...(report.value?.daily || []).map((d) => d.answered)))
/** 有答题记录的天数，用于空态提示。 */
const activeDays = computed(() => (report.value?.daily || []).filter((d) => d.answered > 0).length)

/**
 * 日期标签密度。
 * 30 个 MM-DD 标签在 480px 应用列里每个约 40px，全显会相互压叠、
 * 并把 flex 列撑破卡片右边界；按区间抽样显示即可，末日日期在页脚区间里也有。
 */
const labelStep = computed(() => (days.value === 30 ? 6 : days.value === 14 ? 3 : 1))
function isLabelShown(index: number): boolean {
  return index % labelStep.value === 0
}

async function load(): Promise<void> {
  loading.value = true
  try {
    report.value = await statsApi.report(days.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

function switchDays(value: number): void {
  if (days.value === value) return
  days.value = value
  load()
}

onLoad(() => load())
onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="intro-title">学情报告</view>
      <view class="intro-copy">把每天的答题、复习与专注，汇成看得见的进步。</view>
    </view>

    <view class="period">
      <button
        v-for="item in [7, 14, 30]"
        :key="item"
        class="chip"
        :class="{ active: days === item }"
        @tap="switchDays(item)"
      >近 {{ item }} 天</button>
    </view>

    <view v-if="loading" class="card empty">正在汇总学习数据…</view>
    <template v-else-if="report">
      <view class="card stats">
        <view class="stat">
          <text class="stat-num">{{ report.total_answered }}</text>
          <text class="stat-label">累计答题</text>
        </view>
        <view class="stat">
          <text class="stat-num">{{ Math.round(report.correct_rate * 100) }}%</text>
          <text class="stat-label">正确率</text>
        </view>
        <view class="stat">
          <text class="stat-num">{{ (report.review.completion_rate * 100).toFixed(1) }}%</text>
          <text class="stat-label">复习完成率</text>
        </view>
        <view class="stat">
          <text class="stat-num">{{ report.focus_minutes }}</text>
          <text class="stat-label">专注分钟</text>
        </view>
      </view>

      <view class="card">
        <view class="section-title">每日答题</view>
        <view v-if="!activeDays" class="empty-hint">这段时间还没有答题记录，先去做一组练习吧。</view>
        <view v-else class="chart">
          <view v-for="(item, index) in report.daily" :key="item.date" class="bar-col">
            <view class="bar-track">
              <view
                class="bar"
                :style="{ height: Math.round(item.answered / maxDaily * 100) + '%' }"
              />
            </view>
            <text class="bar-label">{{ isLabelShown(index) ? item.date.slice(5) : '' }}</text>
          </view>
        </view>
      </view>

      <view class="card">
        <view class="section-title">薄弱知识点</view>
        <view v-if="!report.weak_points.length" class="empty-hint">暂无薄弱知识点，继续保持。</view>
        <view v-for="(item, index) in report.weak_points" :key="item.knowledge_point_id" class="weak-row">
          <text class="rank">{{ index + 1 }}</text>
          <view class="weak-main">
            <text class="weak-title">{{ item.title }}</text>
            <text class="weak-meta">错 {{ item.wrong_count }} 次 · 正确率 {{ Math.round(item.correct_rate * 100) }}%</text>
          </view>
        </view>
      </view>

      <view class="card footer">
        <text>统计区间：{{ report.range.start }} 至 {{ report.range.end }}</text>
        <text>打卡 {{ report.checkin_days }} 天 · 复习 {{ report.review.completed }}/{{ report.review.total }} 项</text>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@import '../../uni.scss';

.period { display: flex; gap: 12rpx; padding: 0 24rpx; }
.chip {
  flex: 1; margin: 0; padding: 14rpx 0; border-radius: 16rpx;
  background: $bg-card; color: $text-muted; font-size: 24rpx;
  border: 1rpx solid $border-light;
}
.chip.active { background: rgba(15, 118, 110, 0.1); color: $primary; border-color: $primary; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8rpx; }
.stat { display: flex; flex-direction: column; align-items: center; }
.stat-num { font-size: 36rpx; font-weight: 700; color: $text-main; }
.stat-label { margin-top: 8rpx; font-size: 20rpx; color: $text-muted; }
.section-title { font-size: 28rpx; font-weight: 600; color: $text-main; margin-bottom: 16rpx; }
.empty-hint { color: $text-muted; font-size: 24rpx; padding: 16rpx 0; }
.chart { display: flex; align-items: flex-end; gap: 6rpx; height: 240rpx; }
/* min-width:0 是关键：flex 子项默认以内容最小宽度为下限，
   30/14 天的日期标签会把每列撑宽，最终整行溢出卡片。 */
.bar-col { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; height: 100%; }
.bar-track { flex: 1; width: 100%; min-width: 0; display: flex; align-items: flex-end; justify-content: center; }
.bar { width: 60%; min-height: 4rpx; border-radius: 8rpx 8rpx 0 0; background: $primary; }
.bar-label {
  margin-top: 8rpx;
  font-size: 18rpx;
  color: $text-muted;
  white-space: nowrap; /* 不折行：两行标签会挤高整行，且窄列根本放不下 MM-DD */
  line-height: 1.4;
}
.weak-row { display: flex; align-items: center; gap: 16rpx; padding: 14rpx 0; border-bottom: 1rpx solid $border-light; }
.weak-row:last-child { border-bottom: 0; }
.rank { width: 40rpx; height: 40rpx; line-height: 40rpx; text-align: center; border-radius: 12rpx; background: rgba(15, 118, 110, 0.1); color: $primary; font-size: 22rpx; }
.weak-main { flex: 1; display: flex; flex-direction: column; }
.weak-title { font-size: 26rpx; color: $text-main; }
.weak-meta { margin-top: 4rpx; font-size: 22rpx; color: $text-muted; }
.footer { display: flex; flex-direction: column; gap: 8rpx; font-size: 22rpx; color: $text-muted; }
</style>
