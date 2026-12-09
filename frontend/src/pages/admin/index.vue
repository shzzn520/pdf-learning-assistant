<!-- 管理后台：沿用现有 uni-app 页面结构与设计令牌，集中管理本人课程与文档。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { courseApi, documentApi, statsApi } from '../../api'
import { goBackFrom, navigateWithSource } from '../../utils/nav'
import { DOC_STATUS_TEXT } from '../../utils/format'
import type { Course, CourseDetail, StatsSummary } from '../../types/api'

const from = ref('')
const stats = ref<StatsSummary | null>(null)
const courses = ref<Course[]>([])
const selectedCourseId = ref(0)
const detail = ref<CourseDetail | null>(null)
const loading = ref(true)
const creating = ref(false)
const renaming = ref<Course | null>(null)
const renameValue = ref('')
const form = ref({ name: '', description: '' })
const saving = ref(false)

/** 当前选中的统计卡（点击后保持高亮，作为明确的选中反馈）。 */
const activeStat = ref<'courses' | 'documents' | 'knowledge' | 'answers'>('')

/**
 * 统计卡点击：切换选中态并执行对应的轻量联动。
 * 课程/文档/知识点卡仅定位到对应管理区，不改变数据逻辑；今日答题跳详情页。
 */
function tapStat(key: 'courses' | 'documents' | 'knowledge' | 'answers'): void {
  activeStat.value = key
  if (key === 'answers') {
    navigateWithSource('/pages/stats/answers')
    return
  }
  const selector = key === 'documents' ? '#doc-section' : '#course-section'
  uni.pageScrollTo({ selector, duration: 200 })
}

const documents = computed(() => detail.value?.documents || [])
const knowledgeCount = computed(() =>
  (stats.value?.courses || []).reduce((sum, item) => sum + (item.knowledge_count || 0), 0)
)

async function load(): Promise<void> {
  loading.value = true
  try {
    const [summary, list] = await Promise.all([statsApi.summary(), courseApi.list()])
    stats.value = summary
    courses.value = list || []
    if (!courses.value.some((item) => item.id === selectedCourseId.value)) {
      selectedCourseId.value = courses.value[0]?.id || 0
    }
    await loadDetail()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

async function loadDetail(): Promise<void> {
  if (!selectedCourseId.value) {
    detail.value = null
    return
  }
  try {
    detail.value = await courseApi.detail(selectedCourseId.value)
  } catch (e) {
    detail.value = null
  }
}

function selectCourse(id: number): void {
  if (selectedCourseId.value === id) return
  selectedCourseId.value = id
  void loadDetail()
}

async function createCourse(): Promise<void> {
  const name = form.value.name.trim()
  if (!name) {
    uni.showToast({ title: '请输入课程名称', icon: 'none' })
    return
  }
  saving.value = true
  try {
    await courseApi.create({ name, description: form.value.description.trim() })
    creating.value = false
    form.value = { name: '', description: '' }
    uni.showToast({ title: '课程已创建', icon: 'success' })
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    saving.value = false
  }
}

function openRename(course: Course): void {
  renaming.value = course
  renameValue.value = course.name
}

async function submitRename(): Promise<void> {
  const course = renaming.value
  const name = renameValue.value.trim()
  if (!course || !name) {
    uni.showToast({ title: '请输入课程名称', icon: 'none' })
    return
  }
  saving.value = true
  try {
    await courseApi.update(course.id, { name })
    renaming.value = null
    uni.showToast({ title: '已保存', icon: 'success' })
    await load()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    saving.value = false
  }
}

function removeCourse(course: Course): void {
  uni.showModal({
    title: '删除课程',
    content: `删除「${course.name}」会一并移除其文档与知识点，无法恢复。`,
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await courseApi.remove(course.id)
        uni.showToast({ title: '已删除', icon: 'success' })
        await load()
      } catch (e) {
        /* 请求层已提示 */
      }
    }
  })
}

function removeDocument(id: number, name: string): void {
  uni.showModal({
    title: '删除文档',
    content: `删除「${name}」后其知识点、题目与答题记录将一并清除。`,
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await documentApi.remove(id)
        uni.showToast({ title: '已删除', icon: 'success' })
        await load()
      } catch (e) {
        /* 请求层已提示 */
      }
    }
  })
}

function back(): void {
  goBackFrom(from.value, 'pages/profile/index')
}

onLoad((options: Record<string, string>) => {
  from.value = options.from || ''
})
onShow(() => {
  load()
})
</script>

<template>
  <view class="page stack">
    <view class="head row between">
      <text class="section-action" @tap="back">‹ 返回</text>
      <text class="title">管理后台</text>
      <text class="t-caption t-muted">内容与课程管理</text>
    </view>

    <view class="grid-2">
      <view
        class="stat-card is-tappable"
        :class="{ selected: activeStat === 'courses' }"
        hover-class="stat-hover"
        @tap="tapStat('courses')"
      >
        <text class="stat-num">{{ courses.length }}</text>
        <text class="stat-label">课程总数<text class="stat-go">›</text></text>
      </view>
      <view
        class="stat-card is-accent is-tappable"
        :class="{ selected: activeStat === 'documents' }"
        hover-class="stat-hover"
        @tap="tapStat('documents')"
      >
        <text class="stat-num">{{ stats?.courses?.reduce((sum, item) => sum + (item.document_count || 0), 0) || 0 }}</text>
        <text class="stat-label">文档总数<text class="stat-go">›</text></text>
      </view>
      <view
        class="stat-card is-success is-tappable"
        :class="{ selected: activeStat === 'knowledge' }"
        hover-class="stat-hover"
        @tap="tapStat('knowledge')"
      >
        <text class="stat-num">{{ knowledgeCount }}</text>
        <text class="stat-label">知识点总数<text class="stat-go">›</text></text>
      </view>
      <view
        class="stat-card is-warning is-tappable"
        :class="{ selected: activeStat === 'answers' }"
        hover-class="stat-hover"
        @tap="tapStat('answers')"
      >
        <text class="stat-num">{{ stats?.answered_today || 0 }}</text>
        <text class="stat-label">今日答题<text class="stat-go">›</text></text>
      </view>
    </view>

    <view id="course-section" class="card">
      <view class="section-head">
        <text class="section-title">课程管理</text>
        <text class="section-action" @tap="creating = true">+ 新建课程</text>
      </view>
      <view v-if="loading" class="t-caption t-muted">正在加载…</view>
      <view v-else-if="!courses.length" class="t-caption t-muted">暂无课程</view>
      <view v-for="course in courses" :key="course.id" class="row-item">
        <view class="li-main" @tap="selectCourse(course.id)">
          <view class="name ellipsis" :class="{ active: course.id === selectedCourseId }">{{ course.name }}</view>
          <view class="t-caption t-muted">{{ course.document_count || 0 }} 个文档</view>
        </view>
        <text class="section-action" @tap="openRename(course)">编辑</text>
        <text class="section-action danger" @tap="removeCourse(course)">删除</text>
      </view>
    </view>

    <view id="doc-section" class="card">
      <view class="section-head">
        <text class="section-title">文档管理</text>
        <text class="t-caption t-muted">{{ detail?.name || '未选择课程' }}</text>
      </view>
      <view v-if="!documents.length" class="t-caption t-muted">该课程暂无文档</view>
      <view v-for="doc in documents" :key="doc.id" class="row-item">
        <view class="li-main">
          <view class="name ellipsis">{{ doc.filename }}</view>
          <view class="t-caption t-muted">{{ DOC_STATUS_TEXT[doc.status] || doc.status }} · {{ doc.page_count || 0 }} 页</view>
        </view>
        <text class="section-action danger" @tap="removeDocument(doc.id, doc.filename)">删除</text>
      </view>
    </view>

    <view v-if="creating" class="mask" @tap="creating = false">
      <view class="sheet" @tap.stop>
        <view class="sheet-title">新建课程</view>
        <view class="label">课程名称</view>
        <input v-model="form.name" class="field" maxlength="30" placeholder="如：数据结构与算法" placeholder-class="field-ph" />
        <view class="label mt-3">课程简介（可选）</view>
        <textarea
          v-model="form.description"
          class="field textarea"
          maxlength="200"
          placeholder="一句话说明这门课学什么"
          placeholder-class="field-ph"
        />
        <view class="sheet-actions">
          <button class="btn btn-ghost flex-1" @tap="creating = false">取消</button>
          <button class="btn btn-primary flex-1" :disabled="saving" @tap="createCourse">
            {{ saving ? '创建中…' : '创建' }}
          </button>
        </view>
      </view>
    </view>

    <view v-if="renaming" class="mask" @tap="renaming = null">
      <view class="sheet" @tap.stop>
        <view class="sheet-title">编辑课程名称</view>
        <view class="label">课程名称</view>
        <input v-model="renameValue" class="field" maxlength="30" placeholder-class="field-ph" />
        <view class="sheet-actions">
          <button class="btn btn-ghost flex-1" @tap="renaming = null">取消</button>
          <button class="btn btn-primary flex-1" :disabled="saving" @tap="submitRename">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }

/* 统计卡：悬停/点击/选中三级反馈（仅本页生效，不改全局样式） */
.is-tappable { cursor: pointer; }
.stat-go { margin-left: 6rpx; color: $text-faint; font-size: $fs-caption; }
/* 选中态：主色描边 + 淡色底 + 右上角勾选角标 */
.stat-card.selected {
  border-color: $primary;
  background: $primary-lighter;
  box-shadow: 0 8rpx 22rpx rgba(79, 70, 229, 0.16);
}
.stat-card.selected::after {
  content: '✓'; position: absolute; top: 10rpx; right: 12rpx;
  width: 30rpx; height: 30rpx; line-height: 30rpx; text-align: center;
  border-radius: 999rpx; background: $primary; color: $text-inverse;
  font-size: 20rpx; font-weight: 700;
}
/* 按压态：hover-class 在触屏按下时叠加 */
.stat-hover { transform: scale(0.97); opacity: 0.92; }
@media (hover: hover) and (pointer: fine) {
  .is-tappable:hover { border-color: $primary; transform: translateY(-4rpx); box-shadow: $shadow-float; }
  .is-tappable:hover .stat-go { color: $primary; }
}
@media (prefers-reduced-motion: reduce) {
  .is-tappable:hover, .stat-hover { transform: none; }
}

.row-item { display: flex; align-items: center; gap: $sp-2; padding: $sp-2 0; border-bottom: 1rpx solid $border-light; }
.row-item:last-child { border-bottom: 0; }
.name { font-size: $fs-small; color: $text-main; }
.name.active { color: $primary; font-weight: 600; }
.danger { color: $danger; }
.mask {
  position: fixed; left: 0; right: 0; top: 0; bottom: 0; z-index: 20;
  background: rgba(15, 23, 42, 0.42); display: flex; align-items: flex-end;
}
.sheet { width: 100%; padding: $sp-4; border-radius: $radius-lg $radius-lg 0 0; background: $bg-card; }
.sheet-title { font-size: $fs-h2; font-weight: 700; color: $text-main; margin-bottom: $sp-3; }
.sheet-actions { display: flex; gap: $sp-2; margin-top: $sp-4; }
</style>
