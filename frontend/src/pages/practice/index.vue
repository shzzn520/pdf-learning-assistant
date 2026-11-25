<script setup>
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { questionApi } from '../../api'
import FadeIn from '../../components/animate/FadeIn.vue'

const knowledgeId = ref(null)
const title = ref('')
const mode = ref('config') // config | answering | result
const questions = ref([])
const index = ref(0)
const selected = ref('')
const result = ref(null)
const config = ref({ count: 10, difficulty: 'medium', types: ['single'] })
const typeOptions = [
  { label: '单选', value: 'single' }, { label: '多选', value: 'multiple' },
  { label: '判断', value: 'boolean' }, { label: '填空', value: 'fill' }
]
const difficultyText = { easy: '简单', medium: '中等', hard: '困难' }
const typeText = { single: '单选题', multiple: '多选题', boolean: '判断题', fill: '填空题' }

onLoad((options) => {
  knowledgeId.value = options.knowledgeId
  title.value = decodeURIComponent(options.title || '智能练习')
  if (!knowledgeId.value) {
    uni.showToast({ title: '请从文档详情选择知识点', icon: 'none' })
  }
})

function toggleType(v) {
  const arr = config.value.types
  const i = arr.indexOf(v)
  if (i >= 0) arr.splice(i, 1)
  else arr.push(v)
}

async function start() {
  if (!config.value.types.length) {
    uni.showToast({ title: '请至少选择一种题型', icon: 'none' })
    return
  }
  uni.showLoading({ title: '生成题目中' })
  try {
    const data = await questionApi.generate(knowledgeId.value, config.value)
    questions.value = data.questions || []
    index.value = 0
    mode.value = questions.value.length ? 'answering' : 'result'
    if (!questions.value.length) uni.showToast({ title: '未生成题目', icon: 'none' })
  } catch (e) { /* 已提示 */ }
  uni.hideLoading()
}

const current = () => questions.value[index.value]

async function submit() {
  if (!selected.value.trim()) return
  try {
    result.value = await questionApi.answer(current().id, selected.value.trim())
    mode.value = 'result'
  } catch (e) { /* 已提示 */ }
}

function next() {
  selected.value = ''
  result.value = null
  if (index.value + 1 < questions.value.length) {
    index.value += 1
    mode.value = 'answering'
  } else {
    uni.showToast({ title: '练习完成', icon: 'success' })
    uni.navigateBack()
  }
}

function retryWrong() {
  selected.value = ''
  result.value = null
  mode.value = 'answering'
}
</script>

<template>
  <view class="page stack">
    <!-- 知识点标题 -->
    <view class="title-card">
      <view class="icon-box icon-box-lg"><wd-icon name="play-circle" size="44rpx" color="#0f766e" /></view>
      <view class="flex-1">
        <view class="t-caption t-muted">智能练习</view>
        <view class="t-h2 ellipsis">{{ title }}</view>
      </view>
    </view>

    <!-- 配置 -->
    <view v-if="mode === 'config'" class="card">
      <view class="section-title" style="margin-bottom: 24rpx">练习配置</view>

      <view class="row between cfg-row">
        <view>
          <view class="t-body t-semi">题目数量</view>
          <view class="t-caption t-muted">1–50 题</view>
        </view>
        <wd-input-number v-model="config.count" :min="1" :max="50" />
      </view>

      <view class="cfg-row">
        <view class="t-body t-semi" style="margin-bottom: 14rpx">难度</view>
        <view class="row wrap" style="gap: 16rpx">
          <view v-for="d in ['easy','medium','hard']" :key="d" class="chip"
                :class="{ active: config.difficulty === d }" @tap="config.difficulty = d">
            {{ difficultyText[d] }}
          </view>
        </view>
      </view>

      <view class="cfg-row">
        <view class="row between" style="margin-bottom: 14rpx">
          <text class="t-body t-semi">题型</text>
          <text class="t-caption t-muted">可多选</text>
        </view>
        <view class="row wrap" style="gap: 16rpx">
          <view v-for="t in typeOptions" :key="t.value" class="chip"
                :class="{ active: config.types.includes(t.value) }" @tap="toggleType(t.value)">
            {{ t.label }}
          </view>
        </view>
      </view>

      <button class="btn btn-primary btn-block" style="margin-top: 36rpx" @tap="start">开始练习</button>
    </view>

    <!-- 答题 -->
    <view v-else-if="mode === 'answering'" class="card">
      <view class="row between" style="margin-bottom: 16rpx">
        <text class="t-caption t-muted">第 {{ index + 1 }} / {{ questions.length }} 题</text>
        <text class="badge">{{ typeText[current().question_type] || current().question_type }}</text>
      </view>
      <!-- 进度条 -->
      <view class="progress">
        <view class="progress-fill" :style="{ width: ((index + 1) / questions.length * 100) + '%' }" />
      </view>

      <text class="question">{{ current().question_text }}</text>

      <view v-if="current().options?.length" class="options">
        <view v-for="(opt, i) in current().options" :key="i" class="option"
              :class="{ picked: selected === opt }" @tap="selected = opt">
          <view class="opt-letter">{{ 'ABCDEFGH'[i] }}</view>
          <text class="opt-text flex-1">{{ opt }}</text>
          <wd-icon v-if="selected === opt" name="check-circle-filled" size="36rpx" color="#0f766e" />
        </view>
      </view>
      <view v-else class="surface-muted">
        <wd-input v-model="selected" placeholder="输入答案（判断题填 true / false）" />
      </view>

      <button class="btn btn-primary btn-block" style="margin-top: 36rpx" @tap="submit">提交答案</button>
    </view>

    <!-- 结果 -->
    <view v-else class="card">
      <FadeIn :distance="40" :duration="480" :delay="0">
        <view class="result-hero" :class="result?.is_correct ? 'ok' : 'no'">
          <wd-icon :name="result?.is_correct ? 'check-circle-filled' : 'error-circle'" size="88rpx"
                   :color="result?.is_correct ? '#059669' : '#dc2626'" />
          <text class="result-title" :class="result?.is_correct ? 't-success' : 't-danger'">
            {{ result?.is_correct ? '回答正确' : '回答错误' }}
          </text>
        </view>
      </FadeIn>

      <view class="answer-row">
        <text class="t-caption t-muted">正确答案</text>
        <text class="t-title t-primary">{{ result?.correct_answer }}</text>
      </view>

      <view class="explain-box">
        <view class="row" style="gap: 8rpx; margin-bottom: 10rpx">
          <wd-icon name="file" size="28rpx" color="#64748b" />
          <text class="t-small t-semi t-secondary">答案解析</text>
        </view>
        <text class="explain-text">{{ result?.explanation || '暂无解析' }}</text>
      </view>

      <button class="btn btn-primary btn-block" style="margin-top: 32rpx" @tap="next">下一题</button>
      <button v-if="!result?.is_correct" class="btn btn-ghost btn-block" style="margin-top: 16rpx" @tap="retryWrong">
        再答一次
      </button>
    </view>
  </view>
</template>

<style scoped lang="scss">
.title-card {
  display: flex;
  align-items: center;
  gap: 20rpx;
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-radius: $radius-lg;
  padding: 24rpx 28rpx;
}
.cfg-row { padding: 24rpx 0; border-bottom: 1rpx solid $border-light; }
.cfg-row:last-of-type { border-bottom: none; }

.progress {
  height: 10rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  overflow: hidden;
  margin-bottom: 28rpx;
}
.progress-fill {
  height: 100%;
  border-radius: $radius-pill;
  background: $primary;
  transition: width 0.25s ease;
}

.question { display: block; font-size: $fs-title; line-height: 1.65; font-weight: 600; margin: 8rpx 0 28rpx; }

.options { display: flex; flex-direction: column; gap: 16rpx; }
.option {
  display: flex;
  align-items: center;
  gap: 18rpx;
  padding: 24rpx;
  border: 2rpx solid $border;
  border-radius: $radius-md;
  background: $bg-card;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.option.picked { border-color: $primary; background: $primary-lighter; }
.opt-letter {
  width: 52rpx;
  height: 52rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  color: $text-secondary;
  font-size: $fs-small;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.option.picked .opt-letter { background: $primary; color: #ffffff; }
.opt-text { font-size: $fs-body; color: $text-main; }

.result-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12rpx;
  padding: 24rpx 0 32rpx;
}
.result-title { font-size: $fs-h1; font-weight: 700; }
.answer-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 22rpx 24rpx;
  background: $primary-lighter;
  border-radius: $radius-md;
}
.explain-box {
  margin-top: 20rpx;
  padding: 24rpx;
  background: $bg-muted;
  border-radius: $radius-md;
}
.explain-text { font-size: $fs-small; line-height: 1.7; color: $text-secondary; }
</style>
