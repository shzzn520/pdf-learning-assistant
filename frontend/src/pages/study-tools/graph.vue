<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import { navigateWithSource } from '../../utils/nav'
import type { LearningGraph, LearningGraphNode } from '../../types/api'

const courseId = ref(0)
const graph = ref<LearningGraph | null>(null)
const loading = ref(true)

async function load(): Promise<void> {
  if (!courseId.value) return
  try {
    graph.value = await studyApi.graph(courseId.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  if (!courseId.value) {
    uni.showToast({ title: '缺少课程参数', icon: 'none' })
    return
  }
  load()
})

function nodeClass(node: LearningGraphNode): string {
  return `node-${node.type}`
}

function nodeName(type: LearningGraphNode['type']): string {
  return { course: '课程', document: '文档', section: '章节', knowledge: '知识点' }[type]
}

function openTutor(node: LearningGraphNode): void {
  if (!node.knowledge_point_id) return
  navigateWithSource('/pages/study-tools/tutor', {
    courseId: String(courseId.value),
    knowledgeId: String(node.knowledge_point_id)
  })
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="title">知识图谱</view>
      <view class="subtitle">课程内容按来源文档和章节展开，点知识点即可开始辅导。</view>
    </view>
    <view v-if="loading" class="card empty">正在整理课程结构…</view>
    <view v-else-if="!graph || graph.nodes.length <= 1" class="card empty">
      上传并解析课程文档后，知识结构会显示在这里。
    </view>
    <view v-else class="graph-list">
      <view
        v-for="node in graph.nodes"
        :key="node.id"
        class="graph-node"
        :class="nodeClass(node)"
        @tap="openTutor(node)"
      >
        <view class="node-rail">
          <view class="node-dot" />
          <view v-if="node.type !== 'knowledge'" class="node-line" />
        </view>
        <view class="node-content">
          <view class="node-meta">
            <text class="node-type">{{ nodeName(node.type) }}</text>
            <text v-if="node.knowledge_point_id" class="node-action">开始辅导 ›</text>
          </view>
          <view class="node-title">{{ node.label }}</view>
          <view v-if="node.page_start" class="node-pages">
            来源位置 {{ node.page_start }}{{ node.page_end && node.page_end !== node.page_start ? `–${node.page_end}` : '' }}
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 6rpx; }
.title { color: $text-main; font-size: 40rpx; font-weight: 700; }
.subtitle { margin-top: 8rpx; color: $text-secondary; font-size: 24rpx; line-height: 1.55; }
.graph-list { padding: 20rpx 24rpx; background: $bg-card; border: 1rpx solid $border-light; border-radius: $radius-lg; box-shadow: $shadow-card; }
.graph-node { display: flex; gap: 18rpx; min-height: 98rpx; }
.node-rail { width: 34rpx; display: flex; flex-direction: column; align-items: center; flex-shrink: 0; }
.node-dot { width: 20rpx; height: 20rpx; margin-top: 9rpx; border-radius: 50%; background: $primary; box-shadow: 0 0 0 7rpx #e0e7ff; }
.node-line { width: 2rpx; flex: 1; min-height: 50rpx; margin-top: 8rpx; background: #cbd5e1; }
.node-content { flex: 1; min-width: 0; padding: 2rpx 0 24rpx; border-bottom: 1rpx solid $border-light; }
.graph-node:last-child .node-content { border-bottom: 0; }
.node-document { padding-left: 20rpx; }
.node-section { padding-left: 40rpx; }
.node-knowledge { padding-left: 60rpx; }
.node-document .node-dot { width: 16rpx; height: 16rpx; background: #2563eb; box-shadow: 0 0 0 6rpx #dbeafe; }
.node-section .node-dot { width: 13rpx; height: 13rpx; background: #64748b; box-shadow: 0 0 0 5rpx #f1f5f9; }
.node-knowledge .node-dot { width: 13rpx; height: 13rpx; background: #4f46e5; box-shadow: 0 0 0 5rpx #e0e7ff; }
.node-meta { display: flex; justify-content: space-between; align-items: center; }
.node-type { color: $text-muted; font-size: 20rpx; }
.node-action { color: $primary; font-size: 21rpx; font-weight: 600; }
.node-title { margin-top: 5rpx; color: $text-main; font-size: 25rpx; font-weight: 600; line-height: 1.45; }
.node-pages { margin-top: 5rpx; color: $text-muted; font-size: 20rpx; }
</style>
