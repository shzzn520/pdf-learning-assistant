<!--
  内容管理后台：管理「本人」的课程与文档（普通登录态即可访问）。

  信息架构（本次重构）
  --------------------
  内容概览（只读指标）→ 课程管理（增删改）→ 文档管理（按课程切换 + 删除）。

  关键改动
  --------
  * 概览指标不再假装可点：只有「今日答题」有真实跳转目标，其余三项为只读数字。
  * 文档区自带课程切换条：原先「文档列表取决于上方选中的课程」这种隐式耦合
    让人选完课程还要手动往下滚，现在在文档区顶部就能直接换课程。
  * 新建 / 编辑课程合并为同一个表单弹层，带字数计数与内联校验。
  * 删除统一走 AdminConfirm，先列出级联影响再确认。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { courseApi, documentApi, statsApi } from '../../api'
import { navigateWithSource } from '../../utils/nav'
import { unitOfFormat } from '../../utils/format'
import { docStatusMeta, fileFormatMeta, formatCount } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminConfirm from '../../components/AdminConfirm/AdminConfirm.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import type { Course, CourseDetail, StatsSummary } from '../../types/api'

const stats = ref<StatsSummary | null>(null)
const courses = ref<Course[]>([])
const selectedCourseId = ref(0)
const detail = ref<CourseDetail | null>(null)

const loading = ref(true)
const detailLoading = ref(false)
const errorText = ref('')
const refreshing = ref(false)

/** 课程本地筛选：课程多了以后不必滚动查找。 */
const courseKeyword = ref('')

/** 表单弹层：新建与编辑共用。 */
const formVisible = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const editingCourse = ref<Course | null>(null)
const form = ref({ name: '', description: '' })
const formError = ref('')
const saving = ref(false)

/** 危险确认抽屉。 */
const confirmState = ref<{
  visible: boolean
  kind: 'course' | 'document'
  id: number
  name: string
  title: string
  impacts: string[]
}>({
  visible: false,
  kind: 'course',
  id: 0,
  name: '',
  title: '',
  impacts: []
})
const submitting = ref(false)

const documents = computed(() => detail.value?.documents || [])
const selectedCourse = computed(() => courses.value.find((item) => item.id === selectedCourseId.value) || null)

const documentTotal = computed(() =>
  (stats.value?.courses || []).reduce((sum, item) => sum + (item.document_count || 0), 0)
)
const knowledgeTotal = computed(() =>
  (stats.value?.courses || []).reduce((sum, item) => sum + (item.knowledge_count || 0), 0)
)

const filteredCourses = computed(() => {
  const word = courseKeyword.value.trim().toLowerCase()
  if (!word) return courses.value
  return courses.value.filter((item) => (item.name || '').toLowerCase().indexOf(word) >= 0)
})

/* ------------------------------------------------------------------ 数据 */

async function load(): Promise<void> {
  loading.value = true
  errorText.value = ''
  try {
    const [summary, list] = await Promise.all([statsApi.summary(), courseApi.list()])
    stats.value = summary
    courses.value = list || []
    if (!courses.value.some((item) => item.id === selectedCourseId.value)) {
      selectedCourseId.value = courses.value[0]?.id || 0
    }
    await loadDetail()
  } catch (e) {
    errorText.value = '课程数据加载失败'
  } finally {
    loading.value = false
  }
}

async function loadDetail(): Promise<void> {
  if (!selectedCourseId.value) {
    detail.value = null
    return
  }
  detailLoading.value = true
  try {
    detail.value = await courseApi.detail(selectedCourseId.value)
  } catch (e) {
    detail.value = null
  } finally {
    detailLoading.value = false
  }
}

function selectCourse(id: number): void {
  if (selectedCourseId.value === id) return
  selectedCourseId.value = id
  void loadDetail()
}

async function refreshAll(): Promise<void> {
  refreshing.value = true
  try {
    await load()
  } finally {
    refreshing.value = false
    uni.stopPullDownRefresh()
  }
}

/* ------------------------------------------------------------------ 表单 */

function openCreate(): void {
  formMode.value = 'create'
  editingCourse.value = null
  form.value = { name: '', description: '' }
  formError.value = ''
  formVisible.value = true
}

function openEdit(course: Course): void {
  formMode.value = 'edit'
  editingCourse.value = course
  form.value = { name: course.name, description: course.description || '' }
  formError.value = ''
  formVisible.value = true
}

function closeForm(): void {
  if (saving.value) return
  formVisible.value = false
}

async function submitForm(): Promise<void> {
  const name = form.value.name.trim()
  if (!name) {
    formError.value = '请输入课程名称'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    if (formMode.value === 'create') {
      const created = await courseApi.create({ name, description: form.value.description.trim() })
      // 新课程自动选中，省去再点一次课程列表
      if (created?.id) selectedCourseId.value = created.id
      uni.showToast({ title: '课程已创建', icon: 'success' })
    } else if (editingCourse.value) {
      await courseApi.update(editingCourse.value.id, { name })
      uni.showToast({ title: '已保存', icon: 'success' })
    }
    formVisible.value = false
    await load()
  } catch (e) {
    formError.value = '保存失败，请稍后重试'
  } finally {
    saving.value = false
  }
}

/* ------------------------------------------------------------------ 删除 */

function askRemoveCourse(course: Course): void {
  confirmState.value = {
    visible: true,
    kind: 'course',
    id: course.id,
    name: course.name,
    title: '删除课程',
    impacts: ['课程下的所有文档', '文档关联的知识点、题目与答题记录', '此操作不可恢复']
  }
}

function askRemoveDocument(id: number, name: string): void {
  confirmState.value = {
    visible: true,
    kind: 'document',
    id,
    name,
    title: '删除文档',
    impacts: ['文档本身及其上传文件', '解析出的知识点、题目与作答记录', '此操作不可恢复']
  }
}

function closeConfirm(): void {
  confirmState.value.visible = false
  submitting.value = false
}

async function submitConfirm(): Promise<void> {
  const state = confirmState.value
  submitting.value = true
  try {
    if (state.kind === 'course') await courseApi.remove(state.id)
    else await documentApi.remove(state.id)
    closeConfirm()
    uni.showToast({ title: '已删除', icon: 'success' })
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------------ 生命周期 */

onShow(() => {
  void load()
})

onPullDownRefresh(() => {
  void refreshAll()
})
</script>

<template>
  <admin-shell title="内容管理后台" subtitle="本人课程与文档">
    <template #actions>
      <view class="adm-bar-btn" :class="{ 'is-disabled': refreshing }" @tap="!refreshing && refreshAll()">
        <wd-icon name="refresh" size="32rpx" />
      </view>
    </template>

    <!-- 内容概览：只读指标，避免「看起来能点其实不能点」 -->
    <admin-section title="内容概览" sub="我的全部课程与文档">
      <view class="adm-plain-grid">
        <view class="adm-plain">
          <text class="adm-plain-num">{{ formatCount(courses.length) }}</text>
          <text class="adm-plain-label">课程</text>
        </view>
        <view class="adm-plain">
          <text class="adm-plain-num">{{ formatCount(documentTotal) }}</text>
          <text class="adm-plain-label">文档</text>
        </view>
        <view class="adm-plain">
          <text class="adm-plain-num">{{ formatCount(knowledgeTotal) }}</text>
          <text class="adm-plain-label">知识点</text>
        </view>
      </view>
      <view class="adm-row is-tappable" @tap="navigateWithSource('/pages/stats/answers')">
        <view class="adm-row-main">
          <view class="adm-row-title">
            <text class="adm-row-title-text">今日答题</text>
          </view>
          <text class="adm-row-sub">查看今日答题明细</text>
        </view>
        <view class="adm-row-side">
          <text class="adm-metric-num">{{ stats?.answered_today || 0 }}</text>
          <wd-icon class="adm-chev" name="arrow-right" size="28rpx" />
        </view>
      </view>
    </admin-section>

    <!-- 课程管理 -->
    <admin-section title="课程管理" :count="courses.length">
      <template #actions>
        <view class="btn btn-sm btn-primary" @tap="openCreate">
          <wd-icon name="add" size="26rpx" color="#ffffff" />
          <text>新建课程</text>
        </view>
      </template>

      <view v-if="courses.length > 3" class="adm-toolbar">
        <view class="adm-search">
          <wd-icon name="search" size="28rpx" color="#9ca3af" />
          <input
            v-model="courseKeyword"
            class="adm-search-input"
            placeholder="筛选课程名称"
            placeholder-class="adm-search-ph"
          />
          <wd-icon
            v-if="courseKeyword"
            name="close-circle-filled"
            size="28rpx"
            color="#9ca3af"
            @tap="courseKeyword = ''"
          />
        </view>
      </view>

      <admin-state v-if="loading" state="loading" :rows="3" />
      <admin-state
        v-else-if="errorText"
        state="error"
        title="课程加载失败"
        desc="网络或服务异常，重试即可恢复"
        action-text="重试"
        @action="load"
      />
      <admin-state
        v-else-if="!courses.length"
        state="empty"
        title="还没有课程"
        desc="先建一门课程，再往里面上传文档"
        action-text="新建课程"
        @action="openCreate"
      />
      <admin-state
        v-else-if="!filteredCourses.length"
        state="empty"
        title="没有匹配的课程"
        desc="换个关键词试试"
        action-text="清除筛选"
        @action="courseKeyword = ''"
      />

      <view v-else class="adm-rows">
        <view
          v-for="course in filteredCourses"
          :key="course.id"
          class="adm-row is-tappable"
          :class="{ 'is-selected': course.id === selectedCourseId }"
          @tap="selectCourse(course.id)"
        >
          <view class="adm-row-main">
            <view class="adm-row-title">
              <text class="adm-row-title-text">{{ course.name }}</text>
              <admin-tag v-if="course.id === selectedCourseId" text="当前" tone="primary" />
            </view>
            <view class="adm-row-metrics">
              <text class="adm-metric"><text class="adm-metric-num">{{ course.document_count || 0 }}</text>文档</text>
              <text v-if="course.description" class="adm-metric ellipsis">{{ course.description }}</text>
            </view>
          </view>
          <view class="adm-row-side">
            <view class="adm-act" @tap.stop="openEdit(course)">
              <wd-icon name="edit" size="30rpx" />
            </view>
            <view class="adm-act is-danger" @tap.stop="askRemoveCourse(course)">
              <wd-icon name="delete" size="30rpx" />
            </view>
          </view>
        </view>
      </view>
    </admin-section>

    <!-- 文档管理：课程切换条就放在文档区顶部 -->
    <admin-section
      title="文档管理"
      :count="documents.length"
      :sub="selectedCourse ? selectedCourse.name : '未选择课程'"
    >
      <scroll-view v-if="courses.length" class="adm-entities" scroll-x :show-scrollbar="false" style="padding: 0 0 16rpx">
        <view
          v-for="course in courses"
          :key="course.id"
          class="adm-entity"
          :class="{ 'is-active': course.id === selectedCourseId }"
          @tap="selectCourse(course.id)"
        >
          <text>{{ course.name }}</text>
          <text class="adm-entity-count">{{ course.document_count || 0 }}</text>
        </view>
      </scroll-view>

      <admin-state v-if="detailLoading && !documents.length" state="loading" :rows="3" />
      <admin-state
        v-else-if="!selectedCourseId"
        state="empty"
        title="未选择课程"
        desc="先在上方选择或新建一门课程"
      />
      <admin-state
        v-else-if="!documents.length"
        state="empty"
        title="该课程暂无文档"
        desc="文档上传在课程详情页完成，上传后会自动出现在这里"
      />

      <view v-else class="adm-rows">
        <view v-for="doc in documents" :key="doc.id" class="adm-row">
          <view class="adm-row-main">
            <view class="adm-row-title">
              <text class="adm-row-title-text">{{ doc.filename }}</text>
            </view>
            <view class="adm-tags">
              <admin-tag :text="docStatusMeta(doc.status).text" :tone="docStatusMeta(doc.status).tone" />
              <admin-tag :text="fileFormatMeta(doc.file_format).text" tone="neutral" />
            </view>
            <view class="adm-row-metrics">
              <text class="adm-metric"><text class="adm-metric-num">{{ doc.page_count || 0 }}</text>{{ unitOfFormat(doc.file_format) }}</text>
              <text v-if="doc.error_message" class="adm-metric t-danger">{{ doc.error_message }}</text>
            </view>
          </view>
          <view class="adm-row-side">
            <view class="adm-act is-danger" @tap="askRemoveDocument(doc.id, doc.filename)">
              <wd-icon name="delete" size="30rpx" />
            </view>
          </view>
        </view>
      </view>
    </admin-section>

    <!-- 新建 / 编辑课程 -->
    <view v-if="formVisible" class="mask" @tap="closeForm">
      <view class="sheet" @tap.stop>
        <view class="adm-sheet-title">{{ formMode === 'create' ? '新建课程' : '编辑课程' }}</view>

        <view class="adm-form-head">
          <text class="label" style="margin-bottom: 0">课程名称</text>
          <text class="adm-form-counter">{{ form.name.length }}/30</text>
        </view>
        <input
          v-model="form.name"
          class="field"
          maxlength="30"
          placeholder="如：数据结构与算法"
          placeholder-class="field-ph"
        />

        <view v-if="formMode === 'create'" class="adm-form-row">
          <view class="adm-form-head">
            <text class="label" style="margin-bottom: 0">课程简介（可选）</text>
            <text class="adm-form-counter">{{ form.description.length }}/200</text>
          </view>
          <textarea
            v-model="form.description"
            class="field textarea"
            maxlength="200"
            placeholder="一句话说明这门课学什么"
            placeholder-class="field-ph"
          />
        </view>

        <text v-if="formError" class="adm-form-error">{{ formError }}</text>

        <view class="adm-confirm-actions">
          <button class="btn btn-ghost flex-1" :disabled="saving" @tap="closeForm">取消</button>
          <button class="btn btn-primary flex-1" :disabled="saving" @tap="submitForm">
            {{ saving ? '保存中…' : formMode === 'create' ? '创建' : '保存' }}
          </button>
        </view>
      </view>
    </view>

    <!-- 删除确认 -->
    <admin-confirm
      :visible="confirmState.visible"
      :title="confirmState.title"
      :target="confirmState.name"
      :impacts="confirmState.impacts"
      :loading="submitting"
      @cancel="closeConfirm"
      @confirm="submitConfirm"
    />
  </admin-shell>
</template>
