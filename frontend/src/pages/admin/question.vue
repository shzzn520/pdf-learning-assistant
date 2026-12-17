<!--
  后台题目详情（管理界面内子页）：完整题干 / 选项 / 答案 / 解析 + 作答统计，
  并列出该题作答记录，支持「全部 / 答对 / 答错」筛选。仅从全站后台进入。

  本次修正：原先只按「答案 === 选项字母」高亮正确项，
  判断题（answer_text 为「正确 / 错误」文本）与多选题（「A,C」）都会标错，
  这里按题型分别匹配。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { getAdminKey } from '../../utils/adminSession'
import { typeText, letter, percent, fromNow, pageRange } from '../../utils/format'
import { difficultyMeta, sourceMeta } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminPager from '../../components/AdminPager/AdminPager.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import type { AdminQuestionDetail, AdminQuestionAnswersPage } from '../../types/api'

const detail = ref<AdminQuestionDetail | null>(null)
const page = ref<AdminQuestionAnswersPage>({ items: [], total: 0, page: 1, size: 20, correct: '' })
const loading = ref(true)
const listLoading = ref(false)
const listError = ref('')
const errorText = ref('')
const questionId = ref(0)

type FilterKey = '' | '1' | '0'
const filter = ref<FilterKey>('')

/** 选项文本：judge/boolean 之外的题型 options 可能为空。 */
const options = computed(() => {
  const raw = detail.value?.options || []
  return raw.map((text, index) => ({ key: letter(index), text: String(text) }))
})

const totalPages = computed(() => Math.max(1, Math.ceil(page.value.total / page.value.size)))
const hasFilters = computed(() => !!filter.value)

/** 面包屑：交代来源。 */
const crumbs = computed(() => [
  { label: '全站后台', action: backToAdmin },
  { label: '题目' },
  { label: questionId.value ? `#${questionId.value}` : '详情' }
])

const accuracy = computed(() => Math.round((detail.value?.stats.accuracy || 0) * 100))

/** 选择题答案字母集合（多选题形如「A,C」）。 */
const answerLetters = computed(() => {
  const type = detail.value?.question_type
  if (type !== 'single' && type !== 'multiple') return [] as string[]
  return (detail.value?.answer_text || '')
    .split(/[,，、\s]+/)
    .map((item) => item.trim().toUpperCase())
    .filter(Boolean)
})

/** 该选项是否为正确答案：选择题比字母，判断题比文本。 */
function isAnswerOption(key: string, text: string): boolean {
  const type = detail.value?.question_type
  if (type === 'single' || type === 'multiple') return answerLetters.value.indexOf(key) >= 0
  if (type === 'boolean') return text.trim() === (detail.value?.answer_text || '').trim()
  return false
}

async function loadDetail(id: number): Promise<void> {
  loading.value = true
  errorText.value = ''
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
  listError.value = ''
  try {
    page.value = await adminApi.questionAnswers(getAdminKey(), questionId.value, page.value.page, filter.value)
  } catch (e) {
    listError.value = '作答记录加载失败'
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

function clearFilter(): void {
  setFilter('')
}

function prevPage(): void {
  if (page.value.page <= 1 || listLoading.value) return
  page.value.page -= 1
  void loadAnswers()
}

function nextPage(): void {
  if (page.value.page >= totalPages.value || listLoading.value) return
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
  <admin-shell
    title="题目详情"
    :subtitle="detail ? typeText(detail.question_type) : ''"
    back-text="返回列表"
    :crumbs="crumbs"
    @back="backToAdmin"
  >
    <admin-state v-if="loading" state="loading" :rows="4" />
    <admin-state
      v-else-if="errorText"
      state="error"
      :title="errorText"
      desc="可能已被删除，或当前密钥已失效"
      action-text="重试"
      @action="loadDetail(questionId)"
    />

    <template v-else-if="detail">
      <view class="adm-detail">
        <!-- 题目内容 -->
        <admin-section title="题目内容">
          <view class="adm-tags">
            <admin-tag :text="typeText(detail.question_type)" tone="primary" />
            <admin-tag :text="difficultyMeta(detail.difficulty).text" :tone="difficultyMeta(detail.difficulty).tone" />
            <admin-tag :text="sourceMeta(detail.source_type).text" :tone="sourceMeta(detail.source_type).tone" />
          </view>

          <view class="adm-stem">{{ detail.question_text }}</view>

          <view v-if="options.length" class="adm-options">
            <view
              v-for="opt in options"
              :key="opt.key"
              class="adm-option"
              :class="{ 'is-answer': isAnswerOption(opt.key, opt.text) }"
            >
              <text class="adm-opt-key">{{ opt.key }}</text>
              <text class="adm-opt-text">{{ opt.text }}</text>
            </view>
          </view>

          <view class="adm-answer">
            <text class="adm-meta-k">参考答案</text>
            <text class="adm-answer-val">{{ detail.answer_text || '—' }}</text>
          </view>
          <view v-if="detail.explanation" class="adm-note">{{ detail.explanation }}</view>
        </admin-section>

        <view class="adm-detail-side">
          <!-- 归属与统计 -->
          <admin-section title="归属与统计">
            <view class="adm-meta" style="margin-top: 0; border-top: 0">
              <view class="adm-meta-row">
                <text class="adm-meta-k">知识点</text>
                <text class="adm-meta-v">
                  {{ detail.knowledge_point.title }}（{{ pageRange(detail.knowledge_point.page_start, detail.knowledge_point.page_end) || '—' }}）
                </text>
              </view>
              <view class="adm-meta-row">
                <text class="adm-meta-k">文档 / 课程</text>
                <text class="adm-meta-v">{{ detail.document.filename }} / {{ detail.course.name }}</text>
              </view>
              <view class="adm-meta-row">
                <text class="adm-meta-k">所属用户</text>
                <text class="adm-meta-v">{{ detail.owner }}</text>
              </view>
            </view>

            <view class="adm-plain-grid" style="margin-top: 24rpx">
              <view class="adm-plain">
                <text class="adm-plain-num">{{ detail.stats.answers }}</text>
                <text class="adm-plain-label">作答次数</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num t-success">{{ detail.stats.correct }}</text>
                <text class="adm-plain-label">答对</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num t-danger">{{ detail.stats.wrong }}</text>
                <text class="adm-plain-label">答错</text>
              </view>
            </view>

            <view class="stat-track">
              <view class="stat-track-fill" :style="{ width: `${accuracy}%` }" />
            </view>
            <view class="adm-result">
              <text>正确率 {{ percent(detail.stats.accuracy) }}</text>
              <text>涉及 {{ detail.stats.users }} 名用户</text>
            </view>
          </admin-section>
        </view>

        <!-- 作答记录 -->
        <admin-section title="作答记录" :count="page.total">
          <view class="adm-filters">
            <view class="adm-chip" :class="{ 'is-active': filter === '' }" @tap="setFilter('')">全部</view>
            <view class="adm-chip is-ok" :class="{ 'is-active': filter === '1' }" @tap="setFilter('1')">答对</view>
            <view class="adm-chip is-bad" :class="{ 'is-active': filter === '0' }" @tap="setFilter('0')">答错</view>
          </view>

          <view v-if="hasFilters" class="adm-active-bar">
            <text>已筛选：{{ filter === '1' ? '仅答对' : '仅答错' }}</text>
            <text class="adm-active-clear" @tap="clearFilter">清除筛选</text>
          </view>

          <admin-state v-if="listLoading && !page.items.length" state="loading" :rows="3" />
          <admin-state
            v-else-if="listError"
            state="error"
            title="作答记录加载失败"
            desc="网络或服务异常，重试即可恢复"
            action-text="重试"
            @action="loadAnswers"
          />
          <admin-state
            v-else-if="!page.items.length"
            state="empty"
            :title="hasFilters ? '没有符合条件的作答' : '暂无作答记录'"
            :desc="hasFilters ? '可以切换筛选条件查看全部' : '还没有人作答过这道题'"
            :action-text="hasFilters ? '清除筛选' : ''"
            @action="clearFilter"
          />

          <view v-else class="adm-rows">
            <view v-for="row in page.items" :key="row.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ row.nickname }}</text>
                  <admin-tag :text="row.is_correct ? '答对' : '答错'" :tone="row.is_correct ? 'success' : 'danger'" />
                  <text class="adm-row-id">#{{ row.id }}</text>
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric">作答 <text class="adm-metric-num">{{ row.user_answer || '未作答' }}</text></text>
                  <text class="adm-metric">{{ fromNow(row.answered_at) }}</text>
                </view>
              </view>
            </view>
          </view>

          <admin-pager
            :page="page.page"
            :total-pages="totalPages"
            :loading="listLoading"
            @prev="prevPage"
            @next="nextPage"
          />
        </admin-section>
      </view>
    </template>
  </admin-shell>
</template>

<style scoped lang="scss">
.adm-stem {
  margin-top: $sp-3;
  font-size: $fs-body;
  color: $text-main;
  line-height: 1.7;
  word-break: break-word;
}
.adm-options { margin-top: $sp-3; }
</style>
