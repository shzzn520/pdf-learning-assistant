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
| 1500 | 500 | 未预期异常（不泄露堆栈） |

### 两条必须知道的约定
1. **时间统一为 UTC**，`isoformat()` 输出不带 `Z` 后缀（如 `2026-11-27T05:06:50.03`）。前端展示前需自行补 `Z` 再本地化，否则东八区会偏 8 小时。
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

## 三、文档（3 个）

### POST `/documents/upload`
`multipart/form-data`：`course_id` + `file`（扩展名 `.pdf`、文件头 `%PDF`、≤20MB，三者都校验）。

成功（解析完成）：
```json
{ "code": 0, "data": { "document_id": 12, "status": "parsed", "error_message": null, "knowledge_count": 3 } }
```
解析失败**不返回 5xx**，而是 HTTP 200 + `status=failed`：
```json
{ "code": 0, "data": { "document_id": 13, "status": "failed",
  "error_message": "未提取到有效文字，可能是扫描版 PDF，请先 OCR 或上传文字型 PDF", "knowledge_count": 0 } }
```
> 前端须按 `status` 分支展示，不能按 HTTP 码判断。非 PDF / 伪造扩展名 → 1008；超限 → 1010；缺 `course_id` → 1007。

### GET `/documents/{document_id}`
```json
{ "id": 12, "course_id": 1, "filename": "数据结构复习.pdf", "file_size": 4210,
  "status": "parsed", "page_count": 3, "summary": "文档摘要…", "error_message": null,
  "created_at": "…",
  "knowledge_points": [ { "id": 1, "title": "第一章 二叉树的遍历", "summary": "…",
                          "page_start": 1, "page_end": 1, "section_title": "第 1 页", "favorited": false } ] }
```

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

---

## 五、题目（3 个）

### POST `/knowledge/{knowledge_id}/generate-questions`
```json
// 请求
{ "count": 8, "difficulty": "medium", "types": ["single", "multiple", "boolean", "fill"] }
// 响应
{ "knowledge_point_id": 1, "count": 8, "questions": [ { "id": 1, "question_type": "single",
  "difficulty": "medium", "question_text": "…", "options": ["甲", "乙", "丙", "丁"] } ] }
```
- `count` 1–50；`types` 不可为空，去重保序；难度 `easy|medium|hard`。
- 知识点 ID 以路径为准，body 里的 `knowledge_point_id` 仅兼容，不一致 → 1007。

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
判分同时写入答题记录并更新复习计划（答错次日重来）。

---

## 六、复习与错题（4 个）

### GET `/review/today`
```json
{ "today": [], "overdue": [], "upcoming": [ { "id": 1, "knowledge_point_id": 1, "title": "…",
  "summary": "…", "page_start": 1, "page_end": 1, "due_at": "2026-11-27T05:06:50",
  "review_count": 1, "ease_factor": 2.35, "overdue": false } ], "total": 0 }
```
- `total` 只统计 `today + overdue`；`upcoming` 是**未来 7 天内即将到期**的任务。
- 首次学习后任务排在次日，所以「今日为空」是正常状态，用 `upcoming` 解释排期。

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

## 七、统计与打卡（2 个）

### GET `/statistics/summary`
```json
{ "today_review_count": 0, "overdue_count": 0, "checked_in_today": true,
  "study_days": 1, "streak_days": 1, "answered_today": 2, "total_answered": 2,
  "correct_rate": 0.5, "favorite_count": 1,
  "courses": [ { "course_id": 1, "name": "数据结构与算法", "document_count": 1, "knowledge_count": 3 } ] }
```
`correct_rate` 为 0~1 的小数（前端乘 100 展示）。

### POST `/checkin`
同一天重复调用幂等：
```json
{ "checked_in_today": true, "checkin_date": "2026-11-26", "streak_days": 1, "study_days": 1 }
```

---

## 八、业务规则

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

## 九、实现补充（为满足已确认需求而增加的存储/能力）
- `checkins` 表：支撑 `POST /checkin` 与连续打卡统计。
- `documents.summary`、`knowledge_points.summary`：落实摘要决策。
- `questions.page_start/page_end`：落实 AGENTS 题目 JSON 的页码字段。
- `answer_records.removed_at`：错题「移除」采用软标记，不影响答题总量统计。
- `GET /review/today` 的 `upcoming`：让「今日为空」可解释（否则用户会以为排期失效）。
- `DELETE /mistakes/{record_id}`：对应 spec 第 3 节错题本「移除」能力。

---

## 十、联调自检
```bash
cd backend
python run_demo.py           # 终端 A：SQLite + Mock AI，无需 MySQL / Key
python tools/e2e_smoke.py    # 终端 B：真实 HTTP 走完全链路，62 项检查
```
脚本覆盖：登录 → 建课 → 上传真实 PDF → 解析 → 收藏 → 提问 → 出题 → 答错/答对 → 错题移除 → 复习排期 → 统计打卡 → 越权与非法文件 → 级联删除。
