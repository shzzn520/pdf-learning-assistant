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
import {
  EMOJI_GROUPS,
  RECENT_EMOJI_KEY,
  RECENT_EMOJI_MAX,
  isBigEmoji
} from '../../utils/emoji'
import type { ChatMessage, ChatPeer } from '../../types/api'

const peer = ref<ChatPeer>({ user_id: 0, nickname: '好友', avatar_url: null })
const conversationId = ref(0)
const messages = ref<ChatMessage[]>([])
const draft = ref('')
const sending = ref(false)
const loading = ref(true)
const errorText = ref('')

/** 与后端 chat_service.MAX_CONTENT_LENGTH 保持一致 */
const MAX_LEN = 500

/** ---------- 表情面板 ---------- */
const showEmoji = ref(false)
const activeGroup = ref('smile')
const recentEmojis = ref<string[]>([])
/** 输入框光标位置：点表情时插在光标处而不是无脑追加到末尾 */
const cursorPos = ref(0)
/** 每行 8 个，保证最后一行的表情不会因为 flex-wrap 被挤到中间 */
const EMOJI_COLS = 8

let timer: ReturnType<typeof setInterval> | null = null
let scrollTo = ref('')
let fetching = false

/**
 * 是否跟随到底部。
 * - 用户往上翻看历史时置 false，轮询刷新不再把人拽回底部；
 * - 用户滚回底部（触底事件）或自己发消息时恢复 true。
 */
const atBottom = ref(true)
/** 上一次 scrollTop，用于识别「向上滚动」；两端的 scroll 事件都带 scrollTop */
let lastScrollTop = 0

/** 按时间升序展示：自己靠右，对方靠左 */
const sorted = computed(() => messages.value)

/** 面板分组：有「最近使用」时插到最前面 */
const emojiGroups = computed(() => {
  if (!recentEmojis.value.length) return EMOJI_GROUPS
  return [{ key: 'recent', label: '最近', emojis: recentEmojis.value }, ...EMOJI_GROUPS]
})

const currentEmojis = computed(
  () => emojiGroups.value.find((g) => g.key === activeGroup.value)?.emojis || []
)

/** 把当前分组按 8 个一行切好，渲染时不用算 flex-wrap */
const emojiRows = computed(() => {
  const list = currentEmojis.value
  const rows: string[][] = []
  for (let i = 0; i < list.length; i += EMOJI_COLS) {
    rows.push(list.slice(i, i + EMOJI_COLS))
  }
  return rows
})

/** 读取本地保存的最近使用表情（存储不可用时静默降级，不影响聊天） */
function loadRecentEmojis(): void {
  try {
    const saved = uni.getStorageSync(RECENT_EMOJI_KEY)
    if (Array.isArray(saved)) {
      recentEmojis.value = saved
        .filter((x): x is string => typeof x === 'string' && !!x)
        .slice(0, RECENT_EMOJI_MAX)
    }
  } catch (e) {
    /* 存储不可用：最近使用留空即可 */
  }
}

function pushRecentEmoji(emoji: string): void {
  recentEmojis.value = [emoji, ...recentEmojis.value.filter((e) => e !== emoji)].slice(
    0,
    RECENT_EMOJI_MAX
  )
  try {
    uni.setStorageSync(RECENT_EMOJI_KEY, recentEmojis.value)
  } catch (e) {
    /* 写不进去只影响下次排序 */
  }
}

function onInput(e: { detail: { value: string; cursor?: number } }): void {
  draft.value = e.detail.value
  cursorPos.value = typeof e.detail.cursor === 'number' ? e.detail.cursor : e.detail.value.length
}

/** 在光标处插入表情；超长时提示而不是静默截断 */
function pickEmoji(emoji: string): void {
  const pos = Math.max(0, Math.min(cursorPos.value, draft.value.length))
  const next = draft.value.slice(0, pos) + emoji + draft.value.slice(pos)
  // 后端按码点计数，这里同样按码点判断，避免组合表情被算成多个字
  if (Array.from(next).length > MAX_LEN) {
    uni.showToast({ title: `消息最长 ${MAX_LEN} 字`, icon: 'none' })
    return
  }
  draft.value = next
  cursorPos.value = pos + emoji.length
  pushRecentEmoji(emoji)
}

/** 打开面板时收起系统键盘，两者共用底部空间 */
function toggleEmoji(): void {
  showEmoji.value = !showEmoji.value
  if (showEmoji.value) {
    try {
      uni.hideKeyboard()
    } catch (e) {
      /* 部分平台不支持主动收起键盘，忽略即可 */
    }
  }
}

/** 用户重新点输入框说明想打字，关掉表情面板把空间还给键盘 */
function onInputFocus(): void {
  if (showEmoji.value) showEmoji.value = false
}

/**
 * 点击输入框的兜底：H5 下打开面板时只是收起键盘、input 仍持有焦点，
 * 再次点击不会再触发 focus，只靠 @focus 面板就不会收起，所以补一个点击事件。
 */
function onInputTap(): void {
  if (showEmoji.value) showEmoji.value = false
}

/**
 * 消息时间展示：后端时间戳为带 Z 的 UTC 字符串（如 2026-12-07T06:46:00Z）；
 * 直接 new Date(iso) 对历史不带时区的字符串会按本地时间解析，导致东八区整体少 8 小时；
 * 统一走 parseUTC（带 Z 直接解析，缺失时补 Z）后再用本地 getters 格式化。
 */
function formatTime(iso: string | null): string {
  const d = parseUTC(iso) // 空值/非法值返回 null
  if (!d) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 消息列表是否与上一轮一致（长度 + 逐条 id 与已读态） */
function sameMessages(a: ChatMessage[], b: ChatMessage[]): boolean {
  if (a.length !== b.length) return false
  // 已读态可能在中间批量变化（对方一次读多条），必须逐条比对；
  // 单次最多 500 条、3 秒一次，这点开销可忽略。
  for (let i = 0; i < a.length; i++) {
    if (a[i].id !== b[i].id || a[i].is_read !== b[i].is_read) return false
  }
  return true
}

/**
 * 拉取历史消息（轮询与首次进入共用）。
 * @param forceFollow 强制滚到底：首次进入、自己刚发完消息时用
 */
async function loadHistory(forceFollow = false): Promise<void> {
  if (!conversationId.value) return
  // 防止并发重复请求：上一轮未结束时直接跳过
  if (fetching) return
  fetching = true
  try {
    const data = await chatApi.history(conversationId.value)
    errorText.value = ''
    // 内容没变时不替换数组：每 3 秒无条件换引用会触发重排，
    // 表现为滚动位置抖动，正是原先「对话被拉走/断开」的体感来源之一。
    if (!sameMessages(messages.value, data.messages)) {
      messages.value = data.messages
    }
    // 只在用户本来就在底部（或强制）时才跟随，往上翻历史时保持当前位置
    if (forceFollow || atBottom.value) scrollToBottom()
  } catch (e) {
    errorText.value = '消息加载失败，请下拉重试'
  } finally {
    fetching = false
  }
}

/**
 * 消息区滚动：只有「向上回看」才暂停跟随。
 * 向下回到底部交给 @scrolltolower（带 lower-threshold 容差）恢复，
 * 这样两端都不需要知道可视区高度，避免平台差异。
 */
function onMsgScroll(e: { detail?: { scrollTop?: number } }): void {
  const top = Number(e?.detail?.scrollTop) || 0
  if (top < lastScrollTop - 4) atBottom.value = false
  lastScrollTop = top
}

/** 触底（含阈值）→ 恢复自动跟随 */
function onMsgReachBottom(): void {
  atBottom.value = true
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
    cursorPos.value = 0
    // 自己发消息是明确的「回到最新」意图：恢复跟随并滚到底
    atBottom.value = true
    scrollToBottom()
  } catch (e) {
    errorText.value = '发送失败，请重试'
  } finally {
    sending.value = false
  }
}

onLoad(async (options) => {
  loadRecentEmojis()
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
    await loadHistory(true)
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
      :lower-threshold="80"
      @scroll="onMsgScroll"
      @scrolltolower="onMsgReachBottom"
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
          <view class="bubble" :class="{ 'big-emoji': isBigEmoji(item.content) }">{{ item.content }}</view>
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
      <view
        class="emoji-btn"
        :class="{ active: showEmoji }"
        @tap="toggleEmoji"
      >😊</view>
      <view class="input-wrap" @tap="onInputTap">
        <input
          class="msg-input"
          :value="draft"
          placeholder="说点什么…"
          placeholder-class="ph"
          :maxlength="MAX_LEN"
          confirm-type="send"
          @input="onInput"
          @focus="onInputFocus"
          @confirm="send"
        />
      </view>
      <view
        class="send-btn"
        :class="{ disabled: sending || !draft.trim() }"
        @tap="send"
      >{{ sending ? '发送中' : '发送' }}</view>
    </view>

    <!-- 表情面板：分组 tab + 8 列网格 -->
    <view v-if="showEmoji" class="emoji-panel">
      <!-- 分组用 flex-wrap 而不是横向 scroll：宽度不够时换行显示，
           不要出现最后一个 tab 被容器右边缘切掉半个字的情况 -->
      <view class="emoji-tabs">
        <view
          v-for="g in emojiGroups"
          :key="g.key"
          class="emoji-tab"
          :class="{ active: g.key === activeGroup }"
          @tap="activeGroup = g.key"
        >{{ g.label }}</view>
      </view>

      <scroll-view class="emoji-grid" scroll-y :show-scrollbar="false">
        <view v-for="(row, ri) in emojiRows" :key="ri" class="emoji-row">
          <view
            v-for="(emoji, ci) in row"
            :key="ci"
            class="emoji-cell"
            @tap="pickEmoji(emoji)"
          >{{ emoji }}</view>
        </view>
      </scroll-view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.chat-page {
  display: flex;
  flex-direction: column;
  /* 本页同时带 .page 类，必须抵消掉它的内边距与 min-height：
     聊天页要求「消息区自己滚动、输入区贴底」，任何父级 padding 都会
     让 height 变成 100vh + padding，把输入区顶出视口。 */
  padding: 0;
  min-height: 0;
  height: 100vh;
  /* #ifdef H5 */
  /* H5 的 100vh 含浏览器工具栏与 uni 导航栏，需扣掉 --window-top；
     否则整页比视口高 44px，出现「输入区被挤到屏幕外」的断裂。
     dvh 兼容移动浏览器地址栏伸缩。 */
  height: calc(100vh - var(--window-top, 0px) - var(--window-bottom, 0px));
  height: calc(100dvh - var(--window-top, 0px) - var(--window-bottom, 0px));
  /* 滚动只允许发生在消息区内部，禁止页面级滚动 */
  overflow: hidden;
  /* #endif */
  background: $bg-muted;
}

.msg-scroll {
  /* flex-basis 取 0 并允许收缩：scroll-view 的高度必须由 flex 计算得出，
     其内部 .uni-scroll-view 才有确定的 100% 高度可滚动。
     min-height: 0 是关键——默认 auto 会以内容高度为下限，导致容器被
     消息撑破、整页滚动，输入区与消息列表视觉上「断开」。 */
  flex: 1 1 0;
  min-height: 0;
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
/* 纯表情消息：去掉气泡底色并放大，像微信一样「表情单独发」 */
.bubble.big-emoji {
  padding: 4rpx 8rpx;
  font-size: 72rpx;
  line-height: 1.25;
  background: transparent;
  border-color: transparent;
}
.msg-row.mine .bubble.big-emoji {
  background: transparent;
  border-color: transparent;
  color: inherit;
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

/* 外层包一层是为了接住「点输入框」事件：input 自身在 H5 下可能不冒泡 click */
.input-wrap {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
}

.msg-input {
  flex: 1;
  width: 100%;
  height: 80rpx;
  padding: 0 24rpx;
  box-sizing: border-box;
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

/* ---------- 表情按钮与面板 ---------- */
.emoji-btn {
  flex-shrink: 0;
  width: 80rpx;
  height: 80rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 40rpx;
  line-height: 1;
}
.emoji-btn.active {
  background: $primary-light;
}

.emoji-panel {
  /* 面板整体允许在空间不足时被压缩（原 flex-shrink: 0 会把面板顶出视口）；
     压缩只发生在表情网格上，tab 行保持完整。 */
  flex: 0 1 auto;
  min-height: 0;
  max-height: 55vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: $bg-card;
  border-top: 1rpx solid $border-light;
  padding-bottom: env(safe-area-inset-bottom);
}

.emoji-tabs {
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12rpx;
  padding: 12rpx 16rpx;
  border-bottom: 1rpx solid $border-light;
}
.emoji-tab {
  flex-shrink: 0;
  height: 60rpx;
  line-height: 60rpx;
  padding: 0 26rpx;
  border-radius: $radius-pill;
  background: $bg-muted;
  color: $text-secondary;
  font-size: 26rpx;
}
.emoji-tab.active {
  background: $primary;
  color: #ffffff;
}

.emoji-grid {
  /* 高度由 flex 分配：空间够时按 420rpx，不够时收缩并在组件内部滚动，
     避免固定高度把表情面板底部推出视口。 */
  flex: 1 1 auto;
  min-height: 0;
  height: 420rpx;
  padding: 8rpx 12rpx 16rpx;
  box-sizing: border-box;
}
.emoji-row {
  display: flex;
}
/* 单元格高度取 $touch-min 的触控标准，横向 8 等分 */
.emoji-cell {
  flex: 1;
  height: 88rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 44rpx;
  line-height: 1;
}
.emoji-cell:active {
  background: $bg-muted;
  border-radius: $radius-sm;
}
</style>
