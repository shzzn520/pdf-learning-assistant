<!--
  PointsBadge —— 积分余额与变化提示
  数字用 CountUp 从旧值滚到新值；获得积分时在右上角冒出「+N」并上浮淡出。
  关键帧写固定值，避开小程序 WXSS @keyframes 不解析 var() 的限制。
-->
<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from 'vue'
import CountUp from './CountUp.vue'

const props = defineProps({
  /** 当前积分余额 */
  value: { type: Number, default: 0 },
  /** 本次变化量；>0 时弹出提示 */
  delta: { type: Number, default: 0 },
  /** 每次加分递增，保证连续两次相同分值也能重播提示 */
  trigger: { type: Number, default: 0 },
  label: { type: String, default: '积分' },
  /** dark=深色底白字（hero 卡），light=白底主色字 */
  variant: { type: String, default: 'light' }
})

const bubble = ref('')
let timer: ReturnType<typeof setTimeout> | null = null

watch(
  () => props.trigger,
  () => {
    const v = props.delta
    if (!v || v <= 0) return
    bubble.value = `+${v}`
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => { bubble.value = '' }, 1600)
  }
)

onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})
</script>

<template>
  <view class="pts-badge" :class="`pts-${variant}`">
    <text class="pts-star">★</text>
    <text class="pts-label">{{ label }}</text>
    <text class="pts-num"><CountUp :to="value" :duration="1.2" /></text>
    <view v-if="bubble" class="pts-bubble">{{ bubble }}</view>
  </view>
</template>

<style scoped lang="scss">
.pts-badge {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8rpx;
  padding: 8rpx 18rpx;
  border-radius: 999rpx;
  line-height: 1;
}
.pts-light {
  background: $bg-muted;
  color: $text-main;
}
.pts-dark {
  background: rgba(255, 255, 255, 0.16);
  color: #ffffff;
}
.pts-star { font-size: 22rpx; color: #fbbf24; }
.pts-label { font-size: 22rpx; opacity: 0.82; }
.pts-num { font-size: 28rpx; font-weight: 700; font-variant-numeric: tabular-nums; }

.pts-bubble {
  position: absolute;
  top: -8rpx;
  right: 6rpx;
  padding: 4rpx 12rpx;
  border-radius: 999rpx;
  background: #fbbf24;
  color: #78350f;
  font-size: 22rpx;
  font-weight: 700;
  pointer-events: none;
  animation-name: pts-float;
  animation-duration: 1600ms;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
}
@keyframes pts-float {
  0% { opacity: 0; transform: translateY(12rpx) scale(0.8); }
  20% { opacity: 1; transform: translateY(0) scale(1.08); }
  70% { opacity: 1; transform: translateY(-16rpx) scale(1); }
  100% { opacity: 0; transform: translateY(-36rpx) scale(0.96); }
}
@media (prefers-reduced-motion: reduce) {
  .pts-bubble { animation: none !important; opacity: 1 !important; transform: none !important; }
}
</style>
