<!--
  TapRipple —— 点击涟漪反馈
  形态参照 Material Design 水波：从元素中心扩散一个半透明圆，铺满后淡出。

  实现要点（v3）：
  ① 涟漪用**固定直径的圆 + 负 margin 居中**，不用百分比尺寸。宿主高度是 auto，
     百分比 height 无法解析会退化成 0，节点在但渲染出来是空的（表现仍像「没有涟漪」）。
     也刻意不用 createSelectorQuery 查元素尺寸——小程序里该接口在组件内偶发拿不到节点，
     回调不触发会让整段逻辑静默失败。
  ② 触发用 @tap 冒泡：内部 button 的 tap 会冒泡到父级 view，无需单独绑定。
  ③ 同一元素连续点击时先销毁再重建（16ms），CSS 动画才会重新播放。

  触觉：点击时调 uni.vibrateShort（轻振）。开发者工具模拟器不会振动，需真机验证；
  H5 或未授权环境由 fail 回调静默忽略。
-->
<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'

const props = withDefaults(
  defineProps<{
    /** 涟漪颜色，深色按钮用白色半透明，浅色按钮用主色 */
    color?: string
    /** 单次涟漪动画时长（ms） */
    duration?: number
    /** 容器圆角，需与被包裹元素一致，否则涟漪会露出方形边角 */
    radius?: string
    /** 点击是否触发轻微振动 */
    haptic?: boolean
    /** 禁用时既不画涟漪也不振动 */
    disabled?: boolean
    /** ripple＝实心涟漪；ring＝三道同心圆环依次推开 */
    variant?: 'ripple' | 'ring'
  }>(),
  {
    color: 'rgba(255, 255, 255, 0.5)',
    duration: 620,
    radius: '16rpx',
    haptic: true,
    disabled: false,
    variant: 'ripple'
  }
)

const active = ref(false)
let outerTimer: ReturnType<typeof setTimeout> | null = null
let innerTimer: ReturnType<typeof setTimeout> | null = null

/** ripple 只画一个实心圆；ring 画三道同心圆环 */
const dotCount = computed(() => (props.variant === 'ring' ? 3 : 1))

function dotStyle(i: number) {
  if (props.variant === 'ring') {
    const s = 76
    return {
      width: `${s}rpx`,
      height: `${s}rpx`,
      marginLeft: `-${s / 2}rpx`,
      marginTop: `-${s / 2}rpx`,
      borderColor: props.color,
      animationDuration: `${props.duration}ms`,
      animationDelay: `${(i - 1) * 140}ms`
    }
  }
  return {
    background: props.color,
    animationDuration: `${props.duration}ms`
  }
}

function vibrate(): void {
  if (!props.haptic) return
  try {
    uni.vibrateShort({ type: 'light', fail: () => undefined } as any)
  } catch {
    /* H5 与未授权环境忽略 */
  }
}

function fire(): void {
  if (props.disabled) return
  vibrate()

  if (outerTimer) clearTimeout(outerTimer)
  if (innerTimer) clearTimeout(innerTimer)

  /* 先卸载再挂载，保证同一元素连点也能重播动画 */
  active.value = false
  outerTimer = setTimeout(() => {
    active.value = true
    innerTimer = setTimeout(() => {
      active.value = false
    }, props.duration)
  }, 16)
}

onUnmounted(() => {
  if (outerTimer) clearTimeout(outerTimer)
  if (innerTimer) clearTimeout(innerTimer)
})
</script>

<template>
  <view class="ripple-host" :style="{ borderRadius: radius }" @tap="fire">
    <slot />
    <template v-if="active">
      <view
        v-for="i in dotCount"
        :key="i"
        class="ripple-dot"
        :class="{ 'is-ring': variant === 'ring' }"
        :style="dotStyle(i)"
      />
    </template>
  </view>
</template>

<style scoped lang="scss">
.ripple-host {
  position: relative;
  overflow: hidden;
  display: flex;
}

/* 直径写死 640rpx 并靠负 margin 居中：宿主高度是 auto 时，
   百分比 height 无法解析（会退化成 0），涟漪就会「有节点但看不见」 */
.ripple-dot {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 640rpx;
  height: 640rpx;
  margin-left: -320rpx;
  margin-top: -320rpx;
  border-radius: 50%;
  pointer-events: none;
  animation-name: ripple-out;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
  transform: scale(0);
}

/* 环形波：只描边不填充，三道依次推开 */
.ripple-dot.is-ring {
  background: transparent;
  border: 3rpx solid;
  animation-name: ring-wave;
}

@keyframes ring-wave {
  0% { transform: scale(0.25); opacity: 0.9; }
  100% { transform: scale(1.7); opacity: 0; }
}

@keyframes ripple-out {
  0% {
    transform: scale(0);
    opacity: 0.8;
  }
  100% {
    transform: scale(1);
    opacity: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ripple-dot {
    animation-duration: 1ms !important;
    opacity: 0 !important;
  }
}
</style>
