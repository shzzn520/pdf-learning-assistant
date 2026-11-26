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
        db.create_all()                    # MVP 直接建表；生产改用 migrations
    return app


def _init_cors(app: Flask) -> None:
    """允许 H5 联调跨域；小程序不受同源限制，此配置主要便利前端调试。"""

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
        return response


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
