"""图片识别与纯文本粘贴测试。

覆盖：
- 图片格式判定（扩展名 + 魔数）、伪装拦截、无扩展名嗅探（chooseImage 场景）
- 图片 OCR（含图表语义描述）与优雅失败
- 纯文本粘贴接口：建档、分段、来源单位、落盘行为
"""

import io

import pytest

from app.services import document_parser
from tests.conftest import make_jpeg, make_png, upload_file


def _course_id(client, auth) -> int:
    """测试辅助函数：创建一门名为「图片与文本课」的课程，返回其 ID。

    Args:
        client: Flask 测试客户端，用于模拟发送 HTTP 请求。
        auth:   请求头中的认证信息（如 Authorization Bearer Token）。

    Returns:
        新创建课程的整数 ID，供后续上传图片、粘贴文本等测试复用。
    """
    body = client.post(
        "/api/v1/courses",                 # 课程创建接口
        json={"name": "图片与文本课"},      # 请求体：指定课程名称
        headers=auth,                      # 携带鉴权头
    ).get_json()                           # 解析 JSON 响应
    return body["data"]["id"]              # 从响应中取出新课程的 id


# --------------------------------------------------------------------------- #
# 格式判定
# --------------------------------------------------------------------------- #

def test_detect_image_formats():
    """常见图片格式都应被识别为 image。"""
    png = b"\x89PNG\r\n\x1a\n"
    assert document_parser.detect_format("a.png", png) == "image"
    assert document_parser.detect_format("a.jpg", b"\xff\xd8\xff\xe0") == "image"
    assert document_parser.detect_format("a.jpeg", b"\xff\xd8\xff\xe0") == "image"
    assert document_parser.detect_format("a.bmp", b"BM\x00\x00") == "image"
    assert document_parser.detect_format("a.gif", b"GIF89a") == "image"
    # WEBP 是 RIFF 容器，需确认容器内的 WEBP 标记
    assert document_parser.detect_format("a.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image"


def test_detect_text_format():
    """纯文本文件应被识别为 text。"""
    assert document_parser.detect_format("notes.txt", b"hello world") == "text"


def test_reject_binary_as_text():
    """含空字节的 .txt 应被拒（不是纯文本）。"""
    with pytest.raises(Exception) as exc:
        document_parser.detect_format("a.txt", b"ab\x00cd")
    assert "纯文本" in str(exc.value)


def test_reject_renamed_image_extension():
    """改扩展名的伪装应被拦截。"""
    with pytest.raises(Exception):
        document_parser.detect_format("fake.png", b"%PDF-1.7")
    with pytest.raises(Exception):
        document_parser.detect_format("fake.pdf", b"\x89PNG\r\n\x1a\n")


def test_reject_non_webp_riff():
    """RIFF 容器但不是 WEBP（如 WAV）应被拒。"""
    with pytest.raises(Exception):
        document_parser.detect_format("a.webp", b"RIFF\x00\x00\x00\x00WAVEfmt ")


def test_sniff_format_without_extension():
    """无扩展名时按魔数嗅探——小程序 chooseImage 返回的临时路径没有扩展名。"""
    assert document_parser.detect_format("图片", b"\x89PNG\r\n\x1a\n") == "image"
    assert document_parser.detect_format("wxfile://tmp_abc", b"\xff\xd8\xff\xe0") == "image"
    assert document_parser.detect_format("tmp1", b"%PDF-1.7") == "pdf"


def test_unknown_format_without_extension_rejected():
    """既无扩展名又认不出魔数时应给出明确提示。"""
    with pytest.raises(Exception) as exc:
        document_parser.detect_format("tmp1", b"\x01\x02\x03")
    assert "无法识别文件类型" in str(exc.value)


def test_unsupported_extension_rejected():
    """exe 等可执行文件仍应被拦截。"""
    with pytest.raises(Exception):
        document_parser.detect_format("virus.exe", b"MZ\x90\x00")


# --------------------------------------------------------------------------- #
# 纯文本分段
# --------------------------------------------------------------------------- #

def test_text_sections_split_by_blank_line():
    """纯文本按空行分段。"""
    raw = "第一段内容。\n\n第二段内容。\n\n第三段内容。".encode("utf-8")
    sections = document_parser._text_sections(raw)
    assert len(sections) == 3
    assert sections[0] == "第一段内容。"


def test_text_sections_accept_gbk():
    """GBK 编码的纯文本也应能解析。"""
    raw = "进程调度是从就绪队列选择进程分配CPU的过程。".encode("gbk")
    sections = document_parser._text_sections(raw)
    assert len(sections) == 1
    assert "进程调度" in sections[0]


def test_text_sections_empty_raises():
    """空文本应报错。"""
    with pytest.raises(Exception):
        document_parser._text_sections(b"   \n  \n ")


def test_image_normalize_scales_large_image():
    """超大图应被缩放到上限内，控制 base64 体积与模型耗时。"""
    import os
    import tempfile

    png = make_png("Large Image Test", dpi=300)
    tmp = os.path.join(tempfile.gettempdir(), "rb_large.png")
    with open(tmp, "wb") as fp:
        fp.write(png)

    normalized = document_parser._normalize_image(tmp)
    # 缩放后应显著小于原图
    assert len(normalized) < len(png)
    assert normalized[:8] == b"\x89PNG\r\n\x1a\n"


# --------------------------------------------------------------------------- #
# 图片上传接口
# --------------------------------------------------------------------------- #

def test_upload_png_recognized(client, auth, monkeypatch):
    """PNG 上传应识别出知识点，来源标注为「第 1 图」。"""
    monkeypatch.setattr(
        document_parser,
        "ocr_image",
        lambda data, describe_visual=False: "Process scheduling selects a process from the ready queue.",
    )
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_png(), "photo.png")
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] >= 1

    detail = client.get(
        f"/api/v1/documents/{body['data']['document_id']}", headers=auth
    ).get_json()["data"]
    assert detail["file_format"] == "image"
    assert detail["page_count"] == 1
    points = detail["knowledge_points"]
    assert points and "图" in (points[0].get("section_title") or "")


def test_upload_jpeg_supported(client, auth, monkeypatch):
    """JPEG 也应支持。"""
    monkeypatch.setattr(
        document_parser,
        "ocr_image",
        lambda data, describe_visual=False: "JPEG document about deadlock conditions.",
    )
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_jpeg(), "photo.jpg")
    body = resp.get_json()
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] >= 1


def test_upload_image_without_extension(client, auth, monkeypatch):
    """无扩展名的图片（chooseImage 场景）应按魔数识别成功。"""
    monkeypatch.setattr(
        document_parser,
        "ocr_image",
        lambda data, describe_visual=False: "Image without extension about scheduling algorithms.",
    )
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_png(), "图片")
    body = resp.get_json()
    assert body["data"]["status"] == "parsed"

    detail = client.get(
        f"/api/v1/documents/{body['data']['document_id']}", headers=auth
    ).get_json()["data"]
    assert detail["file_format"] == "image"


def test_image_ocr_failure_is_graceful(client, auth, monkeypatch):
    """识别不出文字时应落 failed 并给出可读原因，不抛 500。"""
    monkeypatch.setattr(
        document_parser, "ocr_image", lambda data, describe_visual=False: "   "
    )
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_png(), "photo.png")
    body = resp.get_json()
    assert body["code"] == 0, "识别失败是业务结果，不应是接口异常"
    assert body["data"]["status"] == "failed"
    assert body["data"]["error_message"]
    assert body["data"]["knowledge_count"] == 0


def test_image_ocr_describe_visual_flag(client, auth, monkeypatch):
    """图片识别应请求图表语义描述（describe_visual=True）。"""
    seen = {}

    def fake_ocr(data, describe_visual=False):
        seen["describe_visual"] = describe_visual
        return "调度算法对比：FCFS 等待长，SJF 等待短但可能饥饿。"

    monkeypatch.setattr(document_parser, "ocr_image", fake_ocr)
    cid = _course_id(client, auth)
    upload_file(client, auth, cid, make_png(), "chart.png")
    assert seen.get("describe_visual") is True


def test_clean_ocr_output_removes_section_markers():
    """模型输出里的「第一部分/第二部分」标记应被清理，避免污染正文。"""
    raw = "第一部分「文字内容」：\n\n调度算法对比表\n\n第二部分「图示说明」：\n\n表格说明 FCFS 与 SJF 的差异。"
    cleaned = document_parser._clean_ocr_output(raw)
    assert "第一部分" not in cleaned
    assert "第二部分" not in cleaned
    assert "调度算法对比表" in cleaned
    assert "FCFS" in cleaned


# --------------------------------------------------------------------------- #
# 纯文本粘贴接口
# --------------------------------------------------------------------------- #

def test_create_document_from_text(client, auth):
    """粘贴纯文本应建档并抽取知识点，来源标注为「第 N 段」。"""
    cid = _course_id(client, auth)
    content = "死锁的四个必要条件是互斥、请求与保持、不可剥夺和循环等待。\n\n这四个条件必须同时成立才会发生死锁。"
    resp = client.post(
        "/api/v1/documents/text",
        json={"course_id": cid, "content": content},
        headers=auth,
    )
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] >= 1

    detail = client.get(
        f"/api/v1/documents/{body['data']['document_id']}", headers=auth
    ).get_json()["data"]
    assert detail["file_format"] == "text"
    assert detail["page_count"] >= 1
    points = detail["knowledge_points"]
    assert points and "段" in (points[0].get("section_title") or "")


def test_create_document_from_text_rejects_empty(client, auth):
    """空内容应被拒绝。"""
    cid = _course_id(client, auth)
    resp = client.post(
        "/api/v1/documents/text", json={"course_id": cid, "content": "   "}, headers=auth
    )
    assert resp.get_json()["code"] != 0


def test_create_document_from_text_requires_course(client, auth):
    """缺 course_id 应被拒绝。"""
    resp = client.post(
        "/api/v1/documents/text", json={"content": "some text"}, headers=auth
    )
    assert resp.get_json()["code"] != 0


def test_create_document_from_text_rejects_non_object_body(client, auth):
    """请求体是 JSON 数组时应 422，而不是因 .get 属性错误返回 500。"""
    resp = client.post(
        "/api/v1/documents/text", json=["not", "an", "object"], headers=auth
    )
    assert resp.status_code == 422
    assert resp.get_json()["code"] != 0


def test_create_document_from_text_checks_ownership(client, auth, other_auth):
    """不能往别人的课程里塞文本。"""
    cid = _course_id(client, auth)
    resp = client.post(
        "/api/v1/documents/text",
        json={"course_id": cid, "content": "injected text"},
        headers=other_auth,
    )
    assert resp.get_json()["code"] != 0


def test_text_document_deletion_works(client, auth):
    """纯文本文档没有磁盘文件，删除时应正常成功。"""
    cid = _course_id(client, auth)
    resp = client.post(
        "/api/v1/documents/text",
        json={"course_id": cid, "content": "第一段。\n\n第二段。"},
        headers=auth,
    )
    doc_id = resp.get_json()["data"]["document_id"]
    deleted = client.delete(f"/api/v1/documents/{doc_id}", headers=auth).get_json()
    assert deleted["data"]["deleted"] is True
    assert client.get(f"/api/v1/documents/{doc_id}", headers=auth).get_json()["code"] != 0