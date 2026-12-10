<!-- 错题本（spec 3 错题本）：展示错题、题型、知识点与错误次数，支持筛选、重新练习与移除。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow, onPullDownRefresh, onBackPress } from '@dcloudio/uni-app'
import { questionApi, reviewApi } from '../../api'
import { difficultyText, formatDateTime, fromNow, typeText } from '../../utils/format'
import { ensureLogin } from '../../utils/guard'
import type { AnswerResult, Mistake, MistakeExplanation, Question } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'
import StateBlock from '../../components/State/State.vue'

const list = ref<Mistake[]>([])
const loading = ref(true)
/** 错题列表加载失败：与「还没有错题」区分，避免答了一堆题却显示「保持得不错」 */
const loadError = ref('')
const typeFilter = ref('all')
const kpFilter = ref(0)
const kpFilterTitle = ref('')
/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)
/** 当前展开讲解的错题（按 question_id 索引），避免重复请求。 */
const explanation = ref<MistakeExplanation | null>(null)
const explainingId = ref(0)
/** 题目详情视图：当前查看的错题，null 表示展示列表 */
const detail = ref<Mistake | null>(null)
/** 详情中的错因讲解：与列表共用缓存，避免重复请求 */
const detailExplanation = ref<MistakeExplanation | null>(null)
const detailExplanationLoading = ref(false)

/** 举一反三变式题弹窗状态 */
const variantOpen = ref(false)
const variantLoading = ref(false)
const variantQuestion = ref<Question | null>(null)
const variantPicked = ref<number[]>([])
const variantFill = ref('')
const variantFeedback = ref<AnswerResult | null>(null)
const variantSubmitting = ref(false)

const typeTabs = [
  { value: 'all', label: '全部' },
  { value: 'single', label: '单选' },
  { value: 'multiple', label: '多选' },
  { value: 'boolean', label: '判断' },
  { value: 'fill', label: '填空' },
  { value: 'essay', label: '简答' }
]

/** 当前筛选在选项中的序号，驱动指示器平移 */
const activeIndex = computed(() => {
  const i = typeTabs.findIndex((t) => t.value === typeFilter.value)
  return i < 0 ? 0 : i
})

const filtered = computed(() => {
  if (typeFilter.value === 'all') return list.value
  return list.value.filter((item) => item.question_type === typeFilter.value)
})

async function load(): Promise<void> {
  loadError.value = ''
  try {
    const params = kpFilter.value ? { knowledge_point_id: kpFilter.value } : {}
    list.value = await reviewApi.mistakes(params)
  } catch (e) {
    // 失败时保留旧列表，但要让用户知道「没取到」而不是「真的没有错题」
    loadError.value = '错题没能加载出来，可能是网络或服务暂时不可用'
  } finally {
    loading.value = false
  }
}

onLoad(() => {
  // tabBar 首屏同步挡一下未登录，避免先渲染空态再跳登录
  ensureLogin()
})

onShow(() => {
  pageTick.value++
  // 从文档详情/练习页跳转过来时，缓存里带着筛选条件
  try {
    const filter = uni.getStorageSync('mistakes_filter')
    if (filter && filter.knowledge_point_id) {
      kpFilter.value = Number(filter.knowledge_point_id)
      kpFilterTitle.value = filter.title || '当前知识点'
      uni.removeStorageSync('mistakes_filter')
    }
  } catch (e) {
    /* 忽略缓存异常 */
  }
  load()
})

onPullDownRefresh(async () => {
  if (detail.value) {
    uni.stopPullDownRefresh()
    return
  }
  await load()
  uni.stopPullDownRefresh()
})

/** 详情视图拦截物理返回：优先返回列表，而不是退出错题本 */
onBackPress(() => {
  if (!detail.value) return false
  closeDetail()
  return true
})

function clearKpFilter() {
  kpFilter.value = 0
  kpFilterTitle.value = ''
  load()
}

/** 选项字母：0 → A */
function letterOf(index: number): string {
  return 'ABCDEFGH'[index] || ''
}

/**
 * 从答案文本中解析出所选项下标集合。
 * 兼容字母（"A"/"A,B"）、带字母前缀的全文（"A. 文本；B. 文本"）以及纯选项全文。
 */
function choiceIndexes(answer: string, options: string[], qtype: string): number[] {
  const text = String(answer || '').trim()
  if (!text) return []
  // 拆出每个字母前缀：A. xxx / A、xxx / A: xxx，或逗号分隔的裸字母
  const letters = new Set<string>()
  for (const part of text.split(/[；;]/)) {
    const m = part.trim().match(/^([A-H])\s*[.、:：）)]/)
    if (m) letters.add(m[1])
  }
  if (!letters.size) {
    for (const token of text.split(/[,，\s]+/)) {
      if (/^[A-H]$/.test(token)) letters.add(token)
    }
  }
  if (letters.size) {
    return [...letters].map((l) => 'ABCDEFGH'.indexOf(l)).filter((i) => i >= 0 && i < options.length)
  }
  // 纯选项全文：直接匹配选项文本
  if (qtype === 'multiple') {
    return text.split(/[,，]/).map((t) => options.indexOf(t.trim())).filter((i) => i >= 0)
  }
  const idx = options.indexOf(text)
  return idx >= 0 ? [idx] : []
}

function isUserChoice(item: Mistake, index: number): boolean {
  return choiceIndexes(item.user_answer, item.options, item.question_type).includes(index)
}

function isCorrectChoice(item: Mistake, index: number): boolean {
  // correct_answer 已是 "A. 文本" 形态，直接解析字母即可
  return choiceIndexes(item.correct_answer, item.options, item.question_type).includes(index)
}

function redo(item: Mistake): void {
  const title = encodeURIComponent(item.knowledge_title || '错题重练')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.knowledge_point_id}&title=${title}` })
}

/** 打开题目详情；若列表已加载过该题错因则直接复用缓存 */
function openDetail(item: Mistake): void {
  detail.value = item
  detailExplanationLoading.value = false
  detailExplanation.value = explainingId.value === item.question_id ? explanation.value : null
  void ensureDetailExplanation(item)
  // 切换视图后回到顶部，避免停留在列表滚动位置
  uni.pageScrollTo({ scrollTop: 0, duration: 0 })
}

/** 返回错题列表；保留列表的加载态与滚动位置由页面自行恢复 */
function closeDetail(): void {
  detail.value = null
  detailExplanation.value = null
}

/** 详情中的错因按需加载：复用列表已展开的讲解，未加载才请求 */
async function ensureDetailExplanation(item: Mistake): Promise<void> {
  if (detailExplanation.value) return
  if (explainingId.value === item.question_id && explanation.value) {
    detailExplanation.value = explanation.value
    return
  }
  detailExplanationLoading.value = true
  try {
    const res = await reviewApi.explainMistake(item.question_id)
    detailExplanation.value = res
    // 同步缓存给列表的「错因讲解」，返回后再次点开无需重复请求
    explanation.value = res
    explainingId.value = item.question_id
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    detailExplanationLoading.value = false
  }
}

/** 展开针对性讲解：错因归类 + 一步式提示，数据带原文页码来源。 */
async function explain(item: Mistake): Promise<void> {
  if (explainingId.value === item.question_id) {
    explanation.value = null
    explainingId.value = 0
    return
  }
  explainingId.value = item.question_id
  explanation.value = null
  try {
    explanation.value = await reviewApi.explainMistake(item.question_id)
  } catch (e) {
    /* 请求层已提示 */
    explainingId.value = 0
  }
}

async function openVariant(item: Mistake): Promise<void> {
  variantOpen.value = true
  variantLoading.value = true
  variantQuestion.value = null
  variantPicked.value = []
  variantFill.value = ''
  variantFeedback.value = null
  try {
    const res = await reviewApi.variantMistake(item.question_id)
    variantQuestion.value = res.question
  } catch (e) {
    variantOpen.value = false
  } finally {
    variantLoading.value = false
  }
}

function closeVariant(): void {
  variantOpen.value = false
  variantQuestion.value = null
}

function chooseVariant(idx: number): void {
  if (variantFeedback.value || !variantQuestion.value) return
  if (variantQuestion.value.question_type === 'multiple') {
    const at = variantPicked.value.indexOf(idx)
    if (at >= 0) variantPicked.value.splice(at, 1)
    else variantPicked.value.push(idx)
  } else {
    variantPicked.value = [idx]
  }
}

function canSubmitVariant(): boolean {
  if (!variantQuestion.value) return false
  const qtype = variantQuestion.value.question_type
  if (qtype === 'fill' || qtype === 'essay') return !!variantFill.value.trim()
  return variantPicked.value.length > 0
}

async function submitVariant(): Promise<void> {
  const q = variantQuestion.value
  if (!q || !canSubmitVariant() || variantSubmitting.value) return
  let answer = ''
  if (q.question_type === 'essay') {
    // 简答题保留书写时的空格与换行，不加 trim
    answer = variantFill.value
  } else if (q.question_type === 'fill') {
    answer = variantFill.value.trim()
  } else if (q.question_type === 'multiple') {
    answer = variantPicked.value.slice().sort((a, b) => a - b).map((i) => 'ABCDEFGH'[i]).join(',')
  } else if (q.question_type === 'boolean') {
    answer = (q.options || [])[variantPicked.value[0]] || ''
  } else {
    answer = 'ABCDEFGH'[variantPicked.value[0]] || ''
  }
  variantSubmitting.value = true
  try {
    variantFeedback.value = await questionApi.answer(q.id, answer)
  } catch (e) {
    /* 已提示 */
  } finally {
    variantSubmitting.value = false
  }
}

function remove(item: Mistake): void {
  uni.showModal({
    title: '移出错题本',
    content: '移除后本条错题不再显示，答题记录仍保留用于统计。',
    confirmText: '移除',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await reviewApi.removeMistake(item.record_id)
        list.value = list.value.filter((row) => row.record_id !== item.record_id)
        uni.showToast({ title: '已移除', icon: 'success' })
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}
</script>

<template>
  <view class="page stack">
    <!-- ===== 错题列表 ===== -->
    <template v-if="!detail">
    <FadeIn :trigger="pageTick">
      <view class="tabs">
        <view
          class="tab-ind"
          :style="{
            width: `calc((100% - 12rpx) / ${typeTabs.length})`,
            transform: `translateX(${activeIndex * 100}%)`
          }"
        />
        <view
          v-for="tab in typeTabs"
          :key="tab.value"
          class="tab"
          :class="{ active: typeFilter === tab.value }"
          @tap="typeFilter = tab.value"
        >{{ tab.label }}</view>
      </view>
    </FadeIn>

    <FadeIn v-if="kpFilter" :trigger="pageTick" :delay="110">
      <view class="filter-tip">
        <view class="filter-tip-main">
          <wd-icon name="filter" size="24rpx" color="#4f46e5" />
          <text class="ellipsis">仅显示「{{ kpFilterTitle }}」的错题</text>
        </view>
        <text class="filter-clear" @tap="clearKpFilter">查看全部</text>
      </view>
    </FadeIn>

    <FadeIn v-if="loading && !list.length" :trigger="pageTick" :delay="180">
      <view class="card skeleton">
        <view class="skeleton-line w80" />
        <view class="skeleton-line w60" />
        <view class="skeleton-line w90" />
      </view>
    </FadeIn>

    <StateBlock
      v-else-if="loadError && !list.length"
      state="error"
      title="错题加载失败"
      :desc="loadError"
      action-text="重新加载"
      @action="load()"
    />

    <FadeIn v-else-if="!filtered.length" :trigger="pageTick" :delay="180">
      <view class="card empty">
        <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
        <text class="empty-title">{{ list.length ? '该题型下暂无错题' : '还没有错题' }}</text>
        <text>{{ list.length ? '换个题型筛选看看' : '继续保持，答错的题会自动收进这里' }}</text>
        <button v-if="kpFilter" class="btn btn-ghost btn-sm" @tap="clearKpFilter">查看全部错题</button>
      </view>
    </FadeIn>

    <view v-else class="stack">
      <view v-for="item in filtered" :key="item.record_id" class="card mistake" @tap="openDetail(item)">
        <view class="m-head">
          <text class="badge">{{ typeText(item.question_type) }}</text>
          <text class="badge badge-danger">错 {{ item.wrong_count }} 次</text>
          <text class="m-time">{{ fromNow(item.last_answered_at) }}</text>
        </view>

        <view class="m-stem">{{ item.question_text }}</view>

        <view class="m-kp">
          <wd-icon name="file" size="24rpx" color="#9ca3af" />
          <text class="m-kp-text ellipsis">{{ item.knowledge_title || '知识点已删除' }}</text>
        </view>

        <view class="m-detail-entry">
          <text>点击查看详情</text>
          <wd-icon name="arrow-right" size="22rpx" color="#4f46e5" />
        </view>

        <view v-if="explainingId === item.question_id && explanation" class="m-explain">
          <view class="m-explain-head">
            <text class="m-cat">错因：{{ explanation.category }}</text>
            <text class="m-src">第 {{ explanation.sources[0]?.page_start }} 页</text>
          </view>
          <text class="m-explain-text">{{ explanation.explanation }}</text>
        </view>

        <view class="m-foot">
          <view class="m-btn" @tap.stop="explain(item)">
            {{ explainingId === item.question_id && explanation ? '收起讲解' : '错因讲解' }}
          </view>
          <view class="m-btn m-btn-soft" @tap.stop="openVariant(item)">举一反三</view>
          <view class="m-btn m-btn-primary" @tap.stop="redo(item)">重新练习</view>
          <view class="m-btn m-btn-danger" @tap.stop="remove(item)">移除</view>
        </view>
      </view>
    </view>
    </template>

    <!-- ===== 题目详情视图 ===== -->
    <template v-else-if="detail">
      <view class="detail-nav">
        <view class="detail-back" @tap="closeDetail">
          <wd-icon name="arrow-left" size="28rpx" color="#4f46e5" />
          <text>返回错题列表</text>
        </view>
        <text class="detail-nav-title">题目详情</text>
      </view>

      <view class="card detail-card">
        <view class="d-head">
          <text class="badge">{{ typeText(detail.question_type) }}</text>
          <text class="badge badge-neutral">{{ difficultyText(detail.difficulty) }}</text>
          <text class="badge badge-danger">错 {{ detail.wrong_count }} 次</text>
          <text v-if="detail.source" class="badge badge-exam">{{ detail.source.label }}</text>
          <text v-else class="badge badge-ai">AI 生成</text>
        </view>

        <view class="d-stem">{{ detail.question_text }}</view>

        <!-- 选择题选项：标出用户所选与正确项 -->
        <view v-if="detail.options && detail.options.length" class="d-options">
          <view
            v-for="(opt, i) in detail.options"
            :key="i"
            class="d-option"
            :class="{ 'd-opt-wrong': isUserChoice(detail, i), 'd-opt-right': isCorrectChoice(detail, i) }"
          >
            <text class="d-opt-key">{{ detail.question_type === 'boolean' ? (i === 0 ? '对' : '错') : letterOf(i) }}</text>
            <text class="d-opt-text">{{ opt }}</text>
            <text v-if="isUserChoice(detail, i)" class="d-opt-tag wrong">你选的</text>
            <text v-if="isCorrectChoice(detail, i)" class="d-opt-tag right">正确</text>
          </view>
        </view>

        <!-- 答案对照 -->
        <view class="d-answers">
          <view class="d-answer-row wrong">
            <text class="d-answer-label">你的答案</text>
            <text class="d-answer-value">{{ detail.user_answer || '未作答' }}</text>
          </view>
          <view class="d-answer-row right">
            <text class="d-answer-label">正确答案</text>
            <text class="d-answer-value">{{ detail.correct_answer || '—' }}</text>
          </view>
        </view>

        <!-- 题目解析 -->
        <view v-if="detail.explanation" class="d-section">
          <view class="d-section-title">题目解析</view>
          <view class="d-explanation">{{ detail.explanation }}</view>
        </view>

        <!-- 错因讲解（按需加载，复用列表缓存） -->
        <view class="d-section">
          <view class="d-section-title">错误原因</view>
          <view v-if="detailExplanationLoading" class="d-loading">正在分析错因…</view>
          <template v-else-if="detailExplanation">
            <view class="d-reason-head">
              <text class="badge badge-warning">{{ detailExplanation.category }}</text>
              <text class="d-reason-src">来源：第 {{ detailExplanation.sources[0]?.page_start }} 页</text>
            </view>
            <view class="d-explanation">{{ detailExplanation.explanation }}</view>
          </template>
          <view v-else class="d-loading">暂无错因分析</view>
        </view>

        <!-- 元信息 -->
        <view class="d-meta">
          <view class="d-meta-row">
            <text class="d-meta-label">知识点</text>
            <text class="d-meta-value">{{ detail.knowledge_title || '知识点已删除' }}</text>
          </view>
          <view class="d-meta-row">
            <text class="d-meta-label">记录时间</text>
            <text class="d-meta-value">{{ formatDateTime(detail.last_answered_at) }}</text>
          </view>
        </view>
      </view>

      <view class="detail-actions">
        <button class="btn btn-secondary" @tap="openVariant(detail)">举一反三</button>
        <button class="btn btn-primary" @tap="redo(detail)">重新练习</button>
      </view>
    </template>

    <!-- 举一反三变式题弹窗 -->
    <view v-if="variantOpen" class="v-mask" @tap="closeVariant">
      <view class="v-sheet card" @tap.stop>
        <view class="v-head">
          <text class="v-title">举一反三 · 变式巩固</text>
          <view class="v-close" @tap="closeVariant">关闭</view>
        </view>

        <view v-if="variantLoading" class="v-loading">正在根据该错题生成同类变式题…</view>

        <template v-else-if="variantQuestion">
          <view class="v-tags">
            <text class="badge">{{ typeText(variantQuestion.question_type) }}</text>
            <text class="badge badge-neutral">AI 变式</text>
          </view>
          <view class="v-stem">{{ variantQuestion.question_text }}</view>

          <view v-if="variantQuestion.question_type !== 'fill' && variantQuestion.question_type !== 'essay'" class="v-opts">
            <view
              v-for="(opt, idx) in variantQuestion.options || []"
              :key="idx"
              class="v-opt"
              :class="{ selected: variantPicked.indexOf(idx) >= 0 }"
              @tap="chooseVariant(idx)"
            >
              <text class="v-opt-key">
                {{ variantQuestion.question_type === 'boolean' ? (idx === 0 ? '对' : '错') : 'ABCDEFGH'[idx] }}
              </text>
              <text class="v-opt-text">{{ opt }}</text>
            </view>
          </view>
          <input
            v-else-if="variantQuestion.question_type !== 'essay'"
            v-model="variantFill"
            class="field v-fill"
            :disabled="!!variantFeedback"
            placeholder="请输入答案"
            placeholder-class="field-ph"
          />
          <textarea
            v-else
            v-model="variantFill"
            class="field v-fill v-essay-input"
            :disabled="!!variantFeedback"
            maxlength="2000"
            placeholder="请在空格内填写答案，可根据需要换行；答案较长时可另起一行继续书写"
            placeholder-class="field-ph"
            auto-height
          />

          <view v-if="variantFeedback" class="v-fb" :class="variantFeedback.is_correct ? 'v-fb-ok' : 'v-fb-bad'">
            <view class="v-fb-title">{{ variantFeedback.is_correct ? '回答正确，已巩固！' : '回答错误' }}</view>
            <view class="v-fb-line">正确答案：{{ variantFeedback.correct_answer }}</view>
            <view v-if="variantFeedback.explanation" class="v-fb-line">解析：{{ variantFeedback.explanation }}</view>
          </view>

          <button
            v-if="!variantFeedback"
            class="btn btn-primary btn-block mt16"
            :disabled="!canSubmitVariant() || variantSubmitting"
            @tap="submitVariant"
          >{{ variantSubmitting ? '提交中…' : '提交答案' }}</button>
          <button v-else class="btn btn-ghost btn-block mt16" @tap="closeVariant">完成</button>
        </template>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
/* ---------- 题型分段控件 ---------- */
.tabs {
  position: relative;
  display: flex;
  padding: 6rpx;
  border-radius: $radius-md;
  background: $bg-muted;
}
/* 指示器宽度与位移都由内联 style 给出，不依赖节点测量 */
.tab-ind {
  position: absolute;
  top: 6rpx;
  bottom: 6rpx;
  left: 6rpx;
  border-radius: $radius-sm;
  background: $bg-card;
  box-shadow: 0 2rpx 8rpx rgba(30, 27, 75, 0.1);
  transition: transform $dur-base $ease-out;
}
.tab {
  position: relative;
  z-index: 1;
  flex: 1;
  text-align: center;
  height: 68rpx;
  line-height: 68rpx;
  border-radius: $radius-sm;
  color: $text-muted;
  font-size: $fs-small;
  font-weight: 600;
  transition: color $dur-fast ease, transform $dur-instant $ease-out;
}
/* 选中态只改字色：底色由滑动指示器承担，避免「白底 + 靛蓝底」两层叠加 */
.tab.active {
  color: $primary;
}

/* ---------- 知识点筛选提示 ---------- */
.filter-tip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $sp-2;
  padding: $sp-2 $sp-3;
  border-radius: $radius-md;
  background: $primary-lighter;
  border: 1rpx solid $primary-light;
  font-size: $fs-caption;
  color: $primary;
}
.filter-tip-main {
  display: flex;
  align-items: center;
  gap: 6rpx;
  min-width: 0;
  flex: 1;
}
.filter-clear {
  font-weight: 700;
  flex-shrink: 0;
  padding: 4rpx 0 4rpx $sp-2;
}

/* ---------- 错题卡 ---------- */
.mistake {
  padding: $sp-3 $sp-4;
}
.m-head {
  display: flex;
  align-items: center;
  gap: $sp-1;
}
.m-time {
  margin-left: auto;
  font-size: $fs-caption;
  color: $text-faint;
}
.m-stem {
  margin-top: $sp-2;
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.m-kp {
  margin-top: $sp-2;
  display: flex;
  align-items: center;
  gap: 6rpx;
  min-width: 0;
}
.m-kp-text {
  font-size: $fs-caption;
  color: $text-muted;
  max-width: 520rpx;
}
/* 错因讲解卡片：来源固定指向原文页码，便于回看 */
.m-explain {
  margin-top: $sp-2;
  padding: $sp-2 $sp-3;
  border-radius: $radius-md;
  background: $primary-lighter;
  border: 1rpx solid $primary-light;
}
.m-explain-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: $sp-2;
}
.m-cat {
  font-size: $fs-small;
  font-weight: 700;
  color: $primary;
}
.m-src {
  font-size: $fs-caption;
  color: $text-muted;
  flex-shrink: 0;
}
.m-explain-text {
  display: block;
  margin-top: $sp-1;
  font-size: $fs-small;
  line-height: 1.6;
  color: $text-main;
}

.m-foot {
  margin-top: $sp-3;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
  display: flex;
  /* 四个操作按钮在 320px 窄屏会挤压文字，允许换行保持可读 */
  flex-wrap: wrap;
  gap: $sp-2;
  justify-content: flex-end;
}
.m-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 20rpx;
  height: 64rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  color: $text-secondary;
  font-size: $fs-caption;
  font-weight: 600;
  transition: transform $dur-instant $ease-out, background-color $dur-fast $ease-out,
    color $dur-fast $ease-out;
}
.m-btn-soft {
  background: $primary-lighter;
  color: $primary;
}
.m-btn-primary {
  background: $primary;
  color: $text-inverse;
}
.m-btn-danger {
  background: $danger-light;
  color: $danger;
}
/* 列表项的可点击提示：明确告知整卡可进入详情 */
.m-detail-entry {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4rpx;
  margin-top: $sp-2;
  font-size: $fs-caption;
  color: $primary;
  opacity: 0.75;
}

/* ---------- 题目详情 ---------- */
.detail-nav {
  display: flex;
  align-items: center;
  min-height: 88rpx;
}
.detail-back {
  display: inline-flex;
  align-items: center;
  gap: 6rpx;
  min-height: 88rpx;
  padding-right: $sp-3;
  font-size: $fs-body-sm;
  font-weight: 600;
  color: $primary;
}
.detail-nav-title {
  flex: 1;
  text-align: center;
  padding-right: 160rpx;
  font-size: $fs-body;
  font-weight: 700;
  color: $text-main;
}
.detail-card {
  padding: $sp-4;
}
.d-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}
.d-stem {
  margin-top: $sp-3;
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.d-options {
  display: flex;
  flex-direction: column;
  gap: 12rpx;
  margin-top: $sp-3;
}
.d-option {
  display: flex;
  align-items: flex-start;
  gap: 14rpx;
  padding: 18rpx 20rpx;
  border-radius: $radius-md;
  background: $bg-muted;
  border: 2rpx solid transparent;
}
.d-opt-key {
  width: 48rpx;
  height: 48rpx;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: $radius-pill;
  background: $bg-card;
  color: $text-secondary;
  font-size: $fs-small;
  font-weight: 700;
}
.d-opt-text {
  flex: 1;
  min-width: 0;
  font-size: $fs-body-sm;
  color: $text-main;
  line-height: 1.55;
}
/* 用户所选：淡红底红框；正确项：淡绿底绿框 */
.d-option.d-opt-wrong {
  background: $danger-light;
  border-color: $danger;
}
.d-option.d-opt-right {
  background: $success-light;
  border-color: $success;
}
.d-opt-wrong .d-opt-key { background: $danger; color: #fff; }
.d-opt-right .d-opt-key { background: $success; color: #fff; }
.d-opt-tag {
  flex-shrink: 0;
  align-self: center;
  padding: 4rpx 12rpx;
  border-radius: $radius-pill;
  font-size: $fs-caption;
  font-weight: 700;
}
.d-opt-tag.wrong { background: $danger; color: #fff; }
.d-opt-tag.right { background: $success; color: #fff; }

.d-answers {
  margin-top: $sp-4;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
  display: flex;
  flex-direction: column;
  gap: $sp-2;
}
.d-answer-row {
  display: flex;
  align-items: flex-start;
  gap: $sp-2;
  padding: $sp-3;
  border-radius: $radius-md;
  font-size: $fs-body-sm;
}
.d-answer-row.wrong { background: $danger-light; }
.d-answer-row.right { background: $success-light; }
.d-answer-label {
  flex-shrink: 0;
  font-weight: 700;
  color: $text-secondary;
}
.d-answer-value {
  flex: 1;
  min-width: 0;
  color: $text-main;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}
.d-section {
  margin-top: $sp-4;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
}
.d-section-title {
  font-size: $fs-body-sm;
  font-weight: 700;
  color: $text-main;
  margin-bottom: $sp-2;
}
.d-explanation {
  padding: $sp-3;
  border-radius: $radius-md;
  background: $bg-muted;
  font-size: $fs-body-sm;
  color: $text-secondary;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}
.d-loading {
  padding: $sp-3;
  font-size: $fs-small;
  color: $text-muted;
}
.d-reason-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $sp-2;
  margin-bottom: $sp-2;
}
.d-reason-src {
  font-size: $fs-caption;
  color: $text-muted;
}
.d-meta {
  margin-top: $sp-4;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
}
.d-meta-row {
  display: flex;
  align-items: flex-start;
  gap: $sp-2;
  padding: 6rpx 0;
  font-size: $fs-small;
}
.d-meta-label {
  flex-shrink: 0;
  width: 120rpx;
  color: $text-muted;
}
.d-meta-value {
  flex: 1;
  min-width: 0;
  color: $text-secondary;
  line-height: 1.55;
  word-break: break-word;
}
.detail-actions {
  display: flex;
  gap: $sp-2;
  margin-top: $sp-3;
}
.detail-actions .btn { flex: 1; }
/* 桌面端宽屏：详情正文限宽，避免长行不易读 */
@media screen and (min-width: 768px) {
  .detail-card { max-width: 900rpx; }
}

/* ---------- 举一反三弹窗 ---------- */
.v-mask {
  position: fixed;
  inset: 0;
  z-index: 99;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: $sp-3;
}
.v-sheet {
  width: 100%;
  max-height: 82vh;
  overflow-y: auto;
  border-radius: $radius-lg;
  padding: $sp-4;
}
.v-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: $sp-3;
}
.v-title {
  font-size: $fs-title;
  font-weight: 700;
  color: $text-main;
}
.v-close {
  font-size: $fs-small;
  color: $text-muted;
  /* 触控目标不小于 44pt（88rpx） */
  min-height: 88rpx;
  display: inline-flex;
  align-items: center;
  padding: 0 $sp-3;
}
.v-loading {
  padding: $sp-6 0;
  text-align: center;
  color: $text-muted;
  font-size: $fs-small;
}
.v-tags {
  display: flex;
  gap: 10rpx;
  margin-bottom: $sp-2;
}
.v-stem {
  font-size: $fs-body;
  font-weight: 600;
  color: $text-main;
  line-height: 1.55;
  margin-bottom: $sp-3;
}
.v-opts {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}
.v-opt {
  display: flex;
  align-items: flex-start;
  gap: 14rpx;
  padding: 18rpx 20rpx;
  border-radius: $radius-md;
  background: $bg-muted;
  border: 1rpx solid $border-light;
}
.v-opt.selected {
  background: $primary-lighter;
  border-color: $primary;
}
.v-opt-key {
  font-weight: 700;
  color: $primary;
  font-size: $fs-small;
}
.v-opt-text {
  flex: 1;
  font-size: $fs-small;
  color: $text-main;
  line-height: 1.5;
}
.v-fill {
  margin-bottom: $sp-2;
}
.v-essay-input {
  width: 100%;
  min-height: 200rpx;
  padding: $sp-3;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
  box-sizing: border-box;
}
.v-fb {
  margin-top: $sp-3;
  padding: $sp-3;
  border-radius: $radius-md;
  font-size: $fs-small;
  line-height: 1.55;
}
.v-fb-ok {
  background: #ecfdf5;
  color: #065f46;
}
.v-fb-bad {
  background: #fef2f2;
  color: #991b1b;
}
.v-fb-title {
  font-weight: 700;
  margin-bottom: 6rpx;
}
.v-fb-line {
  margin-top: 4rpx;
  white-space: pre-wrap;
  word-break: break-word;
}

/* ---------- 骨架屏 ---------- */
.skeleton-line {
  height: 30rpx;
  border-radius: $radius-sm;
  background: $bg-muted;
  margin-bottom: $sp-3;
}
.w80 { width: 80%; }
.w60 { width: 60%; }
.w90 { width: 90%; }

/* 筛选标签、操作按钮与整卡的按压反馈 */
.tab:active,
.m-btn:active { transform: scale(0.95); opacity: 0.88; }
.mistake {
  transition: box-shadow $dur-fast $ease-out, transform $dur-instant $ease-out;
  cursor: pointer;
}
.mistake:active { transform: scale(0.995); box-shadow: 0 4rpx 16rpx rgba(79, 70, 229, 0.14); }
/* 桌面端悬停反馈 */
@media (hover: hover) and (pointer: fine) {
  .mistake:hover { box-shadow: 0 6rpx 20rpx rgba(79, 70, 229, 0.12); }
}

@media (prefers-reduced-motion: reduce) {
  .tab,
  .m-btn,
  .mistake { transition-duration: 1ms; }
  .tab:active,
  .m-btn:active { transform: none; }
  .mistake:active { transform: none; }
}
</style>
