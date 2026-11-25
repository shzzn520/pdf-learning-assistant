<!--
  RevealText —— 文字模糊渐显
  移植自 React Bits BlurText（真实源码：docs/react-bits-source/BlurText/BlurText.jsx）
  保留核心参数：缓动 cubic-bezier(0.22,1,0.36,1)、blur(10→0)、opacity 0→1、逐字 stagger(delay)。
  用纯 CSS animation 重写，class 不设初始透明、不设 fill-mode：文字默认清晰可见，
  动画仅入场增强，即使动画未播放也不会永久模糊/透明（优雅降级）。
-->
<script setup>
import { computed } from 'vue'

const props = defineProps({
  text: { type: String, default: '' },
  delay: { type: Number, default: 60 }, // 每字/词间隔 ms（源自 stagger）
  duration: { type: Number, default: 520 }, // ms
  blur: { type: Number, default: 10 }, // px
  by: { type: String, default: 'word' } // word | char
})

const pieces = computed(() => {
  if (props.by === 'char') return Array.from(props.text)
  return props.text.match(/[\u4e00-\u9fa5]|[^\s\u4e00-\u9fa5]+\s*|\s+/g) || []
})

function style(i) {
  return {
    '--rb-blur-from': `${props.blur}px`,
    animationDelay: `${i * props.delay}ms`,
    animationDuration: `${props.duration}ms`
  }
}
</script>

<template>
  <text class="rb-reveal">
    <text v-for="(p, i) in pieces" :key="i" class="rb-reveal-piece" :style="style(i)">{{ p === ' ' ? '\u00a0' : p }}</text>
  </text>
</template>

<style scoped>
.rb-reveal { display: inline; }
.rb-reveal-piece {
  display: inline-block;
  /* 默认态清晰可见；animation 不设 fill-mode */
  animation-name: rb-reveal-in;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  will-change: transform, opacity, filter;
}
@keyframes rb-reveal-in {
  0% { opacity: 0; filter: blur(var(--rb-blur-from)); transform: translateY(16rpx) scale(1.06); }
  100% { opacity: 1; filter: blur(0px); transform: translateY(0) scale(1); }
}
</style>
