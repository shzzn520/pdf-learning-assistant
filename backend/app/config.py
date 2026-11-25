"""配置：全部敏感值从环境变量读取，禁止硬编码密钥。"""
import os

from dotenv import load_dotenv

# 读取 backend/.env（若存在）；默认不覆盖已有的真实环境变量，便于 CI/生产注入
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))


class Config:
    # JWT 密钥：生产必须设置环境变量，否则使用开发默认值并在启动时告警
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me-please-set-env-in-production-32b")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", SECRET_KEY)

    # MySQL 8，UTF-8（utf8mb4）；测试可用 SQLite（见 TestingConfig）
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:root@localhost:3306/pdf_learning?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    # 上传文件：开发本地目录，生产可切 COS（接口预留见 storage_service）
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024  # 单文件 20MB（spec 6 / PRD 6）

    # AI：OpenAI-compatible REST API。未配置 key 时自动使用 Mock（便于答辩演示）
    AI_API_BASE = os.getenv("AI_API_BASE", "https://api.openai.com/v1")
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))
    AI_MOCK = os.getenv("AI_MOCK", "1") == "1"  # 默认 Mock，保证端到端可演示

    # 微信登录（可选，MVP 以测试登录为主）
    WECHAT_APPID = os.getenv("WECHAT_APPID", "")
    WECHAT_SECRET = os.getenv("WECHAT_SECRET", "")


class TestingConfig(Config):
    """pytest 使用：SQLite 内存库 + Mock AI，不依赖外部服务。"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    AI_MOCK = True
    UPLOAD_FOLDER = "uploads_test"
