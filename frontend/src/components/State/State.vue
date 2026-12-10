<!--
  用户端状态块：加载中 / 加载失败 / 暂无内容。

  为什么需要它：用户端原先 catch 后静默，初值又是 0，
  接口挂了会显示成「累计 0 次练习 · 正确率 0%」，看起来像数据被清空。
  这里把三种状态显式区分，失败时给出「重试」，而不是伪装成「真的是 0」。

  与 AdminState 的区别：后台版用 .adm-* 骨架样式，用户端沿用全局 .card/.empty，
  保证与页面卡片视觉语言一致，不额外引入一套皮肤。
-->
<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    state: 'loading' | 'error' | 'empty'
    title?: string
    desc?: string
    /** 动作按钮文案；为空则不显示按钮 */
    actionText?: string
    /** 骨架屏行数 */
    rows?: number
  }>(),
  {
    title: '',
    desc: '',
    actionText: '',
    rows: 3
  }
)

const emit = defineEmits<{ (e: 'action'): void }>()

const icon = computed(() => {
  if (props.state === 'error') return 'wifi-error'
  return 'folder-open'
})

const iconColor = computed(() => (props.state === 'error' ? '#fca5a5' : '#dfe3ee'))

const titleText = computed(() => {
  if (props.title) return props.title
  return props.state === 'error' ? '加载失败' : '暂无内容'
})

/** 骨架行宽度按 80/60/90 循环，避免每行等宽显得像占位方块 */
const skeletonWidths = ['80%', '60%', '90%', '70%']
const rowIndexes = computed(() => Array.from({ length: props.rows }, (_, i) => i))
</script>

<template>
  <view v-if="state === 'loading'" class="card state-skeleton">
    <view
      v-for="i in rowIndexes"
      :key="i"
      class="skeleton-line"
      :style="{ width: skeletonWidths[i % skeletonWidths.length] }"
    />
  </view>

  <view v-else class="card empty">
    <wd-icon :name="icon" size="72rpx" :color="iconColor" />
    <text class="empty-title">{{ titleText }}</text>
    <text v-if="desc">{{ desc }}</text>
    <button v-if="actionText" class="btn btn-ghost btn-sm" @tap="emit('action')">{{ actionText }}</button>
  </view>
</template>

<style scoped lang="scss">
.state-skeleton {
  padding: $sp-4;
}
/* 最后一行不留下多余的底部间距 */
.state-skeleton .skeleton-line:last-child {
  margin-bottom: 0;
}
</style>
