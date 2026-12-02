from datetime import datetime, timezone

from sqlalchemy import UniqueConstraint

from app import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    courses = db.relationship("Course", back_populates="user")


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True
    )
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )
    deleted_at = db.Column(db.DateTime)
    user = db.relationship("User", back_populates="courses")
    documents = db.relationship("Document", back_populates="course")


class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("course.id"), nullable=False, index=True
    )
    filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(1000), nullable=False)
    file_size = db.Column(db.BigInteger, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="uploaded")
    page_count = db.Column(db.Integer)
    error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    deleted_at = db.Column(db.DateTime)
    course = db.relationship("Course", back_populates="documents")
    knowledge_points = db.relationship(
        "KnowledgePoint", back_populates="document"
    )


class KnowledgePoint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(
        db.Integer, db.ForeignKey("document.id"), nullable=False, index=True
    )
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)
    page_start = db.Column(db.Integer, nullable=False)
    page_end = db.Column(db.Integer, nullable=False)
    document = db.relationship("Document", back_populates="knowledge_points")


class StudySession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        db.Integer, db.ForeignKey("knowledge_point.id"), nullable=False, index=True
    )
    session_type = db.Column(
        db.String(20), nullable=False, default="quiz", server_default="quiz"
    )
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    completed_at = db.Column(db.DateTime)


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    study_session_id = db.Column(
        db.Integer, db.ForeignKey("study_session.id"), nullable=False, index=True
    )
    question_type = db.Column(db.String(20), nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON)
    answer_text = db.Column(db.JSON, nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    page_start = db.Column(db.Integer, nullable=False)
    page_end = db.Column(db.Integer, nullable=False)


class AnswerRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    study_session_id = db.Column(
        db.Integer, db.ForeignKey("study_session.id"), nullable=False, index=True
    )
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    user_answer = db.Column(db.JSON, nullable=False)
    confidence = db.Column(db.Integer, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    answered_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_user_question_answer"),
    )


class ReviewTask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        db.Integer, db.ForeignKey("knowledge_point.id"), nullable=False, index=True
    )
    due_at = db.Column(db.DateTime, nullable=False, index=True)
    interval_days = db.Column(db.Integer, nullable=False, default=0)
    repetitions = db.Column(db.Integer, nullable=False, default=0)
    ease_factor = db.Column(db.Float, nullable=False, default=2.5)
    last_quality = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_now, onupdate=utc_now)
    __table_args__ = (
        UniqueConstraint(
            "user_id", "knowledge_point_id", name="uq_user_knowledge_review"
        ),
    )


class UserPreference(db.Model):
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), primary_key=True
    )
    daily_goal_minutes = db.Column(db.Integer, nullable=False, default=15)


class StudyNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        db.Integer,
        db.ForeignKey("knowledge_point.id"),
        nullable=True,
        index=True,
    )
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )
    deleted_at = db.Column(db.DateTime)


class Checkin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    checkin_date = db.Column(
        db.Date, nullable=False, default=lambda: utc_now().date()
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    __table_args__ = (
        UniqueConstraint("user_id", "checkin_date", name="uq_user_checkin_date"),
    )


class Flashcard(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    study_session_id = db.Column(
        db.Integer, db.ForeignKey("study_session.id"), nullable=False, index=True
    )
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    page_start = db.Column(db.Integer, nullable=False)
    page_end = db.Column(db.Integer, nullable=False)


class FlashcardReview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    study_session_id = db.Column(
        db.Integer, db.ForeignKey("study_session.id"), nullable=False, index=True
    )
    flashcard_id = db.Column(
        db.Integer, db.ForeignKey("flashcard.id"), nullable=False
    )
    recalled = db.Column(db.Boolean, nullable=False)
    confidence = db.Column(db.Integer, nullable=False)
    reviewed_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    __table_args__ = (
        UniqueConstraint("user_id", "flashcard_id", name="uq_user_flashcard_review"),
    )
