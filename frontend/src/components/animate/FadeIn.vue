<!--
  FadeIn —— 方向性淡入滑动容器
  移植自 React Bits FadeContent（真实源码：docs/react-bits-source/FadeContent/FadeContent.jsx）
  保留其 effect 参数（autoAlpha 0→1、方向位移、delay）与缓动 cubic-bezier(0.22,1,0.36,1)。

  实现说明（v6）：回到纯 CSS animation，但**位移距离直接写死在 keyframes 里**。
  踩过的两个坑：
  ① 小程序 WXSS 的 @keyframes 不解析 var()，`transform: var(--rb-from)` 整条被丢弃，
     位移完全失效（表现为「没有动画」）；
  ② 用 transition 驱动时，首帧渲染与 style 切换可能被合并进同一次 setData，
     过渡不触发、直接跳到终态，同样看不到动画。
  现在用 class 区分方向 + keyframes 固定 40rpx，`animation-fill-mode: both` 让 delay
  期间就停在 0% 态（真正逐块入场）；并在 prefers-reduced-motion 下强制回到可见态，
  避免动画被系统关闭时内容永久透明。
-->
<script setup>
import { ref, watch, onMounted } from 'vue'

const props = defineProps({
  duration: { type: Number, default: 1400 }, // ms
  delay: { type: Number, default: 0 }, // ms
  direction: { type: String, default: 'up' }, // up | down | left | right
  /** 页面 onShow 计数：变化时重建节点，让入场动画随每次进入页面重播 */
  trigger: { type: Number, default: 0 }
})

/** 通过 :key 重建节点，CSS 动画会重新从 0% 播放 */
const runId = ref(0)

/** 个人中心「入场动效」开关（本地偏好）。关闭时直接呈现终态，不播动画 */
const motionOff = ref(uni.getStorageSync('pref_motion') === false)

watch(
  () => props.trigger,
  () => {
    runId.value++
    motionOff.value = uni.getStorageSync('pref_motion') === false
  }
)

/** 临时诊断标记：确认页面加载的是最新产物（v6），验证后应删除 */
let bootLogged = false
onMounted(() => {
  if (bootLogged) return
  bootLogged = true
  console.log('[FadeIn] v6 动画组件已加载，单块时长 1400ms')
})
</script>

<template>
  <view
    :key="runId"
    :class="['rb-fadein', `dir-${direction}`, { 'no-motion': motionOff }]"
    :style="{ animationDuration: `${duration}ms`, animationDelay: `${delay}ms` }"
  >
    <slot />
  </view>
</template>

<style scoped lang="scss">
.rb-fadein {
  animation-name: rb-in-up;
  animation-duration: 1400ms;
  animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
  animation-fill-mode: both;
  will-change: transform, opacity;
}

.dir-up { animation-name: rb-in-up; }
.dir-down { animation-name: rb-in-down; }
.dir-left { animation-name: rb-in-left; }
.dir-right { animation-name: rb-in-right; }

@keyframes rb-in-up {
  0% { opacity: 0; transform: translateY(48rpx); }
  100% { opacity: 1; transform: translateY(0); }
}
@keyframes rb-in-down {
  0% { opacity: 0; transform: translateY(-48rpx); }
  100% { opacity: 1; transform: translateY(0); }
}
@keyframes rb-in-left {
  0% { opacity: 0; transform: translateX(56rpx); }
  100% { opacity: 1; transform: translateX(0); }
}
@keyframes rb-in-right {
  0% { opacity: 0; transform: translateX(-56rpx); }
  100% { opacity: 1; transform: translateX(0); }
}

/* 用户手动关闭入场动效 */
.no-motion {
  animation: none !important;
  opacity: 1 !important;
  transform: none !important;
}

/* 系统关闭动画时，必须回到可见态，否则 both 会把它锁在 0% 帧 */
@media (prefers-reduced-motion: reduce) {
  .rb-fadein {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
}
</style>
