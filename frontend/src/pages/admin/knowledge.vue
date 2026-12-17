<!--
  后台知识点详情（管理界面内子页）：正文 / 摘要 / 来源位置 + 归属链路 + 旗下题目与作答统计。

  仅从全站后台列表进入；密钥取自内存会话，不落 URL / 本地缓存。
  页面结构：面包屑 → 基本信息 → 知识点正文 → 学习统计 → 旗下题目。
  题目行可点击进入题目详情；顶栏提供删除入口（级联影响在确认抽屉里摊开）。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { getAdminKey } from '../../utils/adminSession'
import { fromNow, pageRange, percent, typeText, unitOfFormat } from '../../utils/format'
import { difficultyMeta, sourceMeta, formatCount } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import AdminConfirm from '../../components/AdminConfirm/AdminConfirm.vue'
import type { AdminKnowledgePointDetail } from '../../types/api'

const detail = ref<AdminKnowledgePointDetail | null>(null)
const loading = ref(true)
const errorText = ref('')
const kpId = ref(0)
const confirmVisible = ref(false)
const submitting = ref(false)

/** 面包屑：交代来源，返回时不迷路。 */
const crumbs = computed(() => [
  { label: '全站后台', action: backToAdmin },
  { label: '知识点' },
  { label: kpId.value ? `#${kpId.value}` : '详情' }
])

/** 删除知识点的级联影响：与列表页的确认文案保持一致。 */
const deleteImpacts = [
  '该知识点本身及其正文内容',
  '旗下全部题目与对应的答题记录',
  '关联的复习任务、收藏、记忆卡片与辅导会话',
  '此操作不可恢复'
]

/** 来源位置：按文档格式决定用「页」还是「张」。 */
const location = computed(() => {
  const d = detail.value
  if (!d) return '—'
  return pageRange(d.page_start, d.page_end, unitOfFormat(d.document.file_format)) || '—'
})

const accuracy = computed(() => Math.round((detail.value?.stats.accuracy || 0) * 100))

/** 题目可能很多（AI 批量出题），默认只展示前 10 条，避免详情页过长。 */
const QUESTION_PREVIEW = 10
const showAllQuestions = ref(false)
const visibleQuestions = computed(() => {
  const all = detail.value?.questions || []
  return showAllQuestions.value ? all : all.slice(0, QUESTION_PREVIEW)
})
const hiddenQuestionCount = computed(() =>
  Math.max(0, (detail.value?.questions.length || 0) - visibleQuestions.value.length)
)

/** 解析路由参数中的知识点 id。 */
function parseId(value?: string): number {
  const id = Number(value || 0)
  return Number.isFinite(id) && id > 0 ? id : 0
}

async function load(id: number): Promise<void> {
  if (!id) {
    errorText.value = '缺少知识点 id'
    loading.value = false
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    detail.value = await adminApi.knowledgePointDetail(getAdminKey(), id)
  } catch (e) {
    errorText.value = '知识点不存在或已删除'
  } finally {
    loading.value = false
  }
}

/** 进入题目详情：仍在管理界面内，密钥继续走内存会话。 */
function openQuestion(id: number): void {
  uni.navigateTo({ url: `/pages/admin/question?id=${id}` })
}

/** 返回后台列表：仍在管理界面内，不回用户侧。 */
function backToAdmin(): void {
  uni.navigateBack({
    fail: () => uni.redirectTo({ url: '/pages/admin/global' })
  })
}

function closeConfirm(): void {
  confirmVisible.value = false
  submitting.value = false
}

async function confirmDelete(): Promise<void> {
  if (!kpId.value || submitting.value) return
  submitting.value = true
  try {
    await adminApi.removeKnowledgePoint(getAdminKey(), kpId.value)
    closeConfirm()
    uni.showToast({ title: '已删除', icon: 'success' })
    setTimeout(() => backToAdmin(), 500)
  } catch (e) {
    /* 请求层已提示 */
    submitting.value = false
  }
}

onLoad((options: Record<string, string>) => {
  // 直接刷新子页会丢失内存密钥，此时引导回后台重新验证
  if (!getAdminKey()) {
    uni.showToast({ title: '请先进入全站后台', icon: 'none' })
    setTimeout(() => uni.redirectTo({ url: '/pages/admin/global' }), 800)
    loading.value = false
    return
  }
  kpId.value = parseId(options.id)
  void load(kpId.value)
})
</script>

<template>
  <admin-shell
    title="知识点详情"
    :subtitle="detail ? detail.course.name : ''"
    back-text="返回列表"
    :crumbs="crumbs"
    @back="backToAdmin"
  >
    <!-- 顶栏动作：必须保持单一根节点（小程序编译器会给多根插槽包一层块级 view） -->
    <template v-if="detail" #actions>
      <view class="adm-bar-act-group">
        <view class="adm-bar-btn is-danger" @tap="confirmVisible = true">
          <wd-icon name="delete" size="30rpx" />
          <text>删除</text>
        </view>
      </view>
    </template>

    <admin-state v-if="loading" state="loading" :rows="4" />
    <admin-state
      v-else-if="errorText"
      state="error"
      :title="errorText"
      desc="可能已被删除，或当前密钥已失效"
      action-text="重试"
      @action="load(kpId)"
    />

    <template v-else-if="detail">
      <view class="adm-detail">
        <!-- 基本信息 -->
        <admin-section title="基本信息">
          <view class="adm-hero-title">{{ detail.title }}</view>
          <view v-if="detail.section_title" class="adm-tags" style="margin-top: 16rpx">
            <admin-tag :text="detail.section_title" tone="neutral" />
          </view>

          <view class="adm-meta">
            <view class="adm-meta-row">
              <text class="adm-meta-k">所属用户</text>
              <text class="adm-meta-v">{{ detail.owner }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">课程 / 文档</text>
              <text class="adm-meta-v">{{ detail.course.name }} / {{ detail.document.filename }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">来源位置</text>
              <text class="adm-meta-v">{{ location }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">生成时间</text>
              <text class="adm-meta-v">{{ fromNow(detail.created_at) || '—' }}</text>
            </view>
          </view>
        </admin-section>

        <!-- 正文内容 -->
        <admin-section title="知识点内容" sub="解析自原文档">
          <view v-if="detail.summary" class="adm-note">{{ detail.summary }}</view>
          <view v-if="detail.content" class="kp-content">{{ detail.content }}</view>
          <view v-if="detail.content_truncated" class="kp-truncated">
            正文较长，仅展示前 8000 字；完整内容请查看原文档
          </view>
          <admin-state
            v-if="!detail.content && !detail.summary"
            state="empty"
            title="暂无正文"
            desc="该知识点没有保存正文内容"
          />
        </admin-section>

        <view class="adm-detail-side">
          <!-- 学习统计 -->
          <admin-section title="学习统计" sub="该知识点全部用户汇总">
            <view class="adm-plain-grid">
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.questions) }}</text>
                <text class="adm-plain-label">题目</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.answers) }}</text>
                <text class="adm-plain-label">作答次数</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num t-success">{{ formatCount(detail.stats.correct) }}</text>
                <text class="adm-plain-label">答对</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num t-danger">{{ formatCount(detail.stats.wrong) }}</text>
                <text class="adm-plain-label">答错</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.favorites) }}</text>
                <text class="adm-plain-label">收藏</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.flashcards) }}</text>
                <text class="adm-plain-label">记忆卡片</text>
              </view>
            </view>

            <view class="stat-track">
              <view class="stat-track-fill" :style="{ width: `${accuracy}%` }" />
            </view>
            <view class="adm-result">
              <text>正确率 {{ percent(detail.stats.accuracy) }}</text>
              <text>涉及 {{ detail.stats.users }} 名用户 · 复习任务 {{ detail.stats.review_tasks }} · 辅导会话 {{ detail.stats.tutor_sessions }}</text>
            </view>
          </admin-section>
        </view>

        <!-- 旗下题目 -->
        <admin-section title="题目" :count="detail.questions.length" sub="点击查看题目详情">
          <admin-state
            v-if="!detail.questions.length"
            state="empty"
            title="暂无题目"
            desc="该知识点下还没有生成或关联题目"
          />
          <view v-else class="adm-rows">
            <view
              v-for="q in visibleQuestions"
              :key="q.id"
              class="adm-row is-tappable"
              @tap="openQuestion(q.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ q.question_text }}</text>
                  <text class="adm-row-id">#{{ q.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag :text="typeText(q.question_type)" tone="primary" />
                  <admin-tag :text="difficultyMeta(q.difficulty).text" :tone="difficultyMeta(q.difficulty).tone" />
                  <admin-tag :text="sourceMeta(q.source_type).text" :tone="sourceMeta(q.source_type).tone" />
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric"><text class="adm-metric-num">{{ q.answers }}</text>作答</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ q.correct }}</text>答对</text>
                </view>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>

          <!-- 题目很多时默认只展示前 10 条，可一键展开 -->
          <view v-if="detail.questions.length > QUESTION_PREVIEW" class="kp-more" @tap="showAllQuestions = !showAllQuestions">
            <text v-if="!showAllQuestions">展开其余 {{ hiddenQuestionCount }} 题</text>
            <text v-else>收起，仅看前 {{ QUESTION_PREVIEW }} 题</text>
          </view>
        </admin-section>
      </view>
    </template>

    <!-- 删除确认：列出级联影响，避免误删 -->
    <admin-confirm
      :visible="confirmVisible"
      title="删除知识点"
      :target="detail ? detail.title : ''"
      :impacts="deleteImpacts"
      :loading="submitting"
      @cancel="closeConfirm"
      @confirm="confirmDelete"
    />
  </admin-shell>
</template>

<style scoped lang="scss">
/* 后台专属配色：与 admin.scss 同源（B站深粉，AA 达标） */
$primary: #d12e5e;
.kp-content {
  margin-top: $sp-3;
  font-size: $fs-small;
  color: $text-main;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}
.kp-truncated {
  margin-top: $sp-2;
  font-size: $fs-caption;
  color: $text-muted;
}
.kp-more {
  margin-top: $sp-3;
  padding: $sp-2 0;
  text-align: center;
  font-size: $fs-small;
  font-weight: 600;
  color: $primary;
}
.kp-more:active { opacity: 0.6; }
</style>
