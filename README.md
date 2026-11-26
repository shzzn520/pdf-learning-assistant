# PDF 智能学习助手

微信小程序：上传 PDF 课程资料，后端解析并调用 AI 生成知识点、题目、解析、复习任务与问答。
基于 Flask + MySQL + PyMuPDF + OpenAI-compatible API（支持 Mock），前端 Vue3 + uni-app + TypeScript + Wot Design Uni。

## 目录结构
```
AGENTS.md / PRD.md / TechDesign.md / spec.md   项目手册（本项目的唯一需求来源）
backend/                                        Flask 后端（api / services / models / schemas / tests / tools / sql）
frontend/src/                                   uni-app 前端（api / stores / pages / styles / utils / types）
docs/API.md                                     接口文档（22 个接口 + 错误码 + 业务规则）
docs/DEPLOY.md                                  部署与真机联调说明
docs/UI清单.md                                  视觉实现清单与自检记录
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

## 功能（MVP）
- 课程管理（含修改）、PDF 上传与解析状态、知识点与页码、收藏、知识点提问（带页码来源）
- 单选/多选/判断/填空出题与判分、错题本（题型筛选/重练/移除）
- 艾宾浩斯间隔复习（1/2/4/7/15/30 天）、每日打卡、学习统计

## 验收
```bash
# 后端：52 项（服务层 + AC-01~AC-10 + 前端契约）
cd backend && python -m pytest -q

# 真实 HTTP 全链路：62 项检查（需先启动 run_demo.py）
cd backend && python tools/e2e_smoke.py

# 前端：类型检查 + 构建
cd frontend && npm run type-check && npm run build:mp-weixin
```
最近一次结果：`52 passed` / `62/62` 通过 / `tsc` 无错误 / 产物 333K。

## 设计决策记录
复习间隔采用艾宾浩斯 `1/2/4/7/15/30` 天（用户指定）；摘要字段、修改课程、四题型判分均已确认。
文档冲突与信息缺失的处理见 `小程序项目档案.md`。
