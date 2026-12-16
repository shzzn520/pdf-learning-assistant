"""学习工具接口：记忆卡片、图谱、模拟考、辅导、笔记和专注。"""

from datetime import timedelta

from app.extensions import db
from app.models import (
    AnswerRecord,
    DocumentNote,
    Flashcard,
    FocusSession,
    MockExam,
    TutorMessage,
    TutorSession,
    User,
    utcnow,
)
from conftest import make_pdf, upload_file

SOURCE_TEXT = (
    "Process scheduling selects a process from the ready queue and allocates CPU time. "
    "A scheduler balances response time, throughput, and fairness among processes."
)


def _course_with_knowledge(client, auth):
    course = client.post(
        "/api/v1/courses", json={"name": "学习工具测试"}, headers=auth
    ).get_json()["data"]
    uploaded = upload_file(
        client, auth, course["id"], make_pdf([SOURCE_TEXT]), "schedule.pdf"
    ).get_json()["data"]
    detail = client.get(
        f"/api/v1/documents/{uploaded['document_id']}", headers=auth
    ).get_json()["data"]
    return course["id"], uploaded["document_id"], detail["knowledge_points"][0]["id"]


def test_flashcards_are_created_once_and_reviewed(client, auth, other_auth):
    course_id, _, _ = _course_with_knowledge(client, auth)

    first = client.get(f"/api/v1/courses/{course_id}/flashcards", headers=auth).get_json()["data"]
    second = client.get(f"/api/v1/courses/{course_id}/flashcards", headers=auth).get_json()["data"]
    assert first["total"] == second["total"] == 1
    card = first["cards"][0]
    assert card["front"].startswith("请解释：")
    assert card["back"]

    reviewed = client.post(
        f"/api/v1/flashcards/{card['id']}/review",
        json={"rating": "good"},
        headers=auth,
    ).get_json()["data"]
    assert reviewed["interval_days"] == 1
    assert reviewed["repetitions"] == 1

    denied = client.get(
        f"/api/v1/courses/{course_id}/flashcards", headers=other_auth
    ).get_json()
    assert denied["code"] != 0


def test_course_graph_contains_only_verified_hierarchy(client, auth):
    course_id, _, kp_id = _course_with_knowledge(client, auth)

    graph = client.get(
        f"/api/v1/courses/{course_id}/learning-graph", headers=auth
    ).get_json()["data"]

    assert any(node["type"] == "course" for node in graph["nodes"])
    assert any(node["type"] == "document" for node in graph["nodes"])
    assert any(node.get("knowledge_point_id") == kp_id for node in graph["nodes"])
    assert all(edge["type"] == "contains" for edge in graph["edges"])


def test_mock_exam_hides_answers_until_submission(client, auth):
    course_id, _, knowledge_point_id = _course_with_knowledge(client, auth)

    created = client.post(
        f"/api/v1/courses/{course_id}/mock-exams",
        json={
            "course_id": course_id,
            "count": 3,
            "duration_minutes": 5,
            "difficulty": "medium",
            "types": ["single"],
        },
        headers=auth,
    ).get_json()["data"]
    assert created["status"] == MockExam.STATUS_IN_PROGRESS
    assert len(created["questions"]) == 3
    assert all("answer_text" not in question for question in created["questions"])

    answers = [
        {"question_id": question["id"], "answer": "A"}
        for question in created["questions"]
    ]
    result = client.post(
        f"/api/v1/mock-exams/{created['id']}/submit",
        json={"answers": answers},
        headers=auth,
    ).get_json()["data"]
    assert result["status"] == MockExam.STATUS_SUBMITTED
    assert result["score"] in range(0, 101)
    assert all("answer_text" in question for question in result["questions"])
    assert db.session.execute(db.select(AnswerRecord)).scalars().all()
    summary = client.get(
        "/api/v1/statistics/summary", headers=auth
    ).get_json()["data"]
    recommendation = next(
        item for item in summary["recommendations"]
        if item["knowledge_point_id"] == knowledge_point_id
    )
    assert recommendation["attempts"] == 3


def test_mock_exam_rejects_out_of_range_choice(client, auth):
    """单选提交非法选项（如 "Z"）必须 422，且不落答题记录、不改考试状态。"""
    course_id, _, _ = _course_with_knowledge(client, auth)
    created = client.post(
        f"/api/v1/courses/{course_id}/mock-exams",
        json={
            "course_id": course_id, "count": 1, "duration_minutes": 5,
            "difficulty": "medium", "types": ["single"],
        },
        headers=auth,
    ).get_json()["data"]
    before = db.session.execute(db.select(AnswerRecord)).scalars().all()

    resp = client.post(
        f"/api/v1/mock-exams/{created['id']}/submit",
        json={"answers": [{"question_id": created["questions"][0]["id"], "answer": "Z"}]},
        headers=auth,
    ).get_json()

    assert resp["code"] != 0                      # 越界选项被拒
    after = db.session.execute(db.select(AnswerRecord)).scalars().all()
    assert len(after) == len(before)               # 未写入答题记录
    exam = client.get(f"/api/v1/mock-exams/{created['id']}", headers=auth).get_json()["data"]
    assert exam["status"] == MockExam.STATUS_IN_PROGRESS   # 考试未置为已交


def test_mock_exam_counts_review_once_per_knowledge_point(client, auth):
    """同一场考试多题同属一个知识点时，复习进度只推进一次。"""
    from app.models import ReviewTask

    course_id, _, knowledge_point_id = _course_with_knowledge(client, auth)
    created = client.post(
        f"/api/v1/courses/{course_id}/mock-exams",
        json={
            "course_id": course_id, "count": 3, "duration_minutes": 5,
            "difficulty": "medium", "types": ["single"],
        },
        headers=auth,
    ).get_json()["data"]
    answers = [{"question_id": q["id"], "answer": "A"} for q in created["questions"]]
    client.post(
        f"/api/v1/mock-exams/{created['id']}/submit",
        json={"answers": answers}, headers=auth,
    )

    task = db.session.execute(
        db.select(ReviewTask).where(ReviewTask.knowledge_point_id == knowledge_point_id)
    ).scalars().first()
    assert task is not None
    # 3 题同知识点全答对，若逐题推进 review_count 会是 3；修复后应为 1
    assert task.review_count == 1


def test_socratic_tutor_persists_conversation(client, auth):
    _, _, kp_id = _course_with_knowledge(client, auth)

    session = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    response = client.post(
        f"/api/v1/tutor-sessions/{session['id']}/messages",
        json={"message": "调度器为什么要考虑公平性？"},
        headers=auth,
    ).get_json()["data"]

    assert "先不直接给结论" in response["reply"]
    assert len(response["session"]["messages"]) == 2
    assert response["session"]["messages"][0]["role"] == "user"


def test_socratic_tutor_keeps_the_latest_context(client, auth, monkeypatch):
    _, _, kp_id = _course_with_knowledge(client, auth)
    session = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    for turn in range(1, 6):
        client.post(
            f"/api/v1/tutor-sessions/{session['id']}/messages",
            json={"message": f"第 {turn} 轮问题"},
            headers=auth,
        )

    captured = {}

    def fake_reply(_knowledge, history, message):
        captured["history"] = history
        captured["message"] = message
        return "继续思考。"

    monkeypatch.setattr(
        "app.services.study_tools_service.ai_service.socratic_reply", fake_reply
    )
    client.post(
        f"/api/v1/tutor-sessions/{session['id']}/messages",
        json={"message": "最新问题"},
        headers=auth,
    )

    assert len(captured["history"]) == 8
    assert captured["history"][0]["content"] == "第 2 轮问题"
    assert captured["history"][-1]["role"] == "assistant"
    assert captured["message"] == "最新问题"


def test_tutor_session_reuses_latest_until_forced_new(client, auth):
    """退出再进入同一知识点应续上原会话；只有显式 ?new=1 才新建。"""
    _, _, kp_id = _course_with_knowledge(client, auth)

    first = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    client.post(
        f"/api/v1/tutor-sessions/{first['id']}/messages",
        json={"message": "第一步该怎么推？"},
        headers=auth,
    )

    # 二次进入：应返回同一段会话，并带出历史消息
    again = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    assert again["id"] == first["id"]
    assert len(again["messages"]) == 2

    # 显式重新开始：换一段空会话，旧会话仍保留
    fresh = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions?new=1",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    assert fresh["id"] != first["id"]
    assert fresh["messages"] == []
    assert client.get(
        f"/api/v1/tutor-sessions/{first['id']}", headers=auth
    ).get_json()["data"]["messages"]


def test_document_notes_validate_source_and_support_edit_delete(client, auth):
    _, document_id, _ = _course_with_knowledge(client, auth)

    created = client.post(
        f"/api/v1/documents/{document_id}/notes",
        json={
            "content": "复习时关注调度目标。",
            "page_start": 1,
            "page_end": 1,
            "quote": "Process scheduling selects a process",
        },
        headers=auth,
    ).get_json()["data"]
    assert created["quote"]
    assert client.get(
        f"/api/v1/documents/{document_id}/notes", headers=auth
    ).get_json()["data"][0]["id"] == created["id"]

    updated = client.put(
        f"/api/v1/documents/{document_id}/notes/{created['id']}",
        json={"content": "重点复习公平性。", "page_start": 1},
        headers=auth,
    ).get_json()["data"]
    assert updated["content"] == "重点复习公平性。"

    invalid = client.post(
        f"/api/v1/documents/{document_id}/notes",
        json={"content": "越界", "page_start": 2, "page_end": 3},
        headers=auth,
    ).get_json()
    assert invalid["code"] != 0

    deleted = client.delete(
        f"/api/v1/documents/{document_id}/notes/{created['id']}", headers=auth
    ).get_json()["data"]
    assert deleted["deleted"] is True


def test_focus_session_is_idempotent_and_awards_points(client, auth):
    started = client.post(
        "/api/v1/focus", json={"planned_minutes": 25}, headers=auth
    ).get_json()["data"]
    session_id = started["active_session"]["id"]
    repeated = client.post(
        "/api/v1/focus", json={"planned_minutes": 15}, headers=auth
    ).get_json()["data"]
    assert repeated["active_session"]["id"] == session_id

    session = db.session.get(FocusSession, session_id)
    session.started_at = utcnow() - timedelta(seconds=185)
    db.session.commit()

    finished = client.post(
        f"/api/v1/focus/{session_id}/finish", headers=auth
    ).get_json()["data"]
    assert finished["active_session"] is None
    assert finished["points"] == 3
    assert finished["total_minutes"] == 3
    assert finished["completed_sessions"] == 0


def test_focus_points_match_points_ledger(client, auth):
    """专注完成后 /focus 的 points 与 /points 的 points 口径一致。"""
    started = client.post(
        "/api/v1/focus", json={"planned_minutes": 25}, headers=auth
    ).get_json()["data"]
    session_id = started["active_session"]["id"]

    session = db.session.get(FocusSession, session_id)
    session.started_at = utcnow() - timedelta(seconds=185)
    db.session.commit()

    finished = client.post(
        f"/api/v1/focus/{session_id}/finish", headers=auth
    ).get_json()["data"]
    ledger_points = client.get(
        "/api/v1/points", headers=auth
    ).get_json()["data"]["points"]

    assert finished["points"] == ledger_points
    assert finished["points_total"] == ledger_points
    assert finished["session_points"] == 3


def test_document_delete_cleans_new_learning_records(client, auth):
    course_id, document_id, kp_id = _course_with_knowledge(client, auth)
    user_id = db.session.execute(db.select(User.id)).scalar_one()

    client.get(f"/api/v1/courses/{course_id}/flashcards", headers=auth)
    tutor = client.post(
        f"/api/v1/knowledge/{kp_id}/tutor-sessions",
        json={"knowledge_point_id": kp_id},
        headers=auth,
    ).get_json()["data"]
    client.post(
        f"/api/v1/tutor-sessions/{tutor['id']}/messages",
        json={"message": "请给我一个提示"},
        headers=auth,
    )
    client.post(
        f"/api/v1/documents/{document_id}/notes",
        json={"content": "清理测试", "page_start": 1},
        headers=auth,
    )
    client.post(
        f"/api/v1/courses/{course_id}/mock-exams",
        json={
            "course_id": course_id,
            "count": 1,
            "duration_minutes": 5,
            "types": ["single"],
        },
        headers=auth,
    )
    flashcards_before = db.session.execute(
        db.select(Flashcard).where(Flashcard.user_id == user_id)
    ).scalars().all()
    assert flashcards_before
    assert db.session.execute(db.select(TutorSession)).scalars().all()
    assert db.session.execute(db.select(TutorMessage)).scalars().all()
    assert db.session.execute(db.select(DocumentNote)).scalars().all()
    assert db.session.execute(db.select(MockExam)).scalars().all()

    deleted = client.delete(
        f"/api/v1/documents/{document_id}", headers=auth
    ).get_json()
    assert deleted["code"] == 0
    assert db.session.execute(db.select(Flashcard)).scalars().all() == []
    assert db.session.execute(db.select(TutorSession)).scalars().all() == []
    assert db.session.execute(db.select(DocumentNote)).scalars().all() == []
    assert db.session.execute(db.select(MockExam)).scalars().all() == []


def test_mindmap_uses_only_verifiable_hierarchy(client, auth):
    """思维导图树只含 contains 归属，不含先修/跨文档推断节点。"""
    course_id, _, _ = _course_with_knowledge(client, auth)
    data = client.get(f"/api/v1/courses/{course_id}/mindmap", headers=auth).get_json()["data"]
    root = data["root"]
    assert root["type"] == "course" and root["children"]
    doc_types = {child["type"] for child in root["children"]}
    assert doc_types == {"document"}
    # 叶子节点必须是知识点，且带来源页码
    leaves = [n for n in root["children"][0]["children"][0]["children"]]
    assert leaves and all(node["type"] == "knowledge" for node in leaves)
    assert all("page_start" in node for node in leaves)
