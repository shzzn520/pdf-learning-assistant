"""多格式文档解析测试：PDF / Word(.docx) / Markdown + 扫描件 OCR 分支。

覆盖 PRD 5/9 原本列为范围外、经确认纳入本期的能力（Word/MD 支持、扫描件 OCR）。
"""

import io

import pytest

from app.services import document_parser
from tests.conftest import (
    make_blank_pdf,
    make_docx,
    make_image_only_pdf,
    make_markdown,
    make_pdf,
    upload_file,
)


# --------------------------------------------------------------------------- #
# 格式判定
# --------------------------------------------------------------------------- #

def test_detect_formats():
    assert document_parser.detect_format("a.pdf", b"%PDF-1.7") == "pdf"
    assert document_parser.detect_format("a.DOCX", b"PK\x03\x04") == "docx"
    assert document_parser.detect_format("a.md", b"# hello") == "md"


def test_reject_unsupported_extension():
    with pytest.raises(Exception) as exc:
        document_parser.detect_format("a.pptx", b"PK\x03\x04")
    assert "仅支持" in str(exc.value)


def test_reject_renamed_extension():
    """把 PDF 改名为 .docx 上传应被拦截（防伪装）。"""
    with pytest.raises(Exception) as exc:
        document_parser.detect_format("fake.docx", b"%PDF-1.7")
    assert "格式与扩展名不符" in str(exc.value)


def test_reject_old_doc_format():
    """老版 .doc（OLE 头）应给出明确指引，而不是直接报错。"""
    with pytest.raises(Exception) as exc:
        document_parser.detect_format("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    assert ".docx" in str(exc.value)


# --------------------------------------------------------------------------- #
# Markdown 解析
# --------------------------------------------------------------------------- #

def test_markdown_sections():
    text = """# 进程调度

进程调度是从就绪队列选择进程分配 CPU 的过程。

## 调度算法

先来先服务 FCFS，时间片轮转 RR，短作业优先 SJF。

# 内存管理

内存管理负责内存分配与回收。
"""
    sections = document_parser._md_sections(text)
    assert len(sections) == 3
    assert "进程调度" in sections[0]
    assert "调度算法" in sections[1]
    assert "内存管理" in sections[2]


def test_markdown_without_heading():
    """没有标题也要能切出内容，不能返回空。"""
    sections = document_parser._md_sections("这是一段没有标题的正文内容，足够长用于测试。")
    assert len(sections) == 1
    assert "没有标题" in sections[0]


def test_markdown_empty_raises():
    with pytest.raises(Exception):
        document_parser._md_sections("   \n\n  ")


# --------------------------------------------------------------------------- #
# DOCX 解析
# --------------------------------------------------------------------------- #

def test_docx_sections():
    data = make_docx([
        ("操作系统概述", "操作系统是管理计算机硬件与软件资源的系统软件。"),
        ("进程调度", "进程调度是从就绪队列选择进程分配 CPU 的过程。"),
    ])
    sections = document_parser._docx_sections(data)
    assert len(sections) == 2
    assert "操作系统概述" in sections[0]
    assert "进程调度" in sections[1]
    assert "就绪队列" in sections[1]


def test_docx_with_table():
    """表格内容应被提取并入节内。"""
    import docx

    document = docx.Document()
    document.add_heading("算法对比", level=1)
    document.add_paragraph("下表比较两种调度算法。")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "算法"
    table.cell(0, 1).text = "特点"
    table.cell(1, 0).text = "FCFS"
    table.cell(1, 1).text = "公平但响应慢"
    buffer = io.BytesIO()
    document.save(buffer)

    sections = document_parser._docx_sections(buffer.getvalue())
    assert len(sections) >= 1
    assert "FCFS" in sections[0]
    assert "公平但响应慢" in sections[0]


def test_docx_corrupt_raises():
    with pytest.raises(Exception):
        document_parser._docx_sections(b"not a real docx file")


# --------------------------------------------------------------------------- #
# 统一入口
# --------------------------------------------------------------------------- #

def test_parse_document_dispatch(app, tmp_path):
    """按格式分派：md 与 docx 都应返回非空节列表。"""
    md_path = tmp_path / "a.md"
    md_path.write_bytes(make_markdown([("标题", "正文内容足够长用于测试解析结果是否正确。")]))
    pages, count = document_parser.parse_document(str(md_path), "md")
    assert count == len(pages) == 1
    assert "正文内容" in pages[0]

    docx_path = tmp_path / "a.docx"
    docx_path.write_bytes(make_docx([("章节一", "这是 Word 文档正文内容，长度足够。")]))
    pages, count = document_parser.parse_document(str(docx_path), "docx")
    assert count == 1
    assert "Word 文档正文" in pages[0]


# --------------------------------------------------------------------------- #
# 接口层：上传三种格式
# --------------------------------------------------------------------------- #

def _course_id(client, auth):
    resp = client.post("/api/v1/courses", json={"name": "多格式课程"}, headers=auth)
    return resp.get_json()["data"]["id"]


def test_upload_markdown(client, auth):
    cid = _course_id(client, auth)
    content = make_markdown([
        ("进程调度", "进程调度是从就绪队列选择进程分配 CPU 的过程。"),
        ("内存管理", "内存管理负责内存的分配与回收。"),
    ])
    resp = upload_file(client, auth, cid, content, "notes.md")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] > 0


def test_upload_docx(client, auth):
    cid = _course_id(client, auth)
    content = make_docx([
        ("操作系统概述", "操作系统是管理计算机硬件与软件资源的系统软件。"),
        ("进程调度", "进程调度是从就绪队列选择进程分配 CPU 的过程。"),
    ])
    resp = upload_file(client, auth, cid, content, "lecture.docx")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] > 0


def test_document_detail_reports_format_and_unit(client, auth):
    """详情应带 file_format；docx/md 的 page_count 表示章节数。"""
    cid = _course_id(client, auth)
    content = make_markdown([("章节一", "正文内容足够长用于测试解析是否正常工作。")])
    resp = upload_file(client, auth, cid, content, "notes.md")
    doc_id = resp.get_json()["data"]["document_id"]

    detail = client.get(f"/api/v1/documents/{doc_id}", headers=auth)
    data = detail.get_json()["data"]
    assert data["file_format"] == "md"
    assert data["page_count"] >= 1


def test_knowledge_section_title_uses_section_unit(client, auth):
    """Markdown 知识点的来源标注应为「第 N 节」而非「第 N 页」。"""
    cid = _course_id(client, auth)
    content = make_markdown([("进程调度", "进程调度是从就绪队列选择进程分配 CPU 的过程。")])
    resp = upload_file(client, auth, cid, content, "notes.md")
    doc_id = resp.get_json()["data"]["document_id"]

    detail = client.get(f"/api/v1/documents/{doc_id}", headers=auth).get_json()["data"]
    points = detail.get("knowledge_points") or []
    assert points, "应至少抽出一个知识点"
    assert "节" in (points[0].get("section_title") or "")


def test_review_task_reports_source_format(client, auth):
    """复习任务应带 file_format，前端据此把「页」显示为「节」。"""
    cid = _course_id(client, auth)
    content = make_markdown([("进程调度", "进程调度是从就绪队列选择进程分配 CPU 的过程。")])
    resp = upload_file(client, auth, cid, content, "notes.md")
    doc_id = resp.get_json()["data"]["document_id"]

    detail = client.get(f"/api/v1/documents/{doc_id}", headers=auth).get_json()["data"]
    kp_id = detail["knowledge_points"][0]["id"]

    # 生成题目并作答 → 触发复习任务排期
    gen = client.post(
        f"/api/v1/knowledge/{kp_id}/generate-questions",
        json={"count": 1, "difficulty": "medium", "types": ["single"]},
        headers=auth,
    ).get_json()["data"]
    qid = gen["questions"][0]["id"]
    client.post(f"/api/v1/questions/{qid}/answer", json={"answer": "A"}, headers=auth)

    tasks = []
    for path in ("/api/v1/review/today", "/api/v1/review/upcoming"):
        payload = client.get(path, headers=auth).get_json().get("data") or {}
        for key in ("today", "overdue", "upcoming"):
            tasks.extend(payload.get(key) or [])

    assert tasks, "答题后应产生复习任务"
    task = next(t for t in tasks if t["knowledge_point_id"] == kp_id)
    assert task["file_format"] == "md", "复习任务应带来源格式，供前端显示「第 N 节」"


def test_reject_exe_upload(client, auth):
    """可执行文件等不支持的扩展名应被拦截。"""
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, b"MZ\x90\x00fake", "virus.exe")
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1008


def test_pdf_still_supported(client, auth):
    """原有 PDF 上传链路不能被改坏。"""
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_pdf(["Scheduling is how OS picks a process."]), "a.pdf")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] == "parsed"


def test_blank_pdf_reports_ocr_failure(client, auth, monkeypatch):
    """完全空白的 PDF（无文字层也识别不出内容）应解析失败并给出原因。

    真实视觉模型对空白页会返回「（图片中无可识别的文字）」这类说明文本，
    用桩固定该行为：既覆盖占位文案不能算有效内容的回归，也不依赖外部服务。
    """
    from app.services import ai_service

    monkeypatch.setattr(
        ai_service, "vision_ocr",
        lambda image_bytes, describe_visual=False: "（图片中无可识别的文字）",
    )
    cid = _course_id(client, auth)
    resp = upload_file(client, auth, cid, make_blank_pdf(1), "blank.pdf")
    body = resp.get_json()
    assert body["data"]["status"] == "failed"
    assert body["data"]["error_message"]


def test_scanned_pdf_is_ocr_recognized(app, client, auth, monkeypatch):
    """扫描件（无文字层）应自动走 OCR 并被成功解析。

    OCR 走真实云服务会联网且不稳定，这里用桩替换识别函数，
    只验证「无文字层 → 触发 OCR → 用识别结果继续解析」这条链路。
    """
    from app.services import ai_service, document_parser

    monkeypatch.setattr(
        ai_service, "vision_ocr",
        lambda image_bytes, describe_visual=False: (
            "Scheduling is how the OS selects a process from the ready queue."
        ),
    )

    cid = _course_id(client, auth)
    scanned = make_image_only_pdf("Scheduling is how the OS selects a process")
    resp = upload_file(client, auth, cid, scanned, "scan.pdf")
    body = resp.get_json()
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] > 0


def test_scanned_pdf_can_have_unreadable_first_page(app, tmp_path, monkeypatch):
    """空白封面页不应阻止后续页面成功 OCR。"""
    import pymupdf

    from app.services import ai_service

    path = tmp_path / "scanned.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    doc.save(str(path))
    doc.close()

    responses = iter(("", "Scheduling is how the OS selects a process."))
    monkeypatch.setattr(
        ai_service, "vision_ocr",
        lambda image_bytes, describe_visual=False: next(responses),
    )

    with app.app_context():
        pages = document_parser._pdf_pages(str(path))

    assert pages == ["", "Scheduling is how the OS selects a process."]


def test_ocr_failure_is_graceful(app, monkeypatch):
    """OCR 抛错时应转成业务错误，而不是抛出未捕获异常。"""
    from app.errors import BizError
    from app.services import ai_service, document_parser

    def boom(_image_bytes, describe_visual=False):
        raise BizError(1009, "模型服务连接失败，请检查网络", 502)

    monkeypatch.setattr(ai_service, "vision_ocr", boom)

    import pymupdf as pm
    import tempfile, os

    path = os.path.join(tempfile.gettempdir(), "ocr_fail.pdf")
    doc = pm.open()
    doc.new_page()
    doc.save(path)
    doc.close()

    with app.app_context():
        with pytest.raises(BizError):
            document_parser._pdf_pages(path)
