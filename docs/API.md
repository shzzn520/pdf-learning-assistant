# API 文档 — PDF 智能学习助手

> 基准前缀：`/api/v1`　｜　鉴权：`Authorization: Bearer <token>`
> 请求体：`Content-Type: application/json`；文件上传为 `multipart/form-data`
> 本文档与 `backend/app/api/*.py` 的实际实现逐条对齐（2026-11-26 第 3 轮联调校准）。

## 〇、通用约定

### 响应结构
成功：
```json
{ "code": 0, "message": "success", "data": { } }
```
失败（HTTP 状态码同步语义化，如 401/403/404/422）：
```json
{ "code": 1001, "message": "课程不存在", "data": null }
```

### 错误码
| code | HTTP | 含义 |
|---|---|---|
| 0 | 200 | 成功 |
| 1000 | 401 | 未登录 / token 失效 |
| 1001 | 404 | 课程不存在 |
| 1002 | 404 | 文档不存在 |
| 1003 | 404 | 知识点不存在 |
| 1004 | 404 | 题目不存在 |
| 1005 | 404 | 复习任务不存在 |
| 1006 | 403 | 资源不属于当前用户（越权） |
| 1007 | 422 | 参数校验失败 |
| 1008 | 400 | PDF 格式非法 / 无法解析 / 已加密 |
| 1009 | 422 | 模型调用或输出校验失败 |
| 1010 | 413 | 文件超过 20MB |
| 1011 | 404 | 错题记录不存在或已移除 |
| 1012 | 404 | 要添加的用户不存在 / 好友申请不存在 |
| 1013 | 400 | 已是好友 / 不能添加自己 |
| 1016 | 400 | 图片不适合作为学习资料 |
| 1500 | 500 | 未预期异常（不泄露堆栈） |

### 两条必须知道的约定
1. **时间统一为 UTC，接口输出带时区标识 `Z` 的 ISO 8601 字符串**（如 `2026-12-16T08:14:11Z`；由 `clock.utc_iso()` 统一序列化）。数据库仍按 naive UTC 存储（MySQL DATETIME 不带时区），纯日期字段（如 `checkin_date`、`date`、`dates`）保持 `YYYY-MM-DD` 不带 `Z`。前端 `parseUTC` 对带 `Z` 与历史不带 `Z` 的字符串都兼容。
2. **答案永不下发**：`GET /questions/{id}` 与生成接口的响应都**不含** `answer_text`/`explanation`，只有 `POST .../answer` 才返回，防止练习页直接读到正确选项。

---

## 一、认证

### POST `/auth/test-login`
答辩用测试登录，按昵称直接建号（无密码）。
```json
// 请求
{ "nickname": "林同学" }
// 响应 data
{ "token": "eyJhbGciOi...", "user": { "id": 1, "nickname": "林同学", "avatar_url": null, "created_at": "..." } }
```
昵称为空 → 1007。

### POST `/auth/wechat-login`
```json
{ "code": "wx.login 返回的 code", "nickname": "可选", "avatar_url": "可选" }
```
未配置 `WECHAT_APPID`/`WECHAT_SECRET` 时返回 **503**，不伪造登录。

---

## 二、课程（5 个）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/courses` | 课程列表（未删除），按更新时间倒序 |
| POST | `/courses` | 新建 `{name, description?}` |
| GET | `/courses/{course_id}` | 详情，含 `documents` 列表 |
| PUT | `/courses/{course_id}` | 修改 `{name?, description?}`，至少传一个 |
| DELETE | `/courses/{course_id}` | 软删除课程与其文档，并清理文件、题目、答题、复习任务、收藏 |

列表项 / 详情字段：
```json
{
  "id": 1, "name": "数据结构与算法", "description": "答辩演示课程",
  "document_count": 2, "updated_at": "2026-11-26T05:04:31.20",
  "documents": [ { "id": 1, "filename": "数据结构复习.pdf", "status": "parsed", "page_count": 3 } ]
}
```
- 非本人课程 → **1006**；不存在或已删除 → **1001**。
- `DELETE` 返回 `{ "id": 1, "deleted_documents": 2 }`。

---

## 三、文档（5 个）

### POST `/documents/upload`
`multipart/form-data`：`course_id` + `file`（≤20MB）。

**支持格式**（扩展名 + 文件头双重校验，防改扩展名）：

| 扩展名 | 文件头 | 解析方式 | 单位语义 |
|---|---|---|---|
| `.pdf` | `%PDF` | PyMuPDF 提取文字；**文字不足时自动 OCR**（渲染为图片 → 视觉模型识别） | 页 |
| `.docx` | `PK\x03\x04` | python-docx 提取段落与表格，按标题分节 | 节 |
| `.md` | 无（UTF-8/GBK 文本） | 自研标题解析，按 `#` 层级分节 | 节 |
| `.txt` | 无（UTF-8/GBK 文本） | 纯文本按空行分段 | 段 |
| `.png` `.jpg` `.jpeg` `.webp` `.bmp` `.gif` | PNG/JPEG/RIFF-WEBP/BMP/GIF 魔数 | 视觉模型识别文字 **+ 理解图表语义**；超长边自动缩到 2000px | 图 |

> 老版 `.doc`（OLE 头）会被拦截并提示「请另存为 .docx」。非支持扩展名 / 伪造扩展名 → 1008。
>
> **无扩展名的文件**（小程序 `chooseImage` 返回的临时路径）按文件头嗅探识别类型；带不支持的扩展名时一律拒绝（防止 `.pptx` 这类 zip 容器被误判为 docx）。
>
> **前端选文件方式**：小程序用 `uni.chooseMessageFile`（从微信聊天记录选）；H5 用原生 `<input type="file">`，
> 并通过 `FormData` 直接追加 `File` 对象以保留原始文件名——H5 运行时没有 `chooseMessageFile`，
> 且 `uni.uploadFile` 会从 blob URL 重新生成文件名导致扩展名丢失。

成功（默认 `PARSE_ASYNC=1` 异步解析，上传立即返回 `parsing`）：
```json
{ "code": 0, "data": { "document_id": 12, "status": "parsing", "error_message": null, "knowledge_count": 0 } }
```
关闭 `PARSE_ASYNC` 时为同步解析，直接返回 `status=parsed`（单测使用）。
上传后轮询下面的 `GET /documents/{id}/parse-status` 获取终态；解析失败不改 HTTP 码：
```json
{ "code": 0, "data": { "document_id": 13, "status": "failed",
  "error_message": "未提取到有效文字，且 OCR 识别失败，请确认文件清晰或上传文字版", "knowledge_count": 0 } }
```
> 前端须按 `status` 分支展示，不能按 HTTP 码判断。缺 `course_id` → 1007；超限 → 1010。

### GET `/documents/{document_id}/parse-status`
异步解析状态查询（新增），字段与上传响应一致，另含 `page_count`：
```json
{ "code": 0, "data": { "document_id": 12, "status": "parsed",
  "error_message": null, "knowledge_count": 3, "page_count": 3,
  "task_status": "completed", "task_attempts": 1, "task_max_attempts": 3, "task_error": null } }
```
> 状态枚举：`uploaded` / `parsing` / `parsed` / `failed`。前端建议 1.5s 轮询至终态。

### POST `/documents/{document_id}/retry-parse`
仅当文档解析状态为 `failed` 且原文件仍存在时可重试。将持久化任务重置为 `queued`，上传文件无需重复：
```json
{ "code": 0, "data": { "document_id": 12, "status": "parsing",
  "task_status": "queued", "task_attempts": 0 } }
```

### POST `/documents/text`
`application/json`：`{ "course_id": 1, "content": "要解析的正文…" }`。

页面粘贴的纯文本建档后写入 UUID 命名的临时 `.txt` 文件，供持久化解析 worker 在进程重启后恢复任务；删除文档时会一并清理。
文本按空行分段，每段是一「段」，知识点来源标注为「第 N 段」。上限 20000 字。

```json
{ "code": 0, "data": { "document_id": 14, "status": "parsing", "error_message": null, "knowledge_count": 0 } }
```
> 默认异步，同样用 `parse-status` 轮询终态；关闭 `PARSE_ASYNC` 时直接返回 `parsed`。
> `file_format` 为 `text`。空内容 → 1007；非本人课程 → 1006。

### GET `/documents/{document_id}`
```json
{ "id": 12, "course_id": 1, "filename": "数据结构复习.pdf", "file_size": 4210,
  "status": "parsed", "page_count": 3, "file_format": "pdf",
  "summary": "文档摘要…", "error_message": null,
  "created_at": "…",
  "knowledge_points": [ { "id": 1, "title": "第一章 二叉树的遍历", "summary": "…",
                          "page_start": 1, "page_end": 1, "section_title": "第 1 页", "favorited": false } ] }
```
> `file_format` 为 `pdf` / `docx` / `md` / `text` / `image`。`page_count` 对 PDF 是页数、
> 对 docx/md 是章节数、对 image 是图片数（固定 1）、对 text 是段落数；
> 知识点的 `section_title` 相应显示「第 N 页 / 节 / 段 / 图」。

### DELETE `/documents/{document_id}`
级联清理：题目、答题记录、复习任务、收藏、知识点、磁盘文件（AC-09）。返回 `{ "id": 12, "deleted": true }`。

---

## 四、知识点（3 个）

### GET `/documents/{document_id}/knowledge`
返回知识点数组（含 `summary`、`page_start/page_end`、`favorited`）。

### POST `/knowledge/{knowledge_id}/favorite`
**无请求体**，语义为「切换」：
```json
// 返回
{ "knowledge_point_id": 1, "favorited": true }
```
> 已收藏再调即取消，返回 `favorited: false`。不要传 `{favorited: true}` 之类的 body。

### POST `/knowledge/{knowledge_id}/ask`
```json
// 请求
{ "question": "前序遍历的顺序是什么？" }
// 响应
{ "answer": "…", "sources": [ { "page_start": 1, "page_end": 1 } ] }
```
`sources` 的页码来自原文，前端需展示为「见第 1–1 页」（AC-10）。

### POST `/documents/{document_id}/ask`
在整份文档的知识点范围内检索并回答，响应中的来源只引用真实知识点记录：
```json
{ "code": 0, "data": {
  "answer": "缓存写回会在数据被替换或显式刷新时更新主存。[1]",
  "retrieval_mode": "keyword",
  "sources": [{
    "knowledge_point_id": 8, "title": "缓存写回策略",
    "page_start": 2, "page_end": 2, "source_label": "第 2 页",
    "excerpt": "缓存写回策略在缓存数据被替换或显式刷新时……", "score": 0.82
  }]
} }
```
未检索到相关原文时返回空 `sources`，不会把无证据回答伪装成有引用的结论。`retrieval_mode` 为 `keyword`，或在配置 Embeddings 且服务可用时为 `hybrid`。

---

## 五、题目（3 个）

### POST `/knowledge/{knowledge_id}/generate-questions`
```json
// 请求
{ "count": 8, "difficulty": "medium", "types": ["single", "multiple", "boolean", "fill"] }
// 响应（真题优先，AI 补足）
{ "knowledge_point_id": 1, "count": 8,
  "source_breakdown": { "exam": 2, "ai": 6 },
  "questions": [
    { "id": 1, "question_type": "single", "difficulty": "medium",
      "question_text": "…", "options": ["甲", "乙", "丙", "丁"],
      "source_type": "exam",
      "source": { "label": "2024 · 考研数学一 · 第 5 题", "license": "CC BY-NC-SA 4.0", "verified": true } },
    { "id": 2, "question_type": "single", "difficulty": "medium",
      "question_text": "…", "options": ["甲", "乙", "丙", "丁"], "source_type": "ai" }
  ] }
```
- `count` 1–50；`types` 不可为空，去重保序；难度 `easy|medium|hard`。
- 知识点 ID 以路径为准，body 里的 `knowledge_point_id` 仅兼容，不一致 → 1007。
- `source_type=exam` 时附带 `source`（考试/年份/题号/许可证）；同一知识点已出过的真题不会重复落库。

### GET `/questions/{knowledge_id}`
按知识点列出题目，**不含答案**。

### POST `/questions/{question_id}/answer`
```json
// 请求
{ "answer": "A" }
// 响应
{ "is_correct": true, "correct_answer": "A. 第一章 二叉树的遍历", "explanation": "正确项为 A…（见第 1-1 页）" }
```
`answer` 可以是字母 `A`、`A,C`、选项原文，或接口自己下发的 `A. 选项全文`（三种形态都能判对）。
选择题的答案必须落在选项范围内，否则返回 **422 / 1007「答案不在选项范围内」**，不落库、不计入正确率。
判分同时写入答题记录并更新复习计划（答错次日重来）；同一知识点当天多次作答只推进一次复习间隔，
避免连点提交把间隔重复拉长。

---

## 六、复习与错题（4 个）

### GET `/review/today`
```json
{ "today": [], "overdue": [], "upcoming": [ { "id": 1, "knowledge_point_id": 1, "title": "…",
  "summary": "…", "page_start": 1, "page_end": 1, "file_format": "pdf",
  "due_at": "2026-11-27T05:06:50",
  "review_count": 1, "ease_factor": 2.35, "overdue": false } ], "total": 0 }
```
- `total` 只统计 `today + overdue`；`upcoming` 是**未来 7 天内即将到期**的任务。
- 首次学习后任务排在次日，所以「今日为空」是正常状态，用 `upcoming` 解释排期。
- `file_format` 为来源文档格式（`pdf` / `docx` / `md`），前端据此把来源单位显示为「页」或「节」；旧数据为 `null`，按「页」兜底。

### POST `/review/{task_id}/complete`
```json
// 请求（result 缺省为 know）
{ "result": "know" }
// 响应
{ "task_id": 1, "status": "completed", "next_due_at": "2026-11-27T05:06:50", "interval_days": 1 }
```
`result` 只接受 `know` / `unknown`，其他值 → 1007。完成后会自动建下一条待办，任务链不断。

### GET `/mistakes?course_id=&knowledge_point_id=`
同一道题聚合为一条，`wrong_count` 为累计答错次数，按最近答错时间倒序：
```json
[ { "record_id": 5, "question_id": 1, "question_text": "…", "question_type": "single",
    "options": ["甲", "乙", "丙", "丁"], "knowledge_point_id": 1, "knowledge_title": "…",
    "wrong_count": 3, "last_answered_at": "2026-11-26T05:05:10" } ]
```

### DELETE `/mistakes/{record_id}`
移除这道题的全部错误记录（软标记，保留统计）：
```json
{ "record_id": 5, "question_id": 1, "removed": true, "removed_count": 3 }
```
> 因为按题聚合，仅标记一条会让旧记录把这道题「复活」，故一次清全部。已移除再删 → 1011。

---

## 七、统计与打卡

### GET `/statistics/summary`
```json
{ "today_review_count": 0, "overdue_count": 0, "checked_in_today": true,
  "study_days": 1, "streak_days": 1, "answered_today": 2, "total_answered": 2,
  "correct_rate": 0.5, "favorite_count": 1,
  "courses": [ { "course_id": 1, "name": "数据结构与算法", "document_count": 1, "knowledge_count": 3 } ],
  "recommendations": [{
    "knowledge_point_id": 8, "document_id": 12, "course_id": 1,
    "title": "缓存写回策略", "mastery_score": 0.33, "attempts": 1,
    "last_result": "wrong", "last_rating": null,
    "reason": "最近一次答错，建议先复习原文，再重做相关题目。"
  }] }
```
`correct_rate` 为 0~1 的小数（前端乘 100 展示）。
`recommendations` 按答题与记忆卡片自评形成可解释的薄弱点列表；没有练习记录的知识点也会作为初学推荐展示。

### POST `/checkin`
同一天重复调用幂等：
```json
{ "checked_in_today": true, "checkin_date": "2026-11-26", "streak_days": 1, "study_days": 1 }
```

---

## 八、学习工具箱

### GET `/courses/{course_id}/flashcards`
为课程中已解析的知识点惰性创建个人记忆卡片，并返回复习队列：
```json
{
  "course_id": 1, "total": 3, "due_count": 2,
  "cards": [{
    "id": 8, "knowledge_point_id": 4, "title": "进程调度",
    "front": "请解释：进程调度", "back": "…",
    "page_start": 1, "page_end": 1, "file_format": "pdf",
    "due_at": "2026-11-27T05:06:50", "due": true,
    "repetitions": 0, "interval_days": 0, "last_rating": null
  }]
}
```
卡片归当前用户所有；同一用户和知识点只创建一张。课程或知识点越权返回 1006。

### POST `/flashcards/{card_id}/review`
```json
{ "rating": "again" }
```
`rating` 仅接受 `again|hard|good|easy`。`again` 10 分钟后重试；`hard`/`good` 按 1、2、4、7、15、30 天间隔；`easy` 使用更长间隔。响应为更新后的卡片。

### GET `/courses/{course_id}/learning-graph`
返回课程→文档→章节→知识点的可验证归属关系，不推测知识点之间的先修关系：
```json
{
  "course_id": 1,
  "nodes": [{ "id": "course:1", "type": "course", "label": "数据结构" }],
  "edges": [{ "source": "course:1", "target": "document:2", "type": "contains" }]
}
```
知识点节点包含 `knowledge_point_id` 与来源位置；章节节点根据文档格式显示页、节、段或图。

### POST `/courses/{course_id}/mock-exams`
创建限时模拟考，题目来自当前课程已解析的知识点：
```json
{
  "course_id": 1, "count": 10, "duration_minutes": 30,
  "difficulty": "medium", "types": ["single", "multiple"]
}
```
`count` 为 1–30，时长为 5–120 分钟，题型不能为空。响应包含考试 `id`、`status=in_progress`、开始时间与题目；进行中不返回答案或解析。无可用知识点时返回 1007。

### GET `/mock-exams/{exam_id}` / POST `/mock-exams/{exam_id}/submit`
查询本人考试，或提交答案：
```json
{ "answers": [{ "question_id": 21, "answer": "A" }] }
```
漏答按错误计分。交卷后响应包含 `score`、`correct_count`、每题 `user_answer`、`is_correct`、`answer_text` 和 `explanation`；超过时限提交则状态为 `timed_out`。交卷会同步写入答题记录和复习计划。考试只允许本人访问；同一考试重复交卷不会重复记分。

### POST `/knowledge/{knowledge_id}/tutor-sessions`
创建知识点辅导会话，body 为 `{ "knowledge_point_id": 4 }`。路径和请求体 ID 必须一致；响应包含会话 ID、知识点标题和消息列表。

### GET `/tutor-sessions/{session_id}` / POST `/tutor-sessions/{session_id}/messages`
读取本人会话，或发送一条辅导消息：
```json
{ "message": "调度器为什么要考虑公平性？" }
```
消息长度为 1–1000 字符。响应包含用户消息、引导式回复及更新后的会话记录；服务端最多将最近 8 条历史消息带入下一轮模型上下文。

### GET `/documents/{document_id}/notes`
列出本人文档笔记，按更新时间倒序。

### POST `/documents/{document_id}/notes` / PUT `/documents/{document_id}/notes/{note_id}`
新增或修改笔记：
```json
{
  "content": "复习时关注公平性。",
  "page_start": 1, "page_end": 1,
  "quote": "可选的原文摘录"
}
```
`content` 为 1–4000 字符，摘录最多 1000 字；来源范围必须在文档的页/节/段/图数之内。缺省 `page_end` 时与 `page_start` 相同。

### DELETE `/documents/{document_id}/notes/{note_id}`
删除本人文档上的指定笔记，返回 `{ "id": 1, "deleted": true }`。文档删除时，关联笔记会一并清理。

### GET `/focus`
返回个人专注积分、累计分钟、完整场次、徽章、当前活动计时和最近记录。

### POST `/focus` / POST `/focus/{session_id}/finish`
开始或结束一段专注：
```json
{ "planned_minutes": 25 }
```
时长仅接受 `15|25|45` 分钟。同一用户已有活动计时则重复开始返回现有活动会话。提前结束仍记录实际时长和积分，但不计为完整场次；完成或提前结束后响应为最新专注汇总。

## 九、社交与积分（自选扩展）

> 社交为**超出 MVP 的自选扩展**，不是 MVP 必做范围；好友关系需对方确认后生效。以下接口均需登录。
> 隐私契约：**积分明细仅本人可见**；搜索结果、待确认请求与排行榜行都不返回他人积分；
> 排行榜 `rows` 仅含本人一行，只暴露本人排名与参与人数。

### GET `/points`
积分总览：「今日」按 UTC 当日零点切分：
```json
{ "points": 120, "today_points": 30,
  "records": [ { "reason": "checkin", "reason_label": "每日打卡", "amount": 10,
                 "balance_after": 120, "created_at": "..." } ] }
```
积分来源：每日打卡、复习完成（掌握/再看看分值不同）、专注学习；同一事件按 `(user_id, reason, ref_key)` 去重，重复调用不重复加分。

### GET `/friends`
已确认好友列表，按添加时间倒序；仅 `accepted` 关系入列：
```json
[ { "user_id": 2, "nickname": "同学甲", "avatar_url": null,
    "points": 80, "study_days": 3, "added_at": "..." } ]
```

### POST `/friends`
按用户 ID 或精确昵称发起好友申请（二选一）：
```json
{ "friend_id": 2 }
{ "nickname": "同学甲" }
```
**好友确认状态机**：
1. A 发起 → 只写入一条 A→B 的 `pending` 记录，B 在 `GET /friends/requests` 可见；
2. B 调 `POST /friends/{a_id}/accept`（或 B 也发起 `POST /friends`，视为互相同意）→ 双向置为 `accepted`，此后才进入双方好友列表与排行榜；
3. B 调 `POST /friends/{a_id}/reject` → 删除这条 pending 记录，A 可重新发起；
4. 任意一方 `DELETE /friends/{id}` → 移除双向全部记录（含 pending），不留单边好友。
- 添加自己 / 重复申请（含已是好友）→ 1013；目标不存在 → 1012；昵称缺省或匹配到多人 → 1007。

### DELETE `/friends/{friend_id}`
移除双向全部好友记录，返回 `{ "friend_id": 2, "removed": 2 }`；关系不存在 → 1012。

### GET `/friends/search?keyword=`
按昵称子串或用户 ID 搜索可添加的人，排除自己与已有好友，最多 20 条；**不返回积分**：
```json
[ { "user_id": 3, "nickname": "同学乙", "avatar_url": null, "is_friend": false } ]
```
空关键词返回空数组。

**纯数字关键词**：同时匹配「用户 ID 精确相等」与「昵称模糊包含」，两者取并集。
例如昵称恰为「111」的用户，输入 `111` 也能搜到，不会被当成 ID 查找而漏掉。

### GET `/friends/requests`
别人发给我、尚未确认的申请，按时间倒序；**不返回积分**：
```json
[ { "user_id": 4, "nickname": "同学丙", "avatar_url": null, "created_at": "..." } ]
```

### POST `/friends/{friend_id}/accept`
确认发给我的申请，双向置为 `accepted`；返回该好友视图（含积分与学习天数）；申请不存在 → 1012。

### POST `/friends/{friend_id}/reject`
拒绝申请（删除 pending 记录），返回 `{ "friend_id": 4, "rejected": true }`；申请不存在 → 1012。

### GET `/leaderboard`
```json
{ "rows": [ { "rank": 2, "user_id": 1, "nickname": "我", "avatar_url": null,
              "points": 120, "study_days": 5, "is_self": true } ],
  "me": { "rank": 2, "user_id": 1, "nickname": "我", "avatar_url": null,
          "points": 120, "study_days": 5, "is_self": true },
  "friend_count": 3, "total": 4 }
```
排名在「本人 + 已确认好友」范围内按积分降序计算：`total` 为该范围人数，`friend_count` 为已确认好友数。
**契约**：`rows` 只包含本人一行，不返回任何他人的积分或排名；他人仅以人数形式参与统计。

---

## 九点五、好友聊天（Chat）

> 纯人工双人聊天，**不涉及 AI**。只有已确认好友（`accepted`）之间可聊天，陌生人 → 1015。
> 会话按好友对唯一：`(user_id, peer_id)` 唯一约束，重复发起复用同一会话。
> 实时性用 3 秒轮询实现（前端 `pages/chat/index.vue`），不引入 WebSocket，答辩现场不依赖长连接。

### GET `/chat/conversations`
我的会话列表，按最后消息时间倒序，含未读数：
```json
[ { "conversation_id": 1,
    "peer": { "user_id": 2, "nickname": "同组同学", "avatar_url": null },
    "last_message": "第三章的快排怎么写？",
    "last_message_at": "...",
    "unread": 2 } ]
```
**契约**：只返回会话必要字段，`peer` 不含积分与学习天数。

### POST `/chat/start`
`{ "peer_id": 2 }` —— 确保会话存在并返回会话信息（幂等，重复调用返回同一 `conversation_id`）：
```json
{ "conversation_id": 1,
  "peer": { "user_id": 2, "nickname": "同组同学", "avatar_url": null } }
```
对方不是好友 → 1015；对方不存在 → 1012；给自己 → 1007。

### POST `/chat/messages`
`{ "peer_id": 2, "content": "第三章的快排怎么写？" }` —— 发送一条消息：
```json
{ "id": 12, "conversation_id": 1, "sender_id": 1,
  "content": "第三章的快排怎么写？", "is_mine": true, "created_at": "..." }
```
内容为空或超 500 字 → 1007；不是好友 → 1015。

### GET `/chat/messages/{conversation_id}?limit=50`
历史消息按时间升序返回，**读取后自动把发给我的消息标记为已读**（`reader_id` 置空）：
```json
{ "conversation_id": 1,
  "messages": [ { "id": 11, "conversation_id": 1, "sender_id": 2,
                  "content": "用数组模拟就行", "is_mine": false, "created_at": "..." } ] }
```
会话不存在 → 1014；不是该会话成员 → 1006。

### GET `/chat/unread`
我的总未读消息数：`{ "unread": 3 }`。

---


## 十、订阅消息（微信订阅）

> 微信一次性订阅：用户点一次「允许」服务端只能下发一条。配额模型——授权 +1、成功下发 -1，归零需重新授权。
> 未配置 `WX_APPID` / `WX_APP_SECRET` / `WX_REVIEW_TMPL_ID` 时 `configured=false`，前端应降级为本地偏好，不报错。

### GET `/notifications/status`
```json
{ "configured": true, "reminder_ready": true, "tmpl_id": "...", "quota": 2,
  "enabled": true, "last_sent_at": null,
  "pending_review": 3, "pending_overdue": 1 }
```
`enabled` 仅由 `quota > 0` 决定；`configured` / `reminder_ready` 来自服务端微信配置。逾期按 UTC 当日零点切分。

### POST `/notifications/subscribe`
用户同意订阅后登记一次额度，返回 `{ "tmpl_id": "...", "quota": 1, "last_subscribed_at": "...", "last_sent_at": null }`；可重复调用累加。服务端未配置模板 → 1007 / HTTP 400。

### POST `/notifications/unsubscribe`
关闭提醒，额度清零，返回 `{ "quota": 0, "enabled": false }`；幂等，无订阅也不报错。

### POST `/notifications/send-now`
**联调专用**：立即下发一条提醒，用于验证微信模板字段是否配对；生产环境不应对用户暴露此入口。
成功返回 `{ "sent": true, "quota": 1, "pending_review": 3, "pending_overdue": 1 }`，扣 1 额度并更新 `last_sent_at`。
失败：无额度 1007/400；非微信登录账号（openid 为空）1007/400；微信返回 `errcode!=0`（43101 拒收、47003 模板字段不匹配等）→ HTTP 400；微信接口异常 → HTTP 500。

---

## 十一、业务规则

### 判分
| 题型 | 规则 |
|---|---|
| single | 字母或选项原文，双向兼容（含 `A. 文本` 形态） |
| multiple | 拆成字母集合，顺序无关，集合相等才算对 |
| fill | 去空白、忽略大小写、去中英标点后精确比对 |
| boolean | `正确/对/true/t/1/yes` 与 `错误/错/false/f/0/no` 归一化 |

### 复习算法（艾宾浩斯）
天级序列 `[1, 2, 4, 7, 15, 30]`，初始 `ease_factor=2.5`：
- 答对：`review_count+1`，`ease_factor+0.05`（上限 3.0），间隔取序列值 × `ease/2.5`（四舍五入，最小 1 天）；
- 答错：`review_count` 归零，`ease_factor-0.2`（下限 1.3），次日必须复习；
- 复习页「跳过」等同于 `result=unknown`：任务置 `skipped`，同样次日重来。

### 资源归属
所有课程/文档/知识点/题目/任务操作先校验 `user_id`，非本人统一 1006，不通过「查不到」掩盖越权。

---

## 十二、实现补充（为满足已确认需求而增加的存储/能力）
- `checkins` 表：支撑 `POST /checkin` 与连续打卡统计。
- `documents.summary`、`knowledge_points.summary`：落实摘要决策。
- `questions.page_start/page_end`：落实 AGENTS 题目 JSON 的页码字段。
- `answer_records.removed_at`：错题「移除」采用软标记，不影响答题总量统计。
- `GET /review/today` 的 `upcoming`：让「今日为空」可解释（否则用户会以为排期失效）。
- `DELETE /mistakes/{record_id}`：对应 spec 第 3 节错题本「移除」能力。
- `flashcards`、`mock_exams`、`mock_exam_items`、`tutor_sessions`、`tutor_messages`、`document_notes`、`focus_sessions`：持久化六项学习工具及个人进度。
- `parse_jobs`：持久化解析任务、尝试次数与租约；`python run_worker.py` 可作为独立 worker 运行。
- `knowledge_embeddings`：可选 Embeddings 向量缓存；未配置 `EMBEDDING_MODEL` 时仅使用关键词检索。
- `knowledge_mastery`：按用户保存掌握度、答题证据与最近一次自评。
- `python tools/evaluate_learning_quality.py`：运行合成文档问答检索评测集，输出 Recall@3 与 MRR，不调用外部模型。

---

## 十三、联调自检
```bash
cd backend
python run_demo.py                  # 终端 A：SQLite + Mock AI，无需 MySQL / Key
python tools/e2e_smoke.py           # 终端 B：真实 HTTP 走完全链路，62 项基础检查
python tools/e2e_smoke.py           # 设 E2E_IMAGE=1 时额外覆盖图片识别，共 80 项
```
脚本覆盖：登录 → 建课 → 上传真实 PDF → 解析 → 收藏 → 提问 → 出题 → 答错/答对 → 错题移除 → 复习排期 → 统计打卡 → 越权与非法文件 → 级联删除；`E2E_IMAGE=1` 另加图片识别与纯文本粘贴。

### 验收基线（2026-11-29）
- 后端接口：**58 个路由**（含认证、课程、文档、知识点、题目、复习、统计、学习工具箱、社交与积分、订阅消息、好友聊天）。
- 小程序页面：**16 页**（8 个基础页 + 7 个学习工具箱页 + 1 个好友与排行页）。
- 后端单测：`python -m pytest -q` → **144 passed**（其中订阅消息全链路 mock 单测 12 项）。
- 真实 HTTP e2e：`python tools/e2e_smoke.py` → **62 项**基础检查全过；开启 `E2E_IMAGE=1` → **80 项**全过。
- 前端：`npm run type-check` 无错误；`npm run build:mp-weixin` 构建通过。
- 时间约定：所有时间戳为**带 `Z` 的 UTC ISO 8601 字符串**（见「〇、通用约定」第 1 条）；纯日期字段仍为 `YYYY-MM-DD`。前端展示前用 `parseUTC` 本地化。
