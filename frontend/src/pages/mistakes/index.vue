<!-- 错题本（spec 3 错题本）：展示错题、题型、知识点与错误次数，支持筛选、重新练习与移除。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { reviewApi } from '../../api'
import { fromNow, typeText } from '../../utils/format'
import type { Mistake, MistakeExplanation } from '../../types/api'
import FadeIn from '../../components/animate/FadeIn.vue'

const list = ref<Mistake[]>([])
const loading = ref(true)
const typeFilter = ref('all')
const kpFilter = ref(0)
const kpFilterTitle = ref('')
/** 每次 onShow 递增，驱动入场动画重播（tabBar 页常驻内存，不重新挂载） */
const pageTick = ref(0)
/** 当前展开讲解的错题（按 question_id 索引），避免重复请求。 */
const explanation = ref<MistakeExplanation | null>(null)
const explainingId = ref(0)

const typeTabs = [
  { value: 'all', label: '全部' },
  { value: 'single', label: '单选' },
  { value: 'multiple', label: '多选' },
  { value: 'boolean', label: '判断' },
  { value: 'fill', label: '填空' }
]

/** 当前筛选在选项中的序号，驱动指示器平移 */
const activeIndex = computed(() => {
  const i = typeTabs.findIndex((t) => t.value === typeFilter.value)
  return i < 0 ? 0 : i
})

const filtered = computed(() => {
  if (typeFilter.value === 'all') return list.value
  return list.value.filter((item) => item.question_type === typeFilter.value)
})

async function load(): Promise<void> {
  try {
    const params = kpFilter.value ? { knowledge_point_id: kpFilter.value } : {}
    list.value = await reviewApi.mistakes(params)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
}

onShow(() => {
  pageTick.value++
  // 从文档详情/练习页跳转过来时，缓存里带着筛选条件
  try {
    const filter = uni.getStorageSync('mistakes_filter')
    if (filter && filter.knowledge_point_id) {
      kpFilter.value = Number(filter.knowledge_point_id)
      kpFilterTitle.value = filter.title || '当前知识点'
      uni.removeStorageSync('mistakes_filter')
    }
  } catch (e) {
    /* 忽略缓存异常 */
  }
  load()
})

onPullDownRefresh(async () => {
  await load()
  uni.stopPullDownRefresh()
})

function clearKpFilter() {
  kpFilter.value = 0
  kpFilterTitle.value = ''
  load()
}

function redo(item: Mistake): void {
  const title = encodeURIComponent(item.knowledge_title || '错题重练')
  uni.navigateTo({ url: `/pages/practice/index?knowledgeId=${item.knowledge_point_id}&title=${title}` })
}

/** 展开针对性讲解：错因归类 + 一步式提示，数据带原文页码来源。 */
async function explain(item: Mistake): Promise<void> {
  if (explainingId.value === item.question_id) {
    explanation.value = null
    explainingId.value = 0
    return
  }
  explainingId.value = item.question_id
  explanation.value = null
  try {
    explanation.value = await reviewApi.explainMistake(item.question_id)
  } catch (e) {
    /* 请求层已提示 */
    explainingId.value = 0
  }
}

function remove(item: Mistake): void {
  uni.showModal({
    title: '移出错题本',
    content: '移除后本条错题不再显示，答题记录仍保留用于统计。',
    confirmText: '移除',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await reviewApi.removeMistake(item.record_id)
        list.value = list.value.filter((row) => row.record_id !== item.record_id)
        uni.showToast({ title: '已移除', icon: 'success' })
      } catch (e) {
        /* 已提示 */
      }
    }
  })
}
</script>

<template>
  <view class="page stack">
    <FadeIn :trigger="pageTick">
    <view class="tabs">
      <view
        class="tab-ind"
        :style="{
          width: `calc((100% - 12rpx) / ${typeTabs.length})`,
          transform: `translateX(${activeIndex * 100}%)`
        }"
      />
      <view
        v-for="tab in typeTabs"
        :key="tab.value"
        class="tab"
        :class="{ active: typeFilter === tab.value }"
        @tap="typeFilter = tab.value"
      >{{ tab.label }}</view>
    </view>
    </FadeIn>

    <FadeIn v-if="kpFilter" :trigger="pageTick" :delay="110">
    <view v-if="kpFilter" class="filter-tip">
      <text class="ellipsis">仅显示「{{ kpFilterTitle }}」的错题</text>
      <text class="filter-clear" @tap="clearKpFilter">查看全部</text>
    </view>
    </FadeIn>

    <FadeIn v-if="loading && !list.length" :trigger="pageTick" :delay="180">
    <view class="card skeleton">
      <view class="skeleton-line w80" />
      <view class="skeleton-line w60" />
      <view class="skeleton-line w90" />
    </view>
    </FadeIn>

    <FadeIn v-else-if="!filtered.length" :trigger="pageTick" :delay="180">
    <view class="card empty">
      <wd-icon name="check-circle" size="72rpx" color="#a7f3d0" />
      <text>{{ list.length ? '该题型下暂无错题' : '还没有错题，继续保持' }}</text>
        <button class="btn btn-ghost btn-sm" @tap="clearKpFilter" v-if="kpFilter">查看全部错题</button>
      </view>
      </FadeIn>

      <view v-else class="stack">
      <view v-for="item in filtered" :key="item.record_id" class="card mistake">
        <view class="m-head">
          <text class="badge">{{ typeText(item.question_type) }}</text>
          <text class="badge badge-danger">错 {{ item.wrong_count }} 次</text>
          <text class="m-time">{{ fromNow(item.last_answered_at) }}</text>
        </view>

        <view class="m-stem">{{ item.question_text }}</view>

        <view class="m-kp">
          <wd-icon name="file" size="24rpx" color="#94a3b8" />
          <text class="m-kp-text ellipsis">{{ item.knowledge_title || '知识点已删除' }}</text>
        </view>

        <view v-if="explainingId === item.question_id && explanation" class="m-explain">
          <view class="m-explain-head">
            <text class="m-cat">错因：{{ explanation.category }}</text>
            <text class="m-src">第 {{ explanation.sources[0]?.page_start }} 页</text>
          </view>
          <text class="m-explain-text">{{ explanation.explanation }}</text>
        </view>

        <view class="m-foot">
          <view class="m-btn" @tap="explain(item)">
            {{ explainingId === item.question_id && explanation ? '收起讲解' : '错因讲解' }}
          </view>
          <view class="m-btn m-btn-primary" @tap="redo(item)">重新练习</view>
          <view class="m-btn" @tap="remove(item)">移除</view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.tabs {
  position: relative;
  display: flex;
  padding: 6rpx;
  border-radius: 16rpx;
  background: $bg-muted;
}
/* 指示器宽度与位移都由内联 style 给出，不依赖节点测量 */
.tab-ind {
  position: absolute;
  top: 6rpx;
  bottom: 6rpx;
  left: 6rpx;
  border-radius: 12rpx;
  background: $bg-card;
  box-shadow: 0 2rpx 6rpx rgba(20, 48, 45, 0.08);
  transition: transform $dur-base cubic-bezier(0.22, 1, 0.36, 1);
}
.tab {
  position: relative;
  z-index: 1;
  flex: 1;
  text-align: center;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 12rpx;
  color: $text-muted;
  font-size: 24rpx;
  font-weight: 600;
  transition: color $dur-fast ease;
}
.tab.active {
  background: $primary;
  border-color: $primary;
  color: #ffffff;
}

.filter-tip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16rpx 22rpx;
  border-radius: 14rpx;
  background: #f0fdfa;
  border: 1rpx solid #ccfbf1;
  font-size: 22rpx;
  color: $primary;
}
.filter-clear {
  font-weight: 700;
}

.mistake {
  padding: 24rpx 28rpx;
}
.m-head {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.m-time {
  margin-left: auto;
  font-size: 21rpx;
  color: #b6c4c3;
}
.m-stem {
  margin-top: 16rpx;
  font-size: 28rpx;
  font-weight: 600;
  color: #134e4a;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.m-kp {
  margin-top: 14rpx;
  display: flex;
  align-items: center;
  gap: 8rpx;
  min-width: 0;
}
.m-kp-text {
  font-size: 22rpx;
  color: $text-muted;
  max-width: 520rpx;
}
/* 错因讲解卡片：来源固定指向原文页码，便于回看 */
.m-explain { margin-top: 16rpx; padding: 16rpx; border-radius: 14rpx; background: rgba(15, 118, 110, 0.06); }
.m-explain-head { display: flex; justify-content: space-between; align-items: center; }
.m-cat { font-size: 24rpx; font-weight: 600; color: $primary; }
.m-src { font-size: 20rpx; color: $text-muted; }
.m-explain-text { display: block; margin-top: 10rpx; font-size: 24rpx; line-height: 1.6; color: $text-main; }

.m-foot {
  margin-top: 20rpx;
  padding-top: 18rpx;
  border-top: 1rpx solid #edf2f2;
  display: flex;
  gap: 16rpx;
  justify-content: flex-end;
}
.m-btn {
  padding: 0 28rpx;
  height: 64rpx;
  line-height: 64rpx;
  border-radius: 999rpx;
  background: $bg-muted;
  color: $text-secondary;
  font-size: 23rpx;
  font-weight: 600;
}
.m-btn-primary {
  background: $primary-light;
  color: $primary;
}

.skeleton-line {
  height: 30rpx;
  border-radius: 8rpx;
  background: #eef4f3;
  margin-bottom: 18rpx;
}
.w80 { width: 80%; }
.w60 { width: 60%; }
.w90 { width: 90%; }
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
  padding: 88rpx 24rpx;
  color: $text-muted;
  font-size: 26rpx;
  text-align: center;
}

/* 筛选标签与操作按钮的按压反馈 */
.tab,
.m-btn {
  transition: transform $dur-instant $ease-out, background-color $dur-fast $ease-out,
    color $dur-fast $ease-out, border-color $dur-fast $ease-out;
}
.tab:active,
.m-btn:active { transform: scale(0.95); opacity: 0.88; }

@media (prefers-reduced-motion: reduce) {
  .tab,
  .m-btn { transition-duration: 1ms; }
  .tab:active,
  .m-btn:active { transform: none; }
}
</style>
