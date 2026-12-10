<!--
  管理后台状态块：把「加载中 / 出错 / 没数据」三种非正常态统一成一套表达。

  原先后台只有一行「正在加载…」和一行「暂无数据」，用户无法区分
  「数据本来就没有」与「筛选条件太窄」与「请求失败了」，
  这里用图标 + 主副文案 + 可选动作按钮把三种情况明确区分开。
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
    /** 骨架屏是否带副行（列表行通常有两行信息） */
    twoLine?: boolean
  }>(),
  {
    title: '',
    desc: '',
    actionText: '',
    rows: 4,
    twoLine: true
  }
)

const emit = defineEmits<{ (e: 'action'): void }>()

const icon = computed(() => {
  if (props.state === 'error') return 'wifi-error'
  return 'folder-open'
})

const rowIndexes = computed(() => Array.from({ length: props.rows }, (_, i) => i))
</script>

<template>
  <!-- 加载中：骨架屏占位，保持列表版式稳定，避免内容跳动 -->
  <view v-if="state === 'loading'" class="adm-rows">
    <view v-for="i in rowIndexes" :key="i" class="adm-skel-row">
      <view style="width: 62%"><view class="skeleton-line" /></view>
      <view v-if="twoLine" style="width: 38%"><view class="skeleton-line" /></view>
    </view>
  </view>

  <view v-else class="adm-state">
    <view class="adm-state-icon">
      <wd-icon :name="icon" size="44rpx" />
    </view>
    <text class="adm-state-title">{{ title || (state === 'error' ? '加载失败' : '暂无数据') }}</text>
    <text v-if="desc" class="adm-state-desc">{{ desc }}</text>
    <view v-if="actionText" class="btn btn-sm btn-secondary" @tap="emit('action')">{{ actionText }}</view>
  </view>
</template>
