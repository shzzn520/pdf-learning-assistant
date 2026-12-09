"""图片文档原图预览：详情下发短时签名地址，<image src> 不带 token 也能加载。"""

import time

from app.errors import ErrorCode
from app.services import document_service
from conftest import make_png, upload_file

API = "/api/v1"


def _upload_image(client, auth) -> int:
    """建课并上传一张学习图片，返回文档 ID。"""
    cid = client.post(f"{API}/courses", json={"name": "预览课程"}, headers=auth).get_json()["data"]["id"]
    body = upload_file(client, auth, cid, make_png("Study Notes"), "screen.png").get_json()
    return body["data"]["document_id"]


def test_detail_returns_preview_url_and_raw_accessible(client, auth):
    """详情返回相对预览地址；直接 GET 该地址（不带 Authorization）返回原图。"""
    did = _upload_image(client, auth)

    detail = client.get(f"{API}/documents/{did}", headers=auth).get_json()["data"]
    url = detail["preview_url"]
    assert url.startswith(f"/api/v1/documents/{did}/raw?")
    assert "exp=" in url and "sig=" in url

    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
    assert resp.data[:4] == b"\x89PNG"      # PNG 文件头，确认为原图而非占位图
    resp.close()


def test_preview_rejects_bad_signature(client, auth):
    """签名被篡改时拒绝访问，防止枚举下载他人图片。"""
    did = _upload_image(client, auth)
    exp = int(time.time()) + 3600

    resp = client.get(f"{API}/documents/{did}/raw?exp={exp}&sig=deadbeef")

    assert resp.status_code == 403
    assert resp.get_json()["code"] == ErrorCode.FORBIDDEN


def test_preview_rejects_expired_link(client, auth):
    """过期链接即使签名正确也不能访问。"""
    did = _upload_image(client, auth)
    exp = int(time.time()) - 10                     # 已过期
    sig = document_service._preview_sig(did, exp)

    resp = client.get(f"{API}/documents/{did}/raw?exp={exp}&sig={sig}")

    assert resp.status_code == 403
    assert resp.get_json()["code"] == ErrorCode.FORBIDDEN


def test_non_image_document_has_no_preview(client, auth):
    """非图片文档不返回预览地址，避免前端误渲染空图。"""
    cid = client.post(f"{API}/courses", json={"name": "文本课程"}, headers=auth).get_json()["data"]["id"]
    doc_id = client.post(
        f"{API}/documents/text",
        json={"course_id": cid, "content": "极限的定义：ε-δ 语言描述函数趋近过程。"},
        headers=auth,
    ).get_json()["data"]["document_id"]

    detail = client.get(f"{API}/documents/{doc_id}", headers=auth).get_json()["data"]

    assert "preview_url" not in detail
