<!-- 思维导图：课程→文档→章节→知识点的可验证归属树，不推断先修关系。 -->
<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import MindMapNode from '../../components/MindMapNode.vue'
import type { MindMapResult } from '../../types/api'

const courseId = ref(0)
const courseName = ref('')
const mindmap = ref<MindMapResult | null>(null)
const loading = ref(true)

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  if (!courseId.value) {
    uni.showToast({ title: '缺少课程参数', icon: 'none' })
    return
  }
  studyApi.mindmap(courseId.value).then((data) => {
    mindmap.value = data
    courseName.value = data.root.label
  }).catch(() => {
    /* 请求层已提示 */
  }).finally(() => {
    loading.value = false
  })
})
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="intro-title">{{ courseName || '思维导图' }}</view>
      <view class="intro-copy">沿课程、文档、章节与知识点逐层展开；仅展示资料中可验证的归属关系。</view>
    </view>

    <view v-if="loading" class="card empty">正在生成思维导图…</view>
    <view v-else-if="mindmap" class="card">
      <MindMapNode :node="mindmap.root" />
    </view>
    <view v-else class="card empty">暂无可展示的知识结构，请先上传并解析文档。</view>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 24rpx; }
</style>
