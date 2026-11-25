# PDF 智能学习助手

微信小程序：上传 PDF 课程资料，后端解析并调用 AI 生成知识点、题目、解析、复习任务与问答。
基于 Flask + MySQL + PyMuPDF + OpenAI-compatible API（支持 Mock），前端 Vue3 + uni-app + Wot Design Uni。

## 目录结构
```
AGENTS.md / PRD.md / TechDesign.md / spec.md   项目手册（本项目的唯一需求来源）
backend/                                        Flask 后端（api / services / models / schemas / tests / sql）
frontend/src/                                   uni-app 前端（api / stores / pages / styles / utils）
docs/API.md                                     接口文档
docs/DEPLOY.md                                  部署说明
小程序项目档案.md                                开发上下文档案（跨会话续接）
```

## 快速开始
见 [docs/DEPLOY.md](docs/DEPLOY.md)。一句话版：后端 `python app.py`（AI_MOCK=1 免密钥），前端用微信开发者工具打开 `frontend/` 编译，先用「测试登录」进入。

## 功能（MVP）
- 课程管理（含修改）、PDF 上传与解析状态、知识点与页码、收藏、知识点/全文提问（带页码来源）
- 单选/多选/判断/填空出题与判分、错题本（筛选/重练/移除）
- 艾宾浩斯间隔复习、每日打卡、学习统计

## 验收
后端 `cd backend && python -m pytest tests/ -q`（20 项，覆盖 spec AC-01~AC-10 核心链路）；
前端 `cd frontend && node _check.js`（8 页结构自检）。

## 设计决策记录
复习间隔采用艾宾浩斯 `1/2/4/7/15/30` 天（用户指定）；摘要字段、修改课程、四题型判分均已确认。
文档冲突与信息缺失的处理见 `小程序项目档案.md`。
