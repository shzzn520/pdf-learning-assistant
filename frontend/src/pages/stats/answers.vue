<!-- 今日答题详情：从首页「今日答题」统计卡进入，列出当天每道题的作答结果。 -->
<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { statsApi } from '../../api'
import { goBackFrom } from '../../utils/nav'
import type { AnswerDetails } from '../../types/api'

const from = ref('')
const date = ref('')
const data = ref<AnswerDetails | null>(null)
const loading = ref(true)

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await statsApi.answerDetails(date.value || undefined)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

function back(): void {
  goBackFrom(from.value)
}

onLoad((options: Record<string, string>) => {
  from.value = options.from || ''
  date.value = options.date || ''
  load()
})
</script>

<template>
  <view class="page stack">
    <view class="head row between">
      <text class="section-action" @tap="back">‹ 返回</text>
      <text class="title">答题详情</text>
      <text class="t-caption t-muted">{{ data?.date || '' }}</text>
    </view>

    <view class="card stats">
      <view class="stat">
        <text class="stat-num">{{ data?.total || 0 }}</text>
        <text class="stat-label">当日答题</text>
      </view>
      <view class="stat">
        <text class="stat-num">{{ data?.correct || 0 }}</text>
        <text class="stat-label">答对</text>
      </view>
      <view class="stat">
        <text class="stat-num">{{ Math.round((data?.correct_rate || 0) * 100) }}%</text>
        <text class="stat-label">当日正确率</text>
      </view>
    </view>

    <view v-if="loading" class="card empty">正在加载答题记录…</view>
    <view v-else-if="!data || !data.items.length" class="card empty">
      <text>这天还没有答题记录。</text>
    </view>
    <view v-else class="card card-flat list">
      <view v-for="item in data.items" :key="item.id" class="row-item">
        <view class="badge" :class="item.is_correct ? 'badge-success' : 'badge-danger'">
          {{ item.is_correct ? '对' : '错' }}
        </view>
        <view class="li-main">
          <view class="q">{{ item.question_text }}</view>
          <view class="meta">{{ item.course_name }} · {{ item.knowledge_title }}</view>
          <view class="meta">我的答案：{{ item.user_answer || '—' }}</view>
        </view>
        <text class="time t-caption t-faint">{{ (item.answered_at || '').slice(11, 16) }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }
.stats { display: flex; justify-content: space-around; }
.stat { display: flex; flex-direction: column; align-items: center; }
.stat-num { font-size: $fs-h2; font-weight: 700; color: $text-main; }
.stat-label { margin-top: 6rpx; font-size: $fs-caption; color: $text-muted; }
.list { padding: 0 $sp-3; }
/* 题目可能很长：主区必须可收缩（min-width:0），否则 nowrap 文本会把整行撑出屏幕 */
.row-item { display: flex; align-items: flex-start; gap: $sp-2; padding: $sp-3 0; border-bottom: 1rpx solid $border-light; }
.row-item:last-child { border-bottom: 0; }
.row-item .badge { flex-shrink: 0; margin-top: 2rpx; }
.li-main { flex: 1; min-width: 0; }
/* 题目与元信息一律换行显示，不再单行省略——题干被截断就没法核对答案了 */
.q {
  font-size: $fs-small;
  line-height: 1.5;
  color: $text-main;
  word-break: break-word;
  overflow-wrap: anywhere;
}
.meta {
  margin-top: 4rpx;
  font-size: $fs-caption;
  color: $text-muted;
  word-break: break-word;
  overflow-wrap: anywhere;
}
.time { flex-shrink: 0; margin-top: 2rpx; }
</style>
