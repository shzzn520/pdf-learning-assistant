"""服务层单元测试：判分规则、文本切分、PDF 与模型输出校验。"""

import pytest

from app.errors import BizError, ErrorCode
from app.models import Question
from app.services import ai_service, document_parser, grading_service
from conftest import make_blank_pdf, make_pdf


def _question(qtype, options, answer):
    """构造未入库的题目对象，仅用于判分。"""
    return Question(
        question_type=qtype,
        options=options,
        answer_text=answer,
        question_text="测试题干",
        difficulty="medium",
    )


# ---------------------------- 判分规则 ---------------------------- #

def test_grading_single_accepts_letter_and_full_text():
    """单选：传字母 A 或选项全文都应判对（档案判分规则）。"""
    q = _question("single", ["甲", "乙", "丙", "丁"], "甲")
    assert grading_service.judge(q, "A") is True
    assert grading_service.judge(q, "甲") is True
    assert grading_service.judge(q, "B") is False


def test_grading_multiple_order_insensitive():
    """多选：顺序无关，集合相等才算对。"""
    q = _question("multiple", ["甲", "乙", "丙", "丁"], "A,C")
    assert grading_service.judge(q, "C,A") is True
    assert grading_service.judge(q, "A") is False
    assert grading_service.judge(q, "A,B") is False


def test_grading_fill_ignores_space_and_case():
    """填空：归一化后精确比对，别名表处理常见中英/后缀差异。"""
    q = _question("fill", [], "Cache Coherence")
    assert grading_service.judge(q, " cachecoherence ") is True
    assert grading_service.judge(q, "cache") is False

    q_alias = _question("fill", [], "Microsoft")
    assert grading_service.judge(q_alias, "微软") is True
    q_unit = _question("fill", [], "5kg")
    assert grading_service.judge(q_unit, "5 千克") is True


def test_grading_fill_semantic_judge(app, monkeypatch):
    """开启语义判分后，精确失配的答案由模型判定等价。"""
    from app.services import ai_service

    app.config["FILL_SEMANTIC_JUDGE"] = True
    monkeypatch.setattr(
        ai_service, "_chat",
        lambda _messages: '{"equivalent": true}',
    )
    q = _question("fill", [], "人工智能")
    assert grading_service.judge(q, "AI") is True   # 别名表已能命中

    q_other = _question("fill", [], "光合作用")
    assert grading_service.judge(q_other, "光合反应") is True


def test_grading_boolean_normalizes_variants():
    """判断：正确/对/true 视为同一答案。"""
    q = _question("boolean", ["正确", "错误"], "正确")
    assert grading_service.judge(q, "对") is True
    assert grading_service.judge(q, "true") is True
    assert grading_service.judge(q, "错误") is False


def test_grading_accepts_its_own_displayed_answer():
    """接口下发的 correct_answer 是「A. 选项全文」，回传必须判对。"""
    single = _question("single", ["甲", "乙", "丙", "丁"], "A")
    shown = grading_service.correct_answer_text(single)
    assert shown == "A. 甲"
    assert grading_service.judge(single, shown) is True

    multi = _question("multiple", ["甲", "乙", "丙", "丁"], "A,C")
    shown_multi = grading_service.correct_answer_text(multi)
    assert shown_multi == "A. 甲；C. 丙"
    assert grading_service.judge(multi, shown_multi) is True
    assert grading_service.judge(multi, "A. 甲") is False

    # 正文里恰好含「A.」不应被误判成字母前缀
    assert grading_service.judge(_question("fill", [], "A. 甲"), "A. 甲") is True


# ---------------------------- 文本切分 ---------------------------- #

def test_chunk_text_respects_size_limit():
    """切分后每块不超过设定字数。"""
    text = "。".join([f"第{i}句内容用于测试切分逻辑" for i in range(30)]) + "。"
    chunks = ai_service.chunk_text(text, 100)
    assert chunks
    assert all(len(c) <= 120 for c in chunks)


def test_make_title_and_summary_are_bounded():
    """标题与摘要长度受控，便于前端展示。"""
    text = "缓存一致性是分布式系统中的核心问题，涉及多个副本的同步策略与失效处理机制。"
    assert len(ai_service.make_title(text)) <= 24
    assert len(ai_service.make_summary(text, 20)) <= 21


# ---------------------------- PDF 校验 ---------------------------- #

def test_pdf_rejects_non_pdf_extension():
    """非 PDF 扩展名直接拒绝。"""
    with pytest.raises(BizError) as exc:
        document_parser.validate_upload("note.docx", 100, b"%PDF-1.7", 20 * 1024 * 1024)
    assert exc.value.code == ErrorCode.PDF_INVALID


def test_pdf_rejects_oversize_file():
    """超过大小限制返回 1010。"""
    with pytest.raises(BizError) as exc:
        document_parser.validate_upload("big.pdf", 30 * 1024 * 1024, b"%PDF-1.7", 20 * 1024 * 1024)
    assert exc.value.code == ErrorCode.FILE_TOO_LARGE


def test_pdf_rejects_broken_header():
    """扩展名对但文件头不对，说明是改名的文件。"""
    with pytest.raises(BizError) as exc:
        document_parser.validate_upload("fake.pdf", 100, b"PK\x03\x04", 20 * 1024 * 1024)
    assert exc.value.code == ErrorCode.PDF_INVALID


def test_pdf_extracts_text_and_page_count(tmp_path, app):
    """文字型 PDF：成功提取两页文本。"""
    path = tmp_path / "ok.pdf"
    path.write_bytes(make_pdf(["Chapter One Cache Basics", "Chapter Two Consistency Models"]))
    pages, count = document_parser.parse_document(str(path), "pdf")
    assert count == 2
    assert "Chapter One" in pages[0]


def test_pdf_scanned_file_raises_readable_error(tmp_path, app, monkeypatch):
    """扫描件（无文字）应给出可读错误，而不是崩溃。"""
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_blank_pdf(1))
    monkeypatch.setattr(document_parser, "ocr_image", lambda _image: "")
    with pytest.raises(BizError) as exc:
        document_parser.parse_document(str(path), "pdf")
    assert exc.value.code == ErrorCode.PDF_INVALID
    assert "OCR" in exc.value.message


# ---------------------------- 模型输出校验 ---------------------------- #

def test_validate_questions_rejects_answer_out_of_options(app):
    """答案不在选项内必须整批失败（AGENTS 工作原则 4）。"""
    with pytest.raises(BizError) as exc:
        ai_service._validate_questions([{
            "question_type": "single",
            "question_text": "题干",
            "options": ["甲", "乙"],
            "answer_text": "Z",
        }], ["single"])
    assert exc.value.code == ErrorCode.AI_FAILED


def test_validate_questions_rejects_empty_payload(app):
    """空题目列表视为模型失败。"""
    with pytest.raises(BizError) as exc:
        ai_service._validate_questions([], ["single"])
    assert exc.value.code == ErrorCode.AI_FAILED


def test_mock_generation_covers_requested_types(app):
    """Mock 出题覆盖四种题型且数量准确。"""

    class FakeKp:
        id = 1
        title = "缓存一致性"
        content = "缓存一致性要求多个副本对外表现一致。写传播策略决定了更新如何扩散。"
        page_start = 3
        page_end = 4

    rows = ai_service.generate_questions(
        FakeKp(), 4, "medium", ["single", "multiple", "boolean", "fill"]
    )
    assert [r["question_type"] for r in rows] == ["single", "multiple", "boolean", "fill"]
    assert all(r["answer_text"] for r in rows)
