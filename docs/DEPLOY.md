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
# → 数据库：sqlite:///.../demo.db　AI 模式：mock　监听：http://0.0.0.0:8000/api/v1
```

`run_demo.py` 是**实现补充**（PRD/TechDesign 未定义）：让答辩现场不装 MySQL、不配模型 Key 也能跑通全链路。Mock AI 是确定性的——同样的 PDF 每次抽出同样的知识点，出题结果稳定，便于现场复现。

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

### 3. 改前端接口地址并重新构建
```ts
// frontend/src/api/config.ts
export const BASE_URL: string = 'http://192.168.1.10:8000/api/v1'
```
```bash
cd frontend && npm run build:mp-weixin
```
改完必须**重新构建**，开发者工具不会自动把源码改动同步到 `dist`。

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
| MySQL 8 | 建表：应用启动 `create_all`，或 `mysql < sql/init.sql` |
| Redis + Celery | 可选；MVP 解析/出题同步执行，长文档多时再异步化 |
| 对象存储 | `document_service` 已隔离存储路径，可替换为 COS/OSS |
| 密钥 | 全部走环境变量（`SECRET_KEY`、`AI_API_KEY`、`WECHAT_SECRET`），禁止入库或进小程序包 |

接真实模型：`AI_MOCK=0` + `AI_API_KEY` / `AI_API_BASE` / `AI_MODEL`（OpenAI 兼容）。
微信登录：配置 `WECHAT_APPID` / `WECHAT_SECRET` 后 `POST /auth/wechat-login` 才可用；未配置时返回 503，不伪造登录。

---

## 六、已知边界（如实说明）

- **仅支持文字型 PDF**：扫描件解析返回 `status=failed` + 明确提示，OCR 为后续项（PRD 5/9 已列为范围外）。
- **上传体积 ≤20MB**，超限 1010；加密 PDF 直接拒绝。
- **解析同步执行**：大文件会让请求变慢，高并发需按 TechDesign 接 Celery。
- **判分是规则比对**：填空只做去空白/忽略大小写/去标点的精确比对，语义等价的表述不判对。
- **微信登录依赖服务端凭证**：未配置时只能用测试登录。
- **小程序端不能直接传 PDF 给后端**：用 `wx.chooseMessageFile` 从聊天记录选择，所以提示里写了「先发到文件传输助手」。
