<!--
  管理后台区块容器：统一「标题 + 计数 + 说明 + 右侧动作 + 内容」的卡片结构。

  所有列表、指标、表单都放进区块里，保证后台各页的留白、标题字号与分隔线一致。
-->
<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string
    /** 标题右侧的计数，如「128」；不传则不显示 */
    count?: string | number | null
    /** 标题下方的补充说明 */
    sub?: string
  }>(),
  {
    count: null,
    sub: ''
  }
)
</script>

<template>
  <view class="adm-section">
    <view class="adm-section-head">
      <view class="adm-section-heading">
        <text class="adm-section-title">{{ title }}</text>
        <text v-if="count !== null && count !== ''" class="adm-section-count">{{ count }}</text>
      </view>
      <view class="adm-section-actions">
        <text v-if="sub" class="adm-section-sub">{{ sub }}</text>
        <slot name="actions" />
      </view>
    </view>
    <view class="adm-section-body">
      <slot />
    </view>
  </view>
</template>
