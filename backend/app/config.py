"""应用配置：统一从环境变量读取，禁止在代码里写死密钥或数据库密码。"""

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/ 目录，作为上传目录与 .env 的基准
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _default_database_uri() -> str:
    """未配置 DATABASE_URL 时，默认连接本地 MySQL 8（utf8mb4）。"""
    user = os.getenv("MYSQL_USER", "root")
    password = os.getenv("MYSQL_PASSWORD", "root")
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    port = os.getenv("MYSQL_PORT", "3306")
    name = os.getenv("MYSQL_DATABASE", "pdf_learning")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


class Config:
    """开发环境默认配置（生产用环境变量覆盖）。"""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me-at-least-32-bytes")

    # 认证
    JWT_SECRET = os.getenv("JWT_SECRET", SECRET_KEY)
    JWT_ALGORITHM = "HS256"
    JWT_EXPIRE_DAYS = int(os.getenv("JWT_EXPIRE_DAYS", "7"))

    # 跨域（CORS）：仅用于 H5 联调；小程序不受同源策略约束。
    # 逗号分隔的来源白名单，在 __init__.py 中解析；填 * 表示允许任意来源（显式 opt-in）。
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    # 测试登录开关：答辩演示/开发环境默认 1；生产必须设为 0
    TEST_LOGIN_ENABLED = os.getenv("TEST_LOGIN_ENABLED", "1") == "1"

    # 账号登录：历史测试账号统一回填的初始密码。生产环境务必通过环境变量覆盖。
    # 仅影响 openid 为空的历史账号；注册新账号使用用户自选密码。
    DEFAULT_PASSWORD = os.getenv("DEFAULT_PASSWORD", "123456")

    # 全站管理员后台密钥：留空则后台完全关闭（接口统一返回 FORBIDDEN）。
    # 与用户体系解耦——不新增 is_admin 字段、不改动任何现有账号，
    # 仅凭 X-Admin-Key 请求头鉴权。生产必须显式配置。
    ADMIN_KEY = os.getenv("ADMIN_KEY", "")

    # 文档解析是否后台异步执行：默认开启，上传请求不再等待解析完成。
    # 关闭时退回同步解析（用于单测与资源受限环境）。
    PARSE_ASYNC = os.getenv("PARSE_ASYNC", "1") == "1"
    # 解析任务先写数据库队列。内嵌 worker 适合单机演示；生产可关闭并单独运行 worker。
    PARSE_WORKER_ENABLED = os.getenv("PARSE_WORKER_ENABLED", "1") == "1"
    PARSE_WORKER_POLL_SECONDS = float(os.getenv("PARSE_WORKER_POLL_SECONDS", "1"))

    # 数据库
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or _default_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    # 文件上传：仅 PDF，默认 20MB（spec 6 非功能规格）
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_PDF_MB", "20")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf"}

    # 模型接口：mock 用于答辩演示与测试，openai 走 OpenAI 兼容 REST，
    # workbuddy 走 WorkBuddy 云服务 LLM（免密钥，用户无需自备 API Key）
    AI_MODE = os.getenv("AI_MODE", "mock")
    AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1")
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))
    # 可选 OpenAI-compatible Embeddings。未配置模型时使用关键词检索。
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "")
    EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "")
    # 真实模型失败时是否自动回退到本地 Mock（答辩演示稳定性优先，默认开启）。
    # 关闭后仍按原有行为直接抛 AI_FAILED，便于压测时暴露真实故障。
    AI_FALLBACK_TO_MOCK = os.getenv("AI_FALLBACK_TO_MOCK", "1") == "1"
    # 填空精确失配时是否调用模型判定语义等价（默认关闭以控制延迟；开启需真实模型）
    FILL_SEMANTIC_JUDGE = os.getenv("FILL_SEMANTIC_JUDGE", "0") == "1"
    # 简答题语义判分（默认开启；模型不可用时按关键词覆盖度兜底）
    ESSAY_SEMANTIC_JUDGE = os.getenv("ESSAY_SEMANTIC_JUDGE", "1") == "1"

    # WorkBuddy 云服务（免密钥大模型）。publicConfig 由 workbuddy_cloud_service 工具返回，
    # 只需写入环境变量；发布密钥只标识应用，本身不含权限，可放在服务端配置中。
    WB_ENDPOINT = os.getenv("WB_ENDPOINT", "https://mp-api.app.workbuddy.host")
    WB_PUBLISHABLE_KEY = os.getenv("WB_PUBLISHABLE_KEY", "")
    WB_MODEL = os.getenv("WB_MODEL", "glm-5.3-flash")
    # 扫描件 OCR 用的视觉模型；留空则复用 WB_MODEL（需支持图片输入）
    WB_VISION_MODEL = os.getenv("WB_VISION_MODEL", "")

    # 单页文本切分粒度（字符数），用于 mock 知识点抽取
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "600"))

    # RAG 检索（抑制模型幻觉）：真实模型链路先用 BM25 召回原文片段，
    # 再强制模型引用原文，最后逐字校验引用是否真实。
    # 关闭后退回「整段正文塞 prompt」的旧行为，便于对比效果与排障。
    RAG_ENABLED = os.getenv("RAG_ENABLED", "1") == "1"
    # 召回片段数：太少证据不足，太多挤占上下文且引入噪声，6 是经验值
    RAG_TOP_K = int(os.getenv("RAG_TOP_K", "6"))
    # 单个片段字数：与中文句子平均长度匹配，240 字约 2~3 句
    RAG_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "240"))

    # 微信小程序（订阅消息 / code2session）。三项都填齐才会真正下发通知，
    # 缺任意一项时相关接口返回 configured=false，前端降级为「仅记录本地偏好」。
    # 同时兼容旧的 WECHAT_APPID / WECHAT_SECRET 命名。
    WX_APPID = os.getenv("WX_APPID") or os.getenv("WECHAT_APPID", "")
    WX_APP_SECRET = os.getenv("WX_APP_SECRET") or os.getenv("WECHAT_SECRET", "")
    # 订阅消息模板 ID：在小程序后台「功能 → 订阅消息」中选用「学习提醒」类模板后获得
    WX_REVIEW_TMPL_ID = os.getenv("WX_REVIEW_TMPL_ID", "")
    # 点击提醒后跳转的小程序页面
    WX_REMINDER_PAGE = os.getenv("WX_REMINDER_PAGE", "pages/review/index")
    # 订阅消息 miniprogram_state：developer 开发版 / trial 体验版 / formal 正式版
    WX_MINIPROGRAM_STATE = os.getenv("WX_MINIPROGRAM_STATE", "developer")


class TestConfig(Config):
    """测试配置：内存 SQLite + Mock AI，避免依赖外部服务。"""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    AI_MODE = "mock"
    PARSE_ASYNC = False   # 测试保持同步解析，让上传断言可立即读取知识点
    PARSE_WORKER_ENABLED = False
