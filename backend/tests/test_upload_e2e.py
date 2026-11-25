"""AC-02 真实验证：用 PyMuPDF 生成文字型 PDF → 上传 → 解析成功 → 知识点与页码落库。"""
import io

import pymupdf

from conftest import auth


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


class TestUploadE2E:
    def test_text_pdf_upload_parses_to_knowledge(self, client, token):
        h = auth(token)
        cid = client.post("/api/v1/courses", json={"name": "真实PDF测试"}, headers=h).get_json()["data"]["id"]
        pdf = _make_pdf("进程是程序的一次执行过程，是系统进行资源分配和调度的基本单位。" * 8)
        r = client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(cid), "file": (io.BytesIO(pdf), "lesson.pdf")},
            content_type="multipart/form-data", headers=h,
        )
        data = r.get_json()["data"]
        assert data["status"] == "parsed", r.get_json()
        assert data["page_count"] == 1

        kp = client.get(f"/api/v1/documents/{data['document_id']}/knowledge", headers=h).get_json()["data"]
        assert len(kp["knowledge_points"]) >= 1
        first = kp["knowledge_points"][0]
        assert first["page_start"] == 1 and first["page_end"] == 1
        assert first["title"] and first["summary"]

    def test_scanned_like_pdf_fails_gracefully(self, client, token):
        """无文字的 PDF（模拟扫描件）应 status=failed 且保留 error_message。"""
        h = auth(token)
        cid = client.post("/api/v1/courses", json={"name": "扫描件测试"}, headers=h).get_json()["data"]["id"]
        pdf = _make_pdf(" ")  # 空白页
        r = client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(cid), "file": (io.BytesIO(pdf), "scan.pdf")},
            content_type="multipart/form-data", headers=h,
        )
        data = r.get_json()["data"]
        assert data["status"] == "failed"
        detail = client.get(f"/api/v1/documents/{data['document_id']}", headers=h).get_json()["data"]
        assert detail["error_message"]
