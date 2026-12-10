<!--
  管理后台分页条：每页条数 + 页码信息 + 上/下一页 + 跳页。

  · 只有一页且用的是默认条数时整体隐藏——禁用态按钮看起来像「点不动」，反而制造困惑。
    但只要用户改过每页条数就仍然显示，否则选了 100 之后只剩一页、分页条消失，
    就再也切不回 20 了。
  · 翻页中禁用按钮与跳页，避免连点造成请求乱序、页码错乱。
-->
<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{
  page: number
  totalPages: number
  total?: number
  loading?: boolean
  /** 当前每页条数，与后端返回的 size 保持一致 */
  size?: number
  /** 可选条数档位，默认 20/50/100（后端上限 100） */
  sizes?: number[]
}>()

const emit = defineEmits<{
  (e: 'prev'): void
  (e: 'next'): void
  (e: 'size', value: number): void
  (e: 'goto', page: number): void
}>()

const sizeOptions = computed(() => props.sizes || [20, 50, 100])
const currentSize = computed(() => props.size || 20)
const defaultSize = computed(() => sizeOptions.value[0])

const hasPrev = computed(() => props.page > 1)
const hasNext = computed(() => props.page < props.totalPages)
const prevDisabled = computed(() => !hasPrev.value || !!props.loading)
const nextDisabled = computed(() => !hasNext.value || !!props.loading)

/** 条数够多、或用户改过档位、或不止一页时才显示整条 */
const showBar = computed(
  () =>
    (props.total || 0) > defaultSize.value ||
    currentSize.value !== defaultSize.value ||
    props.totalPages > 1
)

const jump = ref('')
const jumpPage = computed(() => {
  const n = parseInt(jump.value, 10)
  return isNaN(n) ? 0 : n
})
const jumpDisabled = computed(
  () =>
    !!props.loading ||
    jumpPage.value < 1 ||
    jumpPage.value > props.totalPages ||
    jumpPage.value === props.page
)

function changeSize(value: number): void {
  if (value === currentSize.value || props.loading) return
  emit('size', value)
}

function doJump(): void {
  const target = jumpPage.value
  if (target < 1 || target > props.totalPages) {
    uni.showToast({ title: `请输入 1–${props.totalPages} 之间的页码`, icon: 'none' })
    return
  }
  if (target === props.page) return
  jump.value = ''
  emit('goto', target)
}

/** 页码由外部变化（翻页、切筛选）后清空输入，避免残留上一次的数字 */
watch(
  () => props.page,
  () => {
    jump.value = ''
  }
)
</script>

<template>
  <view v-if="showBar" class="adm-pager">
    <view class="adm-pager-sizes">
      <text class="adm-pager-label">每页</text>
      <view
        v-for="opt in sizeOptions"
        :key="opt"
        class="adm-size-chip"
        :class="{ 'is-active': currentSize === opt }"
        @tap="changeSize(opt)"
      >{{ opt }}</view>
    </view>

    <view class="adm-pager-nav">
      <view
        class="adm-pager-btn"
        :class="{ 'is-disabled': prevDisabled }"
        @tap="!prevDisabled && emit('prev')"
      >上一页</view>
      <text class="adm-pager-info">
        第 {{ page }} / {{ totalPages }} 页<text v-if="typeof total === 'number'"> · 共 {{ total }} 条</text>
      </text>
      <view
        class="adm-pager-btn"
        :class="{ 'is-disabled': nextDisabled }"
        @tap="!nextDisabled && emit('next')"
      >下一页</view>
    </view>

    <view class="adm-pager-jump">
      <text class="adm-pager-label">跳至</text>
      <input
        v-model="jump"
        class="adm-jump-input"
        type="number"
        confirm-type="go"
        :disabled="!!loading"
        placeholder="页码"
        placeholder-class="adm-jump-ph"
        @confirm="doJump"
      />
      <view
        class="adm-pager-btn adm-jump-go"
        :class="{ 'is-disabled': jumpDisabled }"
        @tap="!jumpDisabled && doJump()"
      >跳转</view>
    </view>
  </view>
</template>
