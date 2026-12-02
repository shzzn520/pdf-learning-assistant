<!--
  CountUp —— 数字滚动计数动画
  移植自 React Bits CountUp（真实源码：docs/react-bits-source/CountUp/CountUp.jsx）
  原版依赖 motion/react 且 roll 模式依赖 DOM 剪裁，小程序不可直接运行；
  此处保留其 easing 公式（expo / spring / easeOut）、duration/delay/前后缀/千分位逻辑，
  用 Vue3 重写为 count 模式。帧调度经 utils/raf 适配——小程序逻辑层没有
  requestAnimationFrame，直调会抛 TypeError。roll 模式因依赖 DOM 未移植。
-->
<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { raf, caf } from '../../utils/raf'

const props = defineProps({
  to: { type: Number, default: 0 },
  from: { type: Number, default: 0 },
  duration: { type: Number, default: 2.4 }, // 秒（演示节奏：放慢便于看清滚动过程）
  delay: { type: Number, default: 0 }, // 秒
  separator: { type: String, default: '' },
  prefix: { type: String, default: '' },
  suffix: { type: String, default: '' },
  decimals: { type: Number, default: -1 }, // -1 自动推断
  easing: { type: String, default: 'expo' }, // expo | easeOut | spring | linear
  /** 页面 onShow 计数：变化时重新计数（tabBar 页不重新挂载，否则只在首次进入时滚动） */
  trigger: { type: Number, default: 0 }
})

const display = ref('')

// ==== easing 公式（源自 CountUp.jsx EASINGS / makeSpring）====
const clamp01 = v => Math.min(1, Math.max(0, v))
const makeSpring = overshoot => {
  const log = Math.log(Math.min(0.5, Math.max(0.001, overshoot)))
  const zeta = -log / Math.sqrt(Math.PI * Math.PI + log * log)
  const damped = Math.PI / 0.52
  const natural = damped / Math.sqrt(1 - zeta * zeta)
  const raw = t => 1 - Math.exp(-zeta * natural * t) * (Math.cos(damped * t) + ((zeta * natural) / damped) * Math.sin(damped * t))
  const residual = 1 - raw(1)
  return t => (t >= 1 ? 1 : raw(t) + residual * t * t * t)
}
const EASINGS = {
  linear: t => t,
  expo: t => (t >= 1 ? 1 : (1 - Math.pow(2, -10 * t)) / (1 - Math.pow(2, -10))),
  easeOut: t => 1 - Math.pow(1 - t, 4), // cubic-bezier(0.33,1,0.68,1) 的等效近似
  spring: makeSpring(0.06)
}

function decimalsOf(n) {
  const s = String(n)
  if (s.includes('.')) {
    const d = s.split('.')[1]
    if (parseInt(d) !== 0) return d.length
  }
  return 0
}
function format(v) {
  const dp = props.decimals >= 0 ? props.decimals : Math.max(decimalsOf(props.from), decimalsOf(props.to))
  const fixed = Math.abs(v).toFixed(dp)
  const parts = fixed.split('.')
  let int = parts[0]
  if (props.separator) int = int.replace(/\B(?=(\d{3})+(?!\d))/g, props.separator)
  const frac = parts[1] ? '.' + parts[1] : ''
  return props.prefix + (v < 0 ? '-' : '') + int + frac + props.suffix
}

let rafId = null
let timerId = null
function clear() {
  if (rafId) { caf(rafId); rafId = null }
  if (timerId) { clearTimeout(timerId); timerId = null }
}
function run() {
  clear()
  const ease = EASINGS[props.easing] || EASINGS.expo
  const total = Math.max(0, props.duration) * 1000
  const wait = Math.max(0, props.delay) * 1000
  const a = props.from
  const b = props.to
  display.value = format(a)
  const start = () => {
    const startedAt = Date.now()
    const frame = () => {
      const p = total > 0 ? clamp01((Date.now() - startedAt) / total) : 1
      display.value = format(a + (b - a) * ease(p))
      if (p < 1) rafId = raf(frame)
    }
    rafId = raf(frame)
  }
  if (wait > 0) timerId = setTimeout(start, wait)
  else start()
}

onMounted(run)
watch(() => props.to, run)
watch(() => props.from, run)
watch(() => props.trigger, run)
onBeforeUnmount(clear)
</script>

<template>
  <text class="rb-countup"><slot :value="display">{{ display }}</slot></text>
</template>

<style scoped lang="scss">
.rb-countup { font-variant-numeric: tabular-nums; }
</style>
