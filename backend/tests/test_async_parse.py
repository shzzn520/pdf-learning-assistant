"""异步解析测试：上传立即返回 parsing，后台线程完成后状态可查询。"""

import os
import time

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Document, ParseJob
from app.parse_queue import stop_worker
from conftest import make_pdf


class AsyncConfig(TestConfig):
    """文件型 SQLite 才能让后台线程看到同一份数据；开启异步解析。"""

    PARSE_ASYNC = True
    PARSE_WORKER_ENABLED = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///{path}"
    UPLOAD_FOLDER = ""


@pytest.fixture()
def async_app(tmp_path):
    """每个用例独立文件数据库 + 上传目录。"""

    class Config(AsyncConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'async.db'}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    application = create_app(Config)
    with application.app_context():
        yield application
        stop_worker(application)
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def async_client(async_app):
    return async_app.test_client()


@pytest.fixture()
def async_auth(async_client):
    """登录后的请求头。"""
    resp = async_client.post("/api/v1/auth/test-login", json={"nickname": "异步同学"})
    return {"Authorization": f"Bearer {resp.get_json()['data']['token']}"}


def _wait_status(client, auth, document_id, timeout=5.0):
    """轮询 parse-status 直到终态，返回最后一个响应 data。"""
    deadline = time.time() + timeout
    data = None
    while time.time() < deadline:
        resp = client.get(f"/api/v1/documents/{document_id}/parse-status", headers=auth)
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        if (
            data["status"] in ("parsed", "failed")
            and data["task_status"] in (
                ParseJob.STATUS_COMPLETED,
                ParseJob.STATUS_FAILED,
                ParseJob.STATUS_CANCELLED,
            )
        ):
            return data
        time.sleep(0.05)
    raise AssertionError(f"解析超时，最后状态：{data}")


def test_upload_returns_immediately_and_polling_reaches_parsed(async_client, async_auth):
    """上传响应为 parsing，后台线程最终产出知识点。"""
    course = async_client.post(
        "/api/v1/courses", json={"name": "异步课程"}, headers=async_auth
    ).get_json()["data"]
    pdf = make_pdf(["缓存一致性保证副本数据一致。写回策略延迟写入主存。"])
    resp = async_client.post(
        "/api/v1/documents/upload",
        data={"course_id": str(course["id"]), "file": (__import__("io").BytesIO(pdf), "async.pdf")},
        headers=async_auth,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    initial = resp.get_json()["data"]
    assert initial["status"] == "parsing"
    assert initial["knowledge_count"] == 0

    final = _wait_status(async_client, async_auth, initial["document_id"])
    assert final["status"] == "parsed", final
    assert final["knowledge_count"] >= 1
    assert final["page_count"] >= 1
    assert final["task_status"] == ParseJob.STATUS_COMPLETED
    assert final["task_attempts"] == 1


def test_parse_status_reflects_failure(async_client, async_auth):
    """后台解析失败时状态落 failed 并返回原因，前端可展示。"""
    course = async_client.post(
        "/api/v1/courses", json={"name": "失败课程"}, headers=async_auth
    ).get_json()["data"]
    resp = async_client.post(
        "/api/v1/documents/upload",
        data={"course_id": str(course["id"]),
              "file": (__import__("io").BytesIO(b"%PDF-1.4 broken payload"), "bad.pdf")},
        headers=async_auth,
        content_type="multipart/form-data",
    )
    final = _wait_status(async_client, async_auth, resp.get_json()["data"]["document_id"])
    assert final["status"] == "failed"
    assert final["error_message"]
    assert final["task_status"] == ParseJob.STATUS_FAILED


def test_failed_parse_can_be_requeued(async_app, async_client, async_auth):
    course = async_client.post(
        "/api/v1/courses", json={"name": "重试课程"}, headers=async_auth
    ).get_json()["data"]
    uploaded = async_client.post(
        "/api/v1/documents/upload",
        data={
            "course_id": str(course["id"]),
            "file": (__import__("io").BytesIO(b"%PDF-1.4 broken payload"), "retry.pdf"),
        },
        headers=async_auth,
        content_type="multipart/form-data",
    ).get_json()["data"]
    failed = _wait_status(async_client, async_auth, uploaded["document_id"])
    assert failed["task_status"] == ParseJob.STATUS_FAILED

    with async_app.app_context():
        document = db.session.get(Document, uploaded["document_id"])
        file_path = os.path.join(async_app.config["UPLOAD_FOLDER"], document.file_path)
        with open(file_path, "wb") as target:
            target.write(make_pdf(["The retry worker can parse this document."]))

    retried = async_client.post(
        f"/api/v1/documents/{uploaded['document_id']}/retry-parse",
        headers=async_auth,
    )
    assert retried.status_code == 200
    assert retried.get_json()["data"]["task_status"] == ParseJob.STATUS_QUEUED

    final = _wait_status(async_client, async_auth, uploaded["document_id"])
    assert final["status"] == "parsed", final
    assert final["task_status"] == ParseJob.STATUS_COMPLETED
    assert final["task_attempts"] == 1
