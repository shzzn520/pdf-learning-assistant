from sqlalchemy import func, select

from app import db
from app.models import (
    AnswerRecord,
    Course,
    Document,
    Flashcard,
    FlashcardReview,
    KnowledgePoint,
    Question,
    ReviewTask,
    StudySession,
    User,
    utc_now,
)
from app.services.profile_service import build_profile, get_daily_goal_minutes
from app.services.study_plan_service import build_daily_plan


def build_dashboard(user: User):
    profile = build_profile(user)
    daily_goal = get_daily_goal_minutes(user.id)
    plan = build_daily_plan(user.id, daily_goal)
    due_reviews = db.session.execute(
        select(ReviewTask, KnowledgePoint)
        .join(KnowledgePoint)
        .join(Document)
        .join(Course)
        .where(
            ReviewTask.user_id == user.id,
            ReviewTask.due_at <= utc_now(),
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .order_by(ReviewTask.due_at, ReviewTask.id)
        .limit(5)
    ).all()
    active_session = db.session.execute(
        select(StudySession, KnowledgePoint)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            StudySession.user_id == user.id,
            StudySession.status == "active",
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
        .order_by(StudySession.created_at.desc(), StudySession.id.desc())
        .limit(1)
    ).first()

    resumable = None
    if active_session:
        session, point = active_session
        if session.session_type == "flashcard":
            total = db.session.scalar(
                select(func.count(Flashcard.id)).where(
                    Flashcard.study_session_id == session.id
                )
            )
            completed = db.session.scalar(
                select(func.count(FlashcardReview.id)).where(
                    FlashcardReview.study_session_id == session.id,
                    FlashcardReview.user_id == user.id,
                )
            )
        else:
            total = db.session.scalar(
                select(func.count(Question.id)).where(
                    Question.study_session_id == session.id
                )
            )
            completed = db.session.scalar(
                select(func.count(AnswerRecord.id)).where(
                    AnswerRecord.study_session_id == session.id,
                    AnswerRecord.user_id == user.id,
                )
            )
        resumable = {
            "study_session_id": session.id,
            "session_type": session.session_type,
            "knowledge_point_id": point.id,
            "knowledge_point_title": point.title,
            "completed_items": completed,
            "total_items": total,
        }

    return {
        "profile": profile,
        "today_plan": plan,
        "due_reviews": [
            {
                "id": task.id,
                "knowledge_point_id": point.id,
                "title": point.title,
                "page_start": point.page_start,
                "page_end": point.page_end,
                "due_at": task.due_at.isoformat(),
            }
            for task, point in due_reviews
        ],
        "resumable_session": resumable,
    }
