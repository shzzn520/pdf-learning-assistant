<script setup>
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { reviewApi } from '../../api'

const filter = ref({})
const list = ref([])
const typeText = { single: '单选题', multiple: '多选题', boolean: '判断题', fill: '填空题' }

onLoad((options) => { if (options.documentId) filter.value.document_id = options.documentId })
onShow(() => load())

async function load() {
  try {
    const data = await reviewApi.mistakes(filter.value)
    list.value = data.mistakes || []
  } catch (e) { /* 已提示 */ }
}

function clearFilter() { filter.value = {}; load() }

function remove(recordId) {
  uni.showModal({
    title: '移除错题', content: '确定从错题本移除这条记录吗？',
    success: async (r) => {
      if (!r.confirm) return
      try {
        await reviewApi.removeMistake(recordId)
        uni.showToast({ title: '已移除', icon: 'success' })
        load()
      } catch (e) { /* 已提示 */ }
    }
  })
}

function practice(kpId, title) {
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${kpId}&title=${encodeURIComponent(title)}` })
}
</script>

<template>
  <view class="page stack">
    <view class="row between" style="padding: 4rpx 4rpx 0">
      <view class="row" style="gap: 10rpx">
        <text class="t-h2">错题本</text>
        <text class="badge badge-danger">{{ list.length }}</text>
      </view>
      <text v-if="filter.document_id" class="section-action" @tap="clearFilter">清除筛选</text>
    </view>

    <view v-for="m in list" :key="m.answer_record_id" class="mistake-card">
      <view class="row between">
        <text class="badge badge-neutral">{{ typeText[m.question_type] || m.question_type }}</text>
        <view class="row" style="gap: 8rpx">
          <wd-icon name="refresh" size="26rpx" color="#dc2626" />
          <text class="t-caption t-danger">错 {{ m.wrong_count }} 次</text>
        </view>
      </view>

      <text class="q-text">{{ m.question_text }}</text>

      <view class="answer-compare">
        <view class="ac-row">
          <view class="ac-dot wrong"><wd-icon name="close" size="22rpx" color="#dc2626" /></view>
          <text class="t-small t-secondary">你的答案：{{ m.user_answer }}</text>
        </view>
        <view class="ac-row">
          <view class="ac-dot right"><wd-icon name="check" size="22rpx" color="#059669" /></view>
          <text class="t-small t-secondary">正确答案：{{ m.correct_answer }}</text>
        </view>
      </view>

      <view class="row" style="gap: 16rpx; margin-top: 22rpx">
        <button class="btn btn-danger btn-sm" @tap="remove(m.answer_record_id)">移除</button>
        <button class="btn btn-primary btn-sm" @tap="practice(m.knowledge_point_id, m.knowledge_title)">重新练习</button>
      </view>
    </view>

    <view v-if="!list.length" class="empty">
      <wd-icon name="check-circle-filled" size="80rpx" color="#a7d9c9" />
      <text>太棒了，当前没有错题</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.mistake-card {
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-radius: $radius-lg;
  padding: 26rpx 28rpx;
  border-left: 6rpx solid $danger;
}
.q-text { display: block; font-size: $fs-body; line-height: 1.65; margin: 16rpx 0 18rpx; color: $text-main; }
.answer-compare {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  background: $bg-muted;
  border-radius: $radius-md;
  padding: 18rpx 20rpx;
}
.ac-row { display: flex; align-items: center; gap: 12rpx; }
.ac-dot {
  width: 34rpx;
  height: 34rpx;
  border-radius: $radius-pill;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.ac-dot.wrong { background: $danger-light; }
.ac-dot.right { background: $success-light; }
</style>
