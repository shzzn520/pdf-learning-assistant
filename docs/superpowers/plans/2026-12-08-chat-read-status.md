# 聊天已读/未读状态 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在好友聊天中展示自己消息的「已读/未读」状态，并在好友列表显示未读数字角标。

**Architecture:** 复用既有 `ChatMessage.reader_id`（发送时写接收方，接收方拉取历史后置空）作为二值已读状态，不新增表或列；后端消息视图增加 `is_read`，前端聊天页与好友页分别渲染状态文案与角标。

**Tech Stack:** Python 3.11 / Flask / SQLAlchemy / pytest；Vue 3 / uni-app / TypeScript / Wot Design Uni。

## Global Constraints

- 设计与代码注释使用中文（AGENTS.md）。
- 后端分层 API → Service → Model；公开接口前缀 `/api/v1`。
- 新增后端接口/行为必须提供 pytest 测试（AGENTS.md）。
- 前端页面复用 API 模块，不直接拼装服务端地址（AGENTS.md）。
- 已读语义：对方拉取到该消息即已读；超过 `limit` 未拉取的部分继续计入未读。
- `is_read` 为可选字段，兼容旧后端。
- H5 构建必须显式覆盖 `VITE_API_BASE=/api/v1`，Git Bash 下需加 `MSYS_NO_PATHCONV=1`。

---

### Task 1: 后端消息返回已读状态

**Files:**
- Modify: `backend/app/services/chat_service.py:79-87`
- Test: `backend/tests/test_chat.py`

**Interfaces:**
- Consumes: `ChatMessage.reader_id`（`None` 表示已读）；`_message_view(msg, mine)` 现有签名。
- Produces: 每条消息新增 `is_read: bool`，供前端聊天页使用。

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_chat.py` 末尾追加：

```python

class TestChatReadStatus:
    """已读状态：发出方能看到对方是否已读。"""

    def test_outgoing_message_is_unread_until_peer_reads(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "已读回执测试"},
            headers=auth,
        ).get_json()["data"]
        assert sent["is_read"] is False  # 刚发出，对方尚未读取
        conv_id = sent["conversation_id"]

        mine_before = client.get(
            f"/api/v1/chat/messages/{conv_id}", headers=auth
        ).get_json()["data"]["messages"]
        assert mine_before[-1]["is_read"] is False

        client.get(f"/api/v1/chat/messages/{conv_id}", headers=other_auth)

        mine_after = client.get(
            f"/api/v1/chat/messages/{conv_id}", headers=auth
        ).get_json()["data"]["messages"]
        assert mine_after[-1]["is_read"] is True

    def test_incoming_message_is_read_on_fetch(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "对方发来的"},
            headers=auth,
        ).get_json()["data"]
        msgs = client.get(
            f"/api/v1/chat/messages/{sent['conversation_id']}", headers=other_auth
        ).get_json()["data"]["messages"]
        assert msgs[0]["is_mine"] is False
        assert msgs[0]["is_read"] is True  # 接收方拉取即已读
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd backend && python -m pytest tests/test_chat.py::TestChatReadStatus -q`
Expected: FAIL，`KeyError: 'is_read'`。

- [ ] **Step 3: 修改 `_message_view`**

将 `backend/app/services/chat_service.py` 中的 `_message_view` 整体替换为：

```python
def _message_view(msg: ChatMessage, mine: bool) -> dict:
    """消息视图：is_read 表示对方是否已读到这条消息。

    注意：list_messages 必须先构造视图，再清空 reader_id，
    否则本次刚标记已读的消息会被误判为「发出时已读」。
    """
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "content": msg.content,
        "is_mine": bool(mine),
        "is_read": True if not mine else msg.reader_id is None,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd backend && python -m pytest tests/test_chat.py -q`
Expected: PASS（含既有未读计数用例）。

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/chat_service.py backend/tests/test_chat.py
git commit -m "feat: 聊天消息返回已读状态"
```

---

### Task 2: 聊天页展示已读/未读

**Files:**
- Modify: `frontend/src/types/api.ts:510-517`
- Modify: `frontend/src/pages/chat/index.vue:156-159`

**Interfaces:**
- Consumes: Task 1 的 `ChatMessage.is_read`。
- Produces: 自己消息气泡下方的状态文案。

- [ ] **Step 1: 扩展消息类型**

在 `frontend/src/types/api.ts` 的 `ChatMessage` 接口内增加一行（放在 `is_mine` 之后）：

```ts
  /** 自己发出的消息：对方是否已读；旧后端可能不返回 */
  is_read?: boolean
```

- [ ] **Step 2: 修改消息行模板**

将 `frontend/src/pages/chat/index.vue` 中的：

```vue
        <view class="bubble-wrap">
          <view class="bubble">{{ item.content }}</view>
          <view class="msg-time">{{ formatTime(item.created_at) }}</view>
        </view>
```

替换为：

```vue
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
```

- [ ] **Step 3: 增加状态样式**

在 `frontend/src/pages/chat/index.vue` 现有 `.msg-time` 样式块之后追加（不要重复声明 `.msg-time`）：

```scss
/* 已读状态：未读灰色，已读主色，和抖音的气泡状态位置一致 */
.read-state {
  margin-left: 12rpx;
  color: $text-muted;
}
.read-state.read { color: $primary; }
```

- [ ] **Step 4: 类型检查**

Run: `cd frontend && ./node_modules/.bin/tsc --noEmit`
Expected: 无输出、退出码 0。

- [ ] **Step 5: 提交**

```bash
git add frontend/src/types/api.ts frontend/src/pages/chat/index.vue
git commit -m "feat: 聊天气泡显示已读未读状态"
```

---

### Task 3: 好友列表未读角标

**Files:**
- Modify: `frontend/src/pages/social/index.vue`

**Interfaces:**
- Consumes: `chatApi.conversations()`（`ChatConversation.unread`，见 `types/api.ts`）。
- Produces: 好友行右侧未读数字角标。

- [ ] **Step 1: 引入聊天 API 与角标状态**

在 `<script setup>` 顶部 import 区追加：

```ts
import { chatApi } from '../../api'
```

在 `const requestBusyId = ref(0)` 之后追加：

```ts
/** 每个好友的未读消息数：peer_id -> unread */
const unreadByPeer = ref<Record<number, number>>({})
```

- [ ] **Step 2: 并行加载未读数**

把 `load()` 中的 `Promise.all` 调用块替换为：

```ts
  try {
    // 会话列表失败不能影响好友/积分/排行榜，因此单独 catch 并置空角标
    const [p, f, b, convs] = await Promise.all([
      socialApi.points(),
      socialApi.friends(),
      socialApi.leaderboard(),
      chatApi.conversations().catch(() => [])
    ])
    points.value = p || points.value
    friends.value = f || []
    board.value = b || board.value
    const next: Record<number, number> = {}
    for (const conv of convs || []) {
      next[conv.peer.user_id] = conv.unread
    }
    unreadByPeer.value = next
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    loading.value = false
  }
```

- [ ] **Step 3: 好友行插入角标**

在好友行模板的 `</view>`（`.li-main` 结束）与 `<view class="friend-actions" @tap.stop>` 之间插入：

```vue
            <!-- 未读角标：0 不显示，>99 折叠为 99+ -->
            <view v-if="unreadByPeer[item.user_id] > 0" class="unread-badge">
              {{ unreadByPeer[item.user_id] > 99 ? '99+' : unreadByPeer[item.user_id] }}
            </view>
```

- [ ] **Step 4: 增加角标样式**

在 `.chat-btn:active` 样式后追加：

```scss
/* 未读数字角标：抖音式红色圆点 */
.unread-badge {
  min-width: 36rpx;
  height: 36rpx;
  line-height: 36rpx;
  padding: 0 8rpx;
  border-radius: 999rpx;
  background: #dc2626;
  color: #ffffff;
  font-size: 20rpx;
  font-weight: 600;
  text-align: center;
  flex-shrink: 0;
}
```

- [ ] **Step 5: 类型检查**

Run: `cd frontend && ./node_modules/.bin/tsc --noEmit`
Expected: 无输出、退出码 0。

- [ ] **Step 6: 提交**

```bash
git add frontend/src/pages/social/index.vue
git commit -m "feat: 好友列表显示未读消息角标"
```

---

### Task 4: 全量验证与上线

**Files:**
- Test: `backend/tests/test_chat.py`
- Build: `frontend/dist/build/h5`、`frontend/dist/build/mp-weixin`

**Interfaces:**
- Consumes: Task 1–3 的全部改动。
- Produces: 可部署的前后端产物；线上已读状态与角标生效。

- [ ] **Step 1: 后端全量测试**

Run: `cd backend && python -m pytest -q`
Expected: 全部 PASS（含新增 `TestChatReadStatus` 2 项）。

- [ ] **Step 2: 前端类型检查与双端构建**

Run:

```bash
cd frontend
./node_modules/.bin/tsc --noEmit
MSYS_NO_PATHCONV=1 VITE_API_BASE=/api/v1 ./node_modules/.bin/uni build -p h5
./node_modules/.bin/uni build -p mp-weixin
```

Expected: 三条命令退出码 0；H5 产物中 `const u="/api/v1"`。

- [ ] **Step 3: 校验 H5 产物基地址**

Run: `grep -o 'const u="[^"]*"' frontend/dist/build/h5/assets/index.*.js | head -1`
Expected: `const u="/api/v1"`。

- [ ] **Step 4: 上线（执行前需用户确认）**

后端与前端必须同时替换，否则 `is_read` 缺失会全部显示「未读」：

```bash
KEY=/c/Users/那年夏天/.ssh/id_ed25519
KH=C:/Users/那年夏天/.ssh/known_hosts
SSH="ssh -i $KEY -o UserKnownHostsFile=$KH -o StrictHostKeyChecking=no deploy@8.148.72.215"
STAMP=$($SSH "date '+%Y%m%d-%H%M'")

# 前端：上传到临时目录后原子交换，旧目录留作备份
$SSH "sudo -n mkdir -p /var/www/h5.new-$STAMP"
tar -czf - -C frontend/dist/build/h5 . | $SSH "sudo -n tar -xzf - -C /var/www/h5.new-$STAMP && sudo -n chown -R www-data:www-data /var/www/h5.new-$STAMP"
$SSH "sudo -n mv /var/www/h5 /var/www/h5.bak-$STAMP && sudo -n mv /var/www/h5.new-$STAMP /var/www/h5"

# 后端：先备份 app 目录，再整目录替换并重启
$SSH "sudo -n cp -a /opt/pdflearning/app /opt/pdflearning/app.bak-$STAMP"
tar -czf - -C backend/app . | $SSH "sudo -n tar -xzf - -C /opt/pdflearning/app && sudo -n chown -R www-data:www-data /opt/pdflearning/app && sudo -n systemctl restart pdflearning"
$SSH "curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1/ && systemctl is-active pdflearning"
```

Expected: `200` 与 `active`；登录 → 好友列表角标 → 发消息 → 两端已读状态符合人工验收步骤。

- [ ] **Step 5: 记录部署**

在 `docs/服务器部署记录.md` 追加 0.5 节，写明本次前后端替换、备份目录与抽检结果。

- [ ] **Step 6: 提交验证记录**

```bash
git add docs/服务器部署记录.md
git commit -m "docs: 记录聊天已读未读上线"
```
