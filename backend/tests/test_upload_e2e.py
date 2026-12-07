"""端到端上传测试：真实 PDF 解析闭环（AC-02）与扫描件优雅失败。"""

import io

from conftest import make_blank_pdf, make_pdf, upload_pdf

LONG_TEXT = (
    "Distributed systems store multiple replicas for fault tolerance. "
    "Cache coherence guarantees that every reader observes a consistent value "
    "regardless of which replica it contacts."
)


def _course(client, headers):
    """建一个课程用于上传。"""
    return client.post("/api/v1/courses", json={"name": "端到端测试"},
                       headers=headers).get_json()["data"]["id"]


def test_upload_text_pdf_end_to_end(client, auth):
    """真实生成 PDF → 上传 → 解析 → 生成知识点，全链路通过。"""
    course_id = _course(client, auth)
    pdf = make_pdf([LONG_TEXT, LONG_TEXT + " Second page content for range check."])

    body = upload_pdf(client, auth, course_id, pdf).get_json()
    assert body["code"] == 0, body
    assert body["data"]["status"] == "parsed"
    assert body["data"]["knowledge_count"] >= 1

    detail = client.get(f"/api/v1/documents/{body['data']['document_id']}",
                        headers=auth).get_json()["data"]
    assert detail["page_count"] == 2
    assert detail["summary"]
    for kp in detail["knowledge_points"]:
        assert 1 <= kp["page_start"] <= kp["page_end"] <= 2


def test_upload_scanned_pdf_marks_failed(client, auth, monkeypatch):
    """空白/无法识别的扫描件：状态落为 failed 并给出可读原因，不抛 500。

    需求变更后扫描件会先尝试 OCR（见 test_multiformat.py），只有 OCR 也识别不出
    内容时才判失败；此处用完全空白的 PDF 覆盖该兜底路径。
    """
    from app.services import ai_service

    # 用桩返回空识别结果，避免测试依赖真实视觉服务
    monkeypatch.setattr(
        ai_service, "vision_ocr",
        lambda image_bytes, describe_visual=False: "",
    )
    course_id = _course(client, auth)
    body = upload_pdf(client, auth, course_id, make_blank_pdf(1)).get_json()

    assert body["code"] == 0, "解析失败通过 status 返回，不应是接口异常"
    assert body["data"]["status"] == "failed"
    # 失败必须带可读原因（具体文案随解析策略演进，不在此处硬断言）
    assert body["data"]["error_message"]

    detail = client.get(f"/api/v1/documents/{body['data']['document_id']}",
                        headers=auth).get_json()["data"]
    assert detail["status"] == "failed"
    assert detail["knowledge_points"] == []


def test_upload_rejects_non_pdf(client, auth):
    """非 PDF 文件被拒绝，返回 1008。"""
    course_id = _course(client, auth)
    resp = client.post(
        "/api/v1/documents/upload",
        data={"course_id": str(course_id), "file": (io.BytesIO(b"not a pdf"), "note.pptx")},
        headers=auth,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1008


def test_upload_requires_course_id(client, auth):
    """缺少 course_id 返回参数错误。"""
    resp = client.post(
        "/api/v1/documents/upload",
        data={"file": (make_pdf([LONG_TEXT]), "a.pdf")},
        headers=auth,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 422
    assert resp.get_json()["code"] == 1007
