"""学习掌握度：用答题与记忆卡片自评生成可解释的轻量推荐。"""

from sqlalchemy import and_

from ..clock import utc_iso
from ..extensions import db
from ..models import Course, Document, KnowledgeMastery, KnowledgePoint, utcnow

_RATING_SCORE = {"again": 0.0, "hard": 0.35, "good": 0.7, "easy": 1.0}


def _refresh_score(row: KnowledgeMastery) -> None:
    """结合平滑后的客观正确率和最近一次自评，避免单次作答导致极端分数。"""
    attempts = int(row.attempts or 0)
    objective = (int(row.correct_count or 0) + 1) / (attempts + 2)
    if row.last_rating in _RATING_SCORE:
        row.mastery_score = round(0.7 * objective + 0.3 * _RATING_SCORE[row.last_rating], 4)
    else:
        row.mastery_score = round(objective, 4)


def _get_or_create(user_id: int, knowledge_point_id: int) -> KnowledgeMastery:
    row = db.session.execute(
        db.select(KnowledgeMastery).where(
            KnowledgeMastery.user_id == user_id,
            KnowledgeMastery.knowledge_point_id == knowledge_point_id,
        )
    ).scalar_one_or_none()
    if row is None:
        row = KnowledgeMastery(
            user_id=user_id,
            knowledge_point_id=knowledge_point_id,
            mastery_score=0.5,
        )
        db.session.add(row)
    return row


def record_answer(user_id: int, knowledge_point_id: int, is_correct: bool) -> None:
    row = _get_or_create(user_id, knowledge_point_id)
    row.attempts = int(row.attempts or 0) + 1
    if is_correct:
        row.correct_count = int(row.correct_count or 0) + 1
    row.last_result = "correct" if is_correct else "wrong"
    row.last_studied_at = utcnow()
    _refresh_score(row)


def record_rating(user_id: int, knowledge_point_id: int, rating: str) -> None:
    row = _get_or_create(user_id, knowledge_point_id)
    row.last_rating = rating
    row.last_studied_at = utcnow()
    _refresh_score(row)


def recommendations(user_id: int, limit: int = 3, course_id: int = None) -> list:
    """返回当前用户最需要处理的知识点，并说明排序依据。"""
    stmt = (
        db.select(KnowledgePoint, Document, Course, KnowledgeMastery)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .join(Course, Course.id == Document.course_id)
        .outerjoin(
            KnowledgeMastery,
            and_(
                KnowledgeMastery.knowledge_point_id == KnowledgePoint.id,
                KnowledgeMastery.user_id == user_id,
            ),
        )
        .where(
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
            Document.status == Document.STATUS_PARSED,
        )
    )
    if course_id is not None:
        stmt = stmt.where(Course.id == course_id)

    rows = db.session.execute(stmt).all()
    items = []
    for point, document, course, mastery in rows:
        score = float(mastery.mastery_score) if mastery else 0.5
        attempts = int(mastery.attempts or 0) if mastery else 0
        if attempts == 0:
            reason = "还没有练习记录，建议先做一组基础题。"
        elif mastery.last_result == "wrong":
            reason = "最近一次答错，建议先复习原文，再重做相关题目。"
        elif score < 0.5:
            reason = "近期答题正确率偏低，建议优先巩固这个知识点。"
        elif mastery.last_rating == "again":
            reason = "上次自评为“再学一次”，建议重新复习。"
        else:
            reason = "继续间隔复习，巩固已学内容。"

        items.append({
            "knowledge_point_id": point.id,
            "document_id": document.id,
            "document_name": document.filename,
            "course_id": course.id,
            "course_name": course.name,
            "title": point.title,
            "summary": point.summary,
            "page_start": point.page_start,
            "page_end": point.page_end,
            "file_format": document.file_format,
            "mastery_score": round(score, 4),
            "attempts": attempts,
            "correct_count": int(mastery.correct_count or 0) if mastery else 0,
            "last_result": mastery.last_result if mastery else None,
            "last_rating": mastery.last_rating if mastery else None,
            "last_studied_at": (
                utc_iso(mastery.last_studied_at)
                if mastery and mastery.last_studied_at else None
            ),
            "reason": reason,
            "_sort": (
                attempts > 0,
                score,
                mastery.last_studied_at if mastery and mastery.last_studied_at else utcnow(),
                point.id,
            ),
        })

    items.sort(key=lambda item: item["_sort"])
    for item in items:
        item.pop("_sort")
    return items[:max(1, min(int(limit), 10))]
