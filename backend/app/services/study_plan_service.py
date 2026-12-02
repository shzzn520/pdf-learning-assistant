from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select

from app import db
from app.models import (
    AnswerRecord,
    Course,
    Document,
    KnowledgePoint,
    Question,
    ReviewTask,
    StudySession,
    utc_now,
)


def build_daily_plan(user_id, minutes):
    now = utc_now()
    capacity = min(10, max(1, minutes // 3))
    point_rows = db.session.execute(
        select(KnowledgePoint, Document.created_at)
        .join(Document)
        .join(Course)
        .where(
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
            Document.status == "parsed",
        )
        .order_by(Document.created_at.desc(), KnowledgePoint.id.desc())
        .limit(200)
    ).all()
    if not point_rows:
        return {
            "minutes": minutes,
            "tasks": [],
            "summary": {
                "due_reviews": 0,
                "weak_points": 0,
                "new_points": 0,
            },
        }

    point_by_id = {point.id: point for point, _created_at in point_rows}
    point_ids = list(point_by_id)
    recent_records = db.session.execute(
        select(AnswerRecord, Question, StudySession.knowledge_point_id)
        .join(Question, AnswerRecord.question_id == Question.id)
        .join(StudySession, AnswerRecord.study_session_id == StudySession.id)
        .where(
            AnswerRecord.user_id == user_id,
            AnswerRecord.answered_at >= now - timedelta(days=30),
            StudySession.knowledge_point_id.in_(point_ids),
        )
        .order_by(AnswerRecord.answered_at.desc(), AnswerRecord.id.desc())
        .limit(1000)
    ).all()
    by_point = defaultdict(list)
    for record, question, knowledge_point_id in recent_records:
        if len(by_point[knowledge_point_id]) < 10:
            by_point[knowledge_point_id].append((record, question))

    due_rows = db.session.execute(
        select(ReviewTask)
        .where(
            ReviewTask.user_id == user_id,
            ReviewTask.knowledge_point_id.in_(point_ids),
            ReviewTask.due_at <= now,
        )
        .order_by(ReviewTask.due_at, ReviewTask.id)
    ).scalars().all()
    due_by_point = {task.knowledge_point_id: task for task in due_rows}

    candidates = []
    summary = {"due_reviews": 0, "weak_points": 0, "new_points": 0}
    for point, _created_at in point_rows:
        records = by_point.get(point.id, [])
        accuracy = (
            sum(record.is_correct for record, _question in records) / len(records)
            if records
            else None
        )
        confident_mistakes = sum(
            not record.is_correct and record.confidence >= 4
            for record, _question in records
        )
        due_task = due_by_point.get(point.id)

        reasons = []
        priority = 0
        if due_task:
            priority += 100
            reasons.append("已到复习时间")
            summary["due_reviews"] += 1
        if confident_mistakes:
            priority += 30 + min(confident_mistakes, 3) * 5
            reasons.append("有答错但信心较高的题目")
        if accuracy is not None and accuracy < 0.7:
            priority += round((0.7 - accuracy) * 50)
            reasons.append("近期正确率偏低")
            summary["weak_points"] += 1
        if not records:
            priority += 10
            reasons.append("尚未进行主动回忆测验")
            summary["new_points"] += 1

        if reasons:
            candidates.append(
                {
                    "knowledge_point_id": point.id,
                    "title": point.title,
                    "page_start": point.page_start,
                    "page_end": point.page_end,
                    "priority": priority,
                    "reason": reasons,
                    "recent_accuracy": round(accuracy, 2) if accuracy is not None else None,
                    "recent_answer_count": len(records),
                    "recommended_question_count": 3 if not records else 5,
                    "recommended_activity": (
                        "flashcard"
                        if due_task or confident_mistakes or (accuracy is not None and accuracy < 0.7)
                        else "quiz"
                    ),
                    "review_task_id": due_task.id if due_task else None,
                }
            )

    candidates.sort(key=lambda item: (-item["priority"], item["knowledge_point_id"]))
    tasks = candidates[:capacity]
    return {
        "minutes": minutes,
        "tasks": tasks,
        "summary": summary,
    }
