# UI 视觉实现清单 — PDF 智能学习助手

> 版本：v3（2026-11-26 第 2 轮前端重写后校准）
> 设计依据：**ui-ux-pro-max** 设计系统（查询 `study productivity focus minimal indigo academic tool` → Flat Design / Teal / Plus Jakarta Sans）。
> 说明：四份手册（AGENTS/PRD/TechDesign/spec）只规定**内容要素与操作**（spec 第 3 节），未定义视觉规范；
> 视觉令牌由该技能的设计系统推导并经 WCAG 对比度校验，可按需调整。
> 预览图（H5 渲染，非真机）：`docs/preview/v3-login.png`、`v3-home.png`、`v3-course.png`、`v3-doc.png`、`v3-practice.png`、`v3-mistakes.png`、`v3-review.png`、`v3-profile.png`。

---

## 一、设计决策与依据

| 决策 | 取值 | 依据 |
|---|---|---|
| 风格 | Flat Design（2D、极简、干净线条、排版导向、无重投影） | 技能检索命中最贴合「工具/生产力」类产品 |
| 主色 | `#0F766E`（Teal-700） | 技能推荐 `#0D9488`，但白字对比度仅 3.76:1 未达 WCAG AA，故调深一档至 5.5:1 |
| 强调色 | `#EA580C`（Orange-600） | 技能 Accent，仅用于关键点缀，不大面积铺 |
| 字体 | Plus Jakarta Sans → 中文回落 PingFang SC / 微软雅黑 | 技能推荐（专业、现代、易读）；小程序不加载网络字体，中文用系统字体 |
| 图标 | Wot Design Uni `wd-icon`（替换全部 emoji） | 技能 pro-rules：**不用 emoji 当图标** |
| 触控 | 主按钮 88rpx（≈iOS 44pt） | 技能 UX：移动端触控目标 ≥44pt/48dp |
| 间距 | 8 的倍数（16/20/24/28/32rpx） | 技能 UX：8px 栅格 |
| 对比度 | 正文/按钮 ≥4.5:1 | WCAG AA |

> 目标用户为大学生/考研/自学者，第一次检索得到的 Claymorphism + 儿童字体（Baloo 2）与受众不符，故按技能要求重试并采用第二次结果。

---

## 二、全局设计令牌

### 2.1 颜色
| 令牌 | 变量 | 色值 | 用途 |
|---|---|---|---|
| 主色 | `$primary` | `#0F766E` | 主按钮、强调数字、选中态、链接 |
| 主色深 | `$primary-strong` | `#115E59` | 渐变收尾 |
| 主色浅 | `$primary-light` | `#CCFBF1` | 图标底、次级按钮、badge |
| 主色极浅 | `$primary-lighter` | `#F0FDFA` | 选中底、页面渐变起点 |
| 强调 | `$accent` | `#EA580C` | 关键 CTA 点缀 |
| 成功 | `$success` | `#059669` | 答对、已掌握、连续打卡 |
| 警告 | `$warning` | `#D97706` | 解析中、收藏星 |
| 危险 | `$danger` | `#DC2626` | 答错、删除、逾期、退出 |
| 主文字 | `$text-main` | `#134E4A` | 标题与正文 |
| 次文字 | `$text-secondary` | `#475569` | 段落正文 |
| 辅文字 | `$text-muted` | `#64748B` | 说明、时间、副标题 |
| 页面底 | `$bg-page` | `#F0FDFA` | 全局背景 |
| 卡片底 | `$bg-card` | `#FFFFFF` | 卡片 |
| 浅灰底 | `$bg-muted` | `#E8F1F4` | 输入区、解析块、对比区 |
| 描边 | `$border` / `$border-light` | `#D7E5E4` / `#EDF2F2` | 输入描边 / 分隔线 |

> 语义浅底：成功 `#D1FAE5`、警告 `#FEF3C7`、危险 `#FEE2E2`、强调 `#FFEDD5`。

### 2.2 字号（rpx，基准 32rpx≈16px，行高 1.5）
| 变量 | 值 | 用途 |
|---|---|---|
| `$fs-caption` | 22 | badge、极小说明 |
| `$fs-small` | 24 | 次要说明、小按钮 |
| `$fs-body-sm` | 26 | chip、次级文字 |
| `$fs-body` | 28 | 正文基准 |
| `$fs-title` | 32 | 卡片标题、题干 |
| `$fs-h2` | 36 | 页面/区块大标题 |
| `$fs-h1` | 40 | 登录主标题、结果标题 |
| `$fs-display` | 52 | 统计数字 |

### 2.3 圆角 / 阴影 / 触控
| 项 | 值 |
|---|---|
| 圆角 | `$radius-sm` 8 / `$radius-md` 16 / `$radius-lg` 24 / `$radius-pill` 999（rpx） |
| 卡片阴影 | `0 1rpx 2rpx rgba(19,78,74,.04), 0 6rpx 16rpx rgba(19,78,74,.05)`（极轻） |
| 主按钮高度 | `$touch-min` = 88rpx |

---

## 三、8 个页面视觉实现

### 3.1 登录页 `pages/login/index`
- 背景：主色极浅渐变（`#F0FDFA` → 页面底）
- 品牌区：128rpx 主色圆角方块 + `wd-icon books` 白色图标（替代原「PDF」文字标）、40rpx 粗标题、灰副标题
- 表单卡：标题 + 说明 + `wd-input` 昵称（可清除）+ 主按钮「进入学习」+ 分割线 + 描边按钮「微信一键登录」（含 chat 图标）+ 灰色提示
- 底部：能力说明（仅文字型 PDF / ≤20MB）

### 3.2 首页 `pages/index/index`
- 问候行：`早上好/下午好，昵称`（按时段变化）+ 副文字
- 待复习 Hero：主色→深主色渐变卡，「今日待复习」大数字 + 逾期胶囊（危险色，可点）+ 连续打卡天数；底部两按钮「今日打卡」（已打卡为浅色完成态）/「去复习」
- 统计网格 2×2：**今日答题 / 总正确率 / 累计学习天数 / 已上传文档**，数字 52rpx（正确率绿色、其余主色）
- 我的课程：区块标题右侧「+ 新建课程」；每行 `books` 图标 + 课程名 + 文档数 + chevron；空态为引导文案 +「新建第一门课程」
- 新建课程：底部弹层（名称 + 简介 + 保存）

### 3.3 课程详情 `pages/course/detail`
- 课程头部卡：名称 + 简介 + 右侧文档总数徽标；副行「已解析 X 个 · 更新于 …」
- 操作行：「上传 PDF」主按钮 +「删除课程」危险按钮；下方提示「小程序需从聊天记录选择文件：先把 PDF 发到「文件传输助手」即可」
- 文档列表：`file-pdf` 图标 + 文件名（省略）+ 状态 badge（已上传=中性/解析中=警告/解析成功=成功/解析失败=危险）+ 页数 · 大小 · 时间；失败文档额外显示红色 `error_message`
- 支持下拉刷新（`pages.json` 已开 `enablePullDownRefresh`）

### 3.4 文档详情 `pages/document/detail`
- 摘要卡：左侧主色竖条 + `file` 图标 + 摘要正文（行高 1.75、次文字色）
- 知识点：独立卡片式（浅描边），标题 + 收藏星（`star`/`star-on`，橙色实心）+ 页码 badge（`file-pdf` + `P12–13`）+ 摘要 3 行截断 + 「生成题目」「提问」按钮
- 提问区：浅灰底容器 + 输入 + 发送；回答块白底，含 `chat` 图标标题与来源页码 badge

### 3.5 练习页 `pages/practice/index`（三态）
- 标题卡：`play-circle` 图标方块 + 「练习知识点 / 知识点名」
- **配置态**：题量 chip（5/10/15/20 题）+ 难度 chip（简单/中等/困难）+ 题型 chip（单选/多选/判断/填空，可多选）；未选白底描边、选中主色实心；「开始练习」主按钮 + 提示「题目由后端基于知识点原文生成，答案在提交后返回」
- **答题态**：进度条（主色）+ `1 / N` 计数 + 题型/难度双 badge + 题干（32rpx 粗）+ 选项卡片（A/B/C/D 字母圆标；选中主色描边浅底，判分后答对绿、答错红）；填空/简答改用输入框；提交后**就地展开反馈块**（答对绿 / 答错红标题 + 正确答案 + 解析），底部按钮变「下一题」
- **小结态**：正确率大数字 + 「答对 x / y 题」+ 两个统计卡（作答题目 / 错题数）+ 「再来一组」「查看错题本」「返回文档」
- 缺少知识点参数时进入空态，提示从文档详情进入

### 3.6 错题本 `pages/mistakes/index`
- 顶部题型筛选 tab（全部/单选/多选/判断/填空），选中态主色下划线
- 从知识点跳转进来时显示筛选提示条「仅显示「知识点名」的错题 + 查看全部」
- 错题卡：题型 badge + 红色「错 N 次」badge + 相对时间；题干（最多 4 行截断）；知识点行（`file` 图标 + 省略号）；底部「重新练习」主按钮 + 「移除」次按钮
- 空态：`check-circle-filled` 大图标 + 「还没有错题，继续保持」；筛选后为空时给「查看全部错题」

### 3.7 复习页 `pages/review/index`
- 概览 Hero：主色渐变卡，「今日待复习」+ 大号数字（项）+ 副标题「逾期 N 项 · 按 1/2/4/7/15/30 天间隔排期」+ 右侧「开始复习」胶囊
- **三个板块**（按 `GET /review/today` 的 `overdue / today / upcoming` 分）：
  - 逾期任务（危险色 badge）→ 任务卡左侧危险竖条
  - 今日任务（中性 badge）
  - 即将到期（未来 7 天；只读，用于解释排期）
- 任务卡：标题 + 到期文案 + 摘要 2 行截断 + 页码 · 已复习次数 + 三按钮「去练习」主色 /「再看看」/「记住了」
- 今日为空但有 upcoming 时显示「今天没有到期任务 + 最近一项在 X」，避免误判排期失效
- 空态：完成图标 + 「还没有复习计划，去文档里生成题目并答一次题就会自动排期」

### 3.8 个人中心 `pages/profile/index`
- 资料卡：104rpx 主色浅底圆形头像（昵称首字）+ 昵称 + 「已学习 N 天 · 连续打卡 N 天」+ 右侧打卡按钮（已打卡为浅色实心态）
- 统计 2×2（数字用 CountUp 滚动）：累计学习天数 / 连续打卡天数 / 收藏知识点 / 答题正确率（副标「共 N 次」）
- 入口列表（`books`/`calendar`/`list` 图标）：我的课程（X 门 · Y 个文档）、今日复习（待复习 N 项）、错题本
- 课程进度列表：课程名 + 「X 个文档 · Y 个知识点」
- 底部「退出登录」ghost 整行按钮

---

## 四、tabBar 与导航

| 项 | 实现 |
|---|---|
| 导航栏 | 背景 `#0F766E`、白字 |
| tabBar 颜色 | 未选中 `#94A3B8`、选中 `#0F766E`、白底 |
| tabBar 图标 | **自动生成**的 81×81 PNG 线条图标（`scripts/gen_tabbar_icons.py`）：首页=房子、复习=时钟、错题=旗帜、我的=人形；含普通/选中两态，共 8 张，置于 `src/static/tabbar/` |
| 页面背景 | `#F0FDFA` |

---

## 五、可访问性与交互规范（已落实）

| 规则 | 落实 |
|---|---|
| 触控目标 | 主按钮 88rpx；列表行内按钮 64rpx + 图标按钮 64rpx 点击区 |
| 对比度 | 主色按钮白字 5.5:1；正文 `#134E4A` 于白底 ≫4.5:1 |
| 图标语义 | 全部改为 `wd-icon` 矢量图标，不再用 emoji |
| 交互反馈 | 按钮 `:active` 透明度反馈 + 统一 `uni.showToast`；加载用 `showLoading` |
| 安全区 | `.page` 底部 `env(safe-area-inset-bottom)` |
| 布局 | 移动优先、单列为主、无横向滚动 |

---

## 六、可调整位置

| 想改什么 | 改哪里 |
|---|---|
| 主色/语义色/字号/圆角/间距令牌 | `frontend/src/uni.scss`（改一处全站生效） |
| 卡片、按钮、badge、列表、空态等组件类 | `frontend/src/styles/index.scss` |
| 单页局部布局 | 对应 `pages/**/*.vue` 的 `<style scoped lang="scss">` |
| tabBar 配色/图标 | `pages.json` 的 `tabBar`；重画图标跑 `scripts/gen_tabbar_icons.py` |
| 导航栏配色 | `pages.json` 的 `globalStyle` 与页面 `style` |
| 动画时长/缓动/位移 | `frontend/src/components/animate/*.vue` 内各组件的 props 默认值 |
| 某页是否用动画/入场顺序 | 对应页面 template 中组件的 `:delay`（错开值形成 stagger） |

---

## 七、动效实现（React Bits 移植）

依据 `@skill:react-bits`，从 React Bits 公共 registry **实时拉取**了 5 个组件的真实源码（存于 `docs/react-bits-source/`，仅作溯源、不参与编译）。由于 React Bits 是 React 生态（依赖 `motion`/`gsap`/`ogl` + DOM 操作），无法在 Vue 3 + uni-app 小程序中直接运行，因此采用"基于真实源码移植"的方式：保留其算法、参数与视觉设计，用小程序兼容的实现重写。

| 组件 | React Bits 来源 | 保留的核心参数 | 小程序实现 |
|---|---|---|---|
| `CountUp.vue` | CountUp | expo/spring easing 公式、duration/delay、前后缀、千分位 | Vue3 + `requestAnimationFrame` 数值插值（roll 模式因依赖 DOM 未移植） |
| `RevealText.vue` | BlurText | `cubic-bezier(0.22,1,0.36,1)`、blur 10→0、opacity 0→1、逐字 stagger | 拆字 + CSS animation |
| `FadeIn.vue` | FadeContent | autoAlpha 0→1、方向位移、blur、delay | 纯 CSS animation |
| `StarBorder.vue` | StarBorder | duration=4s、thickness、track 描边、流光 | conic-gradient 旋转光晕模拟 canvas 星光 |

**降级原则（重要）**：`RevealText`/`FadeIn` 的 class **不设初始透明、不设 `animation-fill-mode`**，元素默认始终可见；动画仅为入场增强。即使动画被打断、设备掉帧或动画未播放，内容也不会永久透明/模糊——避免"动画卡在 0% 帧导致内容不可见"的风险。`CountUp` 用 rAF 插值，必到达终值。

**接入页面**：首页（问候语逐字渐显、4 个统计数字滚动、卡片与课程列表交错淡入、打卡按钮流光描边）、登录页（品牌标题渐显、表单卡淡入）、练习页（答题结果强调淡入）、个人中心（统计数字滚动、课程列表交错淡入）。

预览图：`docs/preview/v3-home.png`（含问候逐字渐显与统计数字滚动后的终态）。动画组件编译产物：`frontend/dist/build/mp-weixin/components/animate/`，4 个页面的 `usingComponents` 均已确认注册。

---

## 八、视觉自检记录（v3，2026-11-26）

对 8 个页面逐个 H5 渲染截图检查，发现并修掉 2 处真实视觉问题：

| 问题 | 现象 | 处理 |
|---|---|---|
| `wd-icon name="flag"` | 真机字形缺失，渲染成方括号 | 个人中心错题本入口改 `list`，错题卡知识点行改 `file` |
| 复习页副标题过长 | 「按艾宾浩斯 1/2/4/7/15/30 天间隔安排」在窄屏把「排」字挤到第二行 | 文案改为「按 1/2/4/7/15/30 天间隔排期」并缩短字数 |

同时确认：无横向溢出、无文字重叠、无内容被安全区遮挡；空态与加载态在 8 个页面均有对应分支。
