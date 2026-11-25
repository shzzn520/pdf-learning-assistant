# 部署说明 — PDF 智能学习助手

## 一、环境要求
- Python 3.11+、Node.js 18+、MySQL 8、微信开发者工具
- 依赖：`backend/requirements.txt`

## 二、后端（本地演示，免 MySQL / 免密钥）
```bash
cd backend
pip install -r requirements.txt
python run_demo.py   # SQLite 文件库 + Mock AI，直接 http://localhost:8000
```
> `run_demo.py` 是实现补充（非 PRD/TechDesign 定义）：让答辩/调试无需安装 MySQL 和 AI Key 即可跑通全链路。已实测启动并返回登录 token。

## 二（续）、后端（MySQL 正式/答辩服务器）
```bash
cd backend
python -m venv .venv && .venv/Scripts/activate   # Windows
pip install -r requirements.txt
copy .env.example .env   # 然后按实际情况填写（勿提交真实密钥）
# 初始化数据库（二选一）
# 方式 A：应用启动自动建表（默认 create_all）
# 方式 B：mysql < sql/init.sql
python app.py        # http://localhost:8000
```
- `.env` 由 `config.py` 自动加载（已存在的真实环境变量优先，不被覆盖）。
- `AI_MOCK=1`（默认）：AI 用确定性 Mock，无需 API Key 即可演示完整闭环（出题/判分/问答/摘要）。
- 接真实模型：设置 `AI_API_KEY`、`AI_API_BASE`（OpenAI-compatible）、`AI_MODEL`，并把 `AI_MOCK=0`。
- 微信登录：设置 `WECHAT_APPID`、`WECHAT_SECRET` 后 `POST /auth/wechat-login` 才可用；否则用测试登录。

## 三、前端（uni-app → 微信小程序）
1. HBuilderX 打开 `frontend/`，或 `npm install && npm run dev:mp-weixin`。
   - 已实测 `npm install`（ vue3 通道版本 `3.0.0-alpha-5030820261124002` ）与 `npm run build:mp-weixin` 编译通过，产物在 `dist/build/mp-weixin`（269K，8 页齐全，远低于 2MB 主包限制）。
   - 若不用 HBuilderX，也可用微信开发者工具直接「导入项目」选择 `dist/build/mp-weixin` 目录（AppID 选测试号即可）。
2. 修改 `src/api/config.js` 的 `BASE_URL` 为后端地址：
   - 模拟器：`http://localhost:8000/api/v1`
   - 真机预览：改为电脑局域网 IP，如 `http://192.168.1.10:8000/api/v1`
3. 微信开发者工具 → 详情 → 本地设置 → 勾选「不校验合法域名、web-view、TLS 版本以及 HTTPS 证书」（`manifest.json` 已设 `urlCheck:false`，模拟器可省，真机仍需勾）。
4. 用测试登录进入 → 新建课程 → 上传文字型 PDF → 查看知识点 → 出题 → 答题 → 错题 → 复习 → 打卡。

## 四、生产环境（TechDesign 10）
- Nginx → Gunicorn → Flask：`gunicorn -w 4 -b 0.0.0.0:8000 'app:create_app()'`
- MySQL、Redis + Celery（可选，长任务异步）、腾讯云 COS（文件存储接口在 `document_service` 预留）
- HTTPS 域名并在小程序后台配置 request 合法域名（PRD 风险项）
- 密钥全部走环境变量，禁止写入代码或小程序包

## 五、测试
```bash
cd backend
python -m pytest tests/ -q     # 20 项：服务层 + AC-01~AC-10 接口链路（SQLite + Mock AI）
cd ../frontend
node _check.js                 # 8 个页面结构自检
```

## 六、已知边界（如实说明）
- 首版仅支持文字型 PDF，扫描件会返回 `status=failed` 并提示；OCR 为后续项（PRD 5/9）。
- MVP PDF 解析/出题同步执行；高并发场景需按 TechDesign 接 Celery/Redis。
- 判分为精确/标准化比对，语义等价的开放式答案不判正确（填空按确认规则）。
- 微信登录依赖服务端凭证；未配置时只能测试登录。
