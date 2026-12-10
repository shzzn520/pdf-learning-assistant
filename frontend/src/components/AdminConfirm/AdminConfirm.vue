<!--
  管理后台确认抽屉：所有破坏性 / 不可逆操作统一走这里。

  相比系统 showModal 的三点改进：
  1) 先说清楚「删的是谁」——目标名称单独高亮，避免在长列表里点错行；
  2) 再列出「会连带删掉什么」——把级联影响摊开，而不是塞进一句话里；
  3) 高危操作（删用户）要求勾选确认，且提交中禁用按钮，杜绝连点重复提交。
-->
<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    visible: boolean
    title: string
    /** 操作对象名称，如课程名 / 文件名 / 用户昵称 */
    target?: string
    /** 连带影响清单，逐条列出 */
    impacts?: string[]
    /** true 时必须勾选确认才可提交（用于删除用户等高危操作） */
    acknowledge?: boolean
    acknowledgeText?: string
    /** true 时显示处理原因输入框，并要求填写后才能提交（审核操作必填） */
    reasonRequired?: boolean
    reasonLabel?: string
    reasonPlaceholder?: string
    confirmText?: string
    cancelText?: string
    tone?: 'danger' | 'primary'
    loading?: boolean
  }>(),
  {
    target: '',
    impacts: () => [],
    acknowledge: false,
    acknowledgeText: '我已确认此操作不可恢复',
    reasonRequired: false,
    reasonLabel: '处理原因',
    reasonPlaceholder: '请说明处理原因，便于追溯',
    confirmText: '确认删除',
    cancelText: '取消',
    tone: 'danger',
    loading: false
  }
)

const emit = defineEmits<{ (e: 'confirm', reason: string): void; (e: 'cancel'): void }>()

const ack = ref(false)
const reason = ref('')

const canSubmit = computed(() =>
  !props.loading &&
  (!props.acknowledge || ack.value) &&
  (!props.reasonRequired || !!reason.value.trim())
)

/** 每次打开都重置勾选态与原因，避免上一次的选择残留到下一次操作。 */
watch(
  () => props.visible,
  (open) => {
    if (open) {
      ack.value = false
      reason.value = ''
    }
  }
)

function cancel(): void {
  if (props.loading) return
  emit('cancel')
}

function confirm(): void {
  if (!canSubmit.value) return
  emit('confirm', reason.value.trim())
}
</script>

<template>
  <view v-if="visible" class="mask" @tap="cancel">
    <view class="sheet" @tap.stop>
      <view class="adm-confirm-title">
        <wd-icon
          :name="tone === 'danger' ? 'warn-bold' : 'info-circle'"
          size="40rpx"
          :color="tone === 'danger' ? '#dc2626' : '#4f46e5'"
        />
        <text>{{ title }}</text>
      </view>

      <view v-if="target" class="adm-confirm-target">{{ target }}</view>

      <view v-if="impacts.length" class="adm-confirm-impacts">
        <view v-for="(item, index) in impacts" :key="index" class="adm-confirm-impact">
          <wd-icon name="bulletpoint" size="22rpx" color="#9ca3af" />
          <text>{{ item }}</text>
        </view>
      </view>

      <view v-if="acknowledge" class="adm-confirm-ack" @tap="ack = !ack">
        <view class="adm-check" :class="{ 'is-on': ack }">
          <wd-icon v-if="ack" name="check-bold" size="24rpx" color="#ffffff" />
        </view>
        <text>{{ acknowledgeText }}</text>
      </view>

      <view v-if="reasonRequired" class="adm-confirm-reason">
        <text class="adm-confirm-reason-label">{{ reasonLabel }} <text class="is-req">*</text></text>
        <textarea
          v-model="reason"
          class="field adm-confirm-reason-input"
          :placeholder="reasonPlaceholder"
          placeholder-class="field-ph"
          maxlength="200"
          :auto-height="false"
        />
      </view>

      <view class="adm-confirm-actions">
        <button class="btn btn-ghost flex-1" :disabled="loading" @tap="cancel">{{ cancelText }}</button>
        <button
          class="btn flex-1"
          :class="tone === 'danger' ? 'btn-danger' : 'btn-primary'"
          :disabled="!canSubmit"
          @tap="confirm"
        >
          {{ loading ? '处理中…' : confirmText }}
        </button>
      </view>
    </view>
  </view>
</template>
