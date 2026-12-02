"""学习统计与打卡服务。"""

from datetime import date, timedelta
from typing import List

from ..extensions import db
from ..models import (
    AnswerRecord, Checkin, Course, Document, Favorite, KnowledgePoint,
    PointLedger, ReviewTask, User, utcnow,
)
from . import points_service
from .review_service import today_tasks


def _checked_dates(user_id: int) -> List[date]:
    """按日期倒序返回打卡日期，用于计算连续天数。"""
    return list(db.session.execute(
        db.select(Checkin.checkin_date)
        .where(Checkin.user_id == user_id)
        .order_by(Checkin.checkin_date.desc())
    ).scalars().all())


def _streak(dates: List[date]) -> int:
    """连续打卡天数：从今天（或昨天）向前连续计数。"""
    if not dates:
        return 0
    today = utcnow().date()
    cursor = today if dates[0] == today else (today - timedelta(days=1))
    if dates[0] not in (today, today - timedelta(days=1)):
        return 0

    streak = 0
    for item in dates:
        if item == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif item < cursor:
            break
    return streak


def summary(user_id: int) -> dict:
    """首页与个人中心共用的统计汇总。"""
    today = utcnow().date()
    day_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    review = today_tasks(user_id)
    checked_dates = _checked_dates(user_id)
    checked_in = bool(checked_dates and checked_dates[0] == today)

    answered_today = db.session.execute(
        db.select(db.func.count(AnswerRecord.id)).where(
            AnswerRecord.user_id == user_id, AnswerRecord.answered_at >= day_start
        )
    ).scalar_one()

    total_answered = db.session.execute(
        db.select(db.func.count(AnswerRecord.id)).where(AnswerRecord.user_id == user_id)
    ).scalar_one()
    correct_answered = db.session.execute(
        db.select(db.func.count(AnswerRecord.id)).where(
            AnswerRecord.user_id == user_id, AnswerRecord.is_correct.is_(True)
        )
    ).scalar_one()

    favorite_count = db.session.execute(
        db.select(db.func.count(Favorite.id)).where(Favorite.user_id == user_id)
    ).scalar_one()

    user = db.session.get(User, user_id)
    today_points = db.session.execute(
        db.select(db.func.coalesce(db.func.sum(PointLedger.amount), 0)).where(
            PointLedger.user_id == user_id, PointLedger.created_at >= day_start
        )
    ).scalar_one()


    courses = db.session.execute(
        db.select(Course).where(Course.user_id == user_id, Course.deleted_at.is_(None))
    ).scalars().all()

    course_progress = []
    for course in courses:
        doc_ids = db.session.execute(
            db.select(Document.id).where(
                Document.course_id == course.id, Document.deleted_at.is_(None)
            )
        ).scalars().all()
        kp_count = 0
        if doc_ids:
            kp_count = db.session.execute(
                db.select(db.func.count(KnowledgePoint.id)).where(
                    KnowledgePoint.document_id.in_(doc_ids)
                )
            ).scalar_one()
        course_progress.append({
            "course_id": course.id,
            "name": course.name,
            "document_count": len(doc_ids),
            "knowledge_count": kp_count,
        })

    return {
        "today_review_count": review["total"],
        "overdue_count": len(review["overdue"]),
        "checked_in_today": checked_in,
        "study_days": len(checked_dates),
        "streak_days": _streak(checked_dates),
        "answered_today": int(answered_today or 0),
        "total_answered": int(total_answered or 0),
        "correct_rate": round(correct_answered / total_answered, 3) if total_answered else 0.0,
        "favorite_count": int(favorite_count or 0),
        "points": int((user.points if user else 0) or 0),
        "today_points": int(today_points or 0),
        "courses": course_progress,
    }


def checkin(user_id: int) -> dict:
    """每日打卡：同一天重复调用幂等，且只在首次打卡时加分。"""
    today = utcnow().date()
    exists = db.session.execute(
        db.select(Checkin).where(Checkin.user_id == user_id, Checkin.checkin_date == today)
    ).scalar_one_or_none()
    created = exists is None

    if created:
        db.session.add(Checkin(user_id=user_id, checkin_date=today))
        db.session.commit()

    points = points_service.award(
        user_id, points_service.REASON_CHECKIN, today.isoformat()
    ) if created else None
    user = db.session.get(User, user_id)

    dates = _checked_dates(user_id)
    return {
        "checked_in_today": True,
        "already_checked_in": not created,
        "checkin_date": today.isoformat(),
        "streak_days": _streak(dates),
        "study_days": len(dates),
        "points_earned": int(points["amount"]) if points else 0,
        "points_total": int(points["points_total"]) if points else int((user.points if user else 0) or 0),
        "reason_label": points["reason_label"] if points else points_service.REASON_LABELS[points_service.REASON_CHECKIN],
    }
