<!--
  FadeIn —— 方向性淡入滑动容器
  移植自 React Bits FadeContent（真实源码：docs/react-bits-source/FadeContent/FadeContent.jsx）
  保留其 effect 参数（autoAlpha 0→1、方向位移、blur、delay）与缓动 cubic-bezier(0.22,1,0.36,1)。
  用纯 CSS animation 重写，关键：class 本身不设初始透明、不设 animation-fill-mode，
  元素默认始终可见；动画只是入场增强，即使动画未播放/被打断，内容也不会永久透明（优雅降级）。
-->
<script setup>
const props = defineProps({
  distance: { type: Number, default: 28 }, // rpx 位移
  duration: { type: Number, default: 620 }, // ms
  delay: { type: Number, default: 0 }, // ms
  direction: { type: String, default: 'up' }, // up | down | left | right
  blur: { type: Number, default: 0 } // px
})
const axis = props.direction === 'left' || props.direction === 'right' ? 'X' : 'Y'
const sign = props.direction === 'down' || props.direction === 'right' ? -1 : 1
const from = `translate${axis}(${sign * props.distance}rpx)`
</script>

<template>
  <view
    class="rb-fadein"
    :style="{
      '--rb-from': from,
      '--rb-blur': blur ? `blur(${blur}px)` : 'blur(0px)',
      animationDuration: `${duration}ms`,
      animationDelay: `${delay}ms`
    }"
  >
    <slot />
  </view>
</template>

<style scoped>
.rb-fadein {
  /* 默认态即可见；animation 不设 fill-mode，播完/未播均回到此态 */
  animation-name: rb-fadein-in;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  will-change: opacity, transform;
}
@keyframes rb-fadein-in {
  0% { opacity: 0; filter: var(--rb-blur); transform: var(--rb-from); }
  100% { opacity: 1; filter: blur(0px); transform: translate(0, 0); }
}
</style>
