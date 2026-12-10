<!-- 练习页（spec 3 练习页）：配置题量/难度/题型 → 逐题作答 → 展示对错、正确答案与解析并保存记录。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { questionApi } from '../../api'
import { difficultyText, typeText } from '../../utils/format'
import type { AnswerResult, Difficulty, Question, QuestionType } from '../../types/api'
import CountUp from '../../components/animate/CountUp.vue'
import FadeIn from '../../components/animate/FadeIn.vue'
import TapRipple from '../../components/animate/TapRipple.vue'
import StateBlock from '../../components/State/State.vue'

const knowledgeId = ref(null)
const kpTitle = ref('')

const mode = ref('config') // config | quiz | summary
const config = ref<{ count: number; difficulty: Difficulty; types: QuestionType[] }>({
  count: 10,
  difficulty: 'medium',
  types: ['single', 'multiple']
})
const countOptions = [5, 10, 15, 20]
const difficultyOptions = [
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' }
]
const typeOptions = [
  { value: 'single', label: '单选' },
  { value: 'multiple', label: '多选' },
  { value: 'boolean', label: '判断' },
  { value: 'fill', label: '填空' },
  { value: 'essay', label: '简答' }
]

const questions = ref<Question[]>([])
const index = ref(0)
const picked = ref<number[]>([]) // 单选/判断：单个下标；多选：下标数组
const fillText = ref('')
const feedback = ref<AnswerResult | null>(null)
const submitting = ref(false)
const starting = ref(false)
const correctCount = ref(0)
const answeredCount = ref(0)

/** 已持久化的题目集（后端 questions 表，退出不丢）：配置页展示并支持继续练习 */
const existing = ref<Question[]>([])
const existingLoading = ref(false)
/** 已生成题目拉取失败：失败时不能显示「全部已答完」，否则像题目被清空 */
const existingError = ref('')
/** 当前答题轮次是否为「继续练习」（区别于新生成的一组） */
const resuming = ref(false)

const existingTotal = computed(() => existing.value.length)
const existingAnswered = computed(() => existing.value.filter((q) => q.answered).length)
const existingUnanswered = computed(() => existingTotal.value - existingAnswered.value)
/** 第一道未答题的下标；全部答完返回 -1 */
const firstUnansweredIndex = computed(() => {
  const at = existing.value.findIndex((q) => !q.answered)
  return at
})

const current = computed(() => questions.value[index.value] || null)
const type = computed(() => current.value?.question_type || 'single')
const options = computed(() => current.value?.options || [])
const isMultiple = computed(() => type.value === 'multiple')
/** 填空与简答均为文本输入作答 */
const isFill = computed(() => type.value === 'fill' || type.value === 'essay')
/** 简答题需要多行书写、保留空格与换行，单独用 textarea；填空仍用单行 input */
const isEssay = computed(() => type.value === 'essay')
const progress = computed(() =>
  questions.value.length ? Math.round(((index.value + (feedback.value ? 1 : 0)) / questions.value.length) * 100) : 0
)
const accuracy = computed(() =>
  answeredCount.value ? Math.round((correctCount.value / answeredCount.value) * 100) : 0
)

/**
 * 选项视图：把字母、选中态、对错态在 JS 侧算好，
 * 模板只做取值，避免把复杂表达式塞进小程序模板。
 */
const optionViews = computed(() =>
  options.value.map((text, i) => {
    const selected = picked.value.indexOf(i) >= 0
    let state = ''
    if (feedback.value && selected) state = feedback.value.is_correct ? 'correct' : 'wrong'
    return {
      index: i,
      key: type.value === 'boolean' ? (i === 0 ? '对' : '错') : 'ABCDEFGH'[i],
      text,
      selected,
      state
    }
  })
)

onLoad((options_: Record<string, string>) => {
  knowledgeId.value = Number(options_.knowledgeId)
  kpTitle.value = decodeURIComponent(options_.title || '知识点')
  if (!knowledgeId.value) {
    uni.showToast({ title: '请从文档详情选择知识点', icon: 'none' })
    return
  }
  void loadExisting()
})

/** 拉取该知识点已持久化的题目与当前用户作答状态（题目退出后不丢失）。 */
async function loadExisting(): Promise<void> {
  if (!knowledgeId.value) return
  existingLoading.value = true
  existingError.value = ''
  try {
    existing.value = (await questionApi.list(knowledgeId.value)) || []
  } catch (e) {
    // 保持 existing 原值，并显式提示失败，避免把「没取到」当成「还没有题目」
    existingError.value = '已生成的题目没能加载出来，可重试或直接开始练习'
  } finally {
    existingLoading.value = false
  }
}

function toggleType(value: QuestionType): void {
  const list = config.value.types
  const at = list.indexOf(value)
  if (at >= 0) {
    if (list.length === 1) {
      uni.showToast({ title: '至少保留一种题型', icon: 'none' })
      return
    }
    list.splice(at, 1)
  } else {
    list.push(value)
  }
}

async function start(): Promise<void> {
  if (!knowledgeId.value) return
  starting.value = true
  try {
    const data = await questionApi.generate(knowledgeId.value, {
      count: config.value.count,
      difficulty: config.value.difficulty,
      types: config.value.types
    })
    const list = data.questions || []
    if (!list.length) {
      uni.showToast({ title: '没有生成题目，请调整配置再试', icon: 'none' })
      return
    }
    questions.value = list
    index.value = 0
    correctCount.value = 0
    answeredCount.value = 0
    resuming.value = false
    resetAnswer()
    mode.value = 'quiz'
    // 告知来源构成，让“真题优先、AI 补足”的规则对用户可见
    const breakdown = data.source_breakdown
    if (breakdown && (breakdown.exam || breakdown.ai)) {
      const parts: string[] = []
      if (breakdown.exam) parts.push(`真题 ${breakdown.exam}`)
      if (breakdown.ai) parts.push(`AI ${breakdown.ai}`)
      uni.showToast({ title: parts.join(' + '), icon: 'none' })
    }
    // 新生成的题目并入已有题目集，恢复卡片保持最新
    void loadExisting()
  } catch (e) {
    /* 已提示 */
  } finally {
    starting.value = false
  }
}

/** 继续练习：载入已持久化的题目，从第一道未答题开始；答过的题保留上次对错标记。 */
function resume(): void {
  if (!existingUnanswered.value) return
  questions.value = existing.value.slice() // 复用同一批对象，提交后状态同步回写
  index.value = Math.max(0, firstUnansweredIndex.value)
  correctCount.value = 0
  answeredCount.value = 0
  resuming.value = true
  resetAnswer()
  mode.value = 'quiz'
}

/** 上一题：允许回到已答题查看历史结果或重新作答。 */
function prev(): void {
  if (index.value <= 0) return
  index.value -= 1
  resetAnswer()
}

function resetAnswer() {
  picked.value = []
  fillText.value = ''
  feedback.value = null
}

function choose(index_: number): void {
  if (feedback.value) return // 已作答不允许改选
  if (isMultiple.value) {
    const at = picked.value.indexOf(index_)
    if (at >= 0) picked.value.splice(at, 1)
    else picked.value.push(index_)
  } else {
    picked.value = [index_]
  }
}

/** 组装提交值：单选传字母、多选传字母集合、判断传选项原文、填空传文本、简答原样保留空格与换行。 */
function buildAnswer(): string {
  if (isFill.value) return isEssay.value ? fillText.value : fillText.value.trim()
  if (isMultiple.value) {
    return picked.value
      .slice()
      .sort((a, b) => a - b)
      .map((i) => 'ABCDEFGH'[i])
      .join(',')
  }
  if (type.value === 'boolean') return options.value[picked.value[0]] || ''
  return 'ABCDEFGH'[picked.value[0]] || ''
}

function canSubmit(): boolean {
  if (isFill.value) return !!fillText.value.trim()
  return picked.value.length > 0
}

async function submit(): Promise<void> {
  if (!canSubmit() || submitting.value) return
  submitting.value = true
  try {
    const data = await questionApi.answer(current.value.id, buildAnswer())
    feedback.value = data
    answeredCount.value += 1
    if (data.is_correct) correctCount.value += 1
    // 继续练习时把作答状态回写到题目对象（与已有题目集共享引用），
    // 退出后重新进入仍能从未答的题继续
    current.value.answered = true
    current.value.answer_count = (current.value.answer_count || 0) + 1
    current.value.last_is_correct = data.is_correct
  } catch (e) {
    /* 已提示 */
  } finally {
    submitting.value = false
  }
}

function next() {
  if (index.value + 1 >= questions.value.length) {
    mode.value = 'summary'
    return
  }
  index.value += 1
  resetAnswer()
}

function restart() {
  mode.value = 'config'
  questions.value = []
  resuming.value = false
  resetAnswer()
}

function goMistakes() {
  try {
    uni.setStorageSync('mistakes_filter', {
      knowledge_point_id: knowledgeId.value,
      title: kpTitle.value
    })
  } catch (e) {
    /* 忽略 */
  }
  uni.switchTab({ url: '/pages/mistakes/index' })
}

function goBack() {
  uni.navigateBack({ fail: () => uni.switchTab({ url: '/pages/index/index' }) })
}
</script>

<template>
  <view class="page stack">
    <!-- 配置 -->
    <template v-if="mode === 'config'">
      <view class="card head">
        <view class="head-label">练习知识点</view>
        <view class="head-title">{{ kpTitle }}</view>
      </view>

      <!-- 已生成题目集取不到：显式报错 + 重试，而不是静默按「没有题目」处理 -->
      <StateBlock
        v-if="existingError"
        state="error"
        title="题目加载失败"
        :desc="existingError"
        action-text="重试"
        @action="loadExisting()"
      />
      <StateBlock v-else-if="existingLoading && !existingTotal" state="loading" :rows="2" />

      <!-- 已生成的题目集：题目已持久化，退出后可回到这里继续，未答题不会丢失 -->
      <view v-else-if="existingTotal" class="card resume-card">
        <view class="row between">
          <view class="resume-title">已生成的题目</view>
          <view class="t-caption t-muted">
            共 {{ existingTotal }} 题 · 已答 {{ existingAnswered }} · 未答 {{ existingUnanswered }}
          </view>
        </view>
        <view class="resume-track">
          <view
            class="resume-track-fill"
            :style="{ width: existingTotal ? Math.round((existingAnswered / existingTotal) * 100) + '%' : '0%' }"
          />
        </view>
        <button
          class="btn btn-secondary btn-block mt24"
          :disabled="!existingUnanswered || existingLoading"
          @tap="resume"
        >
          {{ existingUnanswered ? `继续练习（未答 ${existingUnanswered} 题）` : '全部已答完，可再生成一组' }}
        </button>
      </view>

      <view class="card">
        <view class="group-title">题量</view>
        <view class="chips">
          <view
            v-for="n in countOptions"
            :key="n"
            class="chip"
            :class="{ active: config.count === n }"
            @tap="config.count = n"
          >{{ n }} 题</view>
        </view>

        <view class="group-title mt">难度</view>
        <view class="chips">
          <view
            v-for="item in difficultyOptions"
            :key="item.value"
            class="chip"
            :class="{ active: config.difficulty === item.value }"
            @tap="config.difficulty = item.value"
          >{{ item.label }}</view>
        </view>

        <view class="group-title mt">题型（可多选）</view>
        <view class="chips">
          <view
            v-for="item in typeOptions"
            :key="item.value"
            class="chip"
            :class="{ active: config.types.indexOf(item.value) >= 0 }"
            @tap="toggleType(item.value)"
          >{{ item.label }}</view>
        </view>

        <button class="btn btn-primary btn-block mt24" :disabled="starting" @tap="start">
          {{ starting ? '生成中…' : '开始练习' }}
        </button>
        <view class="hint">题目由后端基于知识点原文生成，答案在提交后返回</view>
      </view>
    </template>

    <!-- 答题 -->
    <template v-else-if="mode === 'quiz' && current">
      <view class="progress-wrap">
        <text class="prev-btn" :class="{ 'is-off': index === 0 }" @tap="prev">‹</text>
        <view class="progress-bar">
          <view class="progress-fill" :style="{ width: progress + '%' }" />
        </view>
        <view class="progress-text t-num">{{ index + 1 }} / {{ questions.length }}</view>
      </view>

      <view class="card q-card">
        <view class="q-tags">
          <text class="badge">{{ typeText(current.question_type) }}</text>
          <text class="badge badge-neutral">{{ difficultyText(current.difficulty) }}</text>
          <!-- 真题优先展示来源，AI 题明确标注，避免把生成题误当真题 -->
          <text v-if="current.source" class="badge badge-exam">{{ current.source.label }}</text>
          <text v-else class="badge badge-ai">AI 生成</text>
          <!-- 继续练习时，答过的题展示上次作答结果 -->
          <text
            v-if="current.answered && !feedback"
            class="badge"
            :class="current.last_is_correct ? 'badge-success' : 'badge-danger'"
          >已答 · 上次{{ current.last_is_correct ? '答对' : '答错' }}</text>
        </view>
        <view class="q-stem">{{ current.question_text }}</view>

        <!-- 选择题 -->
        <view v-if="!isFill" class="opts">
          <view
            v-for="opt in optionViews"
            :key="opt.index"
            class="opt"
            :class="{ selected: opt.selected, correct: opt.state === 'correct', wrong: opt.state === 'wrong' }"
            @tap="choose(opt.index)"
          >
            <view class="opt-key" :class="{ 'opt-key-on': opt.selected }">{{ opt.key }}</view>
            <view class="opt-text">{{ opt.text }}</view>
          </view>
        </view>

        <!-- 填空：单行输入 -->
        <input
          v-else-if="!isEssay"
          v-model="fillText"
          class="field fill-input"
          :disabled="!!feedback"
          placeholder="请输入答案"
          placeholder-class="field-ph"
          confirm-type="done"
        />

        <!-- 简答：多行输入，保留空格与换行，长答案可另起一行继续书写 -->
        <textarea
          v-else
          v-model="fillText"
          class="field essay-input"
          :disabled="!!feedback"
          maxlength="2000"
          placeholder="请在空格内填写答案，可根据需要换行；答案较长时可另起一行继续书写"
          placeholder-class="field-ph"
          auto-height
        />
        <view v-if="isEssay && !feedback" class="essay-tip">支持空格与换行，长答案可另起一行书写</view>

        <!-- 判分反馈 -->
        <FadeIn v-if="feedback">
          <view class="feedback" :class="feedback.is_correct ? 'fb-ok' : 'fb-bad'">
            <view class="fb-head">
              <wd-icon :name="feedback.is_correct ? 'check-circle-filled' : 'error-circle'" size="32rpx"
                       :color="feedback.is_correct ? '#047857' : '#dc2626'" />
              <text class="fb-title">{{ feedback.is_correct ? '回答正确' : '回答错误' }}</text>
            </view>
            <view class="fb-line"><text class="fb-k">正确答案：</text>{{ feedback.correct_answer }}</view>
            <view v-if="feedback.explanation" class="fb-line">
              <text class="fb-k">解析：</text>{{ feedback.explanation }}
            </view>
          </view>
        </FadeIn>

        <TapRipple v-if="!feedback" class="btn-spark" variant="ring"
                  :disabled="!canSubmit() || submitting">
          <button class="btn btn-primary btn-block mt24" :disabled="!canSubmit() || submitting" @tap="submit">
            {{ submitting ? '提交中…' : '提交答案' }}
          </button>
        </TapRipple>
        <TapRipple v-else class="btn-spark">
          <button class="btn btn-primary btn-block mt24" @tap="next">
            {{ index + 1 >= questions.length ? '查看结果' : '下一题' }}
          </button>
        </TapRipple>
      </view>
    </template>

    <!-- 结果 -->
    <template v-else-if="mode === 'summary'">
      <view class="card result-card">
        <view class="result-label">本次练习完成</view>
        <view class="result-rate">
          <CountUp :to="accuracy" :duration="1.8" />
          <text class="result-pct">%</text>
        </view>
        <view class="result-track">
          <view class="result-track-fill" :style="{ width: accuracy + '%' }" />
        </view>
        <view class="result-desc">答对 {{ correctCount }} / {{ answeredCount }} 题</view>
      </view>

      <view class="grid-2">
        <view class="stat-card">
          <view class="stat-num">{{ answeredCount }}</view>
          <view class="stat-label">作答题目</view>
        </view>
        <view class="stat-card is-warning">
          <view class="stat-num">{{ answeredCount - correctCount }}</view>
          <view class="stat-label">错题数</view>
        </view>
      </view>

      <view class="card result-actions">
        <button class="btn btn-primary btn-block" @tap="restart">再来一组</button>
        <button class="btn btn-secondary btn-block" @tap="goMistakes">查看错题本</button>
        <button class="btn btn-ghost btn-block" @tap="goBack">返回文档</button>
      </view>
    </template>

    <view v-else class="card empty">
      <wd-icon name="error-circle" size="64rpx" color="#dfe3ee" />
      <text class="empty-title">缺少知识点参数</text>
      <text>请从文档详情进入练习</text>
      <button class="btn btn-ghost btn-sm" @tap="goBack">返回</button>
    </view>
  </view>
</template>

<style scoped lang="scss">
/* ---------- 配置页 ---------- */
.head {
  padding: $sp-3 $sp-4;
  background: $primary-lighter;
  border: 1rpx solid $primary-light;
  box-shadow: none;
}
.head-label {
  font-size: $fs-caption;
  color: $primary;
  font-weight: 700;
  letter-spacing: 1rpx;
}
.head-title {
  margin-top: $sp-1;
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
  line-height: 1.45;
}
.group-title {
  font-size: $fs-body-sm;
  font-weight: 600;
  color: $text-secondary;
  margin-bottom: $sp-2;
}
.group-title.mt {
  margin-top: $sp-4;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: $sp-2;
}
.hint {
  margin-top: $sp-3;
  font-size: $fs-caption;
  color: $text-muted;
  text-align: center;
}
.mt24 { margin-top: $sp-4; }

/* ---------- 恢复练习卡片 ---------- */
.resume-card {
  padding: $sp-4;
}
.resume-title {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
}
.resume-track {
  margin-top: $sp-3;
  height: 10rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  overflow: hidden;
}
.resume-track-fill {
  height: 100%;
  border-radius: $radius-pill;
  background: linear-gradient(90deg, #818cf8, $primary);
  transition: width $dur-base $ease-out;
}

/* ---------- 进度 ---------- */
.progress-wrap {
  display: flex;
  align-items: center;
  gap: $sp-2;
  padding: 0 4rpx;
}
.prev-btn {
  width: 52rpx;
  height: 52rpx;
  line-height: 48rpx;
  text-align: center;
  border-radius: $radius-pill;
  font-size: $fs-h2;
  color: $text-secondary;
  background: $bg-muted;
  flex-shrink: 0;
  transition: opacity $dur-fast $ease-out;
}
.prev-btn.is-off { opacity: 0.35; }
.progress-bar {
  flex: 1;
  height: 12rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  border-radius: $radius-pill;
  background: linear-gradient(90deg, #818cf8, $primary);
  transition: width $dur-base $ease-out;
}
.progress-text {
  font-size: $fs-caption;
  color: $text-muted;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}

/* ---------- 题目 ---------- */
.q-card {
  padding: $sp-4;
}
.q-tags {
  display: flex;
  flex-wrap: wrap;
  gap: $sp-1;
}
.q-stem {
  margin-top: $sp-3;
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
  line-height: 1.65;
}
.opts {
  margin-top: $sp-3;
  display: flex;
  flex-direction: column;
  gap: $sp-2;
}
.opt {
  display: flex;
  align-items: flex-start;
  gap: $sp-2;
  padding: $sp-3 $sp-3;
  border-radius: $radius-md;
  border: 2rpx solid $border;
  background: $bg-card;
  transition: border-color $dur-fast $ease-out, background-color $dur-fast $ease-out,
    transform $dur-instant $ease-out, box-shadow $dur-fast $ease-out;
}
.opt.selected {
  border-color: $primary;
  background: $primary-lighter;
  box-shadow: 0 4rpx 12rpx rgba(79, 70, 229, 0.12);
}
.opt.correct {
  border-color: $success;
  background: $success-light;
}
.opt.wrong {
  border-color: $danger;
  background: $danger-light;
}
.opt-key {
  width: 52rpx;
  height: 52rpx;
  border-radius: $radius-pill;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: $fs-small;
  font-weight: 700;
  color: $text-muted;
  background: $bg-muted;
  flex-shrink: 0;
  transition: background-color $dur-fast $ease-out, color $dur-fast $ease-out;
}
.opt-key-on {
  background: $primary;
  color: $text-inverse;
}
.opt.correct .opt-key-on { background: $success; }
.opt.wrong .opt-key-on { background: $danger; }
.opt-text {
  flex: 1;
  font-size: $fs-body-sm;
  color: $text-main;
  line-height: 1.55;
  padding-top: 6rpx;
}
.fill-input {
  margin-top: $sp-3;
  height: 96rpx;
}
/* 简答题：多行文本域，保留空格与换行 */
.essay-input {
  margin-top: $sp-3;
  width: 100%;
  min-height: 200rpx;
  padding: $sp-3;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
  box-sizing: border-box;
}
.essay-tip {
  margin-top: $sp-2;
  font-size: $fs-caption;
  color: $text-muted;
}

/* ---------- 反馈 ---------- */
.feedback {
  margin-top: $sp-3;
  padding: $sp-3;
  border-radius: $radius-md;
}
.fb-ok {
  background: $success-light;
  border: 1rpx solid #a7f3d0;
}
.fb-bad {
  background: $danger-light;
  border: 1rpx solid #fecaca;
}
.fb-head {
  display: flex;
  align-items: center;
  gap: $sp-1;
}
.fb-title {
  font-size: $fs-body;
  font-weight: 700;
  color: $text-main;
}
.fb-line {
  margin-top: $sp-2;
  font-size: $fs-body-sm;
  color: $text-main;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.fb-k {
  font-weight: 600;
  color: $text-secondary;
}

/* ---------- 结果 ---------- */
.result-card {
  text-align: center;
  padding: $sp-6 $sp-4;
}
.result-label {
  font-size: $fs-small;
  color: $text-muted;
}
.result-rate {
  margin-top: $sp-2;
  font-size: 104rpx;
  font-weight: 700;
  color: $primary;
  line-height: 1;
  letter-spacing: -2rpx;
  font-variant-numeric: tabular-nums;
}
.result-pct {
  font-size: $fs-h1;
  margin-left: 4rpx;
}
.result-desc {
  margin-top: $sp-2;
  font-size: $fs-body-sm;
  color: $text-muted;
}
.result-actions {
  display: flex;
  flex-direction: column;
  gap: $sp-2;
}

/* 选项卡按压：轻微缩放，不改变布局尺寸 */
.opt:active { transform: scale(0.99); }

/* 提交/下一题按钮的火花层撑满宽度 */
.btn-spark { display: flex; width: 100%; }

/* 结果页正确率进度条：让大数字有「量的参照」 */
.result-track {
  margin: $sp-3 auto 0;
  width: 72%;
  height: 10rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  overflow: hidden;
}
.result-track-fill {
  height: 100%;
  border-radius: $radius-pill;
  background: linear-gradient(90deg, #818cf8, $primary);
  transition: width $dur-slow $ease-out;
}

@media (prefers-reduced-motion: reduce) {
  .opt,
  .progress-fill,
  .resume-track-fill,
  .result-track-fill {
    transition-duration: 1ms;
  }
  .opt:active { transform: none; }
}
</style>
