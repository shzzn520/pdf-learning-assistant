<!--
  后台课程详情（管理界面内子页）：课程归属、内容汇总与文档清单。

  仅从全站后台列表进入；密钥取自内存会话，不落 URL / 本地缓存。
  页面结构：面包屑 → 基本信息 → 内容统计 → 文档清单。
  文档行可点击进入文档详情；顶栏提供删除入口（级联影响在确认抽屉里摊开）。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { getAdminKey } from '../../utils/adminSession'
import { fromNow, unitOfFormat } from '../../utils/format'
import { docStatusMeta, fileFormatMeta, formatCount } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import AdminConfirm from '../../components/AdminConfirm/AdminConfirm.vue'
import type { AdminCourseDetail } from '../../types/api'

const detail = ref<AdminCourseDetail | null>(null)
const loading = ref(true)
const errorText = ref('')
const courseId = ref(0)
const confirmVisible = ref(false)
const submitting = ref(false)

/** 面包屑：交代来源，返回时不迷路。 */
const crumbs = computed(() => [
  { label: '全站后台', action: backToAdmin },
  { label: '课程' },
  { label: courseId.value ? `#${courseId.value}` : '详情' }
])

/** 删除课程的级联影响：与列表页的确认文案保持一致。 */
const deleteImpacts = [
  '课程下的所有文档（含已上传文件）',
  '文档关联的知识点、题目与答题记录',
  '此操作不可恢复'
]

/** 解析路由参数中的课程 id。 */
function parseId(value?: string): number {
  const id = Number(value || 0)
  return Number.isFinite(id) && id > 0 ? id : 0
}

async function load(id: number): Promise<void> {
  if (!id) {
    errorText.value = '缺少课程 id'
    loading.value = false
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    detail.value = await adminApi.courseDetail(getAdminKey(), id)
  } catch (e) {
    errorText.value = '课程不存在或已删除'
  } finally {
    loading.value = false
  }
}

/** 进入文档详情：仍在管理界面内，密钥继续走内存会话。 */
function openDocument(id: number): void {
  uni.navigateTo({ url: `/pages/admin/document?id=${id}` })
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
  if (!courseId.value || submitting.value) return
  submitting.value = true
  try {
    await adminApi.removeCourse(getAdminKey(), courseId.value)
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
  courseId.value = parseId(options.id)
  void load(courseId.value)
})
</script>

<template>
  <admin-shell
    title="课程详情"
    :subtitle="detail ? detail.owner : ''"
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
      @action="load(courseId)"
    />

    <template v-else-if="detail">
      <view class="adm-detail">
        <!-- 基本信息 -->
        <admin-section title="基本信息">
          <view class="adm-hero-title">{{ detail.name }}</view>
          <view v-if="detail.deleted" class="adm-tags" style="margin-top: 16rpx">
            <admin-tag text="已删除" tone="danger" />
          </view>

          <view class="adm-meta">
            <view class="adm-meta-row">
              <text class="adm-meta-k">所属用户</text>
              <text class="adm-meta-v">{{ detail.owner }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">创建时间</text>
              <text class="adm-meta-v">{{ fromNow(detail.created_at) || '—' }}</text>
            </view>
          </view>

          <view v-if="detail.description" class="adm-note">{{ detail.description }}</view>
        </admin-section>

        <view class="adm-detail-side">
          <!-- 内容统计 -->
          <admin-section title="内容统计" sub="课程下全部文档汇总">
            <view class="adm-plain-grid">
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.documents) }}</text>
                <text class="adm-plain-label">文档</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.knowledge_points) }}</text>
                <text class="adm-plain-label">知识点</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.questions) }}</text>
                <text class="adm-plain-label">题目</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.answers) }}</text>
                <text class="adm-plain-label">答题记录</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.stats.mock_exams) }}</text>
                <text class="adm-plain-label">模拟考</text>
              </view>
            </view>
          </admin-section>
        </view>

        <!-- 文档清单 -->
        <admin-section title="文档" :count="detail.documents.length" sub="点击查看文档详情">
          <admin-state
            v-if="!detail.documents.length"
            state="empty"
            title="暂无文档"
            desc="该课程下还没有上传任何文档"
          />
          <view v-else class="adm-rows">
            <view
              v-for="doc in detail.documents"
              :key="doc.id"
              class="adm-row is-tappable"
              @tap="openDocument(doc.id)"
            >
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ doc.filename }}</text>
                  <text class="adm-row-id">#{{ doc.id }}</text>
                </view>
                <view class="adm-tags">
                  <admin-tag :text="docStatusMeta(doc.status).text" :tone="docStatusMeta(doc.status).tone" />
                  <admin-tag :text="fileFormatMeta(doc.file_format).text" tone="neutral" />
                  <admin-tag v-if="doc.deleted" text="已删除" tone="danger" />
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ doc.page_count || 0 }} {{ unitOfFormat(doc.file_format) }}</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ doc.knowledge_points }}</text>知识点</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ doc.questions }}</text>题</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ doc.answers }}</text>作答</text>
                </view>
              </view>
              <view class="adm-row-side">
                <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
              </view>
            </view>
          </view>
        </admin-section>
      </view>
    </template>

    <!-- 删除确认：列出级联影响，避免误删 -->
    <admin-confirm
      :visible="confirmVisible"
      title="删除课程"
      :target="detail ? detail.name : ''"
      :impacts="deleteImpacts"
      :loading="submitting"
      @cancel="closeConfirm"
      @confirm="confirmDelete"
    />
  </admin-shell>
</template>
