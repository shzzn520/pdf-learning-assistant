<!-- 课程详情（spec 3 课程详情页）：课程信息 + 文档列表 + 上传 PDF + 删除文档。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onPullDownRefresh } from '@dcloudio/uni-app'
import { courseApi, documentApi } from '../../api'
import { MAX_UPLOAD_MB } from '../../api/config'
import { DOC_STATUS_TEXT, fileSize, fromNow } from '../../utils/format'
import FadeIn from '../../components/animate/FadeIn.vue'
import type { CourseDetail, DocumentItem } from '../../types/api'

const courseId = ref<number>(0)
const course = ref<CourseDetail | null>(null)
const loading = ref(true)
const uploading = ref(false)

const documents = computed(() => course.value?.documents || [])
const parsedCount = computed(() => documents.value.filter((d) => d.status === 'parsed').length)

function statusClass(status) {
  if (status === 'parsed') return 'badge-success'
  if (status === 'failed') return 'badge-danger'
  if (status === 'parsing') return 'badge-warning'
  return 'badge-neutral'
}

function statusText(status) {
  return DOC_STATUS_TEXT[status] || status || '未知'
}

async function load(): Promise<void> {
  if (!courseId.value) return
  try {
    course.value = await courseApi.detail(courseId.value)
  } catch (e) {
    /* 请求层已提示；课程不存在时会停留在空态 */
  } finally {
    loading.value = false
  }
}

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.id)
  if (!courseId.value) {
    uni.showToast({ title: '缺少课程参数', icon: 'none' })
    return
  }
  load()
})

onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

/** 从聊天记录中选择 PDF（小程序唯一可拿到用户文件的方式）。 */
function pickPdf() {
  uni.chooseMessageFile({
    count: 1,
    type: 'file',
    extension: ['pdf'],
    success: (res) => {
      const file = res.tempFiles && res.tempFiles[0]
      if (!file) return
      if (!/\.pdf$/i.test(file.name || file.path || '')) {
        uni.showToast({ title: '请选择 PDF 文件', icon: 'none' })
        return
      }
      if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
        uni.showToast({ title: `文件不能超过 ${MAX_UPLOAD_MB}MB`, icon: 'none' })
        return
      }
      doUpload(file)
    },
    fail: () => {
      /* 用户取消不提示 */
    }
  })
}

async function doUpload(file: { path: string; size: number; name?: string }): Promise<void> {
  uploading.value = true
  uni.showLoading({ title: '上传并解析中…', mask: true })
  try {
    const data = await documentApi.upload(courseId.value, file.path)
    uni.hideLoading()
    if (data.status === 'failed') {
      // 解析失败是业务结果而非网络错误：把具体原因告诉用户（AC-02 边界）
      uni.showModal({
        title: '解析失败',
        content: data.error_message || '未能从 PDF 中提取文字，可能是扫描版或加密文件',
        showCancel: false
      })
    } else {
      uni.showToast({ title: `已生成 ${data.knowledge_count || 0} 个知识点`, icon: 'none' })
    }
    await load()
  } catch (e) {
    uni.hideLoading()
    if (e.message && e.message !== 'upload') {
      uni.showToast({ title: e.message, icon: 'none' })
    }
  } finally {
    uploading.value = false
  }
}

function goDocument(id: number): void {
  uni.navigateTo({ url: `/pages/document/detail?id=${id}` })
}

function removeDocument(doc: DocumentItem): void {
  uni.showModal({
    title: '删除文档',
    content: `删除「${doc.filename}」后，其知识点、题目与答题记录将一并清除，无法恢复。`,
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await documentApi.remove(doc.id)
        uni.showToast({ title: '已删除', icon: 'success' })
        await load()
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}

function removeCourse() {
  uni.showModal({
    title: '删除课程',
    content: '课程下的所有文档与学习数据都会删除，确定继续？',
    confirmText: '删除',
    confirmColor: '#dc2626',
    success: async (res) => {
      if (!res.confirm) return
      try {
        const data = await courseApi.remove(courseId.value)
        uni.showToast({ title: `已删除 ${data.deleted_documents} 个文档`, icon: 'none' })
        setTimeout(() => uni.navigateBack(), 600)
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}
</script>

<template>
  <view class="page stack">
    <view v-if="loading" class="card skeleton">
      <view class="skeleton-line w60" />
      <view class="skeleton-line w90" />
      <view class="skeleton-line w40" />
    </view>

    <template v-else-if="course">
      <FadeIn>
        <view class="card head-card">
          <view class="row between">
            <view class="flex-1">
              <view class="head-title">{{ course.name }}</view>
              <view class="head-desc">{{ course.description || '暂无课程简介' }}</view>
            </view>
            <view class="head-badge">
              <text class="head-badge-num">{{ documents.length }}</text>
              <text class="head-badge-label">文档</text>
            </view>
          </view>
          <view class="head-meta">
            <text>已解析 {{ parsedCount }} 个</text>
            <text class="dot">·</text>
            <text>更新于 {{ fromNow(course.updated_at) }}</text>
          </view>
          <view class="head-actions">
            <button class="btn btn-primary flex-1" :disabled="uploading" @tap="pickPdf">
              <wd-icon name="cloud-upload" size="30rpx" color="#ffffff" />
              <text class="ml">上传 PDF</text>
            </button>
            <button class="btn btn-danger btn-width" @tap="removeCourse">删除课程</button>
          </view>
          <view class="hint">小程序需从聊天记录选择文件：先把 PDF 发到「文件传输助手」即可</view>
        </view>
      </FadeIn>

      <view class="section-head">
        <text class="section-title">文档列表</text>
        <text class="t-caption t-muted">{{ documents.length }} 个</text>
      </view>

      <view v-if="!documents.length" class="card empty">
        <wd-icon name="file-add" size="72rpx" color="#c3d2d1" />
        <text>还没有文档，上传一份 PDF 试试</text>
        <button class="btn btn-primary btn-sm" @tap="pickPdf">上传 PDF</button>
      </view>

      <view v-else class="stack">
        <view v-for="doc in documents" :key="doc.id" class="card doc-card" @tap="goDocument(doc.id)">
          <view class="row between">
            <view class="row flex-1 doc-title-row">
              <wd-icon name="file-pdf" size="34rpx" color="#0f766e" />
              <text class="doc-name ellipsis">{{ doc.filename }}</text>
            </view>
            <view class="badge" :class="statusClass(doc.status)">{{ statusText(doc.status) }}</view>
          </view>

          <view class="doc-meta">
            <text>{{ doc.page_count || 0 }} 页</text>
            <text class="dot">·</text>
            <text>{{ fileSize(doc.file_size) }}</text>
            <text class="dot">·</text>
            <text>{{ fromNow(doc.created_at) }}</text>
          </view>

          <view v-if="doc.status === 'failed' && doc.error_message" class="doc-error">
            {{ doc.error_message }}
          </view>

          <view class="doc-foot row between">
            <text class="doc-enter">{{ doc.status === 'parsed' ? '查看知识点 ›' : '查看详情 ›' }}</text>
            <view class="doc-delete" @tap.stop="removeDocument(doc)">
              <wd-icon name="delete" size="28rpx" color="#dc2626" />
              <text>删除</text>
            </view>
          </view>
        </view>
      </view>
    </template>

    <view v-else class="card empty">
      <wd-icon name="error-circle" size="64rpx" color="#c3d2d1" />
      <text>课程不存在或已删除</text>
      <button class="btn btn-ghost btn-sm" @tap="load">重新加载</button>
    </view>
  </view>
</template>

<style scoped>
.head-card {
  padding: 32rpx 28rpx 24rpx;
}
.head-title {
  font-size: 38rpx;
  font-weight: 700;
  color: #134e4a;
  line-height: 1.3;
}
.head-desc {
  margin-top: 8rpx;
  font-size: 25rpx;
  color: #64748b;
  line-height: 1.55;
}
.head-badge {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 108rpx;
  height: 108rpx;
  border-radius: 20rpx;
  background: #f0fdfa;
  border: 1rpx solid #ccfbf1;
  flex-shrink: 0;
  margin-left: 16rpx;
}
.head-badge-num {
  font-size: 40rpx;
  font-weight: 700;
  color: #0f766e;
  line-height: 1;
}
.head-badge-label {
  margin-top: 6rpx;
  font-size: 20rpx;
  color: #64748b;
}
.head-meta {
  margin-top: 20rpx;
  font-size: 22rpx;
  color: #94a3b8;
  display: flex;
  align-items: center;
  gap: 8rpx;
}
.dot {
  color: #cbd5e1;
}
.head-actions {
  display: flex;
  gap: 16rpx;
  margin-top: 26rpx;
}
.btn-width {
  padding: 0 28rpx;
  flex-shrink: 0;
}
.ml {
  margin-left: 10rpx;
}
.hint {
  margin-top: 16rpx;
  font-size: 21rpx;
  color: #94a3b8;
  line-height: 1.5;
}

.doc-card {
  padding: 24rpx 28rpx;
}
.doc-title-row {
  gap: 12rpx;
  min-width: 0;
  padding-right: 16rpx;
}
.doc-name {
  font-size: 29rpx;
  font-weight: 600;
  color: #134e4a;
  max-width: 400rpx;
}
.doc-meta {
  margin-top: 12rpx;
  font-size: 22rpx;
  color: #94a3b8;
  display: flex;
  align-items: center;
  gap: 8rpx;
}
.doc-error {
  margin-top: 14rpx;
  padding: 14rpx 18rpx;
  border-radius: 12rpx;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 22rpx;
  line-height: 1.5;
}
.doc-foot {
  margin-top: 18rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid #edf2f2;
}
.doc-enter {
  font-size: 23rpx;
  color: #0f766e;
  font-weight: 600;
}
.doc-delete {
  display: flex;
  align-items: center;
  gap: 6rpx;
  font-size: 22rpx;
  color: #dc2626;
  padding: 6rpx 4rpx 6rpx 16rpx;
}

.skeleton-line {
  height: 32rpx;
  border-radius: 8rpx;
  background: #eef4f3;
  margin-bottom: 20rpx;
}
.w60 { width: 60%; }
.w90 { width: 90%; }
.w40 { width: 40%; }
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 72rpx 24rpx;
  color: #94a3b8;
  font-size: 26rpx;
  text-align: center;
}
</style>
