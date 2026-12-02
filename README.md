# pdf-learning-assistant

PDF 智能学习与复习小程序。当前仓库提供 Flask 后端 MVP，包括课程管理、PDF 文字提取、基于原文的 AI 测验、答题反馈、错题记录和间隔复习。

## 后端启动

需要 Python 3.11 或更高版本。以下命令在 `backend` 目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:JWT_SECRET_KEY = "本地开发用的随机长密钥"
$env:TEST_LOGIN_ENABLED = "true"
$env:AI_API_KEY = "兼容 OpenAI 格式的服务端密钥"
$env:AI_BASE_URL = "https://api.openai.com/v1"
$env:AI_MODEL = "gpt-4o-mini"
python -m flask --app run.py db upgrade
python run.py
```

后端默认使用 `backend/instance/app.db` 作为本地 SQLite 数据库，PDF 保存在 `backend/instance/uploads/`。部署时设置 `DATABASE_URL` 为 MySQL 连接地址、设置强随机 `JWT_SECRET_KEY` 和仅服务端可读的 `AI_API_KEY`，并且不要启用 `TEST_LOGIN_ENABLED`。数据库连接示例：

```text
mysql+pymysql://用户名:密码@主机:3306/数据库名?charset=utf8mb4
```

文件目录可通过 `UPLOAD_DIR` 配置，上传上限为 20MB。

已有数据库如果由此前版本的 `init-db` 创建、还没有 Alembic 迁移记录，请先备份，再根据实际表结构标记基线并升级：

```powershell
# 旧版结构既没有 checkin 表，也没有闪卡表
python -m flask --app run.py db stamp 63b3c55eca47
python -m flask --app run.py db upgrade
```

若旧库已经有 `checkin`、但还没有闪卡表，将 `stamp` 版本改为 `d2c5accddfa6`；若数据库已包含当前所有表，则标记当前版本 `b1c47b4cf953`。不要对已有 `alembic_version` 的数据库重复执行 `stamp`。后续模型变更使用 `flask db migrate -m "变更说明"` 生成迁移，并检查迁移脚本后再运行 `flask db upgrade`。课程/文档删除后若文件系统清理失败，可运行 `python -m flask --app run.py cleanup-deleted-files` 清理暂存文件。

## 当前 API

所有路由使用 `/api/v1` 前缀，响应包含 `code`、`message` 和 `data`：

- `GET /api/v1/health`：服务健康状态。
- `GET /api/v1/dashboard`：首页聚合资料、今日计划、最多 5 条到期复习和可继续的练习进度。
- `GET /api/v1/users/me`：个人中心资料、课程/文档数量、答题正确率、闪卡回忆率、连续学习天数、今日学习状态和待复习数量。
- `PATCH /api/v1/users/me`：更新昵称或每日学习目标（5–30 分钟）。
- `GET /api/v1/users/me/learning-report`：最近 7 天每日答题数、正确率和活跃天数。
- `POST /api/v1/checkin`：独立每日签到，同一天重复调用安全返回已有签到状态。
- `GET|POST /api/v1/users/me/notes`：分页查看或创建个人学习笔记；创建时可选关联自己的知识点。
- `GET|PATCH|DELETE /api/v1/users/me/notes/{note_id}`：查看、编辑或软删除自己的学习笔记。
- `POST /api/v1/auth/test-login`：开发测试登录；需显式启用 `TEST_LOGIN_ENABLED`。
- `GET|POST /api/v1/courses`、`GET|PUT|DELETE /api/v1/courses/{course_id}`：课程管理。
- `GET /api/v1/courses/{course_id}/documents`：查询课程文档。
- `POST /api/v1/documents/upload`：上传并同步提取文字型 PDF；表单字段为 `course_id` 和 `file`。
- `GET|DELETE /api/v1/documents/{document_id}`：查询或删除文档。
- `GET /api/v1/documents/{document_id}/knowledge`：查看按约 1200 字符切分的原文片段和页码范围；长 PDF 最多处理 500 页。
- `POST /api/v1/knowledge/{knowledge_point_id}/generate-questions`：按知识点生成 1–20 道题。可选 JSON 字段：`count`、`difficulty`（`easy|medium|hard`）、`types`（`single|multiple|boolean|fill`）。
- `POST /api/v1/knowledge/{knowledge_point_id}/generate-flashcards`：生成 1–20 张主动回忆闪卡，答案不会随卡片列表返回。
- `POST /api/v1/knowledge/{knowledge_point_id}/ask`：依据当前知识点原文回答问题并返回已校验页码来源；响应中的 `note_draft` 可直接提交到个人笔记接口保存。
- `GET /api/v1/study/sessions/{session_id}`：恢复测验或闪卡；测验答案不会返回，闪卡答案在自评前隐藏。
- `GET /api/v1/flashcards/{flashcard_id}/answer`：主动回忆后翻看闪卡答案和来源页码。
- `POST /api/v1/flashcards/{flashcard_id}/review`：提交 `recalled`（布尔值）和 `confidence`（1–5）；完成整组闪卡后按回忆率更新复习间隔。
- `POST /api/v1/questions/{question_id}/answer`：提交 `answer`，可附带 `confidence`（1–5）。完成一组题后返回解析并根据正确率和信心度安排下次复习。
- `GET /api/v1/study/plan?minutes=15`：生成个性化学习计划；不传 `minutes` 时使用个人中心设定的每日目标，优先安排到期复习、近期薄弱知识点和“高信心答错”内容。
- `GET /api/v1/mistakes`：查看答错记录、正确答案和解析。
- `GET /api/v1/review/today`：获取已到期的复习知识点。

除健康检查和测试登录外，接口需要请求头 `Authorization: Bearer <token>`。题目、闪卡和 PDF 问答由服务端调用 OpenAI-compatible Chat Completions 接口；生成结果经过结构和页码范围校验，资料不足时问答会明确拒答。缺少 `AI_API_KEY` 时会明确返回服务不可用，不会伪装成生成成功。PDF 原文目前按长度切片，并非 AI 语义知识点归纳。扫描件会返回明确的解析失败状态，不会伪装成解析成功。

## 测试

```powershell
cd backend
python -m pytest
```

GitHub Actions 会在后端代码、工作流或本说明变更时，使用 Python 3.11 和 3.13 自动执行数据库迁移检查与测试。
