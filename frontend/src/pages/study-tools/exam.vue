<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { studyApi } from '../../api'
import type { Difficulty, MockExam, MockExamQuestion, QuestionType } from '../../types/api'
import { difficultyText, typeText } from '../../utils/format'

const courseId = ref(0)
const mode = ref<'config' | 'exam' | 'result'>('config')
const exam = ref<MockExam | null>(null)
const starting = ref(false)
const restoring = ref(false)
const submitting = ref(false)
const count = ref(10)
const duration = ref(30)
const difficulty = ref<Difficulty>('medium')
const types = ref<QuestionType[]>(['single', 'multiple', 'boolean', 'fill', 'essay'])
const answers = ref<Record<number, string>>({})
const secondsLeft = ref(0)
let timer: ReturnType<typeof setInterval> | null = null

const currentStatus = computed(() => exam.value?.status || 'in_progress')
const timeText = computed(() => {
  const mins = Math.floor(secondsLeft.value / 60).toString().padStart(2, '0')
  const secs = (secondsLeft.value % 60).toString().padStart(2, '0')
  return `${mins}:${secs}`
})
const answeredCount = computed(() =>
  Object.values(answers.value).filter((answer) => answer.trim()).length
)

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  if (!courseId.value) {
    uni.showToast({ title: '缺少课程参数', icon: 'none' })
    return
  }
  restoreExam()
})
onUnmounted(stopTimer)

function storageKey(): string {
  return `active_mock_exam_${courseId.value}`
}

function persistExam(): void {
  if (!exam.value) return
  try {
    uni.setStorageSync(storageKey(), {
      exam_id: exam.value.id,
      answers: answers.value
    })
  } catch (e) {
    uni.showToast({ title: '本地暂存失败，离开页面后答案可能丢失', icon: 'none' })
  }
}

function clearStoredExam(): void {
  try {
    uni.removeStorageSync(storageKey())
  } catch (e) {
    /* 本地缓存清理失败不影响已提交成绩 */
  }
}

async function restoreExam(): Promise<void> {
  let saved: { exam_id?: number; answers?: Record<number, string> } | null = null
  try {
    saved = uni.getStorageSync(storageKey()) || null
  } catch (e) {
    return
  }
  if (!saved?.exam_id) return
  restoring.value = true
  try {
    const restored = await studyApi.exam(saved.exam_id)
    if (restored.course_id !== courseId.value) {
      clearStoredExam()
      return
    }
    exam.value = restored
    answers.value = saved.answers || {}
    if (restored.status === 'in_progress') {
      mode.value = 'exam'
      persistExam()
      setTimer(restored)
    } else {
      mode.value = 'result'
      clearStoredExam()
    }
  } catch (e) {
    /* 网络不可用时保留本地答案，之后可再次尝试恢复 */
  } finally {
    restoring.value = false
  }
}

function stopTimer(): void {
  if (timer) clearInterval(timer)
  timer = null
}

function toggleType(value: QuestionType): void {
  const index = types.value.indexOf(value)
  if (index >= 0) {
    if (types.value.length === 1) {
      uni.showToast({ title: '至少保留一种题型', icon: 'none' })
      return
    }
    types.value.splice(index, 1)
  } else {
    types.value.push(value)
  }
}

function setTimer(item: MockExam): void {
  stopTimer()
  const started = Date.parse(item.started_at.endsWith('Z') ? item.started_at : `${item.started_at}Z`)
  const deadline = started + item.duration_minutes * 60 * 1000
  const tick = () => {
    secondsLeft.value = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
    if (secondsLeft.value <= 0) submit(true)
  }
  tick()
  if (secondsLeft.value > 0) timer = setInterval(tick, 1000)
}

async function startExam(): Promise<void> {
  if (!courseId.value || starting.value || restoring.value) return
  starting.value = true
  try {
    exam.value = await studyApi.createExam(courseId.value, {
      count: count.value,
      duration_minutes: duration.value,
      difficulty: difficulty.value,
      types: types.value
    })
    answers.value = {}
    mode.value = 'exam'
    persistExam()
    setTimer(exam.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    starting.value = false
  }
}

function answerOf(question: MockExamQuestion): string {
  return answers.value[question.id] || ''
}

function choose(question: MockExamQuestion, optionIndex: number): void {
  const key = 'ABCDEFGH'[optionIndex]
  if (question.question_type === 'multiple') {
    const current = answerOf(question).split(',').filter(Boolean)
    const next = current.includes(key) ? current.filter((value) => value !== key) : [...current, key]
    answers.value[question.id] = next.sort().join(',')
  } else if (question.question_type === 'boolean') {
    answers.value[question.id] = question.options[optionIndex]
  } else {
    answers.value[question.id] = key
  }
  persistExam()
}

function isChosen(question: MockExamQuestion, optionIndex: number): boolean {
  const answer = answerOf(question)
  if (question.question_type === 'multiple') return answer.split(',').includes('ABCDEFGH'[optionIndex])
  if (question.question_type === 'boolean') return answer === question.options[optionIndex]
  return answer === 'ABCDEFGH'[optionIndex]
}

function confirmSubmit(): void {
  if (submitting.value || !exam.value) return
  uni.showModal({
    title: '提交本场考试？',
    content: `已作答 ${answeredCount.value} / ${exam.value.total_count} 题，未作答题目将按错误计分。`,
    confirmText: '提交',
    success: (result) => {
      if (result.confirm) submit(false)
    }
  })
}

async function submit(timedOut: boolean): Promise<void> {
  if (!exam.value || submitting.value || mode.value !== 'exam') return
  submitting.value = true
  stopTimer()
  try {
    exam.value = await studyApi.submitExam(
      exam.value.id,
      exam.value.questions.map((question) => ({
        question_id: question.id,
        answer: answerOf(question)
      }))
    )
    mode.value = 'result'
    clearStoredExam()
    if (timedOut) uni.showToast({ title: '时间到，已自动交卷', icon: 'none' })
  } catch (e) {
    /* 请求层已提示 */
    if (mode.value === 'exam' && secondsLeft.value > 0) setTimer(exam.value)
  } finally {
    submitting.value = false
  }
}

function restart(): void {
  stopTimer()
  exam.value = null
  mode.value = 'config'
}
</script>

<template>
  <view class="page stack">
    <template v-if="mode === 'config'">
      <view class="intro">
        <view class="title">限时模拟考</view>
        <view class="subtitle">题目来自当前课程知识点，交卷后自动判分并加入学习记录。</view>
      </view>
      <view class="card config-card">
        <view class="group-title">题量</view>
        <view class="choices">
          <view v-for="n in [5, 10, 15]" :key="n" class="chip" :class="{ active: count === n }" @tap="count = n">{{ n }} 题</view>
        </view>
        <view class="group-title mt">考试时长</view>
        <view class="choices">
          <view v-for="n in [15, 30, 45]" :key="n" class="chip" :class="{ active: duration === n }" @tap="duration = n">{{ n }} 分钟</view>
        </view>
        <view class="group-title mt">难度</view>
        <view class="choices">
          <view v-for="item in [{ value: 'easy', label: '简单' }, { value: 'medium', label: '中等' }, { value: 'hard', label: '困难' }]" :key="item.value" class="chip" :class="{ active: difficulty === item.value }" @tap="difficulty = item.value">{{ item.label }}</view>
        </view>
        <view class="group-title mt">题型</view>
        <view class="choices">
          <view v-for="item in [{ value: 'single', label: '单选' }, { value: 'multiple', label: '多选' }, { value: 'boolean', label: '判断' }, { value: 'fill', label: '填空' }, { value: 'essay', label: '简答' }]" :key="item.value" class="chip" :class="{ active: types.includes(item.value) }" @tap="toggleType(item.value)">{{ item.label }}</view>
        </view>
        <button class="btn btn-primary btn-block mt24" :disabled="starting || restoring" @tap="startExam">
          {{ restoring ? '正在恢复考试…' : (starting ? '正在生成试题…' : '开始考试') }}
        </button>
      </view>
    </template>

    <template v-else-if="mode === 'exam' && exam">
      <view class="exam-toolbar">
        <view class="timer" :class="{ urgent: secondsLeft <= 60 }">
          <wd-icon name="clock" size="30rpx" :color="secondsLeft <= 60 ? '#dc2626' : '#4f46e5'" />
          <text>{{ timeText }}</text>
        </view>
        <text class="answered">{{ answeredCount }} / {{ exam.total_count }} 已作答</text>
      </view>
      <view v-for="(question, qIndex) in exam.questions" :key="question.id" class="card question-card">
        <view class="q-meta">
          <text class="badge">第 {{ qIndex + 1 }} 题</text>
          <text class="badge badge-neutral">{{ typeText(question.question_type) }}</text>
          <text class="badge badge-neutral">{{ difficultyText(question.difficulty) }}</text>
        </view>
        <view class="q-title">{{ question.question_text }}</view>
        <view v-if="question.question_type !== 'fill' && question.question_type !== 'essay'" class="options">
          <view
            v-for="(option, optionIndex) in question.options"
            :key="optionIndex"
            class="option"
            :class="{ selected: isChosen(question, optionIndex) }"
            @tap="choose(question, optionIndex)"
          >
            <view class="option-key">{{ question.question_type === 'boolean' ? (optionIndex === 0 ? '对' : '错') : 'ABCDEFGH'[optionIndex] }}</view>
            <text class="option-text">{{ option }}</text>
          </view>
        </view>
        <!-- 填空：单行输入 -->
        <input
          v-else-if="question.question_type === 'fill'"
          class="field answer-field"
          :value="answerOf(question)"
          maxlength="200"
          placeholder="请输入答案"
          placeholder-class="field-ph"
          @input="answers[question.id] = $event.detail.value; persistExam()"
        />
        <!-- 简答：多行输入，保留空格与换行，长答案可另起一行继续书写 -->
        <textarea
          v-else
          class="field answer-field essay-field"
          :value="answerOf(question)"
          maxlength="2000"
          placeholder="请在空格内填写答案，可根据需要换行；答案较长时可另起一行继续书写"
          placeholder-class="field-ph"
          auto-height
          @input="answers[question.id] = $event.detail.value; persistExam()"
        />
      </view>
      <button class="btn btn-primary btn-block" :disabled="submitting" @tap="confirmSubmit">{{ submitting ? '正在判分…' : '提交试卷' }}</button>
      <view class="hint">离开页面不会停止计时，返回后剩余时间会继续计算。</view>
    </template>

    <template v-else-if="mode === 'result' && exam">
      <view class="result-card">
        <view class="result-label">{{ currentStatus === 'timed_out' ? '考试超时 · 成绩已保存' : '考试完成' }}</view>
        <view class="result-score">{{ exam.score ?? 0 }}<text>分</text></view>
        <view class="result-sub">{{ exam.correct_count || 0 }} / {{ exam.total_count }} 题正确</view>
      </view>
      <view class="section-head"><text class="section-title">答题解析</text></view>
      <view v-for="(question, qIndex) in exam.questions" :key="question.id" class="card review-card">
        <view class="q-meta">
          <text class="badge" :class="question.is_correct ? 'badge-success' : 'badge-danger'">{{ question.is_correct ? '回答正确' : '需要复习' }}</text>
          <text class="badge badge-neutral">第 {{ qIndex + 1 }} 题</text>
        </view>
        <view class="q-title">{{ question.question_text }}</view>
        <view class="answer-line"><text class="answer-label">你的答案</text>{{ question.user_answer || '未作答' }}</view>
        <view class="answer-line"><text class="answer-label">参考答案</text>{{ question.answer_text || '—' }}</view>
        <view v-if="question.explanation" class="explanation">{{ question.explanation }}</view>
      </view>
      <button class="btn btn-primary btn-block" @tap="restart">再考一次</button>
    </template>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 6rpx; }
.title { color: $text-main; font-size: 40rpx; font-weight: 700; }
.subtitle { margin-top: 8rpx; color: $text-secondary; font-size: 24rpx; line-height: 1.55; }
.config-card { padding: 30rpx 26rpx; }
.group-title { color: $text-main; font-size: 25rpx; font-weight: 600; }
.choices { display: flex; flex-wrap: wrap; gap: 12rpx; margin-top: 16rpx; }
.chip { min-height: 62rpx; padding: 0 22rpx; display: flex; align-items: center; border: 1rpx solid $border-light; border-radius: 999rpx; color: $text-secondary; font-size: 23rpx; background: $bg-card; }
.chip.active { color: $primary; background: $primary-light; border-color: $primary; font-weight: 600; }
.mt { margin-top: 30rpx; }
.mt24 { margin-top: 24rpx; }
.exam-toolbar { display: flex; align-items: center; justify-content: space-between; padding: 6rpx 2rpx; }
.timer { display: flex; align-items: center; gap: 10rpx; color: $primary; font-size: 32rpx; font-weight: 700; }
.timer.urgent { color: #dc2626; }
.answered { color: $text-secondary; font-size: 23rpx; }
.question-card { padding: 28rpx; }
.q-meta { display: flex; flex-wrap: wrap; gap: 10rpx; }
.q-title { margin-top: 22rpx; color: $text-main; font-size: 28rpx; font-weight: 600; line-height: 1.6; white-space: pre-wrap; }
.options { display: flex; flex-direction: column; gap: 12rpx; margin-top: 22rpx; }
.option { min-height: 78rpx; display: flex; align-items: center; gap: 14rpx; padding: 10rpx 16rpx; border: 1rpx solid $border-light; border-radius: $radius-md; }
.option.selected { border-color: $primary; background: $primary-light; }
.option-key { width: 42rpx; height: 42rpx; flex-shrink: 0; display: flex; align-items: center; justify-content: center; border-radius: 50%; background: $bg-muted; color: $text-secondary; font-size: 20rpx; font-weight: 600; }
.option.selected .option-key { background: $primary; color: #fff; }
.option-text { flex: 1; color: $text-main; font-size: 23rpx; line-height: 1.5; }
.answer-field { width: 100%; min-height: 120rpx; box-sizing: border-box; margin-top: 20rpx; padding: 20rpx; background: #f8fafc; border-radius: $radius-md; }
/* 简答题：多行文本域，显式保留空格与换行，最小高度保证长答案可读 */
.essay-field { min-height: 220rpx; line-height: 1.65; white-space: pre-wrap; word-break: break-word; }
.hint { color: $text-muted; text-align: center; font-size: 21rpx; }
.result-card { padding: 38rpx 28rpx; text-align: center; color: #fff; border-radius: $radius-lg; background: $primary; box-shadow: 0 10rpx 22rpx rgba(15, 118, 110, .18); }
.result-label { color: rgba(255,255,255,.82); font-size: 23rpx; }
.result-score { margin-top: 8rpx; font-size: 88rpx; font-weight: 700; line-height: 1.1; }
.result-score text { margin-left: 6rpx; font-size: 30rpx; }
.result-sub { margin-top: 8rpx; color: rgba(255,255,255,.85); font-size: 23rpx; }
.review-card { padding: 26rpx; }
.answer-line { margin-top: 18rpx; color: $text-secondary; font-size: 23rpx; line-height: 1.55; white-space: pre-wrap; }
.answer-label { display: block; margin-bottom: 4rpx; color: $text-muted; font-size: 20rpx; }
.explanation { margin-top: 18rpx; padding: 18rpx; border-radius: $radius-sm; background: #f1f5f9; color: $text-secondary; font-size: 22rpx; line-height: 1.6; }
</style>
