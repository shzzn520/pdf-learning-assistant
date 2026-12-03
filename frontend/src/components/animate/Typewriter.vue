<!--
  Typewriter —— 打字机逐字输出
  每 speed 毫秒追加一个字，尾部有一个闪烁光标。适合「正在处理」这类短提示，
  不适合长文本（摘要那类 100 字以上的内容用它会显得拖沓）。
-->
<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  text: { type: String, default: '' },
  /** 每个字的间隔（ms） */
  speed: { type: Number, default: 70 },
  /** 开始前的等待（ms） */
  delay: { type: Number, default: 0 },
  /** 变化时重播 */
  trigger: { type: Number, default: 0 }
})

const shown = ref('')
const done = ref(false)
let timer = null
let startTimer = null

function stop() {
  if (timer) { clearInterval(timer); timer = null }
  if (startTimer) { clearTimeout(startTimer); startTimer = null }
}

function run() {
  stop()
  shown.value = ''
  done.value = false

  const go = () => {
    let i = 0
    timer = setInterval(() => {
      if (i >= props.text.length) {
        stop()
        done.value = true
        return
      }
      shown.value += props.text.charAt(i)
      i++
    }, props.speed)
  }

  if (props.delay > 0) startTimer = setTimeout(go, props.delay)
  else go()
}

onMounted(run)
watch(() => [props.text, props.trigger], run)
onBeforeUnmount(stop)
</script>

<template>
  <view class="typewriter">
    <text class="tw-text">{{ shown }}</text>
    <text v-if="!done" class="tw-caret">|</text>
  </view>
</template>

<style scoped lang="scss">
.typewriter {
  display: flex;
  align-items: center;
  min-height: 40rpx;
}

.tw-text {
  font-size: 26rpx;
  color: $text-secondary;
  line-height: 1.6;
}

/* 光标用细竖线 + 步进闪烁，模拟终端 */
.tw-caret {
  margin-left: 4rpx;
  font-size: 26rpx;
  color: $primary;
  animation: caret-blink 1s steps(1) infinite;
}

@keyframes caret-blink {
  0%, 50% { opacity: 1; }
  50.01%, 100% { opacity: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .tw-caret { animation: none; opacity: 0; }
}
</style>
