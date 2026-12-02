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

<style lang="scss">
page {
  background: $bg-page;
  color: $text-main;
  font-family: $font-family;
  font-size: $fs-body;
  line-height: 1.5;
}
</style>
