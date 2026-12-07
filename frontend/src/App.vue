<script setup>
import { onLaunch } from '@dcloudio/uni-app'
import { useUserStore } from './stores/user'

onLaunch(() => {
  const user = useUserStore()
  user.restore() // 从本地缓存恢复登录态
})
</script>

<template>
  <slot />
</template>

<!--
  页面根样式统一在 styles/index.scss 的 `page` 规则中定义（含桌面端画布色、
  应用列收拢与减动效兜底）。此处不再重复声明，避免两处全局样式覆盖顺序不确定。
-->
<style lang="scss"></style>
