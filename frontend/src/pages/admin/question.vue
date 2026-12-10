<!--
  后台题目详情（管理界面内子页）：完整题干/选项/答案/解析 + 作答统计，
  并列出该题作答记录，支持「全部 / 正确 / 错误」筛选。仅从全站后台进入。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { getAdminKey } from '../../utils/adminSession'
import { typeText, difficultyText, letter, percent, fromNow, pageRange } from '../../utils/format'
import type {
  AdminQuestionDetail,
  AdminQuestionAnswersPage
} from '../../types/api'

const detail = ref<AdminQuestionDetail | null>(null)
const page = ref<AdminQuestionAnswersPage>({ items: [], total: 0, page: 1, size: 20, correct: '' })
const loading = ref(true)
const listLoading = ref(false)
const errorText = ref('')
const questionId = ref(0)

type FilterKey = '' | '1' | '0'
const filter = ref<FilterKey>('')

/** 选项文本：question_type 为 judge 时 options 可能为空，直接用答案文本兜底。 */
const options = computed(() => {
  const raw = detail.value?.options || []
  return raw.map((text, index) => ({ key: letter(index), text: String(text) }))
})

const hasOptions = computed(() => options.value.length > 0)
const optionType = computed(() => detail.value?.question_type || '')

const totalPages = computed(() => Math.max(1, Math.ceil(page.value.total / page.value.size)))
const hasPrev = computed(() => page.value.page > 1)
const hasNext = computed(() => page.value.page < totalPages.value)

async function loadDetail(id: number): Promise<void> {
  loading.value = true
  try {
    detail.value = await adminApi.questionDetail(getAdminKey(), id)
    await loadAnswers()
  } catch (e) {
    errorText.value = '题目不存在或已删除'
  } finally {
    loading.value = false
  }
}

/** 拉取该题作答记录；filter 变化时回到第 1 页。 */
async function loadAnswers(): Promise<void> {
  if (!questionId.value) return
  listLoading.value = true
  try {
    page.value = await adminApi.questionAnswers(getAdminKey(), questionId.value, page.value.page, filter.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    listLoading.value = false
  }
}

function setFilter(next: FilterKey): void {
  if (filter.value === next) return
  filter.value = next
  page.value.page = 1
  void loadAnswers()
}

function prevPage(): void {
  if (!hasPrev.value) return
  page.value.page -= 1
  void loadAnswers()
}

function nextPage(): void {
  if (!hasNext.value) return
  page.value.page += 1
  void loadAnswers()
}

/** 返回后台列表：仍在管理界面内。 */
function backToAdmin(): void {
  uni.navigateBack({
    fail: () => uni.redirectTo({ url: '/pages/admin/global' })
  })
}

onLoad((options: Record<string, string>) => {
  if (!getAdminKey()) {
    uni.showToast({ title: '请先进入全站后台', icon: 'none' })
    setTimeout(() => uni.redirectTo({ url: '/pages/admin/global' }), 800)
    loading.value = false
    return
  }
  const id = Number(options.id || 0)
  if (!Number.isFinite(id) || id <= 0) {
    errorText.value = '缺少题目 id'
    loading.value = false
    return
  }
  questionId.value = id
  void loadDetail(id)
})
</script>

<template>
  <view class="page stack">
    <view class="head row between">
      <text class="section-action" @tap="backToAdmin">‹ 返回后台</text>
      <text class="title">题目详情</text>
      <text class="t-caption t-muted">{{ detail ? `#${detail.id}` : '' }}</text>
    </view>

    <view v-if="loading" class="card t-caption t-muted">正在加载…</view>
    <view v-else-if="errorText" class="card t-caption t-muted">{{ errorText }}</view>

    <template v-else-if="detail">
      <view class="card">
        <view class="tags">
          <text class="tag">{{ typeText(detail.question_type) }}</text>
          <text class="tag">{{ difficultyText(detail.difficulty) }}</text>
          <text class="tag">{{ detail.source_type }}</text>
        </view>
        <view class="stem">{{ detail.question_text }}</view>

        <view v-if="hasOptions" class="options">
          <view
            v-for="opt in options"
            :key="opt.key"
            class="option"
            :class="{ 'is-answer': optionType !== 'judge' && detail.answer_text === opt.key }"
          >
            <text class="opt-key">{{ opt.key }}</text>
            <text class="opt-text">{{ opt.text }}</text>
          </view>
        </view>

        <view class="answer-row">
          <text class="meta-k">参考答案</text>
          <text class="answer-val">{{ detail.answer_text || '—' }}</text>
        </view>
        <view v-if="detail.explanation" class="explain">{{ detail.explanation }}</view>
      </view>

      <view class="card">
        <view class="section-head">
          <text class="section-title">归属与统计</text>
        </view>
        <view class="meta">
          <view class="meta-row"><text class="meta-k">知识点</text><text class="meta-v">{{ detail.knowledge_point.title }}（{{ pageRange(detail.knowledge_point.page_start, detail.knowledge_point.page_end) }}）</text></view>
          <view class="meta-row"><text class="meta-k">文档 / 课程</text><text class="meta-v ellipsis">{{ detail.document.filename }} / {{ detail.course.name }}</text></view>
          <view class="meta-row"><text class="meta-k">所属用户</text><text class="meta-v">{{ detail.owner }}</text></view>
        </view>
        <view class="grid-3 stats">
          <view class="stat"><text class="stat-num">{{ detail.stats.answers }}</text><text class="stat-label">作答次数</text></view>
          <view class="stat"><text class="stat-num ok">{{ detail.stats.correct }}</text><text class="stat-label">正确</text></view>
          <view class="stat"><text class="stat-num bad">{{ detail.stats.wrong }}</text><text class="stat-label">错误</text></view>
        </view>
        <view class="t-caption t-muted rate">
          正确率 {{ percent(detail.stats.accuracy) }} · 涉及 {{ detail.stats.users }} 名用户
        </view>
      </view>

      <view class="card">
        <view class="section-head">
          <text class="section-title">作答记录</text>
          <text class="t-caption t-muted">共 {{ page.total }} 条 · 第 {{ page.page }}/{{ totalPages }} 页</text>
        </view>
        <view class="filter-row">
          <text class="filter-chip" :class="{ active: filter === '' }" @tap="setFilter('')">全部</text>
          <text class="filter-chip is-ok" :class="{ active: filter === '1' }" @tap="setFilter('1')">正确</text>
          <text class="filter-chip is-bad" :class="{ active: filter === '0' }" @tap="setFilter('0')">错误</text>
        </view>

        <view v-if="listLoading" class="t-caption t-muted">正在加载…</view>
        <view v-else-if="!page.items.length" class="empty">暂无作答记录</view>
        <view v-for="row in page.items" :key="row.id" class="ans-item">
          <view class="ans-main">
            <view class="ans-head">
              <text class="name">{{ row.nickname }}</text>
              <text class="tag" :class="row.is_correct ? 'tag-ok' : 'tag-bad'">{{ row.is_correct ? '正确' : '错误' }}</text>
            </view>
            <view class="t-caption t-muted">作答：{{ row.user_answer || '未作答' }}</view>
            <view class="t-caption t-muted">{{ fromNow(row.answered_at) }}</view>
          </view>
        </view>

        <!-- 仅一页时隐藏分页条：禁用态按钮看起来像「点不动」，直接不展示 -->
        <view v-if="totalPages > 1" class="pager row between">
          <text class="btn btn-sm btn-ghost" :class="{ disabled: !hasPrev }" @tap="prevPage">‹ 上一页</text>
          <text class="btn btn-sm btn-ghost" :class="{ disabled: !hasNext }" @tap="nextPage">下一页 ›</text>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }

.tags { display: flex; gap: $sp-2; margin-bottom: $sp-2; }
.tag { padding: 2rpx 12rpx; border-radius: $radius-pill; background: $primary-lighter; color: $primary; font-size: $fs-caption; }
.tag-ok { background: $success-light; color: $success; }
.tag-bad { background: $danger-light; color: $danger; }

.stem { font-size: $fs-body; color: $text-main; line-height: 1.7; word-break: break-word; }

.options { margin-top: $sp-3; }
.option { display: flex; align-items: flex-start; gap: $sp-2; padding: 12rpx; margin-bottom: 8rpx; border-radius: $radius-sm; background: $bg-muted; }
.option.is-answer { background: $success-light; }
.opt-key { flex: none; width: 36rpx; height: 36rpx; line-height: 36rpx; text-align: center; border-radius: 50%; background: $bg-card; color: $text-muted; font-size: $fs-caption; }
.opt-text { flex: 1; font-size: $fs-small; color: $text-main; line-height: 1.6; }

.answer-row { display: flex; justify-content: space-between; margin-top: $sp-3; padding-top: $sp-2; border-top: 1rpx solid $border-light; }
.meta-k { color: $text-muted; font-size: $fs-caption; }
.meta-v { color: $text-main; font-size: $fs-small; text-align: right; max-width: 70%; }
.answer-val { color: $success; font-size: $fs-small; font-weight: 600; }
.explain { margin-top: $sp-2; padding: $sp-2; border-radius: $radius-sm; background: $bg-muted; color: $text-muted; font-size: $fs-caption; line-height: 1.7; }

.meta { margin-top: $sp-1; }
.meta-row { display: flex; justify-content: space-between; padding: 12rpx 0; border-bottom: 1rpx solid $border-light; }

.grid-3 { display: flex; gap: $sp-2; }
.stats { margin-top: $sp-3; }
.stat { flex: 1; display: flex; flex-direction: column; align-items: center; padding: $sp-3 0; border-radius: $radius-sm; background: $bg-muted; }
.stat-num { font-size: $fs-title; font-weight: 600; color: $text-main; }
.stat-num.ok { color: $success; }
.stat-num.bad { color: $danger; }
.stat-label { margin-top: 4rpx; font-size: $fs-caption; color: $text-muted; }
.rate { margin-top: $sp-2; }

.filter-row { display: flex; align-items: center; gap: $sp-2; margin: $sp-2 0; }
.filter-chip { padding: 6rpx 20rpx; border-radius: $radius-pill; border: 1rpx solid $border; background: $bg-card; color: $text-muted; font-size: $fs-caption; }
.filter-chip.active { border-color: $primary; background: $primary-lighter; color: $primary; }
.filter-chip.is-ok.active { border-color: $success; background: $success-light; color: $success; }
.filter-chip.is-bad.active { border-color: $danger; background: $danger-light; color: $danger; }

.ans-item { padding: 14rpx 0; border-bottom: 1rpx solid $border-light; }
.ans-head { display: flex; align-items: center; gap: $sp-2; }
.name { font-size: $fs-small; color: $text-main; font-weight: 500; }
.ans-main { min-width: 0; }
</style>
