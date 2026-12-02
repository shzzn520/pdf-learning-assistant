# PDF 智能学习助手

在浏览器中访问 **http://8.148.72.215/** 可直接体验，并已部署到云服务器。

微信小程序：上传课程资料，后端分析文档并调用 AI 生成知识点、题目、解析、复习任务和问答。
基于 Flask + MySQL + PyMuPDF + OpenAI兼容API（支持 Mock），前端采用 Vue3 + uni-app + TypeScript + Wot Design Uni。

**导航：** [项目结构](#项目结构) · [快速开始](#快速开始) · [功能特性](#功能特性-mvp) · [验收](#验收) · [更多文档](#更多文档)

## 环境要求

- Python 3.11+
- Node.js 18+ 和 npm
- 微信开发者工具（运行小程序所需）

## 项目结构

```
AGENTS.md / PRD.md / TechDesign.md / spec.md 项目手册（本项目需求的唯一事实来源）
backend/Flask 后端（api/services/models/schemas/tests/tools/sql）
frontend/src/uni-app 前端（api / stores / pages / styles / utils / types）
├── pages/study-tools/ 学习工具箱：7 个页面（卡片/图表/模拟测试/辅导/笔记/专注/录入）
├── pages/social/ 社交模块：好友确认、积分、排行榜
 docs/API.md 接口文档（接口列表、错误码和业务规则）
docs/DEPLOY.md 真实机器部署与调试说明
docs/UI Manifest.md 页面视觉实现清单与自测记录
docs/On-site Defense Manual.md 现场答辩流程、演讲稿和快速排障
docs/H5 Browser Experience.md 浏览器版本体验说明（启动方式、登录方式、与小程序的差异）
Mini Program Project Archive.md 跨会话开发文档（会话断开后继续开发）
```

如需查看接口列表及部署细节，请参阅 [API 文档](docs/API.md) 和 [部署指南](docs/DEPLOY.md)。

## 快速开始（推荐）

参阅 [docs/DEPLOY.md](docs/DEPLOY.md)。一句话版本：

```sh
# 后端：SQLite + Mock AI，无需 MySQL 或密钥
cd backend
python -m pip install -r requirements.txt
python run_demo.py
```

另开一个终端构建前端：

```sh
# 前端：构建完成后，将 dist/build/mp-weixin 导入微信开发者工具
cd frontend
npm install --legacy-peer-deps
npm run build:mp-weixin
```

后端默认使用本地 SQLite 和 Mock AI；如需在真实机器上调试 AI 服务、MySQL 和生产配置，请参阅部署指南。请勿提交 `.env`、真实密钥、数据库文件或上传文件。

首次进入小程序时，请先点击“测试登录”，再创建新课程 → 上传纯文本 PDF（≤20MB）→ 生成知识点 → 自动出题 → 答题 → 错题复习 → 完成复习。

**如需直接在浏览器中体验（无需微信开发者工具）：** 项目也提供了 H5 Web 版本，只需使用一条命令启动后端和 Web 服务：

```bash
python tools/start_h5.py
```

然后在浏览器中打开 **http://localhost:5173/**，输入昵称“现场答辩演示”，点击“测试登录”。

H5 与小程序共用相同的后端和数据，因此展示效果一致；H5 不支持微信一键登录，也不能调用微信订阅消息。详见 [docs/H5 浏览器体验说明](docs/H5%20Browser%20Experience.md)。

