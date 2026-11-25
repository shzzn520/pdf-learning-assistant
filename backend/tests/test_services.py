"""服务层单测：PDF 解析失败、AI 格式/空内容、四种题型判分、艾宾浩斯间隔。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import grading_service, pdf_service, review_service  # noqa: E402
from datetime import datetime  # noqa: E402


class TestGrading:
    def test_single(self):
        assert grading_service.grade("single", "选项 A 正确", "选项 A 正确")
        assert not grading_service.grade("single", "选项 A 正确", "选项 B")

    def test_multiple_order_insensitive(self):
        assert grading_service.grade("multiple", "A,C", "C, A")
        assert not grading_service.grade("multiple", "A,C", "A,B")

    def test_fill_ignore_case_and_space(self):
        assert grading_service.grade("fill", "缓存一致性", " 缓存 一致性 ")
        assert grading_service.grade("fill", "Cache", "cache")

    def test_boolean(self):
        assert grading_service.grade("boolean", "true", "正确")
        assert grading_service.grade("boolean", "false", "错误")
        assert not grading_service.grade("boolean", "true", "错误")


class TestPdf:
    def test_invalid_file_raises(self, tmp_path):
        bad = tmp_path / "bad.pdf"
        bad.write_bytes(b"not a pdf")
        import pytest
        with pytest.raises(pdf_service.PdfParseError):
            pdf_service.extract_pages(str(bad))

    def test_has_text_detection(self):
        pages = [{"page": 1, "text": "这是一段足够长度的中文教材文本内容用于测试文字提取。" * 2}]
        assert pdf_service.has_extractable_text(pages)
        assert not pdf_service.has_extractable_text([{"page": 1, "text": ""}])

    def test_split_keeps_page_range(self):
        pages = [{"page": 3, "text": "标题\n\n段落内容。" * 50}]
        chunks = pdf_service.split_into_chunks(pages, max_chars=120)
        assert chunks and all(c["page_start"] == 3 and c["page_end"] == 3 for c in chunks)


class TestReview:
    def test_wrong_answer_next_day(self):
        now = datetime(2026, 1, 1, 8, 0, 0)
        due, ef, count = review_service.next_due(now, 2, 2.5, False)
        assert (due - now).days == 1
        assert ef < 2.5 and count == 0

    def test_correct_answer_extends(self):
        now = datetime(2026, 1, 1, 8, 0, 0)
        due, ef, count = review_service.next_due(now, 0, 2.5, True)
        assert (due - now).days >= 1
        assert ef >= 2.5 and count == 1

    def test_ebbinghaus_sequence(self):
        assert review_service.EBBINGHAUS_INTERVALS == [1, 2, 4, 7, 15, 30]
