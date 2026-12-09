"""图片审核的回归测试。"""

from app.errors import ErrorCode
from app.services import ai_service
from conftest import make_png, upload_file

API = "/api/v1"
BLOCK_MESSAGE = "请上传学习有关的图片或知识"


def _course_id(client, auth):
    response = client.post(
        f"{API}/courses", json={"name": "审核课程"}, headers=auth
    )
    return response.get_json()["data"]["id"]


def _make_skin_image() -> bytes:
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
    course_id = _course_id(client, auth)
    response = upload_file(client, auth, course_id, make_png(), "色情图片.png")
    body = response.get_json()
    assert body["code"] == ErrorCode.IMAGE_REJECTED
    assert body["message"] == BLOCK_MESSAGE


def test_skin_photo_rejected_without_model(client, auth):
    course_id = _course_id(client, auth)
    response = upload_file(client, auth, course_id, _make_skin_image(), "photo.png")
    body = response.get_json()
    assert body["code"] == ErrorCode.IMAGE_REJECTED
    assert body["message"] == BLOCK_MESSAGE


def test_model_rejects_unrelated_image(app, client, auth, monkeypatch):
    course_id = _course_id(client, auth)
    app.config["AI_MODE"] = "workbuddy"
    monkeypatch.setattr(ai_service, "moderate_image", lambda _image: "unrelated")
    response = upload_file(client, auth, course_id, make_png("Study Notes"), "notes.png")
    assert response.get_json()["code"] == ErrorCode.IMAGE_REJECTED


def test_study_image_allowed(app, client, auth, monkeypatch):
    course_id = _course_id(client, auth)
    app.config["AI_MODE"] = "workbuddy"
    monkeypatch.setattr(ai_service, "moderate_image", lambda _image: "study")
    response = upload_file(client, auth, course_id, make_png("Study Notes"), "notes.png")
    body = response.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] in ("parsing", "uploaded", "parsed", "failed")
