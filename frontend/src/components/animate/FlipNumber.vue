<!--
  FlipNumber —— 数字翻牌
  每一位数字装在独立的小方块里，从上方落入，逐位延迟，像航班信息牌的机械翻页。
  与 CountUp 的区别：CountUp 是同一个数字连续变化，FlipNumber 是「换了一个数」的瞬时落位，
  更适合强调型数值（连续打卡天数、得分）。
-->
<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  /** 单次落位时长（ms） */
  duration: { type: Number, default: 480 },
  /** 位与位之间的延迟（ms） */
  stagger: { type: Number, default: 90 },
  /** 位间距（rpx） */
  gap: { type: Number, default: 8 },
  /** 变化时重播（页面 onShow 计数） */
  trigger: { type: Number, default: 0 },
  /** solid＝深色底白字；plain＝无底色，颜色与字号跟随父级（用于深色卡片内） */
  variant: { type: String, default: 'solid' }
})

const digits = computed(() => String(props.value == null ? 0 : props.value).split(''))

/** 通过 :key 重建让动画重播 */
const runId = ref(0)
watch(
  () => [props.value, props.trigger],
  () => { runId.value++ }
)
</script>

<template>
  <view :key="runId" class="flip">
    <view
      v-for="(d, i) in digits"
      :key="i"
      class="flip-digit"
      :class="{ plain: variant === 'plain' }"
      :style="{
        marginRight: `${gap}rpx`,
        animationDuration: `${duration}ms`,
        animationDelay: `${i * stagger}ms`
      }"
    >
      <text class="flip-num">{{ d }}</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.flip {
  display: flex;
  align-items: center;
}

.flip-digit {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 44rpx;
  height: 60rpx;
  padding: 0 6rpx;
  border-radius: 10rpx;
  background: $primary;
  overflow: hidden;
  animation-name: flip-in;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
}

.flip-digit:last-child { margin-right: 0; }

/* plain：无底色、跟随父级颜色与字号，适合深色卡片内嵌在文本流里 */
.flip-digit.plain {
  background: transparent;
  min-width: 0;
  height: auto;
  padding: 0;
  border-radius: 0;
}

.flip-num {
  color: $text-inverse;
  font-size: 34rpx;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}

.flip-digit.plain .flip-num {
  color: inherit;
  font-size: 1em;
  font-weight: 700;
}

@keyframes flip-in {
  0% { opacity: 0; transform: translateY(-100%); }
  100% { opacity: 1; transform: translateY(0); }
}

@media (prefers-reduced-motion: reduce) {
  .flip-digit {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
}
</style>
