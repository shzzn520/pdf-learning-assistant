"""核心纯逻辑不变量的属性测试。"""

import json
import string
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from flask import Flask
from hypothesis import HealthCheck, assume, given, settings, strategies as st

from app.errors import BizError, ErrorCode
from app.extensions import db
from app.models import Course, Document, Question, User
from app.services import (
    ai_service,
    document_parser,
    document_service,
    grading_service,
    review_service,
)


_OPTION_TEXT = st.text(
    alphabet=string.ascii_lowercase,
    min_size=1,
    max_size=12,
).map(lambda value: f"option:{value}")
_OPTIONS = st.lists(_OPTION_TEXT, min_size=1, max_size=8, unique=True)


@given(text=st.text())
def test_text_normalization_is_idempotent(text):
    normalized = ai_service.normalize_text(text)
    assert ai_service.normalize_text(normalized) == normalized


@given(options=_OPTIONS, data=st.data())
def test_single_choice_displayed_answer_round_trips(options, data):
    index = data.draw(st.integers(min_value=0, max_value=len(options) - 1))
    question = Question(
        question_type="single",
        options=options,
        answer_text="ABCDEFGH"[index],
    )
    displayed = grading_service.correct_answer_text(question)
    assert grading_service.judge(question, displayed)


@given(options=_OPTIONS, data=st.data())
def test_multiple_choice_is_order_independent_and_display_round_trips(options, data):
    selected = data.draw(
        st.sets(
            st.integers(min_value=0, max_value=len(options) - 1),
            min_size=1,
            max_size=len(options),
        )
    )
    letters = ["ABCDEFGH"[index] for index in sorted(selected)]
    question = Question(
        question_type="multiple",
        options=options,
        answer_text=",".join(letters),
    )
    displayed = grading_service.correct_answer_text(question)
    assert grading_service.judge(question, displayed)
    reversed_with_duplicate = ",".join(list(reversed(letters)) + [letters[0]])
    assert grading_service.judge(question, reversed_with_duplicate)


@given(paragraphs=st.lists(
    st.text(alphabet="abc012中文，。", min_size=1, max_size=50),
    min_size=1,
    max_size=12,
))
def test_text_sections_preserve_each_nonempty_paragraph(paragraphs):
    source = "\r\n \r\n".join(paragraphs).encode("utf-8")
    assert document_parser._text_sections(source) == paragraphs


@given(pages=st.lists(
    st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=200),
    min_size=1,
    max_size=50,
))
def test_mock_extraction_respects_cap_and_source_pages(pages):
    app = Flask(__name__)
    app.config["CHUNK_SIZE"] = 50
    with app.app_context():
        items = ai_service._mock_extract_knowledge(pages)
    assert len(items) <= 30
    assert all(1 <= item["page_start"] == item["page_end"] <= len(pages) for item in items)


@given(
    ease=st.floats(min_value=1.3, max_value=3.0, allow_nan=False, allow_infinity=False),
    review_count=st.integers(min_value=1, max_value=1000),
)
def test_review_intervals_are_bounded_and_non_decreasing(ease, review_count):
    current = review_service._interval_days(review_count, ease)
    following = review_service._interval_days(review_count + 1, ease)
    assert 1 <= current <= 36
    assert following >= current


@given(
    start=st.integers(min_value=-5, max_value=8),
    end=st.integers(min_value=-5, max_value=8),
)
def test_remote_knowledge_rejects_invalid_source_ranges(start, end):
    assume(not 1 <= start <= end <= 3)
    response = json.dumps([{
        "title": "test",
        "content": "source range property test",
        "page_start": start,
        "page_end": end,
    }])
    app = Flask(__name__)
    with patch.object(ai_service, "_chat", return_value=response):
        context = app.app_context()
        with context, pytest.raises(BizError) as exc:
            ai_service._remote_extract_knowledge(["page one", "page two", "page three"])
    assert exc.value.code == ErrorCode.AI_FAILED


@given(start=st.integers(min_value=1, max_value=3), data=st.data())
def test_remote_knowledge_preserves_valid_source_ranges(start, data):
    end = data.draw(st.integers(min_value=start, max_value=3))
    response = json.dumps([{
        "title": "test",
        "content": "source range property test",
        "page_start": start,
        "page_end": end,
    }])
    app = Flask(__name__)
    with patch.object(ai_service, "_chat", return_value=response), app.app_context():
        items = ai_service._remote_extract_knowledge(["page one", "page two", "page three"])
    assert (items[0]["page_start"], items[0]["page_end"]) == (start, end)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(requester_id=st.integers(min_value=1_000_000_000, max_value=2**63 - 1))
def test_document_access_is_rejected_for_every_non_owner(app, requester_id):
    """每个属性样本创建独立资源；共享隔离测试库以避免反复初始化应用。"""
    owner = User(nickname="owner")
    db.session.add(owner)
    db.session.flush()
    course = Course(user_id=owner.id, name="course")
    db.session.add(course)
    db.session.flush()
    document = Document(
        course_id=course.id,
        filename="notes.txt",
        file_path="",
        file_size=0,
        file_format="text",
    )
    db.session.add(document)
    db.session.commit()

    with pytest.raises(BizError) as exc:
        document_service.get_owned_document(document.id, requester_id)
    assert exc.value.code == ErrorCode.FORBIDDEN


@given(
    prefix=st.text(alphabet=string.ascii_letters, max_size=10),
    suffix=st.text(alphabet=string.ascii_letters, max_size=10),
    marker=st.sampled_from(["色情", "裸照", "porn", "nude", "erotic"]),
)
def test_unsafe_filename_uploads_always_return_the_domain_error(prefix, suffix, marker):
    app = Flask(__name__)
    app.config.update(AI_MODE="mock", MAX_CONTENT_LENGTH=20 * 1024 * 1024)
    upload = SimpleNamespace(
        filename=f"{prefix}{marker}{suffix}.png",
        read=lambda: b"\x89PNG\r\n\x1a\npayload",
    )
    with patch.object(
        document_service,
        "get_owned_course",
        return_value=SimpleNamespace(id=1),
    ):
        with app.app_context(), pytest.raises(BizError) as exc:
            document_service.create_and_parse(1, 1, upload)
    assert exc.value.code == ErrorCode.IMAGE_REJECTED
    assert exc.value.http_status == 400
