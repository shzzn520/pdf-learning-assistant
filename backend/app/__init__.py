"""Flask 应用工厂：装配配置、扩展、蓝图、全局异常与 CORS。"""

import os

from flask import Flask, request
from werkzeug.exceptions import HTTPException

from .config import Config
from .errors import BizError, ErrorCode
from .extensions import db


def create_app(config_object=Config) -> Flask:
    """创建应用；测试时传入 TestConfig 覆盖数据库与 AI 模式。"""
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.json.ensure_ascii = False          # 中文直接输出，不转 \uXXXX

    db.init_app(app)
    _init_cors(app)
    _register_error_handlers(app)

    from .api import register_blueprints
    register_blueprints(app)

    with app.app_context():
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        _init_schema(app)
        _init_account_passwords(app)
    from .parse_queue import start_worker

    start_worker(app)
    return app


def _init_schema(app: Flask) -> None:
    """建表 + 补列（create_all 只建表不补列：新加字段后旧库需补齐，否则报 no such column）。

    gunicorn 多 worker 会并发执行这里：两个 worker 同时对 SQLite 建同一张表时，
    后到者抛 `table xxx already exists`，此前会导致 worker 启动失败、master 退出、
    systemd 重新拉起，服务中断数秒。此类竞态失败直接忽略——表/列已由另一个 worker
    建好，本 worker 正常使用即可。
    """
    from .schema_migrations import apply_migrations

    try:
        db.create_all()                    # MVP 直接建表；生产改用 migrations
        added = apply_migrations()
        if added:
            app.logger.info("schema 自愈：补齐 %d 个缺失列", added)
    except Exception as exc:               # noqa: BLE001 竞态容错按消息匹配
        message = str(exc).lower()
        if "already exists" in message or "duplicate column" in message:
            app.logger.warning("并发建表/补列竞态，另一 worker 已完成，忽略：%s", exc)
        else:
            raise


def _init_account_passwords(app: Flask) -> None:
    """启动时给历史测试账号统一回填初始密码（幂等，不影响已设密码与微信账号）。"""
    from .services.auth_service import backfill_default_password

    try:
        filled = backfill_default_password()
        if filled:
            app.logger.info("账号密码初始化：为 %d 个历史测试账号回填初始密码", filled)
    except Exception as exc:                  # 回填失败不阻断启动
        app.logger.warning("账号密码初始化失败：%s", exc)


def _init_cors(app: Flask) -> None:
    """配置跨域。小程序不受同源策略约束，此配置只为 H5 联调。"""
    # 逗号分隔来源 → 白名单集合：去空白、去尾斜杠；显式填 * 时保留任意来源行为（opt-in）
    raw = app.config.get("CORS_ORIGINS", "")
    entries = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    allow_all = "*" in entries
    allowed = set(entries) - {"*"}

    def apply_cors(response):
        origin = request.headers.get("Origin")
        if allow_all:
            response.headers["Access-Control-Allow-Origin"] = "*"
        elif origin and origin.rstrip("/") in allowed:
            # 命中白名单才回显该 Origin；未命中则不设置 Allow-Origin（浏览器自然拦截）
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers.add("Vary", "Origin")
        response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization,X-Admin-Key"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
        return response

    @app.before_request
    def handle_preflight():
        # 仅拦截真正的 CORS 预检请求，避免干扰非 CORS 的 OPTIONS 请求
        if request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers:
            # 预检统一返回 204，CORS 响应头由 after_request 统一附加
            return app.response_class(status=204)
        return None

    @app.after_request
    def add_cors_headers(response):
        return apply_cors(response)


def _fail(code: int, message: str, status: int):
    """统一错误响应体。"""
    return {"code": code, "message": message, "data": None}, status


def _register_error_handlers(app: Flask) -> None:
    """业务异常转统一响应；未预期异常不向前端泄露堆栈（AGENTS 后端规范）。"""

    @app.errorhandler(BizError)
    def handle_biz_error(exc: BizError):
        return _fail(exc.code, exc.message, exc.http_status)

    @app.errorhandler(413)
    def handle_too_large(_exc):
        limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return _fail(ErrorCode.FILE_TOO_LARGE, f"文件超过 {limit_mb}MB 限制", 413)

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        if exc.code == 401:
            return _fail(ErrorCode.AUTH, "请先登录", 401)
        return _fail(ErrorCode.VALIDATION, exc.description or "请求无效", exc.code or 400)

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception):
        app.logger.exception("未处理异常：%s %s", request.method, request.path)
        return _fail(ErrorCode.INTERNAL, "服务器内部错误，请稍后再试", 500)
