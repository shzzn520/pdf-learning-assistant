# 部署与联调说明 — PDF 智能学习助手

> 更新：2026-11-26（第 3 轮，前后端全链路联调通过）
> 三条路线：**① 本地演示（推荐答辩用）** → **② 真机联调** → **③ 生产部署**

## 一、环境要求

| 项 | 版本 | 说明 |
|---|---|---|
| Python | 3.11+ | 后端；`requirements.txt` 已含 PyMuPDF、Pydantic v2、PyJWT |
| Node.js | 18+ | 前端构建（uni-app + Vue3 + TS） |
| 微信开发者工具 | 稳定版 | 导入 `dist/build/mp-weixin` |
| MySQL | 8.0（可选） | 不装也能跑，演示默认 SQLite |

---

## 二、本地演示（免 MySQL、免 AI Key）

```bash
cd backend
pip install -r requirements.txt
python run_demo.py
# → 数据库：sqlite:///.../demo.db　AI 模式：workbuddy（未配 .env 时兜底 mock）　监听：http://0.0.0.0:8000/api/v1
```

`run_demo.py` 是**实现补充**（PRD/TechDesign 未定义）：让答辩现场不装 MySQL、不配模型 Key 也能跑通全链路。

### AI 模式（`AI_MODE`，三选一）

| 模式 | 密钥要求 | 特点 | 适用 |
|---|---|---|---|
| `workbuddy` | **免密钥** | WorkBuddy 云服务大模型，真实出题质量，无需自备 API Key | **答辩推荐** |
| `mock` | 无 | 本地确定性规则抽取/出题，结果稳定可复现 | 断网兜底、单元测试 |
| `openai` | 需自备 Key | 任意 OpenAI 兼容服务 | 需换模型时 |

**启用 WorkBuddy 免密钥通道**（已在 `backend/.env` 配好时无需操作）：

```bash
cd backend
# .env 内容（.env 已被 .gitignore 忽略，不会进仓库）
AI_MODE=workbuddy
WB_ENDPOINT=https://mp-api.app.workbuddy.host
WB_PUBLISHABLE_KEY=你的发布密钥
WB_MODEL=glm-5.3-flash
```

模型目录可用（`/.cloud/llm/models` 实测）：`glm-5.3-flash`、`deepseek-v4-flash`、`deepseek-v4.1-flash`、`deepseek-v4-pro`、`hunyuan-chat`、`minimax-m3.1-flash`、`mimo-v2.6-pro`、`default`、`auto` 等 14 个。

> ⚠️ 若答辩现场断网，把 `AI_MODE` 改成 `mock` 即可退回本地规则，无需改代码。

**自检（另开终端）**：
```bash
cd backend
python -m pytest -q            # 52 passed：服务层 + AC-01~AC-10 + 前端契约
python tools/e2e_smoke.py      # 62 项真实 HTTP 检查，全绿即链路完好
```
`e2e_smoke.py` 会自己造一个 3 页中文 PDF，走「登录 → 建课 → 上传解析 → 收藏 → 提问 → 出题 → 答错/答对 → 错题移除 → 复习排期 → 统计打卡 → 越权校验 → 级联删除」。演示前跑一遍，比口头保证可靠。

> 重来一遍：删掉 `backend/demo.db` 再启动即可清库（该文件已被 `.gitignore` 忽略）。

---

## 三、前端构建

```bash
cd frontend
npm install --legacy-peer-deps     # uni-app 生态 peer 依赖较严，需 legacy 解析
npm run type-check                 # tsc --noEmit，无错误
npm run build:mp-weixin            # 产物：dist/build/mp-weixin（约 333K）
```

> `--legacy-peer-deps` 不是可选项：`@dcloudio/*` 的 alpha 通道与 Vue 3.4 存在 peer 声明冲突，普通 `npm install` 会 ERESOLVE 失败。

**导入微信开发者工具**：
1. 首页 → **导入项目**（不要选「新建」）
2. 目录选 `frontend/dist/build/mp-weixin`（该层能直接看到 `app.json`）
3. AppID 填自己的（无 AppID 可用测试号，但测试号不能上传体验版）
4. 后端服务选「不使用云服务」
5. 详情 → 本地设置 → 勾选「不校验合法域名、web-view、TLS 版本以及 HTTPS 证书」

> 产物目录不要用 `frontend/` 根目录导入——那是源码工程，没有 `app.json`。

---

## 四、真机联调（答辩前必做，逐步骤）

真机与模拟器的差别只在**网络可达性**：手机访问 `localhost` 指向手机自己，所以必须换成电脑的局域网 IP。

### 1. 查电脑局域网 IP
```bash
# Windows
ipconfig | findstr /i "IPv4"
# macOS / Linux
ifconfig | grep "inet "
```
取形如 `192.168.1.10` 的那个（不要用 127.0.0.1，也不要用虚拟网卡地址）。

### 2. 确认后端监听 0.0.0.0
`run_demo.py` 与 `app.py` 默认已监听 `0.0.0.0:8000`。验证：
```bash
curl http://192.168.1.10:8000/api/v1/courses
# 返回 {"code":1000,"message":"请先登录"} 即通了（未登录是正常的）
```

### 3. 配前端接口地址并重新构建（不改源码）

新建 `frontend/.env.local`（已被 `.gitignore` 忽略，换电脑/换 WiFi 只改这一个文件）：

```bash
# frontend/.env.local
VITE_API_BASE=http://192.168.1.10:8000/api/v1
```
```bash
cd frontend && npm run build:mp-weixin
```
改完必须**重新构建**，开发者工具不会自动把源码改动同步到 `dist`。想回到模拟器默认值，删掉 `.env.local` 再构建即可（缺省为 `http://localhost:8000/api/v1`）。

> 源码里不再硬编码地址：`src/api/config.ts` 按「`VITE_API_BASE` 优先 → localhost 兜底」取值，见 `frontend/.env.example`。

**推荐：自动探测 IP 构建**。DHCP 分配的局域网 IP 会随网络环境变化（换 WiFi、手机热点），手工改文件容易写错。用下面这条命令，构建前会自动探测当前局域网 IP 并写入 `.env.local`：

```bash
cd frontend && npm run build:lan
```

> 脚本位于 `frontend/scripts/sync-lan-ip.mjs`：取「有默认路由的活动 IPv4」，自动排除虚拟网卡（VMware 等）。换网络环境只需重跑这一条命令。

### 4. 手机与电脑连同一 Wi-Fi
手机热点也可以，但要注意电脑连手机热点时 IP 会变，需重查。

### 5. 放行防火墙
Windows 首次运行 Python 会弹「是否允许访问网络」，必须勾**专用网络**。没弹或点过拒绝的话：
```
控制面板 → Windows Defender 防火墙 → 允许应用通过防火墙 → 勾选 python.exe 的专用网络
```

### 6. 开发者工具里预览
点「预览」生成二维码 → 手机扫码。首次打开若白屏，看开发者工具「Console」——报 `request:fail` 就是域名/IP 问题。

### 7. 手机端打开调试
预览页右上角「···」→ 打开调试 → 重启小程序，可在手机上看 `vConsole` 日志，定位真实报错。

### 8. 正式域名（上线才需要）
微信公众平台 → 开发管理 → 开发设置 → 服务器域名 → **request 合法域名** 加上 HTTPS 域名。
本地 IP 无法配置为合法域名，所以**真机调试阶段只能靠「不校验合法域名」**——这项只在开发/体验版有效；正式版必须备案域名 + HTTPS。

---

## 五、生产部署（TechDesign 第 10 节）

```bash
# 后端
cd backend
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
copy .env.example .env          # 填数据库、密钥，勿提交真实凭据
gunicorn -w 4 -b 0.0.0.0:8000 "app:create_app()"
```

| 组件 | 说明 |
|---|---|
| Nginx | 反向代理 + HTTPS 终结 |
| MySQL 8 | 建表推荐 `mysql < sql/init.sql`：`init.sql` 已补齐 `notify_subscriptions`、`point_ledgers`、`friendships` 三张新表及 `users.points`，是合法且完整的建表路径。应用启动 `create_all` 亦可建表，但只建新表不补旧列，旧库补列依赖 `schema_migrations` |
| Redis + Celery | 可选；MVP 解析/出题同步执行，长文档多时再异步化 |
| 对象存储 | `document_service` 已隔离存储路径，可替换为 COS/OSS |
| 密钥 | 全部走环境变量（`SECRET_KEY`、`WB_PUBLISHABLE_KEY`、`AI_API_KEY`、`WECHAT_SECRET`），禁止入库或进小程序包 |
| 跨域来源 | `CORS_ORIGINS`：逗号分隔的 H5 联调来源白名单（默认 `http://localhost:5173,http://127.0.0.1:5173`）；仅用于 H5 联调，生产改为真实域名，不要留 `*`（`*` 需显式 opt-in） |
| 测试登录 | `TEST_LOGIN_ENABLED`：演示/开发环境默认 `1`（允许免密测试登录）；**生产必须设 `0`** 关闭该入口 |

> 两个新增环境变量均在 `backend/app/config.py` 读取：CORS 白名单在 `app/__init__.py` 的 `after_request` 钩子中解析，`TEST_LOGIN_ENABLED=0` 时 `POST /auth/test-login` 不可用。生产部署前核对 `.env`。

接真实模型（三选一，见第二节表格）：
- **免密钥**：`AI_MODE=workbuddy` + `WB_ENDPOINT` / `WB_PUBLISHABLE_KEY` / `WB_MODEL`（WorkBuddy 云服务，推荐）
- **自备 Key**：`AI_MODE=openai` + `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`（任意 OpenAI 兼容服务）
- **离线兜底**：`AI_MODE=mock`

文档解析使用数据库 `parse_jobs` 队列，内嵌 worker 适合单机演示。生产使用多进程 Web 服务时，建议设置 `PARSE_WORKER_ENABLED=0`，并在共享数据库和共享上传目录的 worker 主机启动 `python run_worker.py`；Web 与 worker 必须使用相同的 `DATABASE_URL`、`UPLOAD_FOLDER`。队列会记录尝试次数并对暂时性错误退避重试，解析失败仍可通过 `POST /api/v1/documents/{id}/retry-parse` 手动重试。

文档问答默认使用轻量关键词检索。可选配置 `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL` 启用 OpenAI-compatible Embeddings 混合检索；不配置时无需向量服务。生产环境应显式设置 `AI_FALLBACK_TO_MOCK=0`，避免真实模型故障时将 Mock 结果当成真实模型回答。

微信登录：配置 `WECHAT_APPID` / `WECHAT_SECRET` 后 `POST /auth/wechat-login` 才可用；未配置时返回 503，不伪造登录。

---

## 六、已知边界（如实说明）

- **支持 PDF / Word(.docx) / Markdown / 纯文本(.txt) / 图片**：PDF 有文字层走直接提取；扫描件（无文字层）自动 OCR，OCR 复用 WorkBuddy 视觉模型（免密钥，实测中文识别准确）。Word 需 `python-docx`（已列入 requirements）；老版 `.doc` 不支持，请另存为 `.docx`。图片（png/jpg/jpeg/webp/bmp/gif）经视觉模型识别文字并理解图表语义；纯文本可在课程详情页直接粘贴（`POST /documents/text`），服务端以 UUID 文件名临时保存以支持任务恢复，删除文档时清理。
- **来源单位按格式区分**：PDF「第 N 页」、Word/Markdown「第 N 节」、纯文本「第 N 段」、图片「第 N 图」。
- **图片会自动缩放**：超长边等比缩到 2000px 以内，降低 base64 体积与模型耗时（实测识别精度不受影响）。手机大图建议用「拍照或从相册选图片」入口。
- **上传体积 ≤20MB**，超限 1010；加密 PDF 直接拒绝。
- **异步解析依赖 worker**：开发默认启用进程内数据库队列 worker；生产应按上文运行独立 worker，并保证上传文件目录由 Web 与 worker 共享。扫描件与图片 OCR 会额外消耗模型调用，耗时更长。
- **Embeddings 是可选能力**：未配置时文档问答使用关键词检索；向量服务失败会降级为关键词路径并在响应中标记 AI 模式。
- **判分是规则比对**：填空只做去空白/忽略大小写/去标点的精确比对，语义等价的表述不判对。
- **微信登录依赖服务端凭证**：未配置时只能用测试登录。
- **小程序端选文件的方式**：文档用 `wx.chooseMessageFile` 从聊天记录选择（提示里写了「先发到文件传输助手」）；图片走 `wx.chooseImage` 拍照或相册，更自然。
- **改表结构需注意**：`db.create_all()` 只建表不补列。新增字段后旧库会报 `no such column`；项目内置了 `schema_migrations` 在启动时自动补列（只加列、不改类型），生产环境建议走正式 migration。
