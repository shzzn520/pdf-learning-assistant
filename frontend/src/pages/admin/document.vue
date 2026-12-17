<!--
  后台文档详情（管理界面内子页）：文档归属、解析状态、内容统计与知识点清单。

  仅从全站后台列表进入；密钥取自内存会话，不落 URL / 本地缓存。
  页面结构：面包屑 → 基本信息 → 内容统计 → 原图预览 → 知识点清单。
-->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { BASE_URL } from '../../api/config'
import { getAdminKey } from '../../utils/adminSession'
import { fileSize, pageRange, fromNow, unitOfFormat } from '../../utils/format'
import { docStatusMeta, fileFormatMeta, formatCount } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import type { AdminDocumentDetail } from '../../types/api'

const detail = ref<AdminDocumentDetail | null>(null)
const loading = ref(true)
const errorText = ref('')
const docId = ref(0)

/** 图片类文档的原图地址：后端只给相对路径，小程序端需补全域名。 */
const imageSrc = computed(() => {
  const url = detail.value?.preview_url
  if (!url) return ''
  if (/^https?:/i.test(url)) return url
  const origin = BASE_URL.match(/^https?:\/\/[^/]+/i)
  return origin ? origin[0] + url : url
})

/** 面包屑：交代来源，返回时不迷路。 */
const crumbs = computed(() => [
  { label: '全站后台', action: backToAdmin },
  { label: '文档' },
  { label: docId.value ? `#${docId.value}` : '详情' }
])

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
  errorText.value = ''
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
  docId.value = parseId(options.id)
  void load(docId.value)
})
</script>

<template>
  <admin-shell
    title="文档详情"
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
      @action="load(docId)"
    />

    <template v-else-if="detail">
      <view class="adm-detail">
        <!-- 基本信息 -->
        <admin-section title="基本信息">
          <view class="adm-hero-title">{{ detail.filename }}</view>
          <view class="adm-tags" style="margin-top: 16rpx">
            <admin-tag :text="docStatusMeta(detail.status).text" :tone="docStatusMeta(detail.status).tone" />
            <admin-tag :text="fileFormatMeta(detail.file_format).text" tone="neutral" />
            <admin-tag v-if="detail.deleted" text="已删除" tone="danger" />
          </view>

          <view v-if="detail.error_message" class="adm-note is-error">
            解析失败：{{ detail.error_message }}
          </view>

          <view class="adm-meta">
            <view class="adm-meta-row">
              <text class="adm-meta-k">所属用户</text>
              <text class="adm-meta-v">{{ detail.owner }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">所属课程</text>
              <text class="adm-meta-v">{{ detail.course_name }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">篇幅 / 大小</text>
              <text class="adm-meta-v">
                {{ detail.page_count ? pageRange(1, detail.page_count, unitOfFormat(detail.file_format)) : '—' }} · {{ fileSize(detail.file_size) }}
              </text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">上传时间</text>
              <text class="adm-meta-v">{{ fromNow(detail.created_at) || '—' }}</text>
            </view>
          </view>

          <view v-if="detail.summary" class="adm-note">{{ detail.summary }}</view>
        </admin-section>

        <view class="adm-detail-side">
          <!-- 内容统计 -->
          <admin-section title="内容统计" sub="由本文档解析产出">
            <view class="adm-plain-grid">
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.knowledge_points.length) }}</text>
                <text class="adm-plain-label">知识点</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.question_total) }}</text>
                <text class="adm-plain-label">题目</text>
              </view>
              <view class="adm-plain">
                <text class="adm-plain-num">{{ formatCount(detail.answer_total) }}</text>
                <text class="adm-plain-label">答题记录</text>
              </view>
            </view>
          </admin-section>
        </view>

        <!-- 图片类文档：直接展示缩略图，可点击查看大图 -->
        <admin-section v-if="imageSrc" title="原图预览" sub="点击可查看大图">
          <image class="adm-preview" :src="imageSrc" mode="widthFix" @tap="openImage" />
        </admin-section>

        <!-- 知识点清单 -->
        <admin-section title="知识点" :count="detail.knowledge_points.length" sub="按来源位置排序">
          <admin-state
            v-if="!detail.knowledge_points.length"
            state="empty"
            title="暂无知识点"
            desc="该文档尚未解析出知识点，或解析失败"
          />
          <view v-else class="adm-rows">
            <view v-for="kp in detail.knowledge_points" :key="kp.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ kp.title }}</text>
                  <text class="adm-row-id">#{{ kp.id }}</text>
                </view>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ pageRange(kp.page_start, kp.page_end, unitOfFormat(detail.file_format)) || '—' }}</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ kp.questions }}</text>题</text>
                  <text class="adm-metric"><text class="adm-metric-num">{{ kp.answers }}</text>作答</text>
                </view>
              </view>
            </view>
          </view>
        </admin-section>
      </view>
    </template>
  </admin-shell>
</template>

<style scoped lang="scss">
.adm-preview {
  width: 100%;
  border-radius: $radius-sm;
  background: $bg-muted;
}
</style>
