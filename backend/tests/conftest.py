"""pytest  fixtures：SQLite 内存库 + Mock AI + 测试客户端（不依赖 MySQL/网络）。"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.config import TestingConfig  # noqa: E402
from app.extensions import db  # noqa: E402


@pytest.fixture()
def app():
    application = create_app(TestingConfig)
    application.config["UPLOAD_FOLDER"] = "uploads_test"
    os.makedirs("uploads_test", exist_ok=True)
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def token(client):
    resp = client.post("/api/v1/auth/test-login", json={"nickname": "答题测试"})
    return resp.get_json()["data"]["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}
