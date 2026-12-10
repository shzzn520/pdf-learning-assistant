"""应用工厂初始化测试：并发建表竞态容错。"""

import sqlite3

from app import create_app
from app.config import TestConfig
from app.extensions import db


def test_create_app_tolerates_concurrent_create_all(monkeypatch, tmp_path):
    """gunicorn 多 worker 并发执行 db.create_all() 时，后到 worker 会抛
    `table xxx already exists`（此前导致 worker 启动失败、服务中断数秒）。
    该竞态应被忽略而不是阻断应用启动。"""

    class FixtureConfig(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    def fake_create_all(*args, **kwargs):
        raise sqlite3.OperationalError("table parse_jobs already exists")

    monkeypatch.setattr(db, "create_all", fake_create_all)
    application = create_app(FixtureConfig)
    assert application is not None


def test_create_app_reraises_other_db_errors(monkeypatch, tmp_path):
    """非竞态类数据库错误仍应向上抛出，不能被静默吞掉。"""

    class FixtureConfig(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    def fake_create_all(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(db, "create_all", fake_create_all)
    try:
        create_app(FixtureConfig)
        raised = False
    except sqlite3.OperationalError:
        raised = True
    assert raised is True
