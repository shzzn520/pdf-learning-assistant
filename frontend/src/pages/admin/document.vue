<!--
  后台文档详情（管理界面内子页）：展示文档归属、解析状态与知识点清单。
  仅从全站后台列表进入；密钥取自内存会话，不落 URL/本地缓存。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { BASE_URL } from '../../api/config'
import { getAdminKey } from '../../utils/adminSession'
import { fileSize, pageRange, fromNow, unitOfFormat } from '../../utils/format'
import type { AdminDocumentDetail } from '../../types/api'

const detail = ref<AdminDocumentDetail | null>(null)
const loading = ref(true)
const errorText = ref('')

/** 图片类文档的原图地址：后端只给相对路径，小程序端需补全域名。 */
const imageSrc = computed(() => {
  const url = detail.value?.preview_url
  if (!url) return ''
  if (/^https?:/i.test(url)) return url
  const origin = BASE_URL.match(/^https?:\/\/[^/]+/i)
  return origin ? origin[0] + url : url
})

/** 点击原图：走系统图片查看器，可缩放/保存。 */
function openImage(): void {
  if (!imageSrc.value) return
  uni.previewImage({ urls: [imageSrc.value], current: 0 })
}

/** 解析路由参数中的文档 id。 */
function parseId(value?: string): number {
  const id = Number(value || 0)
  return Number.isFinite(id) && id > 0 ? id : 0
}

async function load(id: number): Promise<void> {
  if (!id) {
    errorText.value = '缺少文档 id'
    loading.value = false
    return
  }
  loading.value = true
  try {
    detail.value = await adminApi.documentDetail(getAdminKey(), id)
  } catch (e) {
    errorText.value = '文档不存在或已删除'
  } finally {
    loading.value = false
  }
}

/** 返回后台列表：仍在管理界面内，不回用户侧。 */
function backToAdmin(): void {
  uni.navigateBack({
    fail: () => uni.redirectTo({ url: '/pages/admin/global' })
  })
}

onLoad((options: Record<string, string>) => {
  // 直接刷新子页会丢失内存密钥，此时引导回后台重新验证
  if (!getAdminKey()) {
    uni.showToast({ title: '请先进入全站后台', icon: 'none' })
    setTimeout(() => uni.redirectTo({ url: '/pages/admin/global' }), 800)
    loading.value = false
    return
  }
  void load(parseId(options.id))
})
</script>

<template>
  <view class="page stack">
    <view class="head row between">
      <text class="section-action" @tap="backToAdmin">‹ 返回后台</text>
      <text class="title">文档详情</text>
      <text class="t-caption t-muted">全站数据</text>
    </view>

    <view v-if="loading" class="card t-caption t-muted">正在加载…</view>
    <view v-else-if="errorText" class="card t-caption t-muted">{{ errorText }}</view>

    <template v-else-if="detail">
      <view class="card">
        <view class="doc-title">{{ detail.filename }}</view>
        <view class="tags">
          <text class="tag">{{ detail.status }}</text>
          <text class="tag">{{ detail.file_format || 'pdf' }}</text>
          <text v-if="detail.deleted" class="tag tag-bad">已删除</text>
        </view>
        <view class="meta">
          <view class="meta-row"><text class="meta-k">所属用户</text><text class="meta-v">{{ detail.owner }}</text></view>
          <view class="meta-row"><text class="meta-k">所属课程</text><text class="meta-v">{{ detail.course_name }}</text></view>
          <view class="meta-row"><text class="meta-k">页数 / 大小</text><text class="meta-v">{{ detail.page_count ? pageRange(1, detail.page_count, unitOfFormat(detail.file_format)) : '—' }} · {{ fileSize(detail.file_size) }}</text></view>
          <view class="meta-row"><text class="meta-k">上传时间</text><text class="meta-v">{{ fromNow(detail.created_at) }}</text></view>
        </view>
        <view v-if="detail.error_message" class="error-box">解析失败：{{ detail.error_message }}</view>
        <view v-if="detail.summary" class="summary">{{ detail.summary }}</view>
      </view>

      <!-- 图片类文档：直接展示缩略图，可点击查看大图 -->
      <view v-if="imageSrc" class="card">
        <view class="section-head">
          <text class="section-title">原图预览</text>
          <text class="t-caption t-muted">点击可查看大图</text>
        </view>
        <image class="preview" :src="imageSrc" mode="widthFix" @tap="openImage" />
      </view>

      <view class="card">
        <view class="section-head">
          <text class="section-title">内容统计</text>
        </view>
        <view class="grid-3">
          <view class="stat"><text class="stat-num">{{ detail.knowledge_points.length }}</text><text class="stat-label">知识点</text></view>
          <view class="stat"><text class="stat-num">{{ detail.question_total }}</text><text class="stat-label">题目</text></view>
          <view class="stat"><text class="stat-num">{{ detail.answer_total }}</text><text class="stat-label">答题记录</text></view>
        </view>
      </view>

      <view class="card">
        <view class="section-head">
          <text class="section-title">知识点</text>
          <text class="t-caption t-muted">按页码排序</text>
        </view>
        <view v-if="!detail.knowledge_points.length" class="empty">暂无知识点</view>
        <view v-for="kp in detail.knowledge_points" :key="kp.id" class="kp-item">
          <view class="kp-main">
            <view class="name ellipsis">{{ kp.title }}</view>
            <view class="t-caption t-muted">{{ pageRange(kp.page_start, kp.page_end) }}</view>
          </view>
          <view class="kp-nums">
            <text class="tag">{{ kp.questions }} 题</text>
            <text class="tag">{{ kp.answers }} 答</text>
          </view>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
.head { padding: 4rpx 4rpx 0; }
.title { font-size: $fs-title; font-weight: 600; color: $text-main; }

.doc-title { font-size: $fs-body; font-weight: 600; color: $text-main; word-break: break-all; }
.tags { display: flex; gap: $sp-2; margin-top: $sp-2; }
.tag { padding: 2rpx 12rpx; border-radius: $radius-pill; background: $primary-lighter; color: $primary; font-size: $fs-caption; }
.tag-bad { background: $danger-light; color: $danger; }

.meta { margin-top: $sp-3; border-top: 1rpx solid $border-light; }
.meta-row { display: flex; justify-content: space-between; padding: 12rpx 0; border-bottom: 1rpx solid $border-light; }
.meta-k { color: $text-muted; font-size: $fs-caption; }
.meta-v { color: $text-main; font-size: $fs-small; text-align: right; }

.error-box { margin-top: $sp-3; padding: $sp-2; border-radius: $radius-sm; background: $danger-light; color: $danger; font-size: $fs-caption; }
.summary { margin-top: $sp-3; color: $text-muted; font-size: $fs-caption; line-height: 1.6; }
.preview { width: 100%; border-radius: $radius-sm; background: $bg-muted; }

.grid-3 { display: flex; gap: $sp-2; }
.stat { flex: 1; display: flex; flex-direction: column; align-items: center; padding: $sp-3 0; border-radius: $radius-sm; background: $bg-muted; }
.stat-num { font-size: $fs-title; font-weight: 600; color: $text-main; }
.stat-label { margin-top: 4rpx; font-size: $fs-caption; color: $text-muted; }

.kp-item { display: flex; align-items: center; justify-content: space-between; padding: 14rpx 0; border-bottom: 1rpx solid $border-light; }
.kp-main { flex: 1; min-width: 0; }
.name { font-size: $fs-small; color: $text-main; font-weight: 500; }
.kp-nums { display: flex; gap: $sp-1; margin-left: $sp-2; }
</style>
