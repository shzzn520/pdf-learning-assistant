# PDF 智能学习助手

微信小程序：上传课程资料，后端解析并调用 AI 生成知识点、题目、解析、复习任务与问答。
基于 Flask + MySQL + PyMuPDF + OpenAI-compatible API（支持 Mock），前端 Vue3 + uni-app + TypeScript + Wot Design Uni。

## 目录结构
```
AGENTS.md / PRD.md / TechDesign.md / spec.md   项目手册（本项目的唯一需求来源）
backend/                                        Flask 后端（api / services / models / schemas / tests / tools / sql）
frontend/src/                                   uni-app 前端（api / stores / pages / styles / utils / types）
  ├─ pages/study-tools/                         学习工具箱 7 页（卡片/图谱/模拟考/辅导/笔记/专注/入口）
  └─ pages/social/                              好友与排行页（好友确认、积分、排行榜）
docs/API.md                                     接口文档（接口清单、错误码与业务规则）
docs/DEPLOY.md                                  部署与真机联调说明
docs/UI清单.md                                  视觉实现清单与自检记录
docs/答辩现场手册.md                            答辩演示流程、话术与故障速查
docs/H5浏览器体验.md                          浏览器版体验说明（一键启动、登录方式、与小程序的差异）
小程序项目档案.md                                开发上下文档案（跨会话续接）
```

## 快速开始
见 [docs/DEPLOY.md](docs/DEPLOY.md)。一句话版：

```bash
# 后端：SQLite + Mock AI，不装 MySQL、不配 Key 就能跑通全链路
cd backend && pip install -r requirements.txt && python run_demo.py

# 前端：构建后用微信开发者工具导入 dist/build/mp-weixin
cd frontend && npm install --legacy-peer-deps && npm run build:mp-weixin
```
进入小程序后先用「测试登录」，再新建课程 → 上传文字型 PDF（≤20MB）→ 知识点 → 出题 → 答题 → 错题 → 复习。

**想在浏览器里直接打开（不用微信开发者工具）**：项目同时提供 H5 网页版构建，一条命令启动后端 + 网页服务：

```bash
python tools/start_h5.py
```

然后浏览器打开 **http://localhost:5173/**，输入昵称「答辩演示」→ 点「测试登录」。
H5 与小程序共用同一套后端与数据，演示效果一致；差别是 H5 端没有微信一键登录（仅测试登录），也无法调用微信订阅消息。详见 [docs/H5浏览器体验.md](docs/H5浏览器体验.md)。

**答辩演示**：见 [docs/答辩现场手册.md](docs/答辩现场手册.md)。上台前跑一次自检：

```bash
cd backend && python tools/preflight.py
```
该脚本会检查后端存活、演示数据完整、小程序产物是否已构建，并给出修复命令。演示数据可用 `python tools/seed_demo.py` 准备（幂等，`--reset` 彻底重来）。

## 功能（MVP）
- 课程管理（含修改）、PDF/Word/Markdown/纯文本/图片上传（扫描件自动 OCR）、数据库持久化解析任务与失败重试
- 知识点与原文定位、文档范围检索问答和引用、收藏；可选 Embeddings 混合检索，未配置时关键词检索
- 单选/多选/判断/填空出题与判分、错题本（题型筛选/重练/移除）
- 艾宾浩斯间隔复习（1/2/4/7/15/30 天）、每日打卡、学习统计与可解释的掌握度巩固推荐
- 学习工具箱：记忆卡片、知识结构图、限时模拟考、苏格拉底辅导、文档笔记/摘录、专注计时与个人积分

## 自选扩展（超出 MVP）
- 好友与积分：按 ID/昵称搜索添加，好友需对方确认后生效（支持申请列表、接受/拒绝）；积分明细仅本人可见
- 排行榜：仅展示本人排名与参与人数，不暴露他人积分
- 微信订阅消息：复习提醒授权、额度扣减、状态查询；`send-now` 为联调专用入口，生产不对外暴露

## 验收
```bash
# 后端：177 项（服务层 + AC-01~AC-10 + 前端契约 + 社交/通知等链路）
cd backend && python -m pytest -q
python tools/evaluate_learning_quality.py  # 合成检索集，输出 Recall@3 / MRR

# 文档流水线性能基准（PDF 解析 + 本地 Mock AI，不访问外部模型）
cd backend && python tools/benchmark_document_pipeline.py --pages 250 --repeats 5

# 真实 HTTP 全链路：62 项基础检查（需先启动 run_demo.py）
cd backend && python tools/e2e_smoke.py
# 额外覆盖图片识别/纯文本粘贴：共 80 项
cd backend && E2E_IMAGE=1 python tools/e2e_smoke.py

# 前端：类型检查 + 构建
cd frontend && npm run type-check && npm run build:mp-weixin
```
最近验证：后端 `177 passed`、离线检索评测 `Recall@3 1.0 / MRR 1.0`、前端 `type-check` 无错误、`build:mp-weixin` 构建通过。e2e `76/76` 为既有验收结果；页面共 17 页。

## 设计决策记录
复习间隔采用艾宾浩斯 `1/2/4/7/15/30` 天（用户指定）；摘要字段、修改课程、四题型判分均已确认。
文档冲突与信息缺失的处理见 `小程序项目档案.md`。
