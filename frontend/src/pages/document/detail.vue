<!-- 文档详情（spec 3 文档详情页）：摘要、知识点列表、页码范围与收藏；支持生成题目、提问、看错题。 -->
<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { onLoad, onShow, onPullDownRefresh, onUnload } from '@dcloudio/uni-app'
import { documentApi, knowledgeApi } from '../../api'
import { BASE_URL } from '../../api/config'
import { DOC_STATUS_TEXT, fileSize, pageRange, fromNow, unitOfFormat } from '../../utils/format'
import FadeIn from '../../components/animate/FadeIn.vue'
import FoldPanel from '../../components/animate/FoldPanel.vue'
import LoadingRing from '../../components/animate/LoadingRing.vue'
import Typewriter from '../../components/animate/Typewriter.vue'
import type { AskResult, DocumentDetail, KnowledgePoint } from '../../types/api'

const documentId = ref<number>(0)
const pendingKnowledgeId = ref<number>(0)
const doc = ref<DocumentDetail | null>(null)
const loading = ref(true)
const busyId = ref(0)
/** 每次 onShow 递增，驱动入场动画重播（含从练习/错题页返回时） */
const pageTick = ref(0)

// 提问弹层
const asking = ref(false)
const askTarget = ref<KnowledgePoint | null>(null)
const askText = ref('')
const askLoading = ref(false)
const askResult = ref<AskResult | null>(null)
const exporting = ref(false)
const retrying = ref(false)

const knowledgePoints = computed(() => doc.value?.knowledge_points || [])
const failed = computed(() => doc.value?.status === 'failed')
/** 来源单位：PDF 用「页」，Word/Markdown 用「节」，图片用「图」，粘贴文本用「段」。 */
const unitLabel = computed(() => unitOfFormat(doc.value?.file_format))
/** 非 PDF 时 section_title 已带单位，不再重复拼接页码。 */
const unitIsSection = computed(() => unitLabel.value !== '页')
/** 文档图标与格式标签：随实际格式变化，不写死 PDF。 */
const FORMAT_META: Record<string, { label: string; icon: string; color: string }> = {
  pdf: { label: 'PDF', icon: 'file-pdf', color: '#dc2626' },
  docx: { label: 'Word', icon: 'file-word', color: '#2563eb' },
  md: { label: 'Markdown', icon: 'file', color: '#4f46e5' },
  image: { label: '图片', icon: 'image', color: '#7c3aed' },
  text: { label: '文本', icon: 'file-paste', color: '#0891b2' }
}
const formatMeta = computed(() => FORMAT_META[doc.value?.file_format || 'pdf'] || FORMAT_META.pdf)

/**
 * 图片文档的原图地址：后端只下发相对路径（/api/v1/documents/{id}/raw?...），
 * H5 同域可直接用；小程序端 <image> 需要完整域名，故按当前接口基地址补全。
 */
const imageSrc = computed(() => {
  const url = doc.value?.preview_url
  if (!url) return ''
  if (/^https?:/i.test(url)) return url
  const origin = BASE_URL.match(/^https?:\/\/[^/]+/i)
  return origin ? origin[0] + url : url
})

/** 点击预览图：调用系统图片查看器，支持缩放与保存。 */
function openImage(): void {
  if (!imageSrc.value) return
  uni.previewImage({ urls: [imageSrc.value], current: 0 })
}

function statusClass(status) {
  if (status === 'parsed') return 'badge-success'
  if (status === 'failed') return 'badge-danger'
  if (status === 'parsing') return 'badge-warning'
  return 'badge-neutral'
}

/** 页面卸载后停止解析状态轮询。 */
let parsePollActive = true
onUnload(() => { parsePollActive = false })

async function load(): Promise<void> {
  if (!documentId.value) return
  try {
    doc.value = await documentApi.detail(documentId.value)
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

/**
 * 文档详情页进入时若仍在解析，轮询至终态后刷新知识点列表。
 * 与课程页上传后的轮询互不依赖：用户可能中途跳转到详情页。
 */
async function waitForParse(): Promise<void> {
  for (let i = 0; i < 120 && parsePollActive; i++) {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    if (!parsePollActive) return
    try {
      const status = await documentApi.parseStatus(documentId.value)
      if (status.status === 'parsed' || status.status === 'failed') {
        await load()
        return
      }
    } catch (e) {
      /* 网络抖动忽略，继续轮询 */
    }
  }
}

onLoad((options: Record<string, string>) => {
  documentId.value = Number(options.id)
  pendingKnowledgeId.value = Number(options.knowledgeId) || 0
  if (!documentId.value) {
    uni.showToast({ title: '缺少文档参数', icon: 'none' })
    return
  }
  load().then(() => {
    if (pendingKnowledgeId.value && doc.value?.status === 'parsed') {
      scrollToKnowledgePoint(pendingKnowledgeId.value)
    }
    // 上传后立即进入详情页时，文档可能仍在后台解析
    if (doc.value && (doc.value.status === 'parsing' || doc.value.status === 'uploaded')) {
      void waitForParse()
    }
  })
})

onShow(() => {
  pageTick.value++
})

onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

/** 收藏/取消收藏：后端为切换接口，返回值即最终状态。 */
async function toggleFavorite(item: KnowledgePoint): Promise<void> {
  if (busyId.value) return
  busyId.value = item.id
  try {
    const data = await knowledgeApi.toggleFavorite(item.id)
    item.favorited = data.favorited
    uni.showToast({ title: data.favorited ? '已收藏' : '已取消收藏', icon: 'none' })
  } catch (e) {
    /* 已提示 */
  } finally {
    busyId.value = 0
  }
}

function goPractice(item: KnowledgePoint): void {
  const title = encodeURIComponent(item.title)
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.id}&title=${title}` })
}

function goNotes(): void {
  uni.navigateTo({ url: `/pages/study-tools/notes?documentId=${documentId.value}` })
}

async function exportStudyNotes(): Promise<void> {
  if (exporting.value || !documentId.value) return
  exporting.value = true
  try {
    const res = await documentApi.exportMarkdown(documentId.value)
    uni.setClipboardData({
      data: res.markdown,
      success: () => {
        uni.showToast({ title: '已复制 Markdown 复习讲义', icon: 'success' })
      },
      fail: () => {
        uni.showModal({
          title: res.filename || '复习讲义',
          content: res.markdown.slice(0, 600),
          showCancel: false
        })
      },
      // 剪贴板回调结束后才解锁，避免复制过程中重复点击
      complete: () => {
        exporting.value = false
      }
    })
  } catch (e) {
    /* 已提示 */
    exporting.value = false
  }
}

function openAsk(item: KnowledgePoint): void {
  askTarget.value = item
  askText.value = ''
  askResult.value = null
  asking.value = true
}

async function submitAsk(): Promise<void> {
  const question = askText.value.trim()
  if (!question) {
    uni.showToast({ title: '请输入问题', icon: 'none' })
    return
  }
  askLoading.value = true
  try {
    askResult.value = askTarget.value
      ? await knowledgeApi.ask(askTarget.value.id, question)
      : await documentApi.ask(documentId.value, question)
  } catch (e) {
    /* 已提示 */
  } finally {
    askLoading.value = false
  }
}

function openDocumentAsk(): void {
  askTarget.value = null
  askText.value = ''
  askResult.value = null
  asking.value = true
}

function jumpToSource(source: AskResult['sources'][number]): void {
  if (!source.knowledge_point_id) return
  scrollToKnowledgePoint(source.knowledge_point_id)
  asking.value = false
}

function scrollToKnowledgePoint(id: number): void {
  void nextTick(() => {
    setTimeout(() => {
      uni.pageScrollTo({ selector: `#kp-${id}`, duration: 300 })
    }, 100)
  })
}

async function retryParsing(): Promise<void> {
  if (retrying.value) return
  retrying.value = true
  try {
    await documentApi.retryParse(documentId.value)
    if (doc.value) {
      doc.value.status = 'parsing'
      doc.value.error_message = null
    }
    uni.showToast({ title: '已重新加入解析队列', icon: 'none' })
    void waitForParse()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    retrying.value = false
  }
}

/** 错题本为 tabBar 页，switchTab 不能带参数，用缓存传递筛选条件。 */
function goMistakes() {
  const first = knowledgePoints.value[0]
  if (!first) {
    uni.showToast({ title: '还没有知识点', icon: 'none' })
    return
  }
  try {
    uni.setStorageSync('mistakes_filter', { knowledge_point_id: first.id, title: first.title })
  } catch (e) {
    /* 缓存失败则按全部展示 */
  }
  uni.switchTab({ url: '/pages/mistakes/index' })
}
</script>

<template>
  <view class="page stack">
    <view v-if="loading" class="card skeleton">
      <view class="loading-head">
        <LoadingRing :size="34" :thickness="4" />
        <Typewriter text="正在解析文档，请稍候…" :speed="55" />
      </view>
      <view class="skeleton-line w70" />
      <view class="skeleton-line w90" />
      <view class="skeleton-line w50" />
    </view>

    <template v-else-if="doc">
      <FadeIn :trigger="pageTick" :delay="150">
        <view class="card head">
          <view class="row between">
            <view class="row flex-1 head-title-row">
              <!-- 图片文档用真实缩略图替代通用文件图标，视觉上等同于上传的图片 -->
              <image v-if="imageSrc" class="head-thumb" :src="imageSrc" mode="aspectFill" />
              <wd-icon v-else :name="formatMeta.icon" size="36rpx" :color="formatMeta.color" />
              <text class="head-name">{{ doc.filename }}</text>
            </view>
            <view class="badge" :class="statusClass(doc.status)">{{ DOC_STATUS_TEXT[doc.status] || doc.status }}</view>
          </view>
          <view class="head-meta">
            <text class="fmt-pill" :style="{ color: formatMeta.color }">{{ formatMeta.label }}</text>
            <text class="dot">·</text>
            <text>{{ doc.page_count || 0 }} {{ unitLabel }}</text>
            <text class="dot">·</text>
            <text>{{ fileSize(doc.file_size) }}</text>
            <text class="dot">·</text>
            <text>{{ fromNow(doc.created_at) }}</text>
          </view>
          <!-- 原图预览：铺满卡片宽度、超高部分渐隐裁切，点击调用系统看图器 -->
          <view v-if="imageSrc" class="img-box" @tap="openImage">
            <image class="img-full" :src="imageSrc" mode="widthFix" />
            <view class="img-fade" />
            <text class="img-hint">点击查看大图</text>
          </view>
          <view v-if="doc.status === 'parsed'" class="doc-tools">
            <view class="notes-link flex-1" @tap="goNotes">
              <wd-icon name="edit" size="28rpx" color="#4f46e5" />
              <text>笔记与摘录</text>
              <text class="notes-arrow">›</text>
            </view>
            <view class="notes-link notes-link-alt flex-1" @tap="exportStudyNotes">
              <wd-icon name="file" size="28rpx" color="#047857" />
              <text>{{ exporting ? '导出中…' : '导出讲义' }}</text>
              <text class="notes-arrow">›</text>
            </view>
          </view>

          <view v-if="failed" class="fail-box">
            <view class="fail-title">解析失败</view>
            <view class="fail-msg">{{ doc.error_message || '未能从文档中提取文字，可能是扫描件识别失败或文件已加密' }}</view>
            <view class="fail-tip">建议：确认文件清晰可读；加密文件需先解除加密后上传</view>
            <button class="btn btn-ghost retry-btn" :disabled="retrying" @tap="retryParsing">
              {{ retrying ? '重新排队中…' : '重试解析' }}
            </button>
          </view>
        </view>
      </FadeIn>

      <view v-if="doc.summary" class="card summary-card">
        <FoldPanel title="文档摘要" :max-height="900" open>
          <view class="summary-text">{{ doc.summary }}</view>
        </FoldPanel>
      </view>

      <view v-if="doc.status === 'parsed'" class="card document-ask" @tap="openDocumentAsk">
        <wd-icon name="chat" size="32rpx" color="#4f46e5" />
        <view class="document-ask-copy">
          <text class="document-ask-title">向整份资料提问</text>
          <text class="document-ask-sub">检索相关知识点，并查看原文出处</text>
        </view>
        <text class="notes-arrow">›</text>
      </view>

      <view class="section-head">
        <text class="section-title">知识点</text>
        <text class="section-action" @tap="goMistakes">查看错题 ›</text>
      </view>

      <view v-if="!knowledgePoints.length" class="card empty">
        <wd-icon name="file" size="64rpx" color="#dfe3ee" />
        <text>{{ failed ? '解析失败，暂无知识点' : '暂无知识点' }}</text>
      </view>

      <view v-else class="stack">
        <FadeIn
          v-for="(item, idx) in knowledgePoints"
          :key="item.id"
          :trigger="pageTick"
          direction="left"
          :delay="Math.min(idx, 6) * 70"
        >
        <view :id="`kp-${item.id}`" class="card kp-card">
          <view class="row between kp-head">
            <view class="flex-1">
              <view class="kp-title">{{ item.title }}</view>
              <view class="kp-page">
                {{ pageRange(item.page_start, item.page_end, unitLabel) }}
                <text v-if="item.section_title && !unitIsSection" class="kp-section">· {{ item.section_title }}</text>
              </view>
            </view>
            <view class="fav" @tap="toggleFavorite(item)">
              <wd-icon :name="item.favorited ? 'star-on' : 'star'" size="40rpx"
                       :color="item.favorited ? '#f59e0b' : '#9ca3af'" />
            </view>
          </view>

          <view v-if="item.summary" class="kp-summary">{{ item.summary }}</view>

          <view class="kp-actions">
            <view class="kp-btn kp-btn-primary" @tap="goPractice(item)">
              <wd-icon name="edit" size="26rpx" color="#4f46e5" />
              <text>生成题目</text>
            </view>
            <view class="kp-btn" @tap="openAsk(item)">
              <wd-icon name="chat" size="26rpx" color="#475569" />
              <text>提问</text>
            </view>
          </view>
        </view>
        </FadeIn>
      </view>
    </template>

    <view v-else class="card empty">
      <wd-icon name="error-circle" size="64rpx" color="#dfe3ee" />
      <text>文档不存在或已删除</text>
    </view>

    <!-- 提问弹层 -->
    <view v-if="asking" class="mask" @tap="asking = false">
      <view class="sheet" @tap.stop>
        <view class="sheet-title">{{ (askTarget && askTarget.title) || '整份资料提问' }}</view>
        <textarea
          v-model="askText"
          class="field textarea"
          maxlength="200"
          :placeholder="askTarget ? '就这个知识点提问，例如：为什么需要它？' : '例如：这份资料中有哪些主要结论？'"
          placeholder-class="field-ph"
        />
        <button class="btn btn-primary btn-block mt16" :disabled="askLoading" @tap="submitAsk">
          {{ askLoading ? '思考中…' : '提问' }}
        </button>

        <scroll-view v-if="askResult" scroll-y class="answer-box">
          <view class="answer-title">回答</view>
          <view class="answer-text">{{ askResult.answer }}</view>
          <view v-if="askResult.retrieval_mode" class="retrieval-mode">
            {{ askResult.retrieval_mode === 'hybrid' ? '关键词 + 语义检索' : '关键词检索' }}
          </view>
          <view v-if="askResult.sources && askResult.sources.length" class="answer-sources">
            <text class="source-label">参考原文（点选定位知识点）：</text>
            <view
              v-for="(s, i) in askResult.sources"
              :key="`${s.knowledge_point_id || 0}-${i}`"
              class="source-card"
              @tap="jumpToSource(s)"
            >
              <text class="source-item">
                {{ s.source_label || pageRange(s.page_start, s.page_end, unitLabel) }}
                <text v-if="s.title"> · {{ s.title }}</text>
              </text>
              <text v-if="s.excerpt" class="source-excerpt">{{ s.excerpt }}</text>
            </view>
          </view>
        </scroll-view>

        <button class="btn btn-ghost btn-block mt16" @tap="asking = false">关闭</button>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.head {
  padding: 28rpx;
}
.head-title-row {
  gap: 12rpx;
  min-width: 0;
  padding-right: 12rpx;
}
.head-name {
  font-size: 31rpx;
  font-weight: 700;
  color: #1e1b4b;
  word-break: break-all;
}
/* 图片文档：头部缩略图 + 整图预览，替代通用文件图标 */
.head-thumb {
  width: 80rpx;
  height: 80rpx;
  border-radius: 14rpx;
  flex-shrink: 0;
  background: #eef1f8;
}
.img-box {
  position: relative;
  margin-top: 20rpx;
  border-radius: 20rpx;
  overflow: hidden;
  border: 1rpx solid #e6e9f4;
  /* 超高长图限制高度，底部渐隐并提示可点开大图 */
  max-height: 440rpx;
  background: #f4f6fb;
}
.img-full {
  display: block;
  width: 100%;
}
.img-fade {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 96rpx;
  background: linear-gradient(to bottom, rgba(244, 246, 251, 0), #f4f6fb 85%);
  pointer-events: none;
}
.img-hint {
  position: absolute;
  right: 14rpx;
  bottom: 14rpx;
  padding: 6rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(15, 23, 42, 0.55);
  color: #ffffff;
  font-size: 20rpx;
}
.head-meta {
  margin-top: 12rpx;
  font-size: 22rpx;
  color: #94a3b8;
  display: flex;
  align-items: center;
  gap: 8rpx;
}
.doc-tools {
  display: flex;
  gap: 14rpx;
  margin-top: 20rpx;
}
.notes-link {
  display: flex;
  align-items: center;
  gap: 10rpx;
  padding: 16rpx 18rpx;
  border-radius: $radius-md;
  background: $primary-light;
  color: $primary;
  font-size: 23rpx;
  font-weight: 600;
}
.notes-link-alt {
  background: #ecfdf5;
  color: #047857;
}
.notes-arrow { margin-left: auto; font-size: 34rpx; line-height: 1; }
/* 格式标签：PDF / Word / Markdown，颜色随格式 */
.fmt-pill {
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
  border: 1rpx solid currentColor;
  font-weight: 600;
}
.dot {
  color: #cbd5e1;
}
.fail-box {
  margin-top: 20rpx;
  padding: 20rpx;
  border-radius: 14rpx;
  background: #fef2f2;
  border: 1rpx solid #fecaca;
}
.fail-title {
  font-size: 26rpx;
  font-weight: 700;
  color: #b91c1c;
}
.fail-msg {
  margin-top: 8rpx;
  font-size: 23rpx;
  color: #b91c1c;
  line-height: 1.55;
}
.fail-tip {
  margin-top: 10rpx;
  font-size: 21rpx;
  color: #9a3412;
  line-height: 1.5;
}
.retry-btn {
  margin: 18rpx 0 0;
  width: 100%;
}

.summary-card {
  background: #eef2ff;
  border: 1rpx solid #e0e7ff;
}
.card-label {
  font-size: 22rpx;
  font-weight: 700;
  color: #4f46e5;
  letter-spacing: 1rpx;
}
.summary-text {
  margin-top: 10rpx;
  font-size: 26rpx;
  color: #1e1b4b;
  line-height: 1.7;
}
.document-ask {
  display: flex;
  align-items: center;
  gap: 16rpx;
  background: #f5f3ff;
  border: 1rpx solid #e9e5ff;
}
.document-ask-copy {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6rpx;
}
.document-ask-title {
  color: #312e81;
  font-size: 26rpx;
  font-weight: 700;
}
.document-ask-sub {
  color: #64748b;
  font-size: 21rpx;
}

.kp-card {
  padding: 24rpx 28rpx;
}
.kp-head {
  align-items: flex-start;
}
.kp-title {
  font-size: 29rpx;
  font-weight: 600;
  color: #1e1b4b;
  line-height: 1.45;
}
.kp-page {
  margin-top: 8rpx;
  font-size: 21rpx;
  color: #4f46e5;
  background: #eef2ff;
  display: inline-block;
  padding: 2rpx 12rpx;
  border-radius: 999rpx;
}
.kp-section {
  color: #94a3b8;
  margin-left: 4rpx;
}
.fav {
  padding: 4rpx 0 4rpx 16rpx;
}
.kp-summary {
  margin-top: 14rpx;
  font-size: 24rpx;
  color: #64748b;
  line-height: 1.65;
}
.kp-actions {
  margin-top: 20rpx;
  display: flex;
  gap: 16rpx;
}
.kp-btn {
  display: flex;
  align-items: center;
  gap: 6rpx;
  padding: 0 24rpx;
  height: 64rpx;
  border-radius: 999rpx;
  background: #f5f6fb;
  color: #475569;
  font-size: 23rpx;
  font-weight: 600;
}
.kp-btn-primary {
  background: #e0e7ff;
  color: #4f46e5;
}

.loading-head {
  display: flex;
  align-items: center;
  gap: 12rpx;
  margin-bottom: 22rpx;
}

.skeleton-line {
  height: 30rpx;
  border-radius: 8rpx;
  background: #eef0f7;
  margin-bottom: 18rpx;
}
.w70 { width: 70%; }
.w90 { width: 90%; }
.w50 { width: 50%; }
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18rpx;
  padding: 72rpx 24rpx;
  color: #94a3b8;
  font-size: 26rpx;
  text-align: center;
}

/* 弹层 */
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.42);
  display: flex;
  align-items: flex-end;
  z-index: 99;
}
.sheet {
  width: 100%;
  max-height: 82vh;
  background: #fff;
  border-radius: 28rpx 28rpx 0 0;
  padding: 32rpx 32rpx calc(32rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.sheet-title {
  font-size: 32rpx;
  font-weight: 700;
  color: #1e1b4b;
  margin-bottom: 20rpx;
  line-height: 1.4;
}
.field {
  width: 100%;
  padding: 0 24rpx;
  border-radius: 16rpx;
  background: #f5f6fb;
  border: 2rpx solid #dfe3ee;
  font-size: 28rpx;
  color: #1e1b4b;
  box-sizing: border-box;
}
.field.textarea {
  height: 170rpx;
  padding: 20rpx 24rpx;
  line-height: 1.55;
}
.field-ph {
  color: #94a3b8;
}
.mt16 {
  margin-top: 20rpx;
}
.answer-box {
  margin-top: 20rpx;
  max-height: 44vh;
  background: #f5f6fb;
  border-radius: 16rpx;
  padding: 22rpx;
  box-sizing: border-box;
}
.answer-title {
  font-size: 22rpx;
  font-weight: 700;
  color: #4f46e5;
}
.answer-text {
  margin-top: 8rpx;
  font-size: 26rpx;
  color: #1e1b4b;
  line-height: 1.75;
}
.answer-sources {
  margin-top: 14rpx;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8rpx;
}
.retrieval-mode {
  margin-top: 16rpx;
  color: #64748b;
  font-size: 21rpx;
}
.source-card {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  margin-top: 12rpx;
  padding: 14rpx;
  border-radius: 12rpx;
  background: #f8fafc;
}
.source-excerpt {
  color: #475569;
  font-size: 21rpx;
  line-height: 1.5;
}
.source-label {
  font-size: 21rpx;
  color: #94a3b8;
}
.source-item {
  font-size: 21rpx;
  color: #4f46e5;
  background: #e0e7ff;
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
}
</style>
