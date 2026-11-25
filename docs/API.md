# API 文档 — PDF 智能学习助手

> 基准：`/api/v1` 前缀。请求头 `Authorization: Bearer <token>`、`Content-Type: application/json`（上传为 multipart/form-data）。
> 成功响应 `{ "code": 0, "message": "success", "data": {} }`；错误 `{ "code": 1001, "message": "课程不存在", "data": null }`。
> 错误码：1000 认证 / 1001 课程 / 1002 文档 / 1003 知识点 / 1004 题目 / 1005 任务 / 1006 归属 / 1007 参数 / 1008 PDF / 1009 AI。

## 认证
| 方法 | 路径 | 说明 | 请求体 | 返回 data |
|---|---|---|---|---|
| POST | `/auth/test-login` | 测试登录（答辩用） | `{nickname}` | `{token, user}` |
| POST | `/auth/wechat-login` | 微信登录 | `{code}` | `{token, user}`（未配置微信凭证时返回 503，不伪造登录） |

## 课程
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/courses` | 课程列表（含文档数、已解析数） |
| POST | `/courses` | 创建课程 `{name, description?}` |
| GET | `/courses/{course_id}` | 课程详情（含文档列表） |
| PUT | `/courses/{course_id}` | **已确认新增**：修改课程 `{name, description?}` |
| DELETE | `/courses/{course_id}` | 软删除课程 |

## 文档
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/documents/upload` | multipart：字段 `course_id`、`file`。校验 PDF 扩展名/MIME/结构/≤20MB → 保存 UUID 文件名 → 同步解析 → 生成知识点与摘要 → `status` |
| GET | `/documents/{document_id}` | 文档详情（含 status/page_count/summary/error_message） |
| DELETE | `/documents/{document_id}` | 删除：清除文件 + 级联删除答题/题目/收藏/复习任务/知识点（AC-09） |

上传响应示例：
```json
{ "code": 0, "message": "success", "data": { "document_id": 123, "status": "parsed", "page_count": 8 } }
```
解析失败时 `status=failed` 且 `error_message` 保存原因（疑似扫描件、无文字、格式错误等）。

## 知识点
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/documents/{document_id}/knowledge` | 知识点列表（含 summary、page_start/page_end、favorited）+ 文档摘要 |
| POST | `/knowledge/{knowledge_id}/favorite` | 收藏/取消收藏 `{favorited?: boolean}`（不传视为收藏） |
| POST | `/knowledge/{knowledge_id}/ask` | 提问 `{question}` → `{answer, sources:[{page_start,page_end}]}`（AC-10） |

## 题目
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/knowledge/{knowledge_id}/generate-questions` | 生成题目 `{count:1-50, difficulty, types:[...]}` → `{count, questions}`（AC-04） |
| GET | `/questions/{knowledge_id}` | 按知识点列出题目 |
| POST | `/questions/{question_id}/answer` | 提交答案 `{answer}` → `{is_correct, correct_answer, explanation, answer_record_id}`（AC-05/AC-06） |

> 知识点 ID 以路径参数为准；同时兼容 `generate-questions` 请求体中的 `knowledge_point_id`（spec 写法）。

## 复习与统计
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/review/today` | 今日待复习 + 逾期数（AC-07） |
| POST | `/review/{task_id}/complete` | 完成复习 `{is_correct}` → 更新下次到期/ease_factor/次数（AC-08）。答错按艾宾浩斯安排次日 |
| GET | `/mistakes` | 错题本，支持 `?document_id=&knowledge_point_id=` 筛选，含错误次数 |
| DELETE | `/mistakes/{record_id}` | **实现补充**：移除错题（spec 3 要求"移除"能力） |
| GET | `/statistics/summary` | 首页/个人中心数据：今日复习数、打卡状态、答题量、正确率、收藏数、学习天数、连续天数、课程进度 |
| POST | `/checkin` | 每日打卡（幂等），返回连续天数 |

## 判分规则（已确认）
- 单选：去空白后精确比对
- 多选：逗号拆分后集合比对（顺序无关）
- 填空：去空白 + 忽略大小写后精确比对
- 判断：`true/false`（兼容"正确/错误"）

## 复习算法（已确认）
艾宾浩斯天级序列 `[1, 2, 4, 7, 15, 30]`；初始 ease_factor=2.5；答对延长间隔并 +0.1；答错次日复习且 -0.2（下限 1.3）。

## 实现补充说明（非臆造需求，仅为已定义接口提供存储/能力）
- `checkins` 表：支撑 `POST /checkin` 与连续打卡统计。
- `DELETE /mistakes/{id}`：支撑 spec 3 错题本"移除"能力。
- `documents.summary`、`knowledge_points.summary`：落实已确认的摘要决策。
- `questions.page_start/page_end`：落实 AGENTS 题目 JSON 格式中的页码字段。
