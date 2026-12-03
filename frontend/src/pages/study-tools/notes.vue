<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { courseApi, documentApi } from '../../api'
import type { CourseDetail, DocumentDetail, DocumentItem, DocumentNote } from '../../types/api'
import { pageRange, unitOfFormat } from '../../utils/format'

const courseId = ref(0)
const documentId = ref(0)
const course = ref<CourseDetail | null>(null)
const document = ref<DocumentDetail | null>(null)
const notes = ref<DocumentNote[]>([])
const loading = ref(true)
const saving = ref(false)
const editingId = ref(0)
const content = ref('')
const quote = ref('')
const pageStart = ref(1)
const pageEnd = ref(1)
const unit = computed(() => unitOfFormat(document.value?.file_format))
const docs = computed(() => course.value?.documents || [])
const formTitle = computed(() => editingId.value ? '编辑笔记' : '添加笔记')

async function loadDocument(id: number): Promise<void> {
  documentId.value = id
  loading.value = true
  try {
    const [detail, noteList] = await Promise.all([
      documentApi.detail(id),
      documentApi.notes(id)
    ])
    document.value = detail
    notes.value = noteList
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onLoad(async (options: Record<string, string>) => {
  courseId.value = Number(options.courseId) || 0
  const requestedDocumentId = Number(options.documentId) || 0
  if (requestedDocumentId) {
    await loadDocument(requestedDocumentId)
    return
  }
  if (!courseId.value) {
    uni.showToast({ title: '请从课程或文档中打开笔记', icon: 'none' })
    loading.value = false
    return
  }
  try {
    course.value = await courseApi.detail(courseId.value)
    const first = course.value.documents.find((item) => item.status === 'parsed')
    if (first) await loadDocument(first.id)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
})

function chooseDocument(item: DocumentItem): void {
  if (item.status !== 'parsed') {
    uni.showToast({ title: '文档解析完成后才能添加笔记', icon: 'none' })
    return
  }
  resetForm()
  loadDocument(item.id)
}

function resetForm(): void {
  editingId.value = 0
  content.value = ''
  quote.value = ''
  pageStart.value = 1
  pageEnd.value = 1
}

function editNote(note: DocumentNote): void {
  editingId.value = note.id
  content.value = note.content
  quote.value = note.quote || ''
  pageStart.value = note.page_start
  pageEnd.value = note.page_end
}

async function saveNote(): Promise<void> {
  if (!documentId.value || saving.value) return
  if (!content.value.trim()) {
    uni.showToast({ title: '请先写下笔记内容', icon: 'none' })
    return
  }
  if (!Number.isInteger(pageStart.value) || !Number.isInteger(pageEnd.value) ||
      pageStart.value < 1 || pageEnd.value < pageStart.value ||
      pageEnd.value > Math.max(1, document.value?.page_count || 1)) {
    uni.showToast({ title: `页码范围须在 1 至 ${document.value?.page_count || 1} 之间`, icon: 'none' })
    return
  }
  saving.value = true
  try {
    const payload = {
      content: content.value.trim(),
      page_start: pageStart.value,
      page_end: pageEnd.value,
      quote: quote.value.trim() || undefined
    }
    if (editingId.value) {
      await documentApi.updateNote(documentId.value, editingId.value, payload)
    } else {
      await documentApi.createNote(documentId.value, payload)
    }
    resetForm()
    notes.value = await documentApi.notes(documentId.value)
    uni.showToast({ title: '笔记已保存', icon: 'success' })
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    saving.value = false
  }
}

function removeNote(note: DocumentNote): void {
  uni.showModal({
    title: '删除笔记',
    content: '确定删除这条笔记吗？',
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (result) => {
      if (!result.confirm) return
      try {
        await documentApi.removeNote(documentId.value, note.id)
        notes.value = notes.value.filter((item) => item.id !== note.id)
        if (editingId.value === note.id) resetForm()
      } catch (e) {
        /* 请求层已提示 */
      }
    }
  })
}
</script>

<template>
  <view class="page stack">
    <view class="intro">
      <view class="title">文档笔记</view>
      <view class="subtitle">记录摘录、想法和来源位置，复习时快速回到原文。</view>
    </view>

    <view v-if="!document && docs.length" class="card">
      <view class="choose-title">选择文档</view>
      <view v-for="item in docs" :key="item.id" class="doc-row" @tap="chooseDocument(item)">
        <view class="doc-info">
          <view class="doc-name">{{ item.filename }}</view>
          <view class="doc-meta">{{ item.status === 'parsed' ? `${item.page_count} ${unitOfFormat(item.file_format)}` : '尚未解析完成' }}</view>
        </view>
        <text class="chevron">›</text>
      </view>
    </view>

    <template v-if="document">
      <view class="selected-doc">
        <view class="doc-name">{{ document.filename }}</view>
        <view class="doc-meta">{{ document.page_count }} {{ unit }}</view>
      </view>

      <view class="card form-card">
        <view class="form-title">{{ formTitle }}</view>
        <view class="field-label">来源 {{ unit }}范围</view>
        <view class="page-fields">
          <input v-model.number="pageStart" class="field page-input" type="number" />
          <text class="range-sep">至</text>
          <input v-model.number="pageEnd" class="field page-input" type="number" />
          <text class="field-unit">{{ unit }}</text>
        </view>
        <view class="field-label">摘录（可选）</view>
        <textarea v-model="quote" class="field text-area quote-area" maxlength="1000" placeholder="粘贴想保留的原文" placeholder-class="field-ph" />
        <view class="field-label">我的笔记</view>
        <textarea v-model="content" class="field text-area" maxlength="2000" placeholder="写下理解、疑问或复习提醒…" placeholder-class="field-ph" />
        <view class="form-actions">
          <button v-if="editingId" class="btn btn-ghost" @tap="resetForm">取消编辑</button>
          <button class="btn btn-primary flex-1" :disabled="saving" @tap="saveNote">{{ saving ? '保存中…' : (editingId ? '保存修改' : '添加笔记') }}</button>
        </view>
      </view>

      <view class="section-head">
        <text class="section-title">已保存的笔记</text>
        <text class="note-count">{{ notes.length }} 条</text>
      </view>
      <view v-if="loading" class="card empty">正在加载笔记…</view>
      <view v-else-if="!notes.length" class="card empty">还没有笔记，从上方记录第一条想法吧。</view>
      <view v-for="note in notes" :key="note.id" class="card note-card">
        <view class="note-top">
          <text class="badge">{{ pageRange(note.page_start, note.page_end, unit) }}</text>
          <view class="note-actions">
            <text @tap="editNote(note)">编辑</text>
            <text class="delete-action" @tap="removeNote(note)">删除</text>
          </view>
        </view>
        <view v-if="note.quote" class="quote">{{ note.quote }}</view>
        <view class="note-content">{{ note.content }}</view>
      </view>
    </template>
    <view v-else-if="!loading && !docs.length" class="card empty">
      这门课程还没有文档，请先上传并解析文档。
    </view>
  </view>
</template>

<style scoped lang="scss">
.intro { padding: 8rpx 4rpx 4rpx; }
.title { color: $text-main; font-size: 40rpx; font-weight: 700; }
.subtitle { margin-top: 8rpx; color: $text-secondary; font-size: 23rpx; line-height: 1.55; }
.choose-title, .form-title { color: $text-main; font-size: 27rpx; font-weight: 700; }
.doc-row { min-height: 88rpx; display: flex; align-items: center; justify-content: space-between; gap: 12rpx; border-bottom: 1rpx solid $border-light; }
.doc-row:last-child { border-bottom: 0; }
.doc-info { flex: 1; min-width: 0; }
.doc-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: $text-main; font-size: 25rpx; font-weight: 600; }
.doc-meta { margin-top: 5rpx; color: $text-muted; font-size: 21rpx; }
.chevron { color: #94a3b8; font-size: 40rpx; }
.selected-doc { padding: 4rpx 4rpx 2rpx; }
.form-card { padding: 28rpx; }
.field-label { margin-top: 22rpx; margin-bottom: 10rpx; color: $text-secondary; font-size: 22rpx; font-weight: 600; }
.page-fields { display: flex; align-items: center; gap: 12rpx; }
.page-input { width: 140rpx; height: 68rpx; padding: 0 16rpx; text-align: center; }
.range-sep, .field-unit { color: $text-muted; font-size: 22rpx; }
.text-area { width: 100%; min-height: 145rpx; box-sizing: border-box; padding: 16rpx; border-radius: $radius-md; background: #f8fafc; color: $text-main; font-size: 23rpx; line-height: 1.55; }
.quote-area { min-height: 105rpx; }
.form-actions { display: flex; gap: 12rpx; margin-top: 20rpx; }
.note-count { color: $text-muted; font-size: 22rpx; }
.note-card { padding: 24rpx; }
.note-top { display: flex; align-items: center; justify-content: space-between; gap: 10rpx; }
.note-actions { display: flex; gap: 22rpx; color: $primary; font-size: 22rpx; }
.delete-action { color: #dc2626; }
.quote { margin-top: 18rpx; padding: 16rpx 18rpx; border-radius: $radius-sm; background: #f1f5f9; color: $text-secondary; font-size: 22rpx; line-height: 1.55; white-space: pre-wrap; }
.note-content { margin-top: 16rpx; color: $text-main; font-size: 24rpx; line-height: 1.65; white-space: pre-wrap; }
</style>
