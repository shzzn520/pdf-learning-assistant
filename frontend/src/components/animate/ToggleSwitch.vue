<!--
  ToggleSwitch —— 开关
  纯 view 实现的滑动开关：背景色渐变 + 滑块平移，松手有轻微回弹（cubic-bezier y>1）。
  支持 v-model，禁用态降低不透明度且不响应点击。
-->
<script setup>
const props = defineProps({
  modelValue: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false }
})

const emit = defineEmits(['update:modelValue', 'change'])

function onTap() {
  if (props.disabled) return
  const next = !props.modelValue
  emit('update:modelValue', next)
  emit('change', next)
}
</script>

<template>
  <view
    class="switch"
    :class="{ on: modelValue, disabled }"
    @tap="onTap"
  >
    <view class="knob" />
  </view>
</template>

<style scoped lang="scss">
.switch {
  position: relative;
  width: 88rpx;
  height: 52rpx;
  border-radius: 999rpx;
  background: #D8E3E1;
  transition: background $dur-fast ease;
  flex: none;
}

.switch.on {
  background: $primary;
}

.switch.disabled {
  opacity: 0.45;
}

.knob {
  position: absolute;
  left: 4rpx;
  top: 4rpx;
  width: 44rpx;
  height: 44rpx;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 2rpx 6rpx rgba(20, 48, 45, 0.18);
  transition: transform $dur-fast cubic-bezier(0.34, 1.56, 0.64, 1);
}

.switch.on .knob {
  transform: translateX(36rpx);
}

@media (prefers-reduced-motion: reduce) {
  .switch, .knob { transition: none; }
}
</style>
