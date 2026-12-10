<!--
  管理后台外壳：统一「粘性顶栏 + 面包屑 + 内容区」三段式骨架。

  设计意图
  --------
  * 四个后台页面共用同一套顶栏结构，保证标题区、返回、右侧动作的位置与反馈一致。
  * 顶栏与主导航/二级实体条同属一个粘性块（slot="subnav"），滚动时整体吸顶，
    避免多个 sticky 互相遮挡、也避免用户滚到列表中段就失去导航。
  * 面包屑只出现在详情页：交代「从哪来」，返回时不必猜会回到哪个列表。
-->
<script setup lang="ts">
import { ref } from 'vue'

interface Crumb {
  label: string
  /** 传入表示该级可点击（一般只有第一级「返回列表」可点） */
  action?: () => void
}

withDefaults(
  defineProps<{
    title: string
    subtitle?: string
    /** 左侧返回按钮文案；为空则不显示返回 */
    backText?: string
    crumbs?: Crumb[]
  }>(),
  {
    subtitle: '',
    backText: '',
    crumbs: () => []
  }
)

const emit = defineEmits<{ (e: 'back'): void }>()

/**
 * 后台页面使用自定义导航栏（navigationStyle: custom）：
 * · 小程序端需要自己给状态栏留白，否则顶栏会被刘海遮住；
 * · 右上角胶囊按钮会压住顶栏动作区，需要按胶囊位置让出右侧内边距。
 * H5 端没有状态栏与胶囊，两个值保持 0，不产生多余留白。
 */
const statusBarHeight = ref(0)
const capsuleInset = ref(0)

// #ifdef MP-WEIXIN
try {
  const info = uni.getSystemInfoSync()
  statusBarHeight.value = info.statusBarHeight || 0
  const api = uni as unknown as {
    getMenuButtonBoundingClientRect?: () => { left: number }
  }
  const rect = typeof api.getMenuButtonBoundingClientRect === 'function'
    ? api.getMenuButtonBoundingClientRect()
    : null
  if (rect && rect.left) capsuleInset.value = Math.max(0, (info.windowWidth || 0) - rect.left) + 8
} catch (e) {
  /* 取不到系统信息时按无状态栏处理，不阻断渲染 */
}
// #endif
</script>

<template>
  <view class="page adm-root">
    <view class="adm-sticky">
      <view v-if="statusBarHeight" :style="{ height: `${statusBarHeight}px` }" />
      <view class="adm-bar" :style="capsuleInset ? { paddingRight: `${capsuleInset}px` } : ''">
        <view v-if="backText" class="adm-bar-back" @tap="emit('back')">
          <wd-icon name="arrow-left" size="30rpx" />
          <text>{{ backText }}</text>
        </view>
        <view class="adm-bar-main">
          <text class="adm-bar-title">{{ title }}</text>
          <text v-if="subtitle" class="adm-bar-sub">{{ subtitle }}</text>
        </view>
        <view class="adm-bar-actions">
          <slot name="actions" />
        </view>
      </view>
      <slot name="subnav" />
    </view>

    <view v-if="crumbs.length" class="adm-crumbs">
      <template v-for="(crumb, index) in crumbs" :key="index">
        <text
          class="adm-crumb"
          :class="{ 'is-link': !!crumb.action }"
          @tap="crumb.action && crumb.action()"
        >{{ crumb.label }}</text>
        <text v-if="index < crumbs.length - 1" class="adm-crumb-sep">/</text>
      </template>
    </view>

    <view class="adm-body">
      <slot />
    </view>

    <slot name="footer" />
  </view>
</template>
