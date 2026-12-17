<!--
  后台会话审核详情：从「互动 / 会话、消息、好友」下钻进入。

  只在本页内完成闭环：看双方与全部消息 → 标记违规 / 隐藏 / 删除 / 恢复
  → 限制或解除用户互动 → 查看本会话处理记录。密钥取自内存会话，不进 URL。
  与文档/题目详情共用 AdminShell + 面包屑 + 确认抽屉，保持后台风格一致。
-->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { adminApi } from '../../api'
import { getAdminKey } from '../../utils/adminSession'
import { fromNow } from '../../utils/format'
import { auditActionMeta, formatCount, moderationMeta } from '../../utils/adminFormat'
import AdminShell from '../../components/AdminShell/AdminShell.vue'
import AdminSection from '../../components/AdminSection/AdminSection.vue'
import AdminState from '../../components/AdminState/AdminState.vue'
import AdminTag from '../../components/AdminTag/AdminTag.vue'
import AdminConfirm from '../../components/AdminConfirm/AdminConfirm.vue'
import type { AdminConversationDetail } from '../../types/api'

type ActionKind = 'flag' | 'hide' | 'restore' | 'delete' | 'restrict' | 'unrestrict'

const detail = ref<AdminConversationDetail | null>(null)
const loading = ref(true)
const errorText = ref('')
const conversationId = ref(0)
const refreshing = ref(false)
const submitting = ref(false)

const confirmState = ref<{
  visible: boolean
  kind: ActionKind
  id: number
  name: string
  title: string
  impacts: string[]
  confirmText: string
}>({
  visible: false,
  kind: 'flag',
  id: 0,
  name: '',
  title: '',
  impacts: [],
  confirmText: '确认'
})

const crumbs = computed(() => [
  { label: '全站后台', action: backToAdmin },
  { label: '互动 / 会话' },
  { label: conversationId.value ? `#${conversationId.value}` : '详情' }
])

function parseId(value?: string): number {
  const id = Number(value || 0)
  return Number.isFinite(id) && id > 0 ? id : 0
}

async function load(id: number): Promise<void> {
  if (!id) {
    errorText.value = '缺少会话 id'
    loading.value = false
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    detail.value = await adminApi.chatConversationDetail(getAdminKey(), id)
  } catch (e) {
    errorText.value = '会话不存在或密钥已失效'
  } finally {
    loading.value = false
  }
}

async function refresh(): Promise<void> {
  if (refreshing.value) return
  refreshing.value = true
  await load(conversationId.value)
  refreshing.value = false
}

function backToAdmin(): void {
  uni.navigateBack({
    fail: () => uni.redirectTo({ url: '/pages/admin/global' })
  })
}

/* ---------------------------------------------------------------- 处置 */

const ACTION_META: Record<ActionKind, {
  title: string
  impacts: string[]
  confirmText: string
  name: (target: string) => string
}> = {
  flag: {
    title: '标记违规消息',
    impacts: ['后台高亮该消息', '用户侧仍可看到原文', '处理原因写入操作记录'],
    confirmText: '确认标记',
    name: (t) => t
  },
  hide: {
    title: '隐藏消息',
    impacts: ['用户侧历史不再显示该消息', '后台仍可查看原文并恢复', '会话预览同步刷新'],
    confirmText: '确认隐藏',
    name: (t) => t
  },
  restore: {
    title: '恢复消息',
    impacts: ['用户侧历史重新显示该消息', '原审核状态与本次操作均留痕'],
    confirmText: '确认恢复',
    name: (t) => t
  },
  delete: {
    title: '删除消息',
    impacts: ['消息从数据库物理删除，不可恢复', '原文快照保留在操作记录中', '会话预览同步刷新'],
    confirmText: '确认删除',
    name: (t) => t
  },
  restrict: {
    title: '限制用户互动',
    impacts: ['该用户无法发起新会话或发送消息', '历史聊天记录保留', '处理原因写入操作记录'],
    confirmText: '确认限制',
    name: (t) => t
  },
  unrestrict: {
    title: '解除互动限制',
    impacts: ['该用户可恢复发起会话与发送消息', '原限制与本次解除原因均留痕'],
    confirmText: '确认解除',
    name: (t) => t
  }
}

function askAction(kind: ActionKind, id: number, target: string): void {
  const meta = ACTION_META[kind]
  confirmState.value = {
    visible: true,
    kind,
    id,
    name: meta.name(target),
    title: meta.title,
    impacts: meta.impacts,
    confirmText: meta.confirmText
  }
}

function closeConfirm(): void {
  confirmState.value.visible = false
  submitting.value = false
}

async function submitConfirm(reason: string): Promise<void> {
  const state = confirmState.value
  if (!reason.trim()) {
    uni.showToast({ title: '请填写处理原因', icon: 'none' })
    return
  }
  submitting.value = true
  try {
    const key = getAdminKey()
    if (state.kind === 'restrict') await adminApi.restrictUser(key, state.id, reason)
    else if (state.kind === 'unrestrict') await adminApi.unrestrictUser(key, state.id, reason)
    else if (state.kind === 'delete') await adminApi.deleteChatMessage(key, state.id, reason)
    else await adminApi.moderateMessage(key, state.id, state.kind, reason)
    closeConfirm()
    uni.showToast({ title: '已处理', icon: 'success' })
    await load(conversationId.value)
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    submitting.value = false
  }
}

onLoad((options: Record<string, string>) => {
  if (!getAdminKey()) {
    uni.showToast({ title: '请先进入全站后台', icon: 'none' })
    setTimeout(() => uni.redirectTo({ url: '/pages/admin/global' }), 800)
    loading.value = false
    return
  }
  conversationId.value = parseId(options.id)
  void load(conversationId.value)
})
</script>

<template>
  <admin-shell
    title="会话详情"
    :subtitle="detail ? `${detail.user} ↔ ${detail.peer}` : '互动审核'"
    back-text="返回列表"
    :crumbs="crumbs"
    @back="backToAdmin"
  >
    <!-- 与全站后台一致：插槽保持单一根节点，避免小程序端按钮竖排 -->
    <template #actions>
      <view class="adm-bar-act-group">
        <view class="adm-bar-btn" :class="{ 'is-disabled': refreshing }" @tap="refresh">
          <wd-icon name="refresh" size="32rpx" />
        </view>
      </view>
    </template>

    <admin-state v-if="loading" state="loading" :rows="5" />
    <admin-state
      v-else-if="errorText"
      state="error"
      :title="errorText"
      desc="会话可能已被清理，或当前密钥已失效"
      action-text="重试"
      @action="load(conversationId)"
    />

    <template v-else-if="detail">
      <view class="adm-detail">
        <!-- 会话概览 -->
        <admin-section title="会话概览" sub="对话双方与审核状态">
          <view class="adm-hero-title">{{ detail.user }} ↔ {{ detail.peer }}</view>
          <view class="adm-tags" style="margin-top: 16rpx">
            <admin-tag v-if="detail.stats.flagged" :text="`标记 ${detail.stats.flagged}`" tone="warning" />
            <admin-tag v-if="detail.stats.hidden" :text="`隐藏 ${detail.stats.hidden}`" tone="danger" />
            <admin-tag v-if="!detail.stats.flagged && !detail.stats.hidden" text="无异常标记" tone="success" />
          </view>
          <view class="adm-meta">
            <view class="adm-meta-row">
              <text class="adm-meta-k">会话编号</text>
              <text class="adm-meta-v">#{{ detail.id }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">建立时间</text>
              <text class="adm-meta-v">{{ fromNow(detail.created_at) || '—' }}</text>
            </view>
            <view class="adm-meta-row">
              <text class="adm-meta-k">最后互动</text>
              <text class="adm-meta-v">{{ fromNow(detail.last_message_at) || '—' }}</text>
            </view>
          </view>
          <view class="adm-plain-grid">
            <view class="adm-plain">
              <text class="adm-plain-num">{{ formatCount(detail.stats.total) }}</text>
              <text class="adm-plain-label">消息总数</text>
            </view>
            <view class="adm-plain">
              <text class="adm-plain-num">{{ formatCount(detail.stats.flagged) }}</text>
              <text class="adm-plain-label">已标记</text>
            </view>
            <view class="adm-plain">
              <text class="adm-plain-num">{{ formatCount(detail.stats.hidden) }}</text>
              <text class="adm-plain-label">已隐藏</text>
            </view>
          </view>
        </admin-section>

        <view class="adm-detail-side">
          <!-- 互动权限：双方分别限制/解除 -->
          <admin-section title="互动权限" sub="限制后立即生效，操作全程留痕">
            <view v-for="p in detail.participants" :key="p.user_id" class="adm-person">
              <view class="adm-person-main">
                <view class="adm-row-title">
                  <text class="adm-row-title-text">{{ p.nickname }}</text>
                  <text class="adm-row-id">#{{ p.user_id }}</text>
                  <admin-tag :text="p.restricted ? '互动受限' : '正常'" :tone="p.restricted ? 'danger' : 'success'" />
                </view>
                <text class="adm-row-sub">{{ p.restricted ? '无法发起会话或发送消息' : '可正常互动' }}</text>
              </view>
              <view class="adm-person-act" @tap="askAction(p.restricted ? 'unrestrict' : 'restrict', p.user_id, p.nickname)">
                <wd-icon :name="p.restricted ? 'lock-off' : 'lock-on'" size="28rpx" />
                <text>{{ p.restricted ? '解除限制' : '限制互动' }}</text>
              </view>
            </view>
          </admin-section>
        </view>

        <!-- 消息记录：原文 + 审核状态 + 处置入口 -->
        <admin-section title="消息记录" :sub="`共 ${detail.messages.length} 条`">
          <admin-state
            v-if="!detail.messages.length"
            state="empty"
            title="会话还没有消息"
            desc="双方建立会话后尚未发送内容"
          />
          <view v-else class="adm-msg-list">
            <view
              v-for="m in detail.messages"
              :key="m.id"
              class="adm-msg-item"
              :class="{ 'is-flagged': m.state === 'flagged', 'is-hidden': m.state === 'hidden' }"
            >
              <view class="adm-msg-head">
                <text class="adm-msg-sender">{{ m.sender }}</text>
                <text class="adm-msg-id">#{{ m.id }}</text>
                <admin-tag :text="moderationMeta(m.state).text" :tone="moderationMeta(m.state).tone" />
                <text class="adm-msg-time">{{ fromNow(m.created_at) || '—' }}</text>
              </view>
              <view class="adm-msg-content">{{ m.content }}</view>
              <view v-if="m.reason" class="adm-msg-reason">处理原因：{{ m.reason }}（{{ m.operator || '管理员' }}）</view>
              <view class="adm-msg-actions">
                <view
                  v-if="m.state !== 'flagged'"
                  class="adm-msg-act"
                  @tap="askAction('flag', m.id, `消息 #${m.id}`)"
                >
                  <wd-icon name="flag" size="26rpx" />
                  <text>标记违规</text>
                </view>
                <view
                  v-if="m.state !== 'hidden'"
                  class="adm-msg-act is-danger"
                  @tap="askAction('hide', m.id, `消息 #${m.id}`)"
                >
                  <wd-icon name="eye-close" size="26rpx" />
                  <text>隐藏</text>
                </view>
                <view
                  v-if="m.state !== 'normal'"
                  class="adm-msg-act is-ok"
                  @tap="askAction('restore', m.id, `消息 #${m.id}`)"
                >
                  <wd-icon name="check-circle" size="26rpx" />
                  <text>恢复</text>
                </view>
                <view class="adm-msg-act is-danger" @tap="askAction('delete', m.id, `消息 #${m.id}`)">
                  <wd-icon name="delete" size="26rpx" />
                  <text>删除</text>
                </view>
              </view>
            </view>
          </view>
        </admin-section>

        <!-- 处理记录：本会话相关的所有审核操作 -->
        <admin-section title="处理记录" :sub="`${detail.audit_logs.length} 条`">
          <admin-state
            v-if="!detail.audit_logs.length"
            state="empty"
            title="暂无处理记录"
            desc="对该会话的审核与限制操作会显示在这里"
          />
          <view v-else class="adm-rows">
            <view v-for="log in detail.audit_logs" :key="log.id" class="adm-row">
              <view class="adm-row-main">
                <view class="adm-row-title">
                  <admin-tag :text="auditActionMeta(log.action).text" :tone="auditActionMeta(log.action).tone" />
                  <text class="adm-row-id">#{{ log.id }}</text>
                </view>
                <text class="adm-row-sub">{{ log.target_label }}</text>
                <text class="adm-row-sub">原因：{{ log.reason || '—' }}</text>
                <view class="adm-row-metrics">
                  <text class="adm-metric">{{ log.operator }}</text>
                  <text class="adm-metric">指纹 {{ log.key_hint }}</text>
                  <text class="adm-metric">{{ fromNow(log.created_at) || '—' }}</text>
                </view>
              </view>
            </view>
          </view>
        </admin-section>
      </view>
    </template>

    <admin-confirm
      :visible="confirmState.visible"
      :title="confirmState.title"
      :target="confirmState.name"
      :impacts="confirmState.impacts"
      :reason-required="true"
      :tone="confirmState.kind === 'unrestrict' || confirmState.kind === 'restore' ? 'primary' : 'danger'"
      :confirm-text="confirmState.confirmText"
      :loading="submitting"
      @cancel="closeConfirm"
      @confirm="submitConfirm"
    />
  </admin-shell>
</template>
