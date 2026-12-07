<script setup lang="ts">
/**
 * 好友聊天页。
 *
 * 交互设计：
 * - 进入时通过 peerId 调 /chat/start 拿到会话（幂等，重复进入复用同一会话）；
 * - 消息列表用 scroll-view + scroll-into-view 定位到底部；
 * - 3 秒轮询一次历史消息实现「对方已读」的实时感，退出页面时清除定时器；
 * - 发送走乐观更新：先本地插入，再等后端返回的真实 id。
 */
import { computed, onUnmounted, ref } from 'vue'
import { onHide, onLoad, onShow } from '@dcloudio/uni-app'
import { chatApi } from '../../api/index'
import { parseUTC } from '../../utils/format'
import type { ChatMessage, ChatPeer } from '../../types/api'

const peer = ref<ChatPeer>({ user_id: 0, nickname: '好友', avatar_url: null })
const conversationId = ref(0)
const messages = ref<ChatMessage[]>([])
const draft = ref('')
const sending = ref(false)
const loading = ref(true)
const errorText = ref('')

let timer: ReturnType<typeof setInterval> | null = null
let scrollTo = ref('')
let fetching = false

/** 按时间升序展示：自己靠右，对方靠左 */
const sorted = computed(() => messages.value)

/**
 * 消息时间展示：后端返回的是不带时区的 UTC 字符串（如 2026-12-07T06:46:00）。
 * 直接 new Date(iso) 会按本地时间解析，导致东八区整体少 8 小时；
 * 统一走 parseUTC 补 Z 后再用本地 getters 格式化。
 */
function formatTime(iso: string | null): string {
  const d = parseUTC(iso) // 空值/非法值返回 null
  if (!d) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

async function loadHistory(): Promise<void> {
  if (!conversationId.value) return
  // 防止并发重复请求：上一轮未结束时直接跳过
  if (fetching) return
  fetching = true
  try {
    const data = await chatApi.history(conversationId.value)
    messages.value = data.messages
    errorText.value = ''
    scrollToBottom()
  } catch (e) {
    errorText.value = '消息加载失败，请下拉重试'
  } finally {
    fetching = false
  }
}

function scrollToBottom(): void {
  // 等 DOM 更新后再滚动
  setTimeout(() => {
    const last = messages.value[messages.value.length - 1]
    if (last) scrollTo.value = `msg-${last.id}`
  }, 60)
}

async function send(): Promise<void> {
  const text = draft.value.trim()
  if (!text || sending.value) return
  sending.value = true
  try {
    const saved = await chatApi.send(peer.value.user_id, text)
    messages.value.push(saved)
    draft.value = ''
    scrollToBottom()
  } catch (e) {
    errorText.value = '发送失败，请重试'
  } finally {
    sending.value = false
  }
}

onLoad(async (options) => {
  const peerId = Number(options?.peerId || 0)
  if (!peerId) {
    errorText.value = '缺少会话参数'
    loading.value = false
    return
  }
  try {
    const data = await chatApi.start(peerId)
    conversationId.value = data.conversation_id
    peer.value = data.peer
    uni.setNavigationBarTitle({ title: data.peer.nickname || '聊天' })
    await loadHistory()
    loading.value = false
    startPolling()
  } catch (e) {
    loading.value = false
    errorText.value = '无法与该好友聊天，请确认对方已是好友'
  }
})

/** 开始轮询（3 秒一次，答辩现场足够，避免长连接断连风险） */
function startPolling(): void {
  stopPolling()
  timer = setInterval(() => {
    loadHistory()
  }, 3000)
}

function stopPolling(): void {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

// 页面隐藏（切到别的页）时停止轮询，避免后台空转与重复请求
onHide(() => {
  stopPolling()
})

// 页面重新显示时恢复轮询
onShow(() => {
  if (conversationId.value) startPolling()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<template>
  <view class="page chat-page">
    <!-- 消息列表 -->
    <scroll-view
      class="msg-scroll"
      scroll-y
      :scroll-into-view="scrollTo"
      :scroll-with-animation="true"
    >
      <view v-if="loading" class="state-box">正在打开会话…</view>
      <view v-else-if="errorText && !messages.length" class="state-box err">{{ errorText }}</view>
      <view v-else-if="!messages.length" class="state-box">
        还没有聊天记录，发条消息打个招呼吧
      </view>

      <view
        v-for="item in sorted"
        :id="`msg-${item.id}`"
        :key="item.id"
        class="msg-row"
        :class="item.is_mine ? 'mine' : 'theirs'"
      >
        <view v-if="!item.is_mine" class="avatar avatar-sm">
          {{ (peer.nickname || '?').slice(0, 1) }}
        </view>
        <view class="bubble-wrap">
          <view class="bubble">{{ item.content }}</view>
          <view class="msg-time">
            {{ formatTime(item.created_at) }}
            <!-- 仅自己发出的消息显示已读状态；字段缺失按未读处理 -->
            <text v-if="item.is_mine" class="read-state" :class="{ read: !!item.is_read }">
              {{ item.is_read ? '已读' : '未读' }}
            </text>
          </view>
        </view>
        <view v-if="item.is_mine" class="avatar avatar-sm mine-avatar">
          {{ '我'.slice(0, 1) }}
        </view>
      </view>

      <view class="scroll-tail" />
    </scroll-view>

    <!-- 输入区 -->
    <view class="input-bar">
      <input
        class="msg-input"
        :value="draft"
        placeholder="说点什么…"
        placeholder-class="ph"
        :maxlength="500"
        confirm-type="send"
        @input="draft = $event.detail.value"
        @confirm="send"
      />
      <view
        class="send-btn"
        :class="{ disabled: sending || !draft.trim() }"
        @tap="send"
      >{{ sending ? '发送中' : '发送' }}</view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: $bg-muted;
}

.msg-scroll {
  flex: 1;
  padding: 24rpx 24rpx 0;
  box-sizing: border-box;
}

.state-box {
  padding: 120rpx 40rpx;
  text-align: center;
  font-size: 26rpx;
  color: $text-muted;
}
.state-box.err { color: $accent; }

.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 16rpx;
  margin-bottom: 28rpx;
}
.msg-row.mine { flex-direction: row-reverse; }

.bubble-wrap {
  max-width: 68%;
  display: flex;
  flex-direction: column;
}
.msg-row.mine .bubble-wrap { align-items: flex-end; }

.bubble {
  padding: 20rpx 26rpx;
  border-radius: 20rpx;
  font-size: 28rpx;
  line-height: 1.5;
  word-break: break-all;
  background: $bg-card;
  color: $text-main;
  border: 1rpx solid $border-light;
}
.msg-row.mine .bubble {
  background: $primary;
  color: #ffffff;
  border-color: $primary;
}

.msg-time {
  margin-top: 8rpx;
  font-size: 20rpx;
  color: $text-muted;
}
/* 已读状态：未读灰色，已读主色，和抖音的气泡状态位置一致 */
.read-state {
  margin-left: 12rpx;
  color: $text-muted;
}
.read-state.read { color: $primary; }

.avatar {
  flex-shrink: 0;
  border-radius: 50%;
  background: $primary-light;
  color: $primary;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
}
.avatar-sm {
  width: 64rpx;
  height: 64rpx;
  font-size: 26rpx;
}
.mine-avatar {
  background: $accent-light;
  color: $accent;
}

.scroll-tail { height: 24rpx; }

.input-bar {
  display: flex;
  align-items: center;
  gap: 16rpx;
  padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom));
  background: $bg-card;
  border-top: 1rpx solid $border-light;
}

.msg-input {
  flex: 1;
  height: 80rpx;
  padding: 0 24rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  font-size: 28rpx;
}
.ph { color: $text-muted; }

.send-btn {
  flex-shrink: 0;
  padding: 0 34rpx;
  height: 80rpx;
  line-height: 80rpx;
  border-radius: $radius-pill;
  background: $primary;
  color: #ffffff;
  font-size: 28rpx;
  font-weight: 600;
}
.send-btn.disabled {
  background: $bg-muted;
  color: $text-muted;
}
</style>
