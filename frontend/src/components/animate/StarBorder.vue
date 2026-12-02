<!--
  StarBorder —— 流光描边按钮/卡片
  移植自 React Bits StarBorder（真实源码：docs/react-bits-source/StarBorder/StarBorder.jsx + .css）
  原版用 canvas 2d 沿圆角矩形边界绘制流动星光（duration=4s、thickness=1、glow=0.6、track 描边）。
  小程序 canvas 节点查询兼容性差，此处用 CSS conic-gradient 旋转光晕模拟同样的绕边流光，
  保留 duration / thickness / track / surface 参数语义；不支持 tap 时事件由外层处理。
-->
<script setup>
const props = defineProps({
  duration: { type: Number, default: 4 }, // 秒（源自 duration=4）
  thickness: { type: Number, default: 2 }, // rpx 描边宽度
  radius: { type: Number, default: 20 }, // rpx 圆角
  color: { type: String, default: '#2dd4bf' }, // 流光主色
  glowColor: { type: String, default: '#0f766e' }, // 光晕辅色
  surface: { type: String, default: '#0f766e' }, // 表面底色
  track: { type: String, default: 'rgba(255,255,255,0.18)' } // 静态描边
})
</script>

<template>
  <view
    class="rb-star"
    :style="{
      '--rb-duration': duration + 's',
      '--rb-thickness': thickness + 'rpx',
      '--rb-radius': radius + 'rpx',
      '--rb-surface': surface,
      '--rb-track': track,
      '--rb-color': color,
      '--rb-glow': glowColor
    }"
  >
    <view class="rb-star-light" />
    <view class="rb-star-surface"><slot /></view>
  </view>
</template>

<style scoped lang="scss">
.rb-star {
  position: relative;
  isolation: isolate;
  display: inline-flex;
  border-radius: var(--rb-radius);
  background: var(--rb-surface);
  overflow: hidden;
}
.rb-star-light {
  position: absolute;
  inset: -60%;
  z-index: -1;
  background: conic-gradient(
    from 0deg,
    transparent 0deg,
    var(--rb-glow) 40deg,
    var(--rb-color) 70deg,
    transparent 110deg,
    transparent 360deg
  );
  animation: rb-star-spin var(--rb-duration) linear infinite;
}
.rb-star-surface {
  position: relative;
  border-radius: var(--rb-radius);
  box-shadow: inset 0 0 0 var(--rb-thickness) var(--rb-track);
}
@keyframes rb-star-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
