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

    # 数据库
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or _default_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    # 文件上传：仅 PDF，默认 20MB（spec 6 非功能规格）
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_PDF_MB", "20")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf"}

    # 模型接口：mock 用于答辩演示与测试，openai 走 OpenAI 兼容 REST
    AI_MODE = os.getenv("AI_MODE", "mock")
    AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1")
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))

    # 单页文本切分粒度（字符数），用于 mock 知识点抽取
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "600"))


class TestConfig(Config):
    """测试配置：内存 SQLite + Mock AI，避免依赖外部服务。"""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    AI_MODE = "mock"
