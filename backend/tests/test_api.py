from io import BytesIO
from pathlib import Path
from datetime import timedelta
import json
from types import SimpleNamespace

import pytest
import pymupdf as fitz
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import db
from app.models import ReviewTask, utc_now
from app.services.question_service import (
    InvalidQuestionOutput,
    QuestionNotGrounded,
    answer_knowledge_question,
    generate_flashcards,
    generate_questions,
    validate_questions,
)
from app.api import is_answer_correct
from app.services.pdf_service import PdfParseError, chunk_pages, extract_pages


def create_course(client, headers, name="数据结构"):
    result = client.post(
        "/api/v1/courses",
        headers=headers,
        json={"name": name, "description": "课程简介"},
    )
    assert result.status_code == 201
    return result.get_json()["data"]["id"]


def create_knowledge_point(client, headers, pdf_bytes):
    course_id = create_course(client, headers)
    result = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes), "lecture.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert result.status_code == 201
    points = client.get(
        f"/api/v1/documents/{result.get_json()['data']['id']}/knowledge",
        headers=headers,
    ).get_json()["data"]
    return points[0]["id"]


def question_payload():
    return {
        "question_type": "single",
        "difficulty": "medium",
        "question_text": "根据原文，下面哪项正确？",
        "options": ["选项 A", "选项 B"],
        "answer_text": "选项 A",
        "explanation": "原文说明选项 A 正确。",
        "page_start": 1,
        "page_end": 1,
    }


def test_health_endpoint_is_public(client):
    result = client.get("/api/v1/health")
    assert result.status_code == 200
    assert result.get_json()["data"] == {"status": "ok"}


def test_unexpected_api_errors_return_generic_json(app, client):
    def fail():
        raise RuntimeError("internal detail must not be exposed")

    app.add_url_rule("/api/v1/test-failure", view_func=fail)
    result = client.get("/api/v1/test-failure")
    assert result.status_code == 500
    assert result.is_json
    assert result.get_json() == {
        "code": 500,
        "message": "服务器内部错误",
        "data": None,
    }


def test_pdf_chunks_combine_pages_and_preserve_source_ranges():
    pages = [
        {
            "title": "第 1 页",
            "content": "第一段",
            "page_start": 1,
            "page_end": 1,
        },
        {
            "title": "第 2 页",
            "content": "第二段",
            "page_start": 2,
            "page_end": 2,
        },
    ]
    chunks = chunk_pages(pages, max_chars=20)
    assert len(chunks) == 1
    assert chunks[0]["content"] == "第一段\n第二段"
    assert (chunks[0]["page_start"], chunks[0]["page_end"]) == (1, 2)


def test_pdf_long_page_is_split_without_losing_text_or_pages():
    page = {
        "title": "第 4 页",
        "content": "abcdefghijkl",
        "page_start": 4,
        "page_end": 4,
    }
    chunks = chunk_pages([page], max_chars=5)
    assert [chunk["content"] for chunk in chunks] == ["abcde", "fghij", "kl"]
    assert all(
        (chunk["page_start"], chunk["page_end"]) == (4, 4)
        for chunk in chunks
    )
    assert chunks[1]["title"] == "第 4 页（续 2）"


def test_pdf_page_limit_is_reported_as_parse_error(tmp_path):
    pdf = fitz.open()
    pdf.new_page()
    pdf.new_page()
    path = tmp_path / "two-pages.pdf"
    pdf.save(path)
    pdf.close()
    with pytest.raises(PdfParseError, match="页数超过"):
        extract_pages(path, max_pages=1)


def test_test_login_can_be_disabled(app, client):
    app.config["TEST_LOGIN_ENABLED"] = False
    result = client.post("/api/v1/auth/test-login", json={})
    assert result.status_code == 404
    assert result.get_json()["code"] != 0


def test_test_login_rejects_non_object_body(client):
    result = client.post(
        "/api/v1/auth/test-login",
        data='["not", "an", "object"]',
        content_type="application/json",
    )
    assert result.status_code == 400
    assert result.get_json()["code"] != 0


def test_personal_center_updates_profile_and_daily_goal(
    client, auth_headers
):
    profile = client.get("/api/v1/users/me", headers=auth_headers)
    assert profile.status_code == 200
    assert profile.get_json()["data"]["preferences"]["daily_goal_minutes"] == 15
    assert profile.get_json()["data"]["stats"]["checked_in_today"] is False

    updated = client.patch(
        "/api/v1/users/me",
        headers=auth_headers,
        json={"nickname": "新昵称", "daily_goal_minutes": 25},
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["nickname"] == "新昵称"
    assert updated.get_json()["data"]["preferences"]["daily_goal_minutes"] == 25

    invalid = client.patch(
        "/api/v1/users/me",
        headers=auth_headers,
        json={"daily_goal_minutes": 7},
    )
    assert invalid.status_code == 400
    report = client.get(
        "/api/v1/users/me/learning-report", headers=auth_headers
    )
    assert report.status_code == 200
    assert len(report.get_json()["data"]["daily"]) == 7
    assert report.get_json()["data"]["total_answers"] == 0

    first_checkin = client.post("/api/v1/checkin", headers=auth_headers)
    assert first_checkin.status_code == 201
    assert first_checkin.get_json()["data"]["already_checked_in"] is False
    duplicate_checkin = client.post("/api/v1/checkin", headers=auth_headers)
    assert duplicate_checkin.status_code == 200
    assert duplicate_checkin.get_json()["data"]["already_checked_in"] is True
    updated_profile = client.get(
        "/api/v1/users/me", headers=auth_headers
    ).get_json()["data"]
    assert updated_profile["stats"]["checked_in_today"] is True
    assert updated_profile["stats"]["current_streak"] == 1
    weekly_report = client.get(
        "/api/v1/users/me/learning-report", headers=auth_headers
    ).get_json()["data"]
    assert weekly_report["checkin_days"] == 1
    assert any(day["checked_in"] for day in weekly_report["daily"])

    plan = client.get("/api/v1/study/plan", headers=auth_headers)
    assert plan.get_json()["data"]["minutes"] == 25


def test_study_note_crud_and_personal_center_count(
    client, auth_headers, pdf_bytes
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    created = client.post(
        "/api/v1/users/me/notes",
        headers=auth_headers,
        json={
            "title": "重点回忆",
            "content": "先闭卷回忆，再核对 PDF 原文。",
            "knowledge_point_id": knowledge_point_id,
        },
    )
    assert created.status_code == 201
    note = created.get_json()["data"]
    assert note["source"]["knowledge_point_id"] == knowledge_point_id
    assert note["source"]["page_start"] == 1

    listed = client.get("/api/v1/users/me/notes", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.get_json()["data"]["total"] == 1
    assert listed.get_json()["data"]["items"][0]["id"] == note["id"]
    assert client.get(
        f"/api/v1/users/me/notes/{note['id']}", headers=auth_headers
    ).get_json()["data"]["title"] == "重点回忆"

    updated = client.patch(
        f"/api/v1/users/me/notes/{note['id']}",
        headers=auth_headers,
        json={"title": "复习提纲", "knowledge_point_id": None},
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["title"] == "复习提纲"
    assert updated.get_json()["data"]["source"] is None

    profile = client.get("/api/v1/users/me", headers=auth_headers)
    assert profile.get_json()["data"]["stats"]["note_count"] == 1
    deleted = client.delete(
        f"/api/v1/users/me/notes/{note['id']}", headers=auth_headers
    )
    assert deleted.status_code == 200
    assert client.get(
        f"/api/v1/users/me/notes/{note['id']}", headers=auth_headers
    ).status_code == 404
    assert client.get(
        "/api/v1/users/me/notes", headers=auth_headers
    ).get_json()["data"]["total"] == 0
    assert client.get("/api/v1/users/me", headers=auth_headers).get_json()["data"][
        "stats"
    ]["note_count"] == 0


def test_study_notes_enforce_ownership_validation_and_pagination(
    client, auth_headers, pdf_bytes
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    other_login = client.post("/api/v1/auth/test-login", json={}).get_json()
    other_headers = {
        "Authorization": f"Bearer {other_login['data']['access_token']}"
    }
    invalid_reference = client.post(
        "/api/v1/users/me/notes",
        headers=other_headers,
        json={
            "title": "越权引用",
            "content": "不能关联其他用户的知识点",
            "knowledge_point_id": knowledge_point_id,
        },
    )
    assert invalid_reference.status_code == 404

    created = client.post(
        "/api/v1/users/me/notes",
        headers=auth_headers,
        json={"title": "我的笔记", "content": "复习重点"},
    )
    note_id = created.get_json()["data"]["id"]
    assert client.get(
        f"/api/v1/users/me/notes/{note_id}", headers=other_headers
    ).status_code == 404
    assert client.delete(
        f"/api/v1/users/me/notes/{note_id}", headers=other_headers
    ).status_code == 404

    invalid_note = client.post(
        "/api/v1/users/me/notes",
        headers=auth_headers,
        json={"title": " ", "content": "空标题不应通过"},
    )
    assert invalid_note.status_code == 400
    invalid_page = client.get(
        "/api/v1/users/me/notes?page=abc", headers=auth_headers
    )
    assert invalid_page.status_code == 400
def test_course_crud_and_ownership(client, auth_headers):
    course_id = create_course(client, auth_headers)
    courses = client.get("/api/v1/courses", headers=auth_headers).get_json()["data"]
    assert [course["id"] for course in courses] == [course_id]

    updated = client.put(
        f"/api/v1/courses/{course_id}",
        headers=auth_headers,
        json={"name": "算法基础"},
    )
    assert updated.get_json()["data"]["name"] == "算法基础"

    other_login = client.post("/api/v1/auth/test-login", json={}).get_json()
    other_headers = {
        "Authorization": f"Bearer {other_login['data']['access_token']}"
    }
    assert client.get(
        f"/api/v1/courses/{course_id}", headers=other_headers
    ).status_code == 404

    assert client.delete(
        f"/api/v1/courses/{course_id}", headers=auth_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/courses/{course_id}", headers=auth_headers
    ).status_code == 404


def test_course_delete_restores_files_when_database_commit_fails(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    course_id = create_course(client, auth_headers)
    uploaded = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes), "lecture.pdf"),
        },
        content_type="multipart/form-data",
    )
    document_id = uploaded.get_json()["data"]["id"]
    stored_files = list(Path(app.config["UPLOAD_DIR"]).glob("*.pdf"))
    assert len(stored_files) == 1
    stored_path = stored_files[0]

    def fail_commit(_session):
        raise SQLAlchemyError("simulated commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    deleted = client.delete(
        f"/api/v1/courses/{course_id}", headers=auth_headers
    )
    assert deleted.status_code == 500
    assert stored_path.exists()
    assert client.get(
        f"/api/v1/documents/{document_id}", headers=auth_headers
    ).status_code == 200


def test_cleanup_command_restores_file_still_referenced_by_active_document(
    app, client, auth_headers, pdf_bytes
):
    course_id = create_course(client, auth_headers)
    uploaded = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes), "lecture.pdf"),
        },
        content_type="multipart/form-data",
    )
    document_id = uploaded.get_json()["data"]["id"]
    stored_path = next(Path(app.config["UPLOAD_DIR"]).glob("*.pdf"))
    trash_dir = Path(app.config["UPLOAD_DIR"]) / ".trash"
    trash_dir.mkdir()
    staged_path = trash_dir / f"{document_id}-recovery.pdf"
    stored_path.replace(staged_path)

    result = app.test_cli_runner().invoke(args=["cleanup-deleted-files"])
    assert result.exit_code == 0
    assert stored_path.exists()
    assert not staged_path.exists()


def test_course_name_is_required(client, auth_headers):
    result = client.post(
        "/api/v1/courses", headers=auth_headers, json={"name": " "}
    )
    assert result.status_code == 400
    assert result.get_json()["code"] != 0


def test_upload_extracts_text_with_page_numbers(
    client, auth_headers, pdf_bytes
):
    course_id = create_course(client, auth_headers)
    result = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes), "lecture.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert result.status_code == 201
    document = result.get_json()["data"]
    assert document["status"] == "parsed"
    assert document["page_count"] == 1

    points = client.get(
        f"/api/v1/documents/{document['id']}/knowledge",
        headers=auth_headers,
    ).get_json()["data"]
    assert len(points) == 1
    assert points[0]["content"] == "PDF learning content"
    assert (points[0]["page_start"], points[0]["page_end"]) == (1, 1)


def test_parse_failure_is_reported_and_saved(client, auth_headers):
    course_id = create_course(client, auth_headers)
    result = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(b"%PDF-1.4\nnot a real PDF"), "broken.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert result.status_code == 422
    assert result.get_json()["data"]["status"] == "failed"


def test_scanned_pdf_without_text_is_not_marked_as_parsed(
    client, auth_headers
):
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page()
    scanned_pdf = pdf.tobytes()
    pdf.close()
    course_id = create_course(client, auth_headers)

    result = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(scanned_pdf), "scan.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert result.status_code == 422
    assert result.get_json()["data"]["status"] == "failed"


def test_upload_rejects_non_pdf_and_too_large_files(
    client, auth_headers, pdf_bytes
):
    course_id = create_course(client, auth_headers)
    invalid = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(b"not pdf"), "notes.txt"),
        },
        content_type="multipart/form-data",
    )
    assert invalid.status_code == 400

    oversized = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes + b"x" * 2048), "large.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert oversized.status_code == 400


def test_document_delete_removes_file_and_hides_knowledge(
    client, auth_headers, pdf_bytes, app
):
    course_id = create_course(client, auth_headers)
    result = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "course_id": str(course_id),
            "file": (BytesIO(pdf_bytes), "lecture.pdf"),
        },
        content_type="multipart/form-data",
    )
    document_id = result.get_json()["data"]["id"]
    stored_files = list(Path(app.config["UPLOAD_DIR"]).glob("*.pdf"))
    assert len(stored_files) == 1

    deleted = client.delete(
        f"/api/v1/documents/{document_id}", headers=auth_headers
    )
    assert deleted.status_code == 200
    assert not stored_files[0].exists()
    assert client.get(
        f"/api/v1/documents/{document_id}/knowledge", headers=auth_headers
    ).status_code == 404


def test_unauthenticated_course_request_is_rejected(client):
    result = client.get("/api/v1/courses")
    assert result.status_code == 401


def test_generate_answer_and_schedule_review_loop(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.generate_questions",
        lambda **_kwargs: [question_payload()],
    )
    generated = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=auth_headers,
        json={"count": 1, "types": ["single"]},
    )
    assert generated.status_code == 201
    data = generated.get_json()["data"]
    question = data["questions"][0]
    assert "answer_text" not in question
    resumed = client.get(
        f"/api/v1/study/sessions/{data['study_session_id']}",
        headers=auth_headers,
    )
    assert resumed.get_json()["data"]["questions"][0]["answered"] is False
    assert "answer_text" not in resumed.get_json()["data"]["questions"][0]

    answer_result = client.post(
        f"/api/v1/questions/{question['id']}/answer",
        headers=auth_headers,
        json={"answer": "选项 B", "confidence": 2},
    )
    assert answer_result.status_code == 200
    feedback = answer_result.get_json()["data"]
    assert feedback["is_correct"] is False
    assert feedback["correct_answer"] == "选项 A"
    assert feedback["session_completed"] is True
    assert feedback["review_interval_days"] == 1
    dashboard = client.get(
        "/api/v1/dashboard", headers=auth_headers
    ).get_json()["data"]
    assert dashboard["resumable_session"] is None
    assert dashboard["profile"]["stats"]["answered_question_count"] == 1
    profile = client.get("/api/v1/users/me", headers=auth_headers).get_json()["data"]
    assert profile["stats"]["answered_question_count"] == 1
    assert profile["stats"]["correct_rate"] == 0
    assert profile["stats"]["checked_in_today"] is False
    report = client.get(
        "/api/v1/users/me/learning-report", headers=auth_headers
    ).get_json()["data"]
    assert report["total_answers"] == 1
    assert report["correct_rate"] == 0

    assert client.post(
        f"/api/v1/questions/{question['id']}/answer",
        headers=auth_headers,
        json={"answer": "选项 A"},
    ).status_code == 409
    mistakes = client.get("/api/v1/mistakes", headers=auth_headers)
    assert len(mistakes.get_json()["data"]) == 1
    assert mistakes.get_json()["data"][0]["question_id"] == question["id"]

    with app.app_context():
        task = db.session.query(ReviewTask).one()
        task.due_at = utc_now() - timedelta(minutes=1)
        db.session.commit()
    due = client.get("/api/v1/review/today", headers=auth_headers)
    assert due.status_code == 200
    assert due.get_json()["data"][0]["knowledge_point_id"] == knowledge_point_id


def test_daily_plan_prioritizes_due_reviews_and_limits_by_time(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.generate_questions",
        lambda **_kwargs: [question_payload()],
    )
    generated = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=auth_headers,
        json={"count": 1, "types": ["single"]},
    ).get_json()["data"]
    question_id = generated["questions"][0]["id"]
    client.post(
        f"/api/v1/questions/{question_id}/answer",
        headers=auth_headers,
        json={"answer": "选项 B", "confidence": 5},
    )
    with app.app_context():
        task = db.session.query(ReviewTask).one()
        task.due_at = utc_now() - timedelta(minutes=1)
        db.session.commit()

    result = client.get("/api/v1/study/plan?minutes=5", headers=auth_headers)
    plan = result.get_json()["data"]
    assert result.status_code == 200
    assert len(plan["tasks"]) == 1
    assert plan["tasks"][0]["knowledge_point_id"] == knowledge_point_id
    assert "已到复习时间" in plan["tasks"][0]["reason"]
    assert "有答错但信心较高的题目" in plan["tasks"][0]["reason"]
    assert plan["summary"]["due_reviews"] == 1


def test_daily_plan_requires_auth_and_valid_duration(client, auth_headers):
    assert client.get("/api/v1/study/plan").status_code == 401
    invalid = client.get(
        "/api/v1/study/plan?minutes=7", headers=auth_headers
    )
    assert invalid.status_code == 400
    assert invalid.get_json()["code"] != 0


def test_question_generation_checks_ai_config_and_request(
    app, client, auth_headers, pdf_bytes
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    unavailable = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=auth_headers,
        json={},
    )
    assert unavailable.status_code == 503

    app.config["AI_API_KEY"] = "server-side-test-key"
    invalid = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=auth_headers,
        json={"count": 0},
    )
    assert invalid.status_code == 400


def test_dashboard_exposes_resume_session_progress(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.generate_questions",
        lambda **_kwargs: [question_payload(), question_payload()],
    )
    generated = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=auth_headers,
        json={"count": 2, "types": ["single"]},
    )
    assert generated.status_code == 201
    dashboard = client.get("/api/v1/dashboard", headers=auth_headers)
    assert dashboard.status_code == 200
    session = dashboard.get_json()["data"]["resumable_session"]
    assert session["study_session_id"] == generated.get_json()["data"]["study_session_id"]
    assert session["session_type"] == "quiz"
    assert session["completed_items"] == 0
    assert session["total_items"] == 2


def test_generate_reveal_and_review_flashcard_loop(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.generate_flashcards",
        lambda **_kwargs: [
            {
                "front": "闭卷回忆原文中的核心概念。",
                "back": "核心概念是先回忆、再核对来源。",
                "page_start": 1,
                "page_end": 1,
            }
        ],
    )
    generated = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-flashcards",
        headers=auth_headers,
        json={"count": 1},
    )
    assert generated.status_code == 201
    data = generated.get_json()["data"]
    card = data["flashcards"][0]
    assert "back" not in card

    resumed = client.get(
        f"/api/v1/study/sessions/{data['study_session_id']}",
        headers=auth_headers,
    )
    session = resumed.get_json()["data"]
    assert session["session_type"] == "flashcard"
    assert session["flashcards"][0]["back"] is None

    revealed = client.get(
        f"/api/v1/flashcards/{card['id']}/answer", headers=auth_headers
    )
    assert revealed.status_code == 200
    assert "核心概念" in revealed.get_json()["data"]["answer"]
    review = client.post(
        f"/api/v1/flashcards/{card['id']}/review",
        headers=auth_headers,
        json={"recalled": False, "confidence": 4},
    )
    assert review.status_code == 200
    assert review.get_json()["data"]["session_completed"] is True
    assert review.get_json()["data"]["review_interval_days"] == 1
    stats = client.get(
        "/api/v1/users/me", headers=auth_headers
    ).get_json()["data"]["stats"]
    assert stats["flashcard_review_count"] == 1
    assert stats["flashcard_recall_rate"] == 0
    assert stats["today_flashcard_review_count"] == 1
    assert stats["active_days"] == 1
    assert client.post(
        f"/api/v1/flashcards/{card['id']}/review",
        headers=auth_headers,
        json={"recalled": True, "confidence": 5},
    ).status_code == 409
    dashboard = client.get(
        "/api/v1/dashboard", headers=auth_headers
    ).get_json()["data"]
    assert dashboard["resumable_session"] is None


def test_flashcards_require_owner_and_valid_self_assessment(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.generate_flashcards",
        lambda **_kwargs: [
            {
                "front": "问题",
                "back": "答案",
                "page_start": 1,
                "page_end": 1,
            }
        ],
    )
    generated = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-flashcards",
        headers=auth_headers,
        json={"count": 1},
    ).get_json()["data"]
    card_id = generated["flashcards"][0]["id"]
    invalid = client.post(
        f"/api/v1/flashcards/{card_id}/review",
        headers=auth_headers,
        json={"recalled": "yes", "confidence": 3},
    )
    assert invalid.status_code == 400

    other_login = client.post("/api/v1/auth/test-login", json={}).get_json()
    other_headers = {
        "Authorization": f"Bearer {other_login['data']['access_token']}"
    }
    assert client.get(
        f"/api/v1/flashcards/{card_id}/answer", headers=other_headers
    ).status_code == 404


def test_grounded_pdf_qa_returns_validated_sources_and_note_draft(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.answer_knowledge_question",
        lambda **_kwargs: {
            "answer": "按原文，答案是先回忆再核对。",
            "sources": [{"page_start": 1, "page_end": 1}],
        },
    )
    result = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/ask",
        headers=auth_headers,
        json={"question": "应该怎样复习？"},
    )
    assert result.status_code == 200
    data = result.get_json()["data"]
    assert data["sources"] == [{"page_start": 1, "page_end": 1}]
    assert data["note_draft"]["knowledge_point_id"] == knowledge_point_id
    saved = client.post(
        "/api/v1/users/me/notes",
        headers=auth_headers,
        json=data["note_draft"],
    )
    assert saved.status_code == 201


def test_grounded_pdf_qa_rejects_unsupported_questions(
    app, client, auth_headers, pdf_bytes, monkeypatch
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    app.config["AI_API_KEY"] = "server-side-test-key"
    monkeypatch.setattr(
        "app.api.answer_knowledge_question",
        lambda **_kwargs: (_ for _ in ()).throw(
            QuestionNotGrounded("原文没有相关依据")
        ),
    )
    result = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/ask",
        headers=auth_headers,
        json={"question": "文中没有提到的内容是什么？"},
    )
    assert result.status_code == 422
    assert result.get_json()["code"] != 0


def test_question_generation_enforces_knowledge_point_ownership(
    client, auth_headers, pdf_bytes
):
    knowledge_point_id = create_knowledge_point(client, auth_headers, pdf_bytes)
    other_login = client.post("/api/v1/auth/test-login", json={}).get_json()
    other_headers = {
        "Authorization": f"Bearer {other_login['data']['access_token']}"
    }
    result = client.post(
        f"/api/v1/knowledge/{knowledge_point_id}/generate-questions",
        headers=other_headers,
        json={},
    )
    assert result.status_code == 404


@pytest.mark.parametrize(
    "content",
    ["", "{invalid json"],
)
def test_ai_question_output_rejects_empty_or_invalid_json(
    monkeypatch, content
):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": content}}]}
            ).encode()

    monkeypatch.setattr(
        "app.services.question_service.urlopen",
        lambda *_args, **_kwargs: FakeResponse(),
    )
    with pytest.raises(InvalidQuestionOutput):
        generate_questions(
            api_key="test-key",
            base_url="https://example.test/v1",
            model="test-model",
            timeout=1,
            content="source",
            title="title",
            page_start=1,
            page_end=1,
            count=1,
            allowed_types=["single"],
            difficulty="medium",
        )


def test_question_output_must_match_count_and_source_pages():
    with pytest.raises(InvalidQuestionOutput):
        validate_questions([], 1, ["single"], "medium", 1, 1)

    invalid_page_question = question_payload()
    invalid_page_question["page_start"] = 2
    with pytest.raises(InvalidQuestionOutput):
        validate_questions(
            [invalid_page_question], 1, ["single"], "medium", 1, 1
        )


def test_flashcard_generation_rejects_out_of_range_pages(monkeypatch):
    monkeypatch.setattr(
        "app.services.question_service._request_chat_json",
        lambda *_args, **_kwargs: {
            "cards": [
                {
                    "front": "问题",
                    "back": "答案",
                    "page_start": 3,
                    "page_end": 3,
                }
            ]
        },
    )
    with pytest.raises(InvalidQuestionOutput, match="页码"):
        generate_flashcards(
            api_key="test-key",
            base_url="https://example.test/v1",
            model="test-model",
            timeout=1,
            content="source",
            title="title",
            page_start=1,
            page_end=2,
            count=1,
        )


def test_pdf_qa_rejects_citations_outside_source_pages(monkeypatch):
    monkeypatch.setattr(
        "app.services.question_service._request_chat_json",
        lambda *_args, **_kwargs: {
            "supported": True,
            "answer": "答案",
            "cited_pages": [7],
        },
    )
    with pytest.raises(InvalidQuestionOutput, match="页码"):
        answer_knowledge_question(
            api_key="test-key",
            base_url="https://example.test/v1",
            model="test-model",
            timeout=1,
            content="source",
            title="title",
            page_start=1,
            page_end=2,
            question="问题",
        )


@pytest.mark.parametrize(
    ("question_type", "expected", "submitted", "correct"),
    [
        ("single", "A", " a ", True),
        ("multiple", ["A", "C"], ["C", "A"], True),
        ("multiple", ["A", "C"], ["A", "A", "C"], None),
        ("boolean", "正确", "true", True),
        ("boolean", "错误", "正确", False),
        ("fill", "主动回忆", "主动 回忆。", True),
        ("fill", "主动回忆", "间隔复习", False),
    ],
)
def test_answer_validation(question_type, expected, submitted, correct):
    question = SimpleNamespace(
        question_type=question_type,
        answer_text=expected,
    )
    assert is_answer_correct(question, submitted) is correct
