<!-- 错题本（spec 3 错题本）：展示错题、题型、知识点与错误次数，支持筛选、重新练习与移除。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { questionApi, reviewApi } from '../../api'
import { fromNow, typeText } from '../../utils/format'
import type { AnswerResult, Mistake, MistakeExplanation, Question } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'

const list = ref<Mistake[]>([])
const loading = ref(true)
const typeFilter = ref('all')
const kpFilter = ref(0)
const kpFilterTitle = ref('')
/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)
/** 当前展开讲解的错题（按 question_id 索引），避免重复请求。 */
const explanation = ref<MistakeExplanation | null>(null)
const explainingId = ref(0)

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
  try {
    const params = kpFilter.value ? { knowledge_point_id: kpFilter.value } : {}
    list.value = await reviewApi.mistakes(params)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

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
  await load()
  uni.stopPullDownRefresh()
})

function clearKpFilter() {
  kpFilter.value = 0
  kpFilterTitle.value = ''
  load()
}

function redo(item: Mistake): void {
  const title = encodeURIComponent(item.knowledge_title || '错题重练')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.knowledge_point_id}&title=${title}` })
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
  if (q.question_type === 'fill' || q.question_type === 'essay') {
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

    <FadeIn v-else-if="!filtered.length" :trigger="pageTick" :delay="180">
      <view class="card empty">
        <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
        <text class="empty-title">{{ list.length ? '该题型下暂无错题' : '还没有错题' }}</text>
        <text>{{ list.length ? '换个题型筛选看看' : '继续保持，答错的题会自动收进这里' }}</text>
        <button v-if="kpFilter" class="btn btn-ghost btn-sm" @tap="clearKpFilter">查看全部错题</button>
      </view>
    </FadeIn>

    <view v-else class="stack">
      <view v-for="item in filtered" :key="item.record_id" class="card mistake">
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

        <view v-if="explainingId === item.question_id && explanation" class="m-explain">
          <view class="m-explain-head">
            <text class="m-cat">错因：{{ explanation.category }}</text>
            <text class="m-src">第 {{ explanation.sources[0]?.page_start }} 页</text>
          </view>
          <text class="m-explain-text">{{ explanation.explanation }}</text>
        </view>

        <view class="m-foot">
          <view class="m-btn" @tap="explain(item)">
            {{ explainingId === item.question_id && explanation ? '收起讲解' : '错因讲解' }}
          </view>
          <view class="m-btn m-btn-soft" @tap="openVariant(item)">举一反三</view>
          <view class="m-btn m-btn-primary" @tap="redo(item)">重新练习</view>
          <view class="m-btn m-btn-danger" @tap="remove(item)">移除</view>
        </view>
      </view>
    </view>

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
            v-else
            v-model="variantFill"
            class="field v-fill"
            :disabled="!!variantFeedback"
            :placeholder="variantQuestion.question_type === 'essay' ? '请输入简答要点' : '请输入答案'"
            placeholder-class="field-ph"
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

/* 筛选标签与操作按钮的按压反馈 */
.tab:active,
.m-btn:active { transform: scale(0.95); opacity: 0.88; }

@media (prefers-reduced-motion: reduce) {
  .tab,
  .m-btn { transition-duration: 1ms; }
  .tab:active,
  .m-btn:active { transform: none; }
}
</style>
