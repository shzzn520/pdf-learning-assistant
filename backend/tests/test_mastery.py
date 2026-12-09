"""掌握度由答题与记忆卡片自评共同更新。"""

from app.extensions import db
from app.models import Document, KnowledgePoint, Question

API = "/api/v1"


def _create_learning_point(client, auth):
    course = client.post(
        f"{API}/courses", json={"name": "掌握度课程"}, headers=auth
    ).get_json()["data"]
    document = Document(
        course_id=course["id"],
        filename="操作系统讲义.txt",
        file_path="",
        file_size=0,
        file_format="text",
        status=Document.STATUS_PARSED,
        page_count=1,
    )
    db.session.add(document)
    db.session.flush()
    point = KnowledgePoint(
        document_id=document.id,
        title="死锁必要条件",
        content="互斥、占有并等待、不可剥夺、循环等待构成死锁发生的四个必要条件。",
        summary="死锁的四个必要条件。",
        page_start=1,
        page_end=1,
    )
    db.session.add(point)
    db.session.flush()
    question = Question(
        knowledge_point_id=point.id,
        question_type="single",
        difficulty="easy",
        question_text="以下哪项是死锁必要条件？",
        options=["循环等待", "缓存命中"],
        answer_text="A",
        explanation="循环等待是死锁的必要条件之一。",
        source_type="ai",
    )
    db.session.add(question)
    db.session.commit()
    return course["id"], point.id, question.id


def test_wrong_answer_and_flashcard_rating_update_recommendation(client, auth):
    course_id, point_id, question_id = _create_learning_point(client, auth)

    answer = client.post(
        f"{API}/questions/{question_id}/answer",
        json={"answer": "B"},
        headers=auth,
    )
    assert answer.status_code == 200
    assert answer.get_json()["data"]["is_correct"] is False

    summary = client.get(f"{API}/statistics/summary", headers=auth).get_json()["data"]
    recommendation = summary["recommendations"][0]
    assert recommendation["knowledge_point_id"] == point_id
    assert recommendation["attempts"] == 1
    assert recommendation["last_result"] == "wrong"
    assert "最近一次答错" in recommendation["reason"]

    cards = client.get(
        f"{API}/courses/{course_id}/flashcards", headers=auth
    ).get_json()["data"]["cards"]
    reviewed = client.post(
        f"{API}/flashcards/{cards[0]['id']}/review",
        json={"rating": "again"},
        headers=auth,
    )
    assert reviewed.status_code == 200

    summary = client.get(f"{API}/statistics/summary", headers=auth).get_json()["data"]
    recommendation = summary["recommendations"][0]
    assert recommendation["last_rating"] == "again"
    assert "最近一次答错" in recommendation["reason"]
