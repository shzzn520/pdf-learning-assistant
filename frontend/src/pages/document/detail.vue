<script setup>
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { knowledgeApi, questionApi } from '../../api'

const documentId = ref(null)
const summary = ref('')
const points = ref([])
const asking = ref(null) // 当前提问的知识点 id
const questionText = ref('')
const answer = ref(null)

onLoad((options) => {
  documentId.value = options.id
  load()
})

async function load() {
  try {
    const data = await knowledgeApi.list(documentId.value)
    summary.value = data.summary || ''
    points.value = data.knowledge_points || []
  } catch (e) { /* 已提示 */ }
}

async function toggleFav(kp) {
  try {
    const r = await knowledgeApi.favorite(kp.id, !kp.favorited)
    kp.favorited = r.favorited
    uni.showToast({ title: r.favorited ? '已收藏' : '已取消收藏', icon: 'none' })
  } catch (e) { /* 已提示 */ }
}

async function generate(kp, count = 10) {
  uni.showLoading({ title: 'AI 出题中…' })
  try {
    await questionApi.generate(kp.id, {
      count, difficulty: 'medium', types: ['single', 'multiple', 'boolean', 'fill']
    })
    uni.hideLoading()
    uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${kp.id}&title=${encodeURIComponent(kp.title)}` })
  } catch (e) { uni.hideLoading() }
}

function openAsk(kp) {
  asking.value = kp.id
  questionText.value = ''
  answer.value = null
}

async function doAsk() {
  if (!questionText.value.trim()) return
  uni.showLoading({ title: '思考中' })
  try {
    answer.value = await knowledgeApi.ask(asking.value, questionText.value.trim())
  } catch (e) { /* 已提示 */ }
  uni.hideLoading()
}

function goMistakes() { uni.navigateTo({ url: `/pages/mistakes/index?documentId=${documentId.value}` }) }
</script>

<template>
  <view class="page stack">
    <!-- 摘要 -->
    <view class="summary-card">
      <view class="row" style="gap: 12rpx; margin-bottom: 14rpx">
        <wd-icon name="file" size="32rpx" color="#0f766e" />
        <text class="t-title">文档摘要</text>
      </view>
      <text class="summary-text">{{ summary || '暂无摘要' }}</text>
    </view>

    <!-- 知识点 -->
    <view class="row between" style="padding: 4rpx 4rpx 0">
      <text class="section-title">知识点（{{ points.length }}）</text>
      <view class="row" style="gap: 6rpx" @tap="goMistakes">
        <wd-icon name="error-circle" size="28rpx" color="#0f766e" />
        <text class="section-action" style="padding: 0">查看错题</text>
      </view>
    </view>

    <view v-for="kp in points" :key="kp.id" class="kp-card">
      <view class="row between">
        <text class="t-title flex-1">{{ kp.title }}</text>
        <view class="star-hit" @tap="toggleFav(kp)">
          <wd-icon :name="kp.favorited ? 'star-on' : 'star'" size="42rpx"
                   :color="kp.favorited ? '#d97706' : '#c3d2d1'" />
        </view>
      </view>

      <view class="row" style="gap: 8rpx; margin-top: 12rpx" v-if="kp.page_start">
        <text class="badge">
          <wd-icon name="file-pdf" size="22rpx" color="#0f766e" />
          P{{ kp.page_start }}<text v-if="kp.page_end && kp.page_end !== kp.page_start">–{{ kp.page_end }}</text>
        </text>
      </view>

      <text class="kp-summary">{{ kp.summary || kp.content }}</text>

      <view class="row" style="gap: 16rpx; margin-top: 22rpx">
        <button class="btn btn-secondary btn-sm" @tap="generate(kp, 10)">生成题目</button>
        <button class="btn btn-ghost btn-sm" @tap="openAsk(kp)">提问</button>
      </view>

      <!-- 内嵌提问 -->
      <view v-if="asking === kp.id" class="ask-box">
        <wd-input v-model="questionText" placeholder="输入你的问题，例如：这个概念怎么理解？" />
        <button class="btn btn-primary btn-sm" style="margin-top: 16rpx" @tap="doAsk">发送提问</button>

        <view v-if="answer" class="answer">
          <view class="row" style="gap: 8rpx; margin-bottom: 8rpx">
            <wd-icon name="chat" size="28rpx" color="#0f766e" />
            <text class="t-semi" style="font-size: 26rpx">AI 回答</text>
          </view>
          <text class="answer-text">{{ answer.answer }}</text>
          <view class="row wrap" style="gap: 8rpx; margin-top: 14rpx" v-if="answer.sources?.length">
            <text class="t-caption t-muted">来源：</text>
            <text class="badge" v-for="(s, i) in answer.sources" :key="i">
              P{{ s.page_start }}<text v-if="s.page_end !== s.page_start">–{{ s.page_end }}</text>
            </text>
          </view>
        </view>
      </view>
    </view>

    <view v-if="!points.length" class="empty">
      <wd-icon name="books" size="72rpx" color="#c3d2d1" />
      <text>暂无知识点，文档可能解析失败或仍在处理</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
.summary-card {
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-left: 6rpx solid $primary;
  border-radius: $radius-lg;
  padding: 26rpx 28rpx;
}
.summary-text { font-size: $fs-body; line-height: 1.75; color: $text-secondary; }
.kp-card {
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-radius: $radius-lg;
  padding: 28rpx;
}
.star-hit {
  width: 64rpx;
  height: 64rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-left: 12rpx;
}
.kp-summary {
  display: block;
  margin-top: 14rpx;
  font-size: $fs-small;
  line-height: 1.65;
  color: $text-muted;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
}
.ask-box {
  margin-top: 22rpx;
  padding: 22rpx;
  background: $bg-muted;
  border-radius: $radius-md;
}
.answer {
  margin-top: 18rpx;
  padding: 22rpx;
  background: $bg-card;
  border-radius: $radius-md;
  border: 1rpx solid $border-light;
}
.answer-text { font-size: $fs-small; line-height: 1.7; color: $text-secondary; }
</style>
