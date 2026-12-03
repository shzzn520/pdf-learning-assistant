<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import type { Flashcard, FlashcardList, FlashcardRating } from '../../types/api'
import { pageRange } from '../../utils/format'

const courseId = ref(0)
const data = ref<FlashcardList | null>(null)
const loading = ref(true)
const busy = ref(false)
const flipped = ref(false)
const activeCard = computed<Flashcard | null>(() =>
  data.value?.cards.find((card) => card.due) || null
)
const dueRemaining = computed(() => data.value?.due_count || 0)

async function load(): Promise<void> {
  if (!courseId.value) return
  loading.value = true
  try {
    data.value = await studyApi.flashcards(courseId.value)
    flipped.value = false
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
onShow(() => {
  if (courseId.value && data.value) load()
})

async function rate(rating: FlashcardRating): Promise<void> {
  if (!activeCard.value || busy.value) return
  busy.value = true
  try {
    await studyApi.reviewFlashcard(activeCard.value.id, rating)
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <view class="page stack">
    <view class="intro row between">
      <view>
        <view class="title">记忆卡片</view>
        <view class="subtitle">先回想，再翻面核对</view>
      </view>
      <view class="queue-count">
        <text class="queue-num">{{ dueRemaining }}</text>
        <text class="queue-label">待复习</text>
      </view>
    </view>

    <view v-if="loading && !data" class="card empty">正在准备卡片…</view>
    <template v-else-if="activeCard">
      <view class="card source">
        <text class="badge">{{ activeCard.title }}</text>
        <text class="source-page">{{ pageRange(activeCard.page_start, activeCard.page_end) }}</text>
      </view>
      <view class="flashcard" :class="{ flipped }" @tap="flipped = !flipped">
        <view class="face-label">{{ flipped ? '参考内容' : '试着回想' }}</view>
        <view class="face-copy">{{ flipped ? activeCard.back : activeCard.front }}</view>
        <view class="face-hint">{{ flipped ? '轻触卡片收起' : '轻触卡片查看参考内容' }}</view>
      </view>
      <view class="rate-title">你记得怎么样？</view>
      <view class="rating-row">
        <button class="rate-btn again" :disabled="!flipped || busy" @tap="rate('again')">
          <text class="rate-name">再练一次</text><text class="rate-time">10 分钟后</text>
        </button>
        <button class="rate-btn hard" :disabled="!flipped || busy" @tap="rate('hard')">
          <text class="rate-name">有点难</text><text class="rate-time">明天再看</text>
        </button>
        <button class="rate-btn good" :disabled="!flipped || busy" @tap="rate('good')">
          <text class="rate-name">记住了</text><text class="rate-time">按计划复习</text>
        </button>
        <button class="rate-btn easy" :disabled="!flipped || busy" @tap="rate('easy')">
          <text class="rate-name">很熟悉</text><text class="rate-time">延长间隔</text>
        </button>
      </view>
    </template>
    <view v-else-if="data?.total" class="card finished">
      <view class="finished-mark"><wd-icon name="check-circle-filled" size="58rpx" color="#0f766e" /></view>
      <view class="finished-title">今天的卡片复习完成</view>
      <view class="finished-copy">课程中共有 {{ data.total }} 张卡片，稍后到期的卡片会在下一轮出现。</view>
      <button class="btn btn-secondary btn-block mt16" @tap="load">刷新卡片</button>
    </view>
    <view v-else class="card empty">
      <view class="finished-title">还没有可用卡片</view>
      <view class="finished-copy">为课程上传并解析文档后，系统会根据知识点生成卡片。</view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 10rpx; }
.title { color: $text-main; font-size: 40rpx; font-weight: 700; }
.subtitle { margin-top: 6rpx; color: $text-muted; font-size: 24rpx; }
.queue-count { min-width: 100rpx; display: flex; flex-direction: column; align-items: flex-end; }
.queue-num { color: $primary; font-size: 44rpx; font-weight: 700; line-height: 1; }
.queue-label { margin-top: 6rpx; color: $text-muted; font-size: 22rpx; }
.source { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.source-page { color: $text-muted; font-size: 22rpx; flex-shrink: 0; }
.flashcard {
  min-height: 480rpx; padding: 40rpx 34rpx; display: flex; flex-direction: column;
  justify-content: center; align-items: center; text-align: center;
  border: 1rpx solid #99f6e4; border-radius: 28rpx; background: #ecfdf5;
  box-shadow: 0 12rpx 24rpx rgba(15, 118, 110, 0.1);
}
.flashcard.flipped { border-color: #bfdbfe; background: #eff6ff; }
.face-label { color: $primary; font-size: 24rpx; font-weight: 600; }
.face-copy { margin-top: 34rpx; color: $text-main; font-size: 34rpx; font-weight: 600; line-height: 1.65; white-space: pre-wrap; }
.face-hint { margin-top: 36rpx; color: $text-muted; font-size: 21rpx; }
.rate-title { color: $text-secondary; font-size: 25rpx; font-weight: 600; margin: 4rpx 2rpx -4rpx; }
.rating-row { display: grid; grid-template-columns: 1fr 1fr; gap: 14rpx; }
.rate-btn {
  min-height: 92rpx; display: flex; flex-direction: column; align-items: flex-start;
  justify-content: center; padding: 12rpx 20rpx; border-radius: $radius-md; text-align: left;
  border: 1rpx solid $border-light; background: $bg-card;
}
.rate-btn::after { border: 0; }
.rate-btn:disabled { opacity: .42; }
.rate-name { color: $text-main; font-size: 25rpx; font-weight: 600; }
.rate-time { margin-top: 4rpx; color: $text-muted; font-size: 20rpx; }
.again { border-color: #fecaca; }
.hard { border-color: #fed7aa; }
.good { border-color: #a7f3d0; }
.easy { border-color: #bfdbfe; }
.finished { padding: 44rpx 34rpx; text-align: center; }
.finished-mark { margin-bottom: 20rpx; }
.finished-title { color: $text-main; font-size: 30rpx; font-weight: 700; }
.finished-copy { margin-top: 12rpx; color: $text-secondary; font-size: 24rpx; line-height: 1.6; }
</style>
