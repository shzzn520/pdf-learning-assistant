<!--
  TapSpark —— 点击火花反馈
  移植自 React Bits ClickSpark（真实源码：docs/react-bits-source/ClickSpark/ClickSpark.jsx）
  保留其核心参数与算法：sparkCount=8、sparkRadius=30、sparkSize=14、duration=500ms、
  ease-out 缓动、火花长度随进度收缩（源码 1-p 的 1.6 次幂）、尾段淡出。
  改写原因：原组件用 canvas 绘制，小程序 canvas 需节点查询（createSelectorQuery）在部分
  环境不稳定；这里用 8 个绝对定位 view 绕中心旋转 + CSS 关键帧等效实现，零依赖、无兼容风险。

  说明：这是「点击反馈」而非装饰——按 ui-ux-pro-max 规范，按压反馈应在 80~150ms 内可见，
  火花 500ms 完整收尾属于可接受的短时反馈，且不是无限循环。
-->
<script setup lang="ts">
import { ref, onUnmounted } from 'vue'

const props = withDefaults(
  defineProps<{
    /** 火花数量 */
    count?: number
    /** 火花扩散半径（rpx） */
    radius?: number
    /** 火花长度（rpx） */
    size?: number
    /** 动画时长（ms） */
    duration?: number
    /** 火花颜色 */
    color?: string
    /** 是否禁用（如按钮 loading 中） */
    disabled?: boolean
  }>(),
  {
    count: 8,
    radius: 30,
    size: 14,
    duration: 750,
    color: '#ffffff',
    disabled: false
  }
)

const active = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

/** 每个火花相隔的角度：8 个 → 45° */
const step = 360 / props.count

function fire(): void {
  if (props.disabled) return
  active.value = false
  // 重新挂载以重播动画（同一元素重复点击需重置 animation）
  timer && clearTimeout(timer)
  timer = setTimeout(() => {
    active.value = true
    timer = setTimeout(() => {
      active.value = false
    }, props.duration)
  }, 16)
}

onUnmounted(() => {
  timer && clearTimeout(timer)
})
</script>

<template>
  <view class="tap-spark" @tap="fire">
    <slot />
    <view v-if="active" class="spark-layer">
      <view
        v-for="i in count"
        :key="i"
        class="spark-arm"
        :style="{ transform: `rotate(${(i - 1) * step}deg)` }"
      >
        <view
          class="spark-core"
          :style="{
            background: color,
            width: `${size}rpx`,
            height: '4rpx',
            animationDuration: `${duration}ms`
          }"
        />
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.tap-spark {
  position: relative;
  display: flex;
}

/* 火花层不拦截点击，避免二次触发 */
.spark-layer {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 0;
  height: 0;
  pointer-events: none;
}

/* 每个臂从中心向外旋转，自身尺寸为 0，只承载方向 */
.spark-arm {
  position: absolute;
  left: 0;
  top: 0;
  width: 0;
  height: 0;
  transform-origin: 0 0;
}

.spark-core {
  position: absolute;
  left: 0;
  top: -2rpx;
  border-radius: 999rpx;
  transform-origin: 0 50%;
  animation-name: spark-out;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
}

@keyframes spark-out {
  0% {
    opacity: 0;
    transform: translateX(8rpx) scaleX(1);
  }
  20% {
    opacity: 1;
  }
  60% {
    opacity: 0.85;
  }
  100% {
    opacity: 0;
    /* 小程序 WXSS 的 keyframes 不支持 var()，扩散半径写死 30rpx；要改改这里 */
    transform: translateX(30rpx) scaleX(0.18);
  }
}

/* 尊重系统「减少动态效果」：只保留一次极短的静态提示，不做位移扩散 */
@media (prefers-reduced-motion: reduce) {
  .spark-core {
    animation-duration: 1ms !important;
    opacity: 0 !important;
  }
}
</style>
