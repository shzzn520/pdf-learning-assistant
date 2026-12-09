<!-- 学习日历：从首页「累计学习天数」统计卡进入，标记已学习（打卡）日期。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { statsApi } from '../../api'
import { goBackFrom } from '../../utils/nav'
import type { CheckinDates } from '../../types/api'

const from = ref('')
const today = new Date()
const year = ref(today.getFullYear())
const month = ref(today.getMonth() + 1)
const data = ref<CheckinDates | null>(null)
const loading = ref(true)

/** 已学习日期集合，用于日历格子标记。 */
const learned = computed(() => new Set((data.value?.dates || []).map((item) => item.slice(0, 10))))

const monthLabel = computed(() => `${year.value} 年 ${month.value} 月`)
const title = computed(() => `${year.value}-${String(month.value).padStart(2, '0')}`)

/** 周一开头的空白格数量 */
const leadingBlanks = computed(() => {
  const first = new Date(year.value, month.value - 1, 1)
  return (first.getDay() + 6) % 7
})

const days = computed(() => {
  const count = new Date(year.value, month.value, 0).getDate()
  const list: Array<{ day: number; date: string; learned: boolean; today: boolean }> = []
  for (let day = 1; day <= count; day++) {
    const date = `${year.value}-${String(month.value).padStart(2, '0')}-${String(day).padStart(2, '0')}`
    list.push({
      day,
      date,
      learned: learned.value.has(date),
      today: date === `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
    })
  }
  return list
})

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await statsApi.checkinDates()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

function shiftMonth(delta: number): void {
  const next = new Date(year.value, month.value - 1 + delta, 1)
  year.value = next.getFullYear()
  month.value = next.getMonth() + 1
}

function tapDate(item: { date: string; learned: boolean }): void {
  if (!item.learned) return
  uni.showToast({ title: `${item.date} 已学习`, icon: 'none' })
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
      <text class="title">学习日历</text>
      <text class="total">累计 {{ data?.total || 0 }} 天</text>
    </view>

    <view class="card">
      <view class="month row between">
        <text class="section-action" @tap="shiftMonth(-1)">上个月</text>
        <text class="month-label">{{ monthLabel }}</text>
        <text class="section-action" @tap="shiftMonth(1)">下个月</text>
      </view>
      <view class="week row">
        <text v-for="label in ['一', '二', '三', '四', '五', '六', '日']" :key="label">{{ label }}</text>
      </view>
      <view class="grid">
        <view v-for="n in leadingBlanks" :key="`blank-${n}`" class="cell blank" />
        <view
          v-for="item in days"
          :key="item.date"
          class="cell"
          :class="{ learned: item.learned, today: item.today }"
          @tap="tapDate(item)"
        >
          <view class="day-inner">{{ item.day }}</view>
        </view>
      </view>
      <view class="legend row">
        <view class="legend-badge"><text>学</text></view>
        <text>已学习日期</text>
        <view class="dot today" />
        <text>今天</text>
      </view>
    </view>

    <view class="card summary">
      <text class="t-caption t-muted">当前月份 {{ title }}</text>
      <text class="t-caption t-muted">连续学习 {{ data?.streak_days || 0 }} 天</text>
      <text v-if="loading" class="t-caption t-faint">正在加载打卡记录…</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }
.total { font-size: $fs-caption; color: $text-muted; }
.month { padding-bottom: 16rpx; }
.month-label { font-size: $fs-body; font-weight: 600; color: $text-main; }
.week { margin-top: 8rpx; padding: 8rpx 0; border-bottom: 1rpx solid $border-light; }
.week text { width: 14.28%; text-align: center; font-size: $fs-caption; color: $text-muted; }
.grid { display: flex; flex-wrap: wrap; padding-top: 8rpx; }
.cell {
  width: 14.28%; height: 88rpx; display: flex; align-items: center; justify-content: center;
  font-size: $fs-small; color: $text-secondary; position: relative;
}
.cell.blank { height: 88rpx; }
/* 日期数字容器：已学日期用浅紫圆形徽章底 + 主色数字，醒目且与主题一致 */
.day-inner {
  width: 62rpx; height: 62rpx; border-radius: 999rpx;
  display: flex; align-items: center; justify-content: center;
  font-variant-numeric: tabular-nums;
  transition: background-color $dur-fast $ease-out, color $dur-fast $ease-out, transform $dur-instant $ease-out;
}
.cell.learned .day-inner {
  background: $primary-lighter;
  color: $primary;
  font-weight: 700;
  box-shadow: inset 0 0 0 2rpx rgba(79, 70, 229, 0.18);
}
/* 已学标记圆点：加外圈光晕，避免与徽章底粘连 */
.cell.learned::after {
  content: ''; position: absolute; bottom: 8rpx; width: 10rpx; height: 10rpx;
  border-radius: 999rpx; background: $primary;
  box-shadow: 0 0 0 4rpx rgba(79, 70, 229, 0.14);
}
/* 今天：主色描边徽章；与已学叠加时填充主色并保持白字 */
.cell.today .day-inner { box-shadow: inset 0 0 0 3rpx $primary; }
.cell.today.learned .day-inner {
  background: $primary; color: $text-inverse;
  box-shadow: 0 6rpx 14rpx rgba(79, 70, 229, 0.28);
}
.cell.today.learned::after { background: $primary; }
.cell.learned:active .day-inner { transform: scale(0.9); }
.legend { gap: 10rpx; margin-top: 12rpx; padding-top: 16rpx; border-top: 1rpx solid $border-light; }
.legend text { font-size: $fs-caption; color: $text-muted; margin-right: 16rpx; }
.legend-badge {
  width: 28rpx; height: 28rpx; border-radius: 999rpx;
  display: flex; align-items: center; justify-content: center;
  background: $primary-lighter; color: $primary; font-size: 18rpx; font-weight: 700;
  box-shadow: inset 0 0 0 2rpx rgba(79, 70, 229, 0.18);
}
.dot { width: 14rpx; height: 14rpx; border-radius: 999rpx; background: $primary; }
.dot.today { background: $bg-card; border: 2rpx solid $primary; }
.summary { display: flex; flex-direction: column; gap: 8rpx; }
@media (prefers-reduced-motion: reduce) {
  .day-inner { transition-duration: 1ms; }
  .cell.learned:active .day-inner { transform: none; }
}
</style>
