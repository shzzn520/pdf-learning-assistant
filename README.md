# PDF 智能学习助手
浏览器输入"http://8.148.72.215/"能直接访问,已放入云服务器

微信小程序：上传课程资料，后端解析并调用 AI 生成知识点、题目、解析、复习任务与问答。
基于 Flask + MySQL + PyMuPDF + OpenAI-compatible API（支持 Mock），前端 Vue3 + uni-app + TypeScript + Wot Design Uni。

**导航：**[项目结构](#目录结构) · [快速开始](#快速开始) · [功能](#功能mvp) · [验收](#验收) · [更多文档](#更多文档)

## 环境要求

- Python 3.11+
- Node.js 18+ 和 npm
- 微信开发者工具（运行小程序时需要）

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

接口清单和部署细节见 [API 文档](docs/API.md) 与 [部署指南](docs/DEPLOY.md)。

## 快速开始
见 [docs/DEPLOY.md](docs/DEPLOY.md)。一句话版：

```sh
# 后端：SQLite + Mock AI，不装 MySQL、不配 Key 就能跑通全链路
cd backend
python -m pip install -r requirements.txt
python run_demo.py
```

在另一个终端构建前端：

```sh
# 前端：构建后用微信开发者工具导入 dist/build/mp-weixin
cd frontend
npm install --legacy-peer-deps
npm run build:mp-weixin
```

后端默认使用本地 SQLite 和 Mock AI；详细的真机联调、AI 服务、MySQL 与生产配置请阅读部署指南。不要提交 `.env`、真实密钥、数据库文件或上传文件。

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
- 课程管理（含修改）、PDF/Word/Markdown/纯文本/图片上传（扫描件自动 OCR）与解析状态、知识点与来源、收藏、知识点提问（带来源）
- 单选/多选/判断/填空出题与判分、错题本（题型筛选/重练/移除）
- 艾宾浩斯间隔复习（1/2/4/7/15/30 天）、每日打卡、学习统计
- 学习工具箱：记忆卡片、知识结构图、限时模拟考、苏格拉底辅导、文档笔记/摘录、专注计时与个人积分

## 自选扩展（超出 MVP）
- 好友与积分：按 ID/昵称搜索添加，好友需对方确认后生效（支持申请列表、接受/拒绝）；积分明细仅本人可见
- 排行榜：仅展示本人排名与参与人数，不暴露他人积分
- 微信订阅消息：复习提醒授权、额度扣减、状态查询；`send-now` 为联调专用入口，生产不对外暴露

## 验收
```sh
# 后端单元与接口测试
cd backend
python -m pytest -q

# 另开终端启动后端后，运行真实 HTTP 全链路检查
python tools/e2e_smoke.py
# 可选：联网验证图片 OCR（需要可用的视觉模型配置）

# 前端：类型检查 + 构建
cd ../frontend
npm run type-check
npm run build:mp-weixin
```

可选图片 OCR 检查需在 `backend` 目录设置 `E2E_IMAGE=1` 后运行：PowerShell 使用 `$env:E2E_IMAGE="1"`，bash 使用 `export E2E_IMAGE=1`。

最近验证：后端 `144 passed`、HTTP E2E `76/76 passed`、前端 TypeScript 检查和微信小程序构建通过。图片 OCR 检查默认跳过，以免测试依赖外部视觉模型服务。

## 设计决策记录
复习间隔采用艾宾浩斯 `1/2/4/7/15/30` 天（用户指定）；摘要字段、修改课程、四题型判分均已确认。
文档冲突与信息缺失的处理见 `小程序项目档案.md`。

## 更多文档

- [API 接口与错误码](docs/API.md)
- [部署与真机联调](docs/DEPLOY.md)
- [答辩演示手册](docs/答辩现场手册.md)
- [H5 浏览器体验](docs/H5浏览器体验.md)
