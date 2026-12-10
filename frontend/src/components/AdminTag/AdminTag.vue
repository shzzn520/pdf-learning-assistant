<!--
  管理后台语义徽标：把「状态词 + 颜色」固定成一套映射。

  后台原先直接展示后端原始值（uploaded / parsed / pending / exam…），
  中英混排且没有颜色语义，扫读时无法快速定位异常项。
  这里统一由 utils/adminFormat 的元信息驱动，保证同一状态在任何页面长得一样。
-->
<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    text: string
    tone?: 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'accent'
    icon?: string
  }>(),
  {
    tone: 'primary',
    icon: ''
  }
)

const TONE_CLASS: Record<string, string> = {
  neutral: 'badge badge-neutral',
  primary: 'badge',
  success: 'badge badge-success',
  warning: 'badge badge-warning',
  danger: 'badge badge-danger',
  accent: 'badge badge-accent'
}

const cls = computed(() => TONE_CLASS[props.tone] || TONE_CLASS.primary)
</script>

<template>
  <text :class="cls">
    <wd-icon v-if="icon" :name="icon" size="22rpx" />
    {{ text }}
  </text>
</template>
