<!-- 思维导图节点：递归渲染归属树，点击知识点可进入练习。 -->
<script setup lang="ts">
import { ref } from 'vue'
import type { MindMapNode } from '../types/api'

const props = defineProps<{ node: MindMapNode; depth?: number }>()
const depth = props.depth ?? 0
const expanded = ref(depth < 2)   // 默认展开课程与文档层，章节层按需展开

// 图标统一用项目已验证可用的 wot-design-uni 名称，避免小程序端图标缺失
const TYPE_META: Record<string, { icon: string; color: string }> = {
  course: { icon: 'share', color: '#0f766e' },
  document: { icon: 'file', color: '#2563eb' },
  section: { icon: 'file', color: '#b45309' },
  knowledge: { icon: 'edit', color: '#7c3aed' }
}

function meta(type: string) {
  return TYPE_META[type] || TYPE_META.section
}

function toggle(): void {
  expanded.value = !expanded.value
}

function openKnowledge(): void {
  if (props.node.type !== 'knowledge' || !props.node.knowledge_point_id) return
  const id = props.node.knowledge_point_id
  const title = encodeURIComponent(props.node.label)
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${id}&title=${title}` })
}
</script>

<template>
  <view class="node-wrap" :style="{ marginLeft: depth * 20 + 'rpx' }">
    <view class="node-row" @tap="node.children?.length ? toggle() : openKnowledge()">
      <wd-icon :name="meta(node.type).icon" size="30rpx" :color="meta(node.type).color" />
      <text class="node-label">{{ node.label }}</text>
      <text v-if="node.children?.length" class="node-count">{{ expanded ? '−' : '+' }}</text>
      <text v-else-if="node.page_start" class="node-page">第 {{ node.page_start }} 页</text>
    </view>
    <view v-if="expanded && node.children?.length" class="node-children">
      <MindMapNode
        v-for="child in node.children"
        :key="child.id"
        :node="child"
        :depth="depth + 1"
      />
    </view>
  </view>
</template>

<style scoped lang="scss">
.node-row {
  display: flex; align-items: center; gap: 12rpx; min-height: 72rpx;
  padding: 12rpx 16rpx; margin: 8rpx 0; border-radius: 14rpx;
  background: rgba(15, 118, 110, 0.05);
}
.node-label { flex: 1; font-size: 26rpx; color: $text-main; }
.node-count { font-size: 28rpx; color: $primary; }
.node-page { font-size: 20rpx; color: $text-muted; }
.node-children { padding-left: 12rpx; border-left: 2rpx solid rgba(15, 118, 110, 0.15); }
</style>
