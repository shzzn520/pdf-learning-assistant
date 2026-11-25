"""Flask 应用工厂。"""
import os

from flask import Flask
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

from .config import Config
from .errors import ERR_VALIDATION, ApiError, fail
from .extensions import db


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or Config)

    # 生产环境密钥告警（不阻断，便于答辩环境默认启动）
    if not app.config.get("TESTING") and app.config.get("SECRET_KEY", "").startswith("dev-only"):
        app.logger.warning("SECRET_KEY 使用开发默认值，生产请通过环境变量设置")

    db.init_app(app)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # 统一错误处理：异常不泄露堆栈（AGENTS 后端规范）
    @app.errorhandler(ApiError)
    def handle_api_error(exc):
        return fail(exc.code, exc.message, exc.http_status)

    @app.errorhandler(ValidationError)
    def handle_validation(exc):
        return fail(ERR_VALIDATION, "请求参数不合法：" + exc.errors()[0].get("msg", "校验失败"), 400)

    @app.errorhandler(HTTPException)
    def handle_http(exc):
        return fail(exc.code or 500, exc.description or "请求错误", exc.code or 500)

    @app.errorhandler(Exception)
    def handle_unknown(exc):
        app.logger.exception("未处理异常")
        return fail(500, "服务端内部错误", 500)

    from .api import register_blueprints
    register_blueprints(app)

    # 开发/答辩联调：H5 预览(localhost:5173)与小程序开发者工具走 HTTP 都需要 CORS。
    # 小程序真机请求不受浏览器同源策略约束，此钩子仅便利本机 H5 联调。
    @app.after_request
    def _cors(response):
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
        response.headers.setdefault("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        return response

    with app.app_context():
        db.create_all()  # MVP 用 create_all；生产可改用 migrations 里的 SQL 脚本

    return app
