"""pytest 公共夹具：内存 SQLite、临时上传目录、已登录客户端。"""

import io

import pytest

try:
    import pymupdf
except ImportError:            # pragma: no cover
    import fitz as pymupdf

from app import create_app
from app.config import TestConfig
from app.extensions import db


@pytest.fixture()
def app(tmp_path):
    """每个用例独立数据库与上传目录，避免相互污染。"""

    class FixtureConfig(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    application = create_app(FixtureConfig)
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """未登录客户端。"""
    return app.test_client()


@pytest.fixture()
def auth(client):
    """登录后的请求头，供需要鉴权的接口使用。"""
    resp = client.post("/api/v1/auth/test-login", json={"nickname": "答辩同学"})
    body = resp.get_json()
    token = body["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def other_auth(client):
    """第二个用户，用于校验资源归属。"""
    resp = client.post("/api/v1/auth/test-login", json={"nickname": "另一位同学"})
    token = resp.get_json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def make_pdf(page_texts) -> bytes:
    """生成文字型 PDF（英文文本，避免测试机缺中文字体）。"""
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def make_blank_pdf(page_count: int = 1) -> bytes:
    """生成无文字的 PDF，模拟扫描件。"""
    doc = pymupdf.open()
    for _ in range(page_count):
        doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def upload_pdf(client, headers, course_id, pdf_bytes, filename="lecture.pdf"):
    """上传 PDF 的封装，返回响应对象。"""
    return client.post(
        "/api/v1/documents/upload",
        data={"course_id": str(course_id), "file": (io.BytesIO(pdf_bytes), filename)},
        headers=headers,
        content_type="multipart/form-data",
    )


def make_docx(sections) -> bytes:
    """生成 Word(.docx) 文件：一级标题分段，sections 为 [(标题, 正文), ...]。"""
    import docx

    document = docx.Document()
    for heading, body in sections:
        document.add_heading(heading, level=1)
        document.add_paragraph(body)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_markdown(sections) -> bytes:
    """生成 Markdown 文件：sections 为 [(标题, 正文), ...]，编码 UTF-8。"""
    parts = []
    for heading, body in sections:
        parts.append(f"# {heading}\n\n{body}\n")
    return "\n".join(parts).encode("utf-8")


def make_image_only_pdf(text: str = "Hello OCR Test Page", dpi: int = 110) -> bytes:
    """生成无文字层的扫描件 PDF：文字画成图片，模拟拍照/扫描件。"""
    import pymupdf as pm

    source = pm.open()
    page = source.new_page(width=595, height=842)
    page.insert_text((72, 72), text, fontsize=14)
    pix = page.get_pixmap(dpi=dpi)
    source.close()

    scanned = pm.open()
    target = scanned.new_page(width=595, height=842)
    target.insert_image(pm.Rect(0, 0, 595, 842), pixmap=pix)
    data = scanned.tobytes()
    scanned.close()
    return data


def upload_file(client, headers, course_id, content, filename):
    """上传任意格式文档的封装。"""
    return client.post(
        "/api/v1/documents/upload",
        data={"course_id": str(course_id), "file": (io.BytesIO(content), filename)},
        headers=headers,
        content_type="multipart/form-data",
    )


def make_png(text: str = "Process Scheduling Test", dpi: int = 120) -> bytes:
    """生成 PNG 图片（文字画进像素），用于图片识别测试。"""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 72), text, fontsize=14)
    pix = page.get_pixmap(dpi=dpi)
    data = pix.tobytes("png")
    doc.close()
    return data


def make_jpeg(text: str = "JPEG Test", dpi: int = 120) -> bytes:
    """生成 JPEG 图片，用于验证多图片格式支持。"""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 72), text, fontsize=14)
    pix = page.get_pixmap(dpi=dpi)
    data = pix.tobytes("jpg")
    doc.close()
    return data
