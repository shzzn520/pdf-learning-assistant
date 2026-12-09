"""学习统计与打卡服务。"""

from datetime import date, datetime, time, timedelta
from typing import List, Optional

from ..extensions import db
from ..models import (
    AnswerRecord, Checkin, Course, Document, Favorite, FocusSession,
    KnowledgePoint, PointLedger, Question, ReviewTask, User, utcnow,
)
from . import mastery_service, points_service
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
        "recommendations": mastery_service.recommendations(user_id),
    }


def checkin_dates(user_id: int) -> dict:
    """日历视图数据：已打卡（已学习）日期、累计天数与连续天数。"""
    dates = _checked_dates(user_id)
    return {
        "dates": [item.isoformat() for item in dates],
        "total": len(dates),
        "streak_days": _streak(dates),
    }


def answer_details(user_id: int, day: Optional[str] = None) -> dict:
    """指定日期的答题明细（默认今天），供「今日答题」统计卡跳转的详情页使用。"""
    try:
        target = date.fromisoformat(day) if day else utcnow().date()
    except (TypeError, ValueError):
        target = utcnow().date()
    start_at = datetime.combine(target, time.min)
    end_at = start_at + timedelta(days=1)

    # 一次 join 取出展示所需字段，避免逐条查询题目/知识点/课程（N+1）。
    rows = db.session.execute(
        db.select(
            AnswerRecord.id,
            AnswerRecord.answered_at,
            AnswerRecord.is_correct,
            AnswerRecord.user_answer,
            Question.question_text,
            KnowledgePoint.title,
            Course.name,
        )
        .join(Question, Question.id == AnswerRecord.question_id)
        .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .join(Course, Course.id == Document.course_id)
        .where(
            AnswerRecord.user_id == user_id,
            AnswerRecord.answered_at >= start_at,
            AnswerRecord.answered_at < end_at,
        )
        .order_by(AnswerRecord.answered_at.desc())
    ).all()

    items = [
        {
            "id": int(row.id),
            "answered_at": row.answered_at.isoformat() if row.answered_at else None,
            "is_correct": bool(row.is_correct),
            "user_answer": row.user_answer,
            "question_text": row.question_text,
            "knowledge_title": row.title,
            "course_name": row.name,
        }
        for row in rows
    ]
    correct = sum(1 for item in items if item["is_correct"])
    return {
        "date": target.isoformat(),
        "total": len(items),
        "correct": correct,
        "correct_rate": round(correct / len(items), 3) if items else 0.0,
        "items": items,
    }


def accuracy_detail(user_id: int) -> dict:
    """总正确率详情：整体、按课程、按知识点的正确率聚合（本地统计）。"""
    rows = db.session.execute(
        db.select(
            Course.id.label("course_id"),
            Course.name.label("course_name"),
            KnowledgePoint.id.label("kp_id"),
            KnowledgePoint.title.label("kp_title"),
            AnswerRecord.is_correct,
        )
        .join(Question, Question.id == AnswerRecord.question_id)
        .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .join(Course, Course.id == Document.course_id)
        .where(AnswerRecord.user_id == user_id)
    ).all()

    total = len(rows)
    correct = sum(1 for row in rows if row.is_correct)

    def _aggregate(key) -> List[dict]:
        buckets: dict = {}
        for row in rows:
            bucket = buckets.setdefault(key(row), {"answered": 0, "correct": 0})
            bucket["answered"] += 1
            bucket["correct"] += int(bool(row.is_correct))
        result = []
        for ident, value in buckets.items():
            answered = value["answered"]
            result.append({
                "id": ident[0],
                "name": ident[1],
                "answered": answered,
                "correct": value["correct"],
                "correct_rate": round(value["correct"] / answered, 3) if answered else 0.0,
            })
        return sorted(result, key=lambda item: item["answered"], reverse=True)

    return {
        "total": total,
        "correct": correct,
        "correct_rate": round(correct / total, 3) if total else 0.0,
        "by_course": _aggregate(lambda row: (row.course_id, row.course_name)),
        "by_knowledge": _aggregate(lambda row: (row.kp_id, row.kp_title))[:10],
    }


def report(user_id: int, days: int = 7) -> dict:
    """阶段学情报告：按天聚合答题与复习，按知识点统计薄弱项。

    只做聚合与本地统计，不涉及云端个性化推荐（PRD 红线）。
    """
    days = max(1, min(int(days or 7), 90))
    today = utcnow().date()
    start_date = today - timedelta(days=days - 1)
    start_at = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)

    # 按天聚合答题量/正确量（一次 group by，避免逐日查询）
    daily_rows = db.session.execute(
        db.select(
            db.func.date(AnswerRecord.answered_at).label("day"),
            db.func.count(AnswerRecord.id).label("answered"),
            db.func.sum(db.cast(AnswerRecord.is_correct, db.Integer)).label("correct"),
        )
        .where(AnswerRecord.user_id == user_id, AnswerRecord.answered_at >= start_at)
        .group_by(db.func.date(AnswerRecord.answered_at))
        .order_by(db.func.date(AnswerRecord.answered_at))
    ).all()
    daily_map = {row.day: row for row in daily_rows}

    trend = []
    for offset in range(days):
        day = (start_date + timedelta(days=offset)).isoformat()
        row = daily_map.get(day)
        answered = int(row.answered) if row else 0
        correct = int(row.correct or 0) if row else 0
        trend.append({
            "date": day,
            "answered": answered,
            "correct": correct,
            "correct_rate": round(correct / answered, 3) if answered else 0.0,
        })

    # 薄弱知识点 Top5：一次 join + group by，避免逐条 N+1 查询
    weak_rows = db.session.execute(
        db.select(
            Question.knowledge_point_id.label("kp_id"),
            KnowledgePoint.title.label("title"),
            db.func.count(AnswerRecord.id).label("answered"),
            db.func.sum(db.cast(AnswerRecord.is_correct, db.Integer)).label("correct"),
        )
        .join(Question, Question.id == AnswerRecord.question_id)
        .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .where(AnswerRecord.user_id == user_id, AnswerRecord.answered_at >= start_at)
        .group_by(Question.knowledge_point_id, KnowledgePoint.title)
        .order_by(db.func.count(AnswerRecord.id).desc())
        .limit(5)
    ).all()

    weak_points = []
    for row in weak_rows:
        answered = int(row.answered or 0)
        correct = int(row.correct or 0)
        weak_points.append({
            "knowledge_point_id": int(row.kp_id),
            "title": row.title,
            "wrong_count": answered - correct,
            "answered": answered,
            "correct_rate": round(correct / answered, 3) if answered else 0.0,
        })

    review_rows = db.session.execute(
        db.select(ReviewTask.status, db.func.count(ReviewTask.id))
        .where(ReviewTask.user_id == user_id, ReviewTask.created_at >= start_at)
        .group_by(ReviewTask.status)
    ).all()
    review_counts = {status: int(count) for status, count in review_rows}
    review_total = sum(review_counts.values())

    focus_seconds = int(db.session.execute(
        db.select(db.func.coalesce(db.func.sum(FocusSession.duration_seconds), 0))
        .where(
            FocusSession.user_id == user_id,
            FocusSession.status == FocusSession.STATUS_COMPLETED,
            FocusSession.started_at >= start_at,
        )
    ).scalar_one() or 0)

    checkin_days = int(db.session.execute(
        db.select(db.func.count(Checkin.id))
        .where(Checkin.user_id == user_id, Checkin.checkin_date >= start_date)
    ).scalar_one() or 0)

    answered_total = sum(item["answered"] for item in trend)
    correct_total = sum(item["correct"] for item in trend)
    return {
        "days": days,
        "range": {"start": start_date.isoformat(), "end": today.isoformat()},
        "total_answered": answered_total,
        "total_correct": correct_total,
        "correct_rate": round(correct_total / answered_total, 3) if answered_total else 0.0,
        "daily": trend,
        "weak_points": weak_points,
        "review": {
            "total": review_total,
            "completed": review_counts.get(ReviewTask.STATUS_COMPLETED, 0),
            "pending": review_counts.get(ReviewTask.STATUS_PENDING, 0),
            "skipped": review_counts.get(ReviewTask.STATUS_SKIPPED, 0),
            "completion_rate": round(
                review_counts.get(ReviewTask.STATUS_COMPLETED, 0) / review_total, 3
            ) if review_total else 0.0,
        },
        "focus_minutes": round(focus_seconds / 60, 1),
        "checkin_days": checkin_days,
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
