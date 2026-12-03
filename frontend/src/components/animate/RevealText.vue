<!--
  RevealText —— 文字模糊渐显
  移植自 React Bits BlurText（真实源码：docs/react-bits-source/BlurText/BlurText.jsx）
  保留核心参数：缓动 cubic-bezier(0.22,1,0.36,1)、blur(10→0)、opacity 0→1、逐字 stagger(delay)。
  用纯 CSS animation 重写，class 不设初始透明、不设 fill-mode：文字默认清晰可见，
  动画仅入场增强，即使动画未播放也不会永久模糊/透明（优雅降级）。
-->
<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  text: { type: String, default: '' },
  delay: { type: Number, default: 110 }, // 每字/词间隔 ms（源自 stagger，演示节奏放慢）
  duration: { type: Number, default: 720 }, // ms
  blur: { type: Number, default: 10 }, // px
  by: { type: String, default: 'word' }, // word | char
  /** 页面 onShow 计数：变化时重建节点，让逐字动画重播 */
  trigger: { type: Number, default: 0 }
})

/** 通过 :key 重建根节点来重启 CSS 动画 */
const runId = ref(0)
watch(
  () => props.trigger,
  () => { runId.value++ }
)

const pieces = computed(() => {
  if (props.by === 'char') return Array.from(props.text)
  return props.text.match(/[\u4e00-\u9fa5]|[^\s\u4e00-\u9fa5]+\s*|\s+/g) || []
})

function style(i) {
  return {
    animationDelay: `${i * props.delay}ms`,
    animationDuration: `${props.duration}ms`
  }
}

/**
 * 逐字/词渲染时 piece 是 inline-block，行内空格会被浏览器裁掉，
 * 导致「PDF 智能学习助手」渲染成「PDF智能学习助手」。
 * 这里把普通空格换成不换行空格，保证间距不丢。
 */
function display(piece) {
  return String(piece || '').replace(/ /g, '\u00a0')
}
</script>

<template>
  <text :key="runId" class="rb-reveal">
    <text v-for="(p, i) in pieces" :key="i" class="rb-reveal-piece" :style="style(i)">{{ display(p) }}</text>
  </text>
</template>

<style scoped lang="scss">
.rb-reveal { display: inline; }
.rb-reveal-piece {
  display: inline-block;
  /* both：delay 期间停在 0% 帧，逐字才会「从无到有」；结束保持终态 */
  animation-name: rb-reveal-in;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
  will-change: transform, opacity, filter;
}
@keyframes rb-reveal-in {
  /* 小程序 WXSS 的 keyframes 不支持 var()，数值写死；需要调整改这里 */
  0% { opacity: 0; filter: blur(10px); transform: translateY(24rpx) scale(1.06); }
  100% { opacity: 1; filter: blur(0px); transform: translateY(0) scale(1); }
}
/* 系统关闭动画时必须回到可见态，否则 both 会把它锁在 0% 帧 */
@media (prefers-reduced-motion: reduce) {
  .rb-reveal-piece {
    animation: none !important;
    opacity: 1 !important;
    filter: none !important;
    transform: none !important;
  }
}
</style>
