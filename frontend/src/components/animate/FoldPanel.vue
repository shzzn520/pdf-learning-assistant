<!--
  FoldPanel —— 折叠展开面板
  标题行可点击，内容区用 max-height + opacity 过渡，避免内容「突然出现」。
  注意：max-height 需要一个足够大的上界，值过小会截断内容；这里默认 800rpx，
  知识点摘要这类长文本可通过 maxHeight 参数调大。
-->
<script setup>
import { ref } from 'vue'

const props = defineProps({
  title: { type: String, default: '' },
  /** 初始是否展开 */
  open: { type: Boolean, default: false },
  /** 展开后的高度上限（rpx） */
  maxHeight: { type: Number, default: 800 },
  /** 右侧的次要文字（如页码） */
  meta: { type: String, default: '' }
})

const expanded = ref(props.open)

function toggle() {
  expanded.value = !expanded.value
}
</script>

<template>
  <view class="fold">
    <view class="fold-head" @tap="toggle">
      <view class="fold-title-wrap">
        <text class="fold-title">{{ title }}</text>
        <text v-if="meta" class="fold-meta">{{ meta }}</text>
      </view>
      <text class="fold-arrow" :class="{ open: expanded }">▾</text>
    </view>
    <view
      class="fold-body"
      :class="{ open: expanded }"
      :style="{ maxHeight: expanded ? `${maxHeight}rpx` : '0rpx' }"
    >
      <view class="fold-inner">
        <slot />
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.fold {
  width: 100%;
}

.fold-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12rpx 0;
}

.fold-title-wrap {
  display: flex;
  align-items: baseline;
  flex: 1;
  min-width: 0;
}

.fold-title {
  font-size: 28rpx;
  font-weight: 600;
  color: $text-main;
  line-height: 1.4;
}

.fold-meta {
  margin-left: 12rpx;
  font-size: 22rpx;
  color: $text-muted;
  flex: none;
}

.fold-arrow {
  flex: none;
  margin-left: 12rpx;
  font-size: 24rpx;
  color: $text-muted;
  transition: transform $dur-fast $ease-out;
}

.fold-arrow.open {
  transform: rotate(180deg);
}

.fold-body {
  overflow: hidden;
  opacity: 0;
  transition: max-height $dur-base $ease-out, opacity $dur-fast ease;
}

.fold-body.open {
  opacity: 1;
}

.fold-inner {
  padding: 4rpx 0 12rpx;
}

@media (prefers-reduced-motion: reduce) {
  .fold-body { transition: none; }
  .fold-arrow { transition: none; }
}
</style>
