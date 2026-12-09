"""图片上传内容过滤：低俗色情与无关学习类图片应被拦截且不落盘。"""

from app.errors import ErrorCode
from app.services import ai_service
from conftest import make_png, upload_file

API = "/api/v1"
BLOCK_MESSAGE = "请上传学习有关的图片或知识"


def _course_id(client, auth):
    resp = client.post(f"{API}/courses", json={"name": "审核课程"}, headers=auth)
    return resp.get_json()["data"]["id"]


def _make_skin_image() -> bytes:
    """生成高肤色占比图片，模拟本地初审可识别的裸露照片。"""
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz

    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    page.draw_rect(fitz.Rect(0, 0, 200, 200), color=None, fill=(0.96, 0.62, 0.45))
    data = page.get_pixmap().tobytes("png")
    doc.close()
    return data


def test_blocked_filename_rejected(client, auth):
    """明显违规文件名在上传入口即被拦截。"""
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_png(), "色情图片.png")
    body = resp.get_json()
    assert body["code"] == ErrorCode.IMAGE_REJECTED
    assert body["message"] == BLOCK_MESSAGE


def test_skin_photo_rejected_without_model(app, client, auth):
    """Mock 模式下本地初审拦截明显生活照。"""
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, _make_skin_image(), "photo.png")
    body = resp.get_json()
    assert body["code"] == ErrorCode.IMAGE_REJECTED
    assert body["message"] == BLOCK_MESSAGE


def test_model_rejects_unrelated_image(app, client, auth, monkeypatch):
    """真实模型可用时按模型判定拦截无关图片。"""
    cid = _course_id(client, auth)
    app.config["AI_MODE"] = "workbuddy"
    monkeypatch.setattr(ai_service, "moderate_image", lambda _: "unrelated")
    try:
        resp = upload_file(client, auth, cid, make_png("Study Notes"), "notes.png")
    finally:
        app.config["AI_MODE"] = "mock"
    assert resp.get_json()["code"] == ErrorCode.IMAGE_REJECTED


def test_study_image_allowed(app, client, auth, monkeypatch):
    """学习资料图片正常进入解析链路，审核失败不影响上传。"""
    cid = _course_id(client, auth)
    app.config["AI_MODE"] = "workbuddy"
    monkeypatch.setattr(ai_service, "moderate_image", lambda _: "study")
    try:
        resp = upload_file(client, auth, cid, make_png("Study Notes"), "notes.png")
    finally:
        app.config["AI_MODE"] = "mock"
    assert resp.get_json()["code"] == 0
    assert resp.get_json()["data"]["status"] in ("parsing", "uploaded", "parsed", "failed")
