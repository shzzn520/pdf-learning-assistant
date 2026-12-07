<!--
  LoadingRing —— 环形旋转指示器
  只保留顶边着色，匀速旋转，用于加载态与按钮提交中的占位。
  比三点跳动更「安静」，适合出现在文字旁边（如「加载中」）。
-->
<script setup lang="ts">
withDefaults(
  defineProps<{
    /** 直径（rpx） */
    size?: number
    /** 线条粗细（rpx） */
    thickness?: number
    /** 是否反色（用于深色按钮上的小圈） */
    inverse?: boolean
  }>(),
  {
    size: 40,
    thickness: 4,
    inverse: false
  }
)
</script>

<template>
  <view
    class="ring"
    :class="{ inverse }"
    :style="{
      width: `${size}rpx`,
      height: `${size}rpx`,
      borderWidth: `${thickness}rpx`
    }"
  />
</template>

<style scoped lang="scss">
.ring {
  border-style: solid;
  border-color: $border;
  border-top-color: $primary;
  border-radius: 50%;
  animation: ring-spin 0.8s linear infinite;
  box-sizing: border-box;
  flex: none;
}

.ring.inverse {
  border-color: rgba(255, 255, 255, 0.35);
  border-top-color: #ffffff;
}

@keyframes ring-spin {
  to { transform: rotate(360deg); }
}

@media (prefers-reduced-motion: reduce) {
  .ring { animation-duration: 2s; }
}
</style>
