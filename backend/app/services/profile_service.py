from datetime import datetime, time, timedelta

from sqlalchemy import case, func, select

from app import db
from app.models import (
    AnswerRecord,
    Checkin,
    Course,
    Document,
    FlashcardReview,
    KnowledgePoint,
    ReviewTask,
    StudyNote,
    UserPreference,
    utc_now,
)


def get_daily_goal_minutes(user_id):
    preference = db.session.get(UserPreference, user_id)
    return preference.daily_goal_minutes if preference else 15


def build_profile(user):
    now = utc_now()
    today = now.date()
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)

    answer_count, correct_count = db.session.execute(
        select(
            func.count(AnswerRecord.id),
            func.coalesce(
                func.sum(case((AnswerRecord.is_correct.is_(True), 1), else_=0)),
                0,
            ),
        ).where(AnswerRecord.user_id == user.id)
    ).one()
    flashcard_count, recalled_count = db.session.execute(
        select(
            func.count(FlashcardReview.id),
            func.coalesce(
                func.sum(case((FlashcardReview.recalled.is_(True), 1), else_=0)),
                0,
            ),
        ).where(FlashcardReview.user_id == user.id)
    ).one()
    course_count = db.session.scalar(
        select(func.count(Course.id)).where(
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
        )
    )
    today_flashcard_count = db.session.scalar(
        select(func.count(FlashcardReview.id)).where(
            FlashcardReview.user_id == user.id,
            FlashcardReview.reviewed_at >= today_start,
            FlashcardReview.reviewed_at < tomorrow_start,
        )
    )
    document_count = db.session.scalar(
        select(func.count(Document.id))
        .join(Course)
        .where(
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
    )
    note_count = db.session.scalar(
        select(func.count(StudyNote.id)).where(
            StudyNote.user_id == user.id,
            StudyNote.deleted_at.is_(None),
        )
    )
    due_review_count = db.session.scalar(
        select(func.count(ReviewTask.id))
        .join(
            KnowledgePoint,
            ReviewTask.knowledge_point_id == KnowledgePoint.id,
        )
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            ReviewTask.user_id == user.id,
            ReviewTask.due_at <= now,
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
    )
    today_answer_count = db.session.scalar(
        select(func.count(AnswerRecord.id)).where(
            AnswerRecord.user_id == user.id,
            AnswerRecord.answered_at >= today_start,
            AnswerRecord.answered_at < tomorrow_start,
        )
    )
    answer_dates = db.session.scalars(
        select(func.date(AnswerRecord.answered_at))
        .where(
            AnswerRecord.user_id == user.id,
            AnswerRecord.answered_at >= now - timedelta(days=366),
        )
        .distinct()
    ).all()
    active_date_set = {
        value.isoformat() if hasattr(value, "isoformat") else str(value)[:10]
        for value in answer_dates
    }
    flashcard_dates = db.session.scalars(
        select(func.date(FlashcardReview.reviewed_at))
        .where(
            FlashcardReview.user_id == user.id,
            FlashcardReview.reviewed_at >= now - timedelta(days=366),
        )
        .distinct()
    ).all()
    active_date_set.update(
        value.isoformat() if hasattr(value, "isoformat") else str(value)[:10]
        for value in flashcard_dates
    )
    checkin_dates = db.session.scalars(
        select(Checkin.checkin_date).where(Checkin.user_id == user.id)
    ).all()
    checkin_date_set = {value.isoformat() for value in checkin_dates}
    streak_date = (
        today
        if today.isoformat() in checkin_date_set
        else today - timedelta(days=1)
    )
    streak = 0
    while streak_date.isoformat() in checkin_date_set:
        streak += 1
        streak_date -= timedelta(days=1)

    return {
        "id": user.id,
        "nickname": user.nickname,
        "created_at": user.created_at.isoformat(),
        "preferences": {"daily_goal_minutes": get_daily_goal_minutes(user.id)},
        "stats": {
            "course_count": course_count,
            "document_count": document_count,
            "note_count": note_count,
            "answered_question_count": answer_count,
            "flashcard_review_count": flashcard_count,
            "flashcard_recall_rate": (
                round(recalled_count / flashcard_count, 3)
                if flashcard_count
                else None
            ),
            "correct_rate": (
                round(correct_count / answer_count, 3) if answer_count else None
            ),
            "active_days": len(active_date_set),
            "current_streak": streak,
            "checkin_days": len(checkin_date_set),
            "today_answer_count": today_answer_count,
            "today_flashcard_review_count": today_flashcard_count,
            "checked_in_today": today.isoformat() in checkin_date_set,
            "due_review_count": due_review_count,
        },
    }


def build_weekly_report(user_id):
    today = utc_now().date()
    first_day = today - timedelta(days=6)
    counts = db.session.execute(
        select(
            func.date(AnswerRecord.answered_at).label("activity_date"),
            func.count(AnswerRecord.id).label("answer_count"),
            func.coalesce(
                func.sum(case((AnswerRecord.is_correct.is_(True), 1), else_=0)),
                0,
            ).label("correct_count"),
        )
        .where(
            AnswerRecord.user_id == user_id,
            AnswerRecord.answered_at
            >= datetime.combine(first_day, time.min),
        )
        .group_by(func.date(AnswerRecord.answered_at))
    ).all()
    checkin_dates = {
        value.isoformat()
        for value in db.session.scalars(
            select(Checkin.checkin_date).where(
                Checkin.user_id == user_id,
                Checkin.checkin_date >= first_day,
                Checkin.checkin_date <= today,
            )
        ).all()
    }
    by_day = {}
    for row in counts:
        day_key = (
            row.activity_date.isoformat()
            if hasattr(row.activity_date, "isoformat")
            else str(row.activity_date)[:10]
        )
        by_day[day_key] = row
    daily = []
    total_correct = 0
    for offset in range(7):
        day = first_day + timedelta(days=offset)
        row = by_day.get(day.isoformat())
        answer_count = row.answer_count if row else 0
        correct_count = row.correct_count if row else 0
        total_correct += correct_count
        daily.append(
            {
                "date": day.isoformat(),
                "answer_count": answer_count,
                "correct_rate": (
                    round(correct_count / answer_count, 3)
                    if answer_count
                    else None
                ),
                "checked_in": day.isoformat() in checkin_dates,
            }
        )

    total_answers = sum(day["answer_count"] for day in daily)
    return {
        "period_start": first_day.isoformat(),
        "period_end": today.isoformat(),
        "total_answers": total_answers,
        "correct_rate": (
            round(total_correct / total_answers, 3) if total_answers else None
        ),
        "active_days": sum(day["answer_count"] > 0 for day in daily),
        "checkin_days": sum(day["checked_in"] for day in daily),
        "daily": daily,
    }
