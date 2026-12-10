<!-- 课程详情（spec 3 课程详情页）：课程信息 + 文档列表 + 上传文档(PDF/Word/MD) + 删除文档。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow, onPullDownRefresh, onUnload } from '@dcloudio/uni-app'
import { courseApi, documentApi } from '../../api'
import { ERR, MAX_UPLOAD_MB } from '../../api/config'
import { DOC_STATUS_TEXT, fileSize, fromNow } from '../../utils/format'
import { IMAGE_BLOCK_MESSAGE, isBlockedImageName } from '../../utils/imageFilter'
import FadeIn from '../../components/animate/FadeIn.vue'
import type { CourseDetail, DocumentItem } from '../../types/api'

const courseId = ref<number>(0)
const course = ref<CourseDetail | null>(null)
const loading = ref(true)
const uploading = ref(false)
/** 每次 onShow 递增，驱动入场动画重播（含从练习/文档页返回时） */
const pageTick = ref(0)

/** 粘贴文本面板 */
const textPanelOpen = ref(false)
const textContent = ref('')

function openTextPanel(): void {
  textPanelOpen.value = true
}

function closeTextPanel(): void {
  textPanelOpen.value = false
}

async function submitTextContent(): Promise<void> {
  const ok = await submitText(textContent.value)
  if (ok) {
    textContent.value = ''
    closeTextPanel()
  }
}

const documents = computed(() => course.value?.documents || [])
const parsedCount = computed(() => documents.value.filter((d) => d.status === 'parsed').length)

/** 页面卸载后停止轮询，避免后台请求泄漏。 */
let parsePollActive = true
onUnload(() => { parsePollActive = false })

/**
 * 异步解析轮询：上传返回 parsing 后每 1.5s 查询状态，最多 120 次（约 3 分钟）。
 * 小程序逻辑层无 requestAnimationFrame，统一用 setTimeout 做定时。
 */
async function waitForParse(documentId: number, label: string): Promise<void> {
  for (let i = 0; i < 120 && parsePollActive; i++) {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    if (!parsePollActive) return
    try {
      const status = await documentApi.parseStatus(documentId)
      if (status.status === 'parsed' || status.status === 'failed') {
        if (status.status === 'parsed') {
          uni.showToast({ title: `${label}已生成 ${status.knowledge_count || 0} 个知识点`, icon: 'none' })
        } else {
          uni.showModal({
            title: '解析失败',
            content: status.error_message || `未能从${label}中提取知识点`,
            showCancel: false
          })
        }
        await load()
        return
      }
    } catch (e) {
      /* 轮询期间网络抖动可忽略，下一轮继续 */
    }
  }
}

function statusClass(status) {
  if (status === 'parsed') return 'badge-success'
  if (status === 'failed') return 'badge-danger'
  if (status === 'parsing') return 'badge-warning'
  return 'badge-neutral'
}

function statusText(status) {
  return DOC_STATUS_TEXT[status] || status || '未知'
}

/** 来源格式 → 展示名 / 图标 / 单位 / 主色；缺省按 pdf 兼容旧数据。 */
const FORMAT_META: Record<string, { label: string; icon: string; unit: string; color: string }> = {
  pdf: { label: 'PDF', icon: 'file-pdf', unit: '页', color: '#dc2626' },
  docx: { label: 'Word', icon: 'file-word', unit: '节', color: '#2563eb' },
  md: { label: 'Markdown', icon: 'file', unit: '节', color: '#4f46e5' },
  image: { label: '图片', icon: 'image', unit: '图', color: '#7c3aed' },
  text: { label: '文本', icon: 'file-paste', unit: '段', color: '#0891b2' }
}

/** 支持格式的展示顺序（空态标签用）。 */
const SUPPORTED_FORMATS = [
  { ext: 'pdf', label: 'PDF', icon: 'file-pdf', color: '#dc2626' },
  { ext: 'docx', label: 'Word', icon: 'file-word', color: '#2563eb' },
  { ext: 'md', label: 'Markdown', icon: 'file', color: '#4f46e5' },
  { ext: 'image', label: '图片', icon: 'image', color: '#7c3aed' }
]

function formatMeta(doc: DocumentItem) {
  return FORMAT_META[doc.file_format || 'pdf'] || FORMAT_META.pdf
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

/** 首次 onShow 紧跟在 onLoad 之后，跳过以免重复请求；后续返回才刷新 */
let firstShow = true

onLoad((options: Record<string, string>) => {
  courseId.value = Number(options.id)
  if (!courseId.value) {
    uni.showToast({ title: '缺少课程参数', icon: 'none' })
    return
  }
  load()
})

onShow(() => {
  pageTick.value++
  // onLoad 已经取过一次，首次 onShow 不重复请求；
  // 之后的 onShow（从文档详情/练习页返回）要刷新，否则文档数与解析状态还是旧的
  if (firstShow) {
    firstShow = false
    return
  }
  if (courseId.value) load()
})

onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

/** 支持的文档格式：PDF / Word(.docx) / Markdown(.md) / 纯文本(.txt) / 图片。 */
const ACCEPTED_EXT = ['pdf', 'docx', 'md', 'txt', 'png', 'jpg', 'jpeg', 'webp', 'bmp', 'gif']
const IMAGE_EXT = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'gif']
const ACCEPT_HINT = 'PDF、Word、Markdown、纯文本或图片'

/** H5 端判定：uni-app H5 运行时没有 chooseMessageFile，必须走原生 file input。 */
function isH5(): boolean {
  return typeof window !== 'undefined' && typeof document !== 'undefined'
}

/** 从本地选择文档：H5 走原生 file input，小程序走聊天记录。 */
function pickDocument() {
  // 先让用户选来源：文档走本地文件，图片走拍照/相册更自然
  uni.showActionSheet({
    itemList: ['从本地电脑选择文件', '拍照或从相册选图片'],
    success: (res) => {
      if (res.tapIndex === 0) {
        if (isH5()) chooseFromLocalFile()
        else chooseFromChat()
      } else chooseImageFile()
    },
    fail: () => {
      /* 用户取消 */
    }
  })
}

/** 缓存的隐藏文件输入框：复用同一个节点，避免每次点击都向 DOM 追加元素。 */
let h5FileInput: HTMLInputElement | null = null

/** 创建（或复用）隐藏的原生文件输入框，并把选择结果交给统一上传流程。 */
function getH5FileInput(): HTMLInputElement {
  if (h5FileInput) return h5FileInput

  // 原生 input 必须手动创建：uni-app 的 <input> 组件不支持 type="file"
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = ACCEPTED_EXT.map((ext) => `.${ext}`).join(',')
  input.style.display = 'none'
  input.addEventListener('change', () => {
    const file = input.files && input.files[0]
    // 先清空 value，保证重复选择同一个文件仍能触发 change
    input.value = ''
    if (!file) return
    const ext = (file.name.split('.').pop() || '').toLowerCase()
    if (!ACCEPTED_EXT.includes(ext)) {
      uni.showToast({ title: `仅支持 ${ACCEPT_HINT}`, icon: 'none' })
      return
    }
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      uni.showToast({ title: `文件不能超过 ${MAX_UPLOAD_MB}MB`, icon: 'none' })
      return
    }
    if (IMAGE_EXT.includes(ext) && isBlockedImageName(file.name)) {
      uni.showToast({ title: IMAGE_BLOCK_MESSAGE, icon: 'none' })
      return
    }
    doUpload({ path: '', size: file.size, name: file.name, nativeFile: file })
  })
  document.body.appendChild(input)
  h5FileInput = input
  return input
}

/** H5：打开系统文件选择框。 */
function chooseFromLocalFile(): void {
  getH5FileInput().click()
}

/** 小程序：从聊天记录中选择文档（小程序唯一可拿到用户文件的方式）。 */
function chooseFromChat(): void {
  uni.chooseMessageFile({
    count: 1,
    type: 'file',
    extension: ACCEPTED_EXT,
    success: (res) => {
      const file = res.tempFiles && res.tempFiles[0]
      if (!file) return
      const name = file.name || file.path || ''
      const ext = (name.split('.').pop() || '').toLowerCase()
      if (!ACCEPTED_EXT.includes(ext)) {
        uni.showToast({ title: `仅支持 ${ACCEPT_HINT}`, icon: 'none' })
        return
      }
      if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
        uni.showToast({ title: `文件不能超过 ${MAX_UPLOAD_MB}MB`, icon: 'none' })
        return
      }
      if (IMAGE_EXT.includes(ext) && isBlockedImageName(name)) {
        uni.showToast({ title: IMAGE_BLOCK_MESSAGE, icon: 'none' })
        return
      }
      doUpload(file)
    },
    fail: () => {
      /* 用户取消不提示 */
    }
  })
}

/** 拍照或从相册选择图片：走 chooseImage，返回的临时路径可直接上传。 */
function chooseImageFile(): void {
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    sourceType: ['album', 'camera'],
    success: (res) => {
      const path = (res.tempFilePaths && res.tempFilePaths[0]) || ''
      if (!path) return
      const file = res.tempFiles && res.tempFiles[0]
      const size = (file && file.size) || 0
      if (size > MAX_UPLOAD_MB * 1024 * 1024) {
        uni.showToast({ title: `图片不能超过 ${MAX_UPLOAD_MB}MB`, icon: 'none' })
        return
      }
      doUpload({ path, size, name: '图片' })
    },
    fail: () => {
      /* 用户取消不提示 */
    }
  })
}

async function doUpload(file: {
  path: string
  size: number
  name?: string
  nativeFile?: File
}): Promise<void> {
  // 统一兜底：任何入口的图片都先做一次文件名过滤
  if (file.name && isBlockedImageName(file.name)) {
    uni.showToast({ title: IMAGE_BLOCK_MESSAGE, icon: 'none' })
    return
  }
  uploading.value = true
  uni.showLoading({ title: '上传并解析中…', mask: true })
  try {
    const data = await documentApi.upload(courseId.value, file.path, file.nativeFile)
    uni.hideLoading()
    if (data.status === 'parsing' || data.status === 'uploaded') {
      // 异步解析：上传请求立即返回，改为后台轮询结果，不阻塞用户继续操作
      uni.showToast({ title: '已上传，正在后台解析', icon: 'none' })
      await load()
      void waitForParse(data.document_id, '文档')
      return
    }
    if (data.status === 'failed') {
      // 解析失败是业务结果而非网络错误：把具体原因告诉用户（AC-02 边界）
      uni.showModal({
        title: '解析失败',
        content: data.error_message || '未能从文档中提取文字，可能是扫描件识别失败或文件已加密',
        showCancel: false
      })
    } else {
      uni.showToast({ title: `已生成 ${data.knowledge_count || 0} 个知识点`, icon: 'none' })
    }
    await load()
  } catch (e) {
    uni.hideLoading()
    if (e.code === ERR.IMAGE_REJECTED) {
      uni.showToast({ title: IMAGE_BLOCK_MESSAGE, icon: 'none' })
    } else if (e.message && e.message !== 'upload') {
      uni.showToast({ title: e.message, icon: 'none' })
    }
  } finally {
    uploading.value = false
  }
}

/** 粘贴纯文本：直接提交给后端建档并抽取知识点。返回是否成功。 */
async function submitText(content: string): Promise<boolean> {
  const text = (content || '').trim()
  if (!text) {
    uni.showToast({ title: '请先输入文本内容', icon: 'none' })
    return false
  }
  uploading.value = true
  uni.showLoading({ title: '解析中…', mask: true })
  try {
    const data = await documentApi.createFromText(courseId.value, text)
    uni.hideLoading()
    if (data.status === 'parsing' || data.status === 'uploaded') {
      uni.showToast({ title: '已提交，正在后台解析', icon: 'none' })
      await load()
      void waitForParse(data.document_id, '文本')
      return true
    }
    if (data.status === 'failed') {
      uni.showModal({
        title: '解析失败',
        content: data.error_message || '未能从文本中抽取知识点',
        showCancel: false
      })
      return false
    }
    uni.showToast({ title: `已生成 ${data.knowledge_count || 0} 个知识点`, icon: 'none' })
    await load()
    return true
  } catch (e) {
    uni.hideLoading()
    if (e.message && e.message !== 'upload') {
      uni.showToast({ title: e.message, icon: 'none' })
    }
    return false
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
      <FadeIn :trigger="pageTick" :delay="150">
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
            <view class="head-meta-item">
              <wd-icon name="check-circle" size="24rpx" color="#047857" />
              <text>已解析 {{ parsedCount }} 个</text>
            </view>
            <text class="dot">·</text>
            <view class="head-meta-item">
              <wd-icon name="clock" size="24rpx" color="#9ca3af" />
              <text>更新于 {{ fromNow(course.updated_at) }}</text>
            </view>
          </view>

          <!-- 主操作独占一行，次要操作并列：触控目标更充足，层级更清晰 -->
          <button class="btn btn-primary btn-block head-btn" :disabled="uploading" @tap="pickDocument">
            <wd-icon name="cloud-upload" size="30rpx" color="#ffffff" />
            <text>上传文档</text>
          </button>
          <view class="head-actions">
            <button class="btn btn-secondary flex-1" :disabled="uploading" @tap="openTextPanel">
              <wd-icon name="file-paste" size="28rpx" color="#4f46e5" />
              <text>粘贴文本</text>
            </button>
            <button class="btn btn-danger flex-1" @tap="removeCourse">
              <wd-icon name="delete" size="28rpx" color="#dc2626" />
              <text>删除课程</text>
            </button>
          </view>

          <view class="hint">
            <wd-icon name="info-circle" size="22rpx" color="#9ca3af" />
            <text>支持 PDF / Word / Markdown / 纯文本 / 图片；图片会自动识别文字与图表</text>
          </view>
        </view>
      </FadeIn>

      <!-- 粘贴文本输入面板 -->
      <view v-if="textPanelOpen" class="mask" @tap="closeTextPanel">
        <view class="sheet sheet-text" @tap.stop>
          <view class="sheet-head">
            <text class="sheet-title">粘贴文本</text>
            <view class="sheet-close" @tap="closeTextPanel">
              <wd-icon name="close" size="34rpx" color="#6b7280" />
            </view>
          </view>
          <textarea
            v-model="textContent"
            class="sheet-input"
            placeholder="把要学习的正文粘贴到这里，空行分段会作为不同知识点来源"
            :maxlength="20000"
            auto-height
          />
          <view class="sheet-foot">
            <text class="t-caption t-muted t-num">{{ textContent.length }} 字</text>
            <view class="row gap-2">
              <button class="btn btn-ghost btn-sm" @tap="closeTextPanel">取消</button>
              <button class="btn btn-primary btn-sm" :disabled="uploading" @tap="submitTextContent">
                解析
              </button>
            </view>
          </view>
        </view>
      </view>

      <view class="section-head">
        <text class="section-title">文档列表</text>
        <text class="t-caption t-muted t-num">{{ documents.length }} 个</text>
      </view>

      <view v-if="!documents.length" class="card empty">
        <wd-icon name="file-add" size="72rpx" color="#dfe3ee" />
        <text class="empty-title">还没有文档</text>
        <text>上传一份资料，系统会自动抽取知识点</text>
        <view class="fmt-tags">
          <view v-for="f in SUPPORTED_FORMATS" :key="f.ext" class="fmt-tag">
            <wd-icon :name="f.icon" size="26rpx" :color="f.color" />
            <text class="fmt-tag-text">{{ f.label }}</text>
          </view>
        </view>
        <button class="btn btn-primary btn-sm" @tap="pickDocument">上传文档</button>
      </view>

      <view v-else class="stack">
        <view v-for="doc in documents" :key="doc.id" class="card doc-card" hover-class="doc-card-hover" @tap="goDocument(doc.id)">
          <view class="row between">
            <view class="row flex-1 doc-title-row">
              <view class="doc-icon"><wd-icon :name="formatMeta(doc).icon" size="32rpx" :color="formatMeta(doc).color" /></view>
              <text class="doc-name ellipsis">{{ doc.filename }}</text>
            </view>
            <view class="badge" :class="statusClass(doc.status)">{{ statusText(doc.status) }}</view>
          </view>

          <view class="doc-meta">
            <text class="fmt-chip">{{ formatMeta(doc).label }}</text>
            <text>{{ doc.page_count || 0 }} {{ formatMeta(doc).unit }}</text>
            <text class="dot">·</text>
            <text>{{ fileSize(doc.file_size) }}</text>
            <text class="dot">·</text>
            <text>{{ fromNow(doc.created_at) }}</text>
          </view>

          <view v-if="doc.status === 'failed' && doc.error_message" class="doc-error">
            <wd-icon name="error-circle" size="24rpx" color="#dc2626" />
            <text>{{ doc.error_message }}</text>
          </view>

          <view class="doc-foot row between">
            <text class="doc-enter">{{ doc.status === 'parsed' ? '查看知识点' : '查看详情' }} ›</text>
            <view class="doc-delete" @tap.stop="removeDocument(doc)">
              <wd-icon name="delete" size="26rpx" color="#dc2626" />
              <text>删除</text>
            </view>
          </view>
        </view>
      </view>
    </template>

    <view v-else class="card empty">
      <wd-icon name="error-circle" size="64rpx" color="#dfe3ee" />
      <text class="empty-title">课程不存在或已删除</text>
      <button class="btn btn-ghost btn-sm" @tap="load">重新加载</button>
    </view>
  </view>
</template>

<style scoped lang="scss">
/* ---------- 课程头卡 ---------- */
.head-card {
  padding: $sp-4 $sp-4 $sp-3;
}
.head-title {
  font-size: $fs-h1;
  font-weight: 700;
  color: $text-main;
  line-height: 1.3;
  letter-spacing: -0.5rpx;
}
.head-desc {
  margin-top: $sp-1;
  font-size: $fs-body-sm;
  color: $text-muted;
  line-height: 1.55;
}
.head-badge {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 112rpx;
  height: 112rpx;
  border-radius: $radius-lg;
  background: $primary-lighter;
  border: 1rpx solid $primary-light;
  flex-shrink: 0;
  margin-left: $sp-2;
}
.head-badge-num {
  font-size: $fs-h1;
  font-weight: 700;
  color: $primary;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.head-badge-label {
  margin-top: 6rpx;
  font-size: $fs-caption;
  color: $text-muted;
}
.head-meta {
  margin-top: $sp-3;
  font-size: $fs-caption;
  color: $text-muted;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: $sp-1;
}
.head-meta-item {
  display: flex;
  align-items: center;
  gap: 6rpx;
}
.dot {
  color: $border;
}
.head-btn {
  margin-top: $sp-4;
}
.head-actions {
  display: flex;
  gap: $sp-2;
  margin-top: $sp-2;
}
.hint {
  display: flex;
  align-items: flex-start;
  gap: 6rpx;
  margin-top: $sp-3;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
  font-size: $fs-caption;
  color: $text-muted;
  line-height: 1.5;
}

/* ---------- 粘贴文本面板 ---------- */
.sheet-text {
  display: flex;
  flex-direction: column;
  gap: $sp-3;
  max-height: 82vh;
}
.sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.sheet-title {
  font-size: $fs-h2;
  font-weight: 700;
  color: $text-main;
}
.sheet-close {
  padding: $sp-1;
  margin-right: -$sp-1;
}
.sheet-input {
  width: 100%;
  min-height: 320rpx;
  max-height: 46vh;
  background: $bg-page;
  border: 2rpx solid $border;
  border-radius: $radius-md;
  padding: $sp-3;
  font-size: $fs-body-sm;
  line-height: 1.6;
  color: $text-main;
  box-sizing: border-box;
}
.sheet-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $sp-2;
}

/* ---------- 文档卡 ---------- */
.doc-card {
  padding: $sp-3 $sp-4;
  transition: transform $dur-instant $ease-out, box-shadow $dur-base $ease-out;
}
.doc-card:active { transform: scale(0.99); }
.doc-card-hover { background: $primary-lighter; }
.doc-title-row {
  gap: $sp-2;
  min-width: 0;
  padding-right: $sp-2;
}
.doc-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 60rpx;
  height: 60rpx;
  border-radius: 16rpx;
  background: $bg-muted;
  flex-shrink: 0;
}
.doc-name {
  font-size: $fs-title;
  font-weight: 600;
  color: $text-main;
  max-width: 380rpx;
}
.doc-meta {
  margin-top: $sp-2;
  font-size: $fs-caption;
  color: $text-muted;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6rpx;
}
.fmt-chip {
  padding: 2rpx 12rpx;
  border-radius: $radius-sm;
  background: $primary-lighter;
  color: $primary;
  font-size: $fs-caption;
  font-weight: 600;
  line-height: 1.5;
  margin-right: 4rpx;
}
.doc-error {
  margin-top: $sp-2;
  display: flex;
  align-items: flex-start;
  gap: 8rpx;
  padding: 14rpx $sp-2;
  border-radius: $radius-sm;
  background: $danger-light;
  color: #b91c1c;
  font-size: $fs-caption;
  line-height: 1.5;
}
.doc-foot {
  margin-top: $sp-3;
  padding-top: $sp-3;
  border-top: 1rpx solid $border-light;
}
.doc-enter {
  font-size: $fs-caption;
  color: $primary;
  font-weight: 600;
}
.doc-delete {
  display: flex;
  align-items: center;
  gap: 6rpx;
  font-size: $fs-caption;
  color: $danger;
  padding: 6rpx 4rpx 6rpx $sp-2;
}

/* ---------- 骨架屏 ---------- */
.skeleton-line {
  height: 32rpx;
  border-radius: $radius-sm;
  background: $bg-muted;
  margin-bottom: $sp-3;
}
.w60 { width: 60%; }
.w90 { width: 90%; }
.w40 { width: 40%; }

/* ---------- 空态里的「支持格式」标签：让用户一眼看到可以传什么 ---------- */
.fmt-tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: $sp-2;
  margin: $sp-1 0;
}
.fmt-tag {
  display: flex;
  align-items: center;
  gap: 6rpx;
  padding: $sp-1 $sp-2;
  border-radius: $radius-pill;
  background: $bg-page;
  border: 1rpx solid $border;
}
.fmt-tag-text {
  font-size: $fs-caption;
  color: $text-secondary;
  font-weight: 500;
}
</style>
