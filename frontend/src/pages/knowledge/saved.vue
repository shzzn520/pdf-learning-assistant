<!-- 收藏与知识检索页：跨课程查看收藏知识点、全文检索知识点并一键跳转原文或练习。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onLoad, onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { knowledgeApi } from '../../api'
import { pageRange, unitOfFormat } from '../../utils/format'
import type { SavedKnowledgePoint } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'

const mode = ref<'favorites' | 'search'>('favorites')
const keyword = ref('')
const favorites = ref<SavedKnowledgePoint[]>([])
const searchResults = ref<SavedKnowledgePoint[]>([])
const loading = ref(true)
const searching = ref(false)
const hasSearched = ref(false)
const busyId = ref(0)
const pageTick = ref(0)

const list = computed(() => (mode.value === 'favorites' ? favorites.value : searchResults.value))

async function loadFavorites(): Promise<void> {
  loading.value = true
  try {
    favorites.value = await knowledgeApi.favorites()
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

// 搜索序号：只接受最新一次请求的结果，避免慢请求覆盖新关键词的结果
let searchSeq = 0

async function runSearch(): Promise<void> {
  const q = keyword.value.trim()
  if (!q) {
    searchSeq++
    mode.value = 'favorites'
    hasSearched.value = false
    searchResults.value = []
    return
  }
  mode.value = 'search'
  searching.value = true
  hasSearched.value = true
  const seq = ++searchSeq
  try {
    const rows = await knowledgeApi.search(q)
    if (seq === searchSeq && keyword.value.trim() === q) searchResults.value = rows
  } catch (e) {
    /* 已提示 */
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}

function clearSearch(): void {
  keyword.value = ''
  hasSearched.value = false
  searchResults.value = []
  mode.value = 'favorites'
}

async function toggleFav(item: SavedKnowledgePoint): Promise<void> {
  if (busyId.value) return
  busyId.value = item.id
  try {
    const res = await knowledgeApi.toggleFavorite(item.id)
    const id = item.id
    // 同一知识点可能同时存在于搜索结果与收藏列表中，
    // 必须按 id 同步两个数据源，否则切换 Tab 后星标会显示旧状态。
    for (const row of searchResults.value) {
      if (row.id === id) row.favorited = res.favorited
    }
    item.favorited = res.favorited
    favorites.value = favorites.value.filter((row) => row.id !== id)
    if (res.favorited) {
      // 用同一对象快照重建，避免浅拷贝副本的状态再次漂移
      const source = searchResults.value.find((row) => row.id === id) || item
      favorites.value.unshift({ ...source, favorited: true })
    }
    uni.showToast({ title: res.favorited ? '已收藏' : '已取消收藏', icon: 'none' })
  } catch (e) {
    /* 已提示 */
  } finally {
    busyId.value = 0
  }
}

function openDocument(item: SavedKnowledgePoint): void {
  uni.navigateTo({ url: `/pages/document/detail?id=${item.document_id}` })
}

function goPractice(item: SavedKnowledgePoint): void {
  const title = encodeURIComponent(item.title || '知识点')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.id}&title=${title}` })
}

onLoad((options: Record<string, string>) => {
  if (options.tab === 'search') mode.value = 'search'
  if (options.q) {
    keyword.value = decodeURIComponent(options.q)
    void runSearch()
  }
})

onShow(() => {
  pageTick.value++
  void loadFavorites()
})

onPullDownRefresh(async () => {
  if (mode.value === 'search' && keyword.value.trim()) {
    await runSearch()
  } else {
    await loadFavorites()
  }
  uni.stopPullDownRefresh()
})
</script>

<template>
  <view class="page stack">
    <!-- 顶部检索条 -->
    <FadeIn :trigger="pageTick">
      <view class="search-shell">
        <view class="search-box">
          <wd-icon name="search" size="30rpx" color="#9ca3af" />
          <input
            v-model="keyword"
            class="search-input"
            placeholder="搜索课程中的知识点、摘要或关键词"
            placeholder-class="field-ph"
            confirm-type="search"
            @confirm="runSearch"
          />
          <view v-if="keyword" class="search-clear" @tap="clearSearch">
            <wd-icon name="close-circle-filled" size="30rpx" color="#cbd5e1" />
          </view>
          <view class="search-btn" @tap="runSearch">搜索</view>
        </view>

        <view class="seg-tabs">
          <view
            class="seg-tab"
            :class="{ active: mode === 'favorites' }"
            @tap="mode = 'favorites'"
          >我的收藏（{{ favorites.length }}）</view>
          <view
            class="seg-tab"
            :class="{ active: mode === 'search' }"
            @tap="mode = 'search'"
          >全局检索{{ hasSearched ? `（${searchResults.length}）` : '' }}</view>
        </view>
      </view>
    </FadeIn>

    <!-- 加载态 -->
    <view v-if="(mode === 'favorites' && loading) || (mode === 'search' && searching)" class="card skeleton">
      <view class="skeleton-line w70" />
      <view class="skeleton-line w90" />
      <view class="skeleton-line w50" />
    </view>

    <!-- 空态 -->
    <FadeIn v-else-if="!list.length" :trigger="pageTick" :delay="100">
      <view class="card empty">
        <wd-icon :name="mode === 'favorites' ? 'star' : 'search'" size="68rpx" color="#cbd5e1" />
        <text class="empty-title">
          {{
            mode === 'favorites'
              ? '还没有收藏的知识点'
              : hasSearched
                ? '没有找到匹配的知识点'
                : '输入关键词开始检索'
          }}
        </text>
        <text class="empty-sub">
          {{
            mode === 'favorites'
              ? '在文档详情页点击星标，重要考点会汇总到这里'
              : '支持按知识点标题、摘要或正文跨课程搜索'
          }}
        </text>
      </view>
    </FadeIn>

    <!-- 列表 -->
    <view v-else class="stack">
      <FadeIn
        v-for="(item, idx) in list"
        :key="item.id"
        :trigger="pageTick"
        :delay="Math.min(idx, 6) * 50"
      >
        <view class="card kp-card">
          <view class="kp-meta-top">
            <text class="badge">{{ item.course_name }}</text>
            <text class="doc-name ellipsis">{{ item.document_name }}</text>
            <view class="fav-btn" @tap="toggleFav(item)">
              <wd-icon
                :name="item.favorited ? 'star-on' : 'star'"
                size="36rpx"
                :color="item.favorited ? '#f59e0b' : '#9ca3af'"
              />
            </view>
          </view>

          <view class="kp-title">{{ item.title }}</view>
          <view class="kp-loc">
            {{ pageRange(item.page_start, item.page_end, unitOfFormat(item.file_format)) }}
            <text v-if="item.section_title && unitOfFormat(item.file_format) === '页'"> · {{ item.section_title }}</text>
          </view>

          <view v-if="item.summary" class="kp-summary">{{ item.summary }}</view>

          <view class="kp-actions">
            <view class="kp-btn" @tap="openDocument(item)">
              <wd-icon name="file" size="26rpx" color="#475569" />
              <text>查看原文</text>
            </view>
            <view class="kp-btn kp-btn-primary" @tap="goPractice(item)">
              <wd-icon name="edit" size="26rpx" color="#4f46e5" />
              <text>立即刷题</text>
            </view>
          </view>
        </view>
      </FadeIn>
    </view>
  </view>
</template>

<style scoped lang="scss">
.search-shell {
  display: flex;
  flex-direction: column;
  gap: $sp-3;
}
.search-box {
  display: flex;
  align-items: center;
  gap: $sp-2;
  padding: 10rpx 12rpx 10rpx 22rpx;
  border-radius: $radius-lg;
  background: $bg-card;
  border: 1rpx solid $border-light;
  box-shadow: $shadow-card;
}
.search-input {
  flex: 1;
  min-width: 0;
  height: 60rpx;
  font-size: $fs-body;
  color: $text-main;
}
.search-clear {
  padding: 6rpx;
}
.search-btn {
  padding: 12rpx 26rpx;
  border-radius: $radius-md;
  background: linear-gradient(135deg, $primary, $primary-strong);
  color: $text-inverse;
  font-size: $fs-caption;
  font-weight: 600;
}
.search-btn:active {
  opacity: 0.88;
}

.seg-tabs {
  display: flex;
  gap: 8rpx;
  padding: 6rpx;
  border-radius: $radius-md;
  background: $bg-muted;
}
.seg-tab {
  flex: 1;
  text-align: center;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: $radius-sm;
  font-size: $fs-small;
  font-weight: 600;
  color: $text-muted;
  transition: all $dur-fast $ease-out;
}
.seg-tab.active {
  background: $bg-card;
  color: $primary;
  box-shadow: 0 2rpx 8rpx rgba(30, 27, 75, 0.08);
}

.empty-sub {
  color: $text-muted;
  font-size: $fs-caption;
  text-align: center;
  line-height: 1.5;
}

.kp-card {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}
.kp-meta-top {
  display: flex;
  align-items: center;
  gap: $sp-2;
}
.doc-name {
  flex: 1;
  min-width: 0;
  font-size: $fs-caption;
  color: $text-muted;
}
.fav-btn {
  padding: 4rpx 6rpx;
}
.kp-title {
  font-size: $fs-title;
  font-weight: 700;
  color: $text-main;
  line-height: 1.4;
}
.kp-loc {
  font-size: $fs-caption;
  color: $primary;
  font-weight: 500;
}
.kp-summary {
  padding: $sp-2 $sp-3;
  border-radius: $radius-sm;
  background: $bg-muted;
  color: $text-secondary;
  font-size: $fs-small;
  line-height: 1.6;
}
.kp-actions {
  display: flex;
  gap: $sp-2;
  margin-top: 6rpx;
}
.kp-btn {
  flex: 1;
  height: 70rpx;
  border-radius: $radius-md;
  background: $bg-muted;
  color: $text-secondary;
  font-size: $fs-small;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8rpx;
}
.kp-btn-primary {
  background: $primary-lighter;
  color: $primary;
}
</style>
