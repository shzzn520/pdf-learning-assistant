import os
from pathlib import Path

import click
from flask import Flask, jsonify
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

db = SQLAlchemy()
jwt = JWTManager()
migrate = Migrate()


def create_app(test_config=None):
    instance_directory = Path(__file__).resolve().parent.parent / "instance"
    app = Flask(
        __name__,
        instance_path=str(instance_directory),
        instance_relative_config=True,
    )
    instance_path = Path(app.instance_path)
    instance_path.mkdir(parents=True, exist_ok=True)
    default_database = instance_path / "app.db"
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "DATABASE_URL", f"sqlite:///{default_database.as_posix()}"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY"),
        JWT_ACCESS_TOKEN_EXPIRES=7 * 24 * 60 * 60,
        UPLOAD_DIR=os.getenv("UPLOAD_DIR", str(instance_path / "uploads")),
        MAX_UPLOAD_SIZE=20 * 1024 * 1024,
        MAX_CONTENT_LENGTH=21 * 1024 * 1024,
        PDF_CHUNK_SIZE=1200,
        MAX_PDF_PAGES=500,
        TEST_LOGIN_ENABLED=os.getenv("TEST_LOGIN_ENABLED", "false").lower()
        == "true",
        AI_BASE_URL=os.getenv("AI_BASE_URL", "https://api.openai.com/v1"),
        AI_API_KEY=os.getenv("AI_API_KEY"),
        AI_MODEL=os.getenv("AI_MODEL", "gpt-4o-mini"),
        AI_TIMEOUT_SECONDS=45,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["JWT_SECRET_KEY"]:
        if app.config["TESTING"]:
            app.config["JWT_SECRET_KEY"] = "test-only-signing-key"
        else:
            raise RuntimeError("必须通过 JWT_SECRET_KEY 配置令牌签名密钥")
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db, compare_type=True)

    @jwt.unauthorized_loader
    def handle_missing_token(_reason):
        return (
            jsonify({"code": 1001, "message": "请先登录", "data": None}),
            401,
        )

    @jwt.invalid_token_loader
    def handle_invalid_token(_reason):
        return (
            jsonify({"code": 1001, "message": "登录凭证无效", "data": None}),
            401,
        )

    @jwt.expired_token_loader
    def handle_expired_token(_header, _payload):
        return (
            jsonify({"code": 1001, "message": "登录已过期", "data": None}),
            401,
        )

    from app.api import api

    app.register_blueprint(api, url_prefix="/api/v1")

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return (
            jsonify(
                {
                    "code": error.code or 500,
                    "message": error.description,
                    "data": None,
                }
            ),
            error.code or 500,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(_error):
        app.logger.exception("未处理的 API 异常")
        return (
            jsonify(
                {
                    "code": 500,
                    "message": "服务器内部错误",
                    "data": None,
                }
            ),
            500,
        )

    @app.cli.command("init-db")
    def init_db():
        """创建当前配置对应的数据库表。"""
        with app.app_context():
            db.create_all()
        click.echo("数据库表已创建")

    @app.cli.command("cleanup-deleted-files")
    def cleanup_deleted_files():
        """清理数据库已软删除后残留的暂存 PDF 文件。"""
        trash_dir = Path(app.config["UPLOAD_DIR"]) / ".trash"
        if not trash_dir.exists():
            click.echo("没有待清理文件")
            return
        from app.models import Document

        failures = []
        for path in trash_dir.iterdir():
            if not path.is_file():
                continue
            try:
                document_id = int(path.name.split("-", 1)[0])
            except ValueError:
                failures.append(path.name)
                continue
            document = db.session.get(Document, document_id)
            if document is not None and document.deleted_at is None:
                original_path = Path(document.file_path)
                upload_root = Path(app.config["UPLOAD_DIR"]).resolve()
                if (
                    original_path.is_symlink()
                    or not original_path.resolve().is_relative_to(upload_root)
                    or original_path.exists()
                ):
                    failures.append(path.name)
                    continue
                try:
                    original_path.parent.mkdir(parents=True, exist_ok=True)
                    path.replace(original_path)
                except OSError:
                    failures.append(path.name)
                continue
            try:
                path.unlink()
            except OSError:
                failures.append(path.name)
        if failures:
            raise click.ClickException(
                f"有 {len(failures)} 个暂存文件无法安全处理，请检查日志和目录权限"
            )
        click.echo("已清理已删除文档的暂存文件，并恢复活动文档文件")

    return app
