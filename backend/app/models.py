"""ORM 模型。

字段严格对应 TechDesign.md 第 5 节，并按已确认决策补充：
- documents.summary、knowledge_points.summary（AI 生成摘要）；
- answer_records.removed_at（错题本移除，属实现补充）；
- checkins 表（每日打卡，spec 3 个人中心需要）。
"""

from datetime import datetime, timezone

from .extensions import db

# SQLite 不支持 BIGINT 自增主键，按方言降级为 INTEGER
BigIntPK = db.BigInteger().with_variant(db.Integer, "sqlite")


def utcnow() -> datetime:
    """统一存储不带时区的 UTC 时间，避免 MySQL 与 SQLite 行为差异。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    """创建/更新时间。"""

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class User(TimestampMixin, db.Model):
    """用户：openid 为微信唯一标识，测试登录时可为空。"""

    __tablename__ = "users"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    openid = db.Column(db.String(64), unique=True, nullable=True, comment="微信 openid")
    nickname = db.Column(db.String(100), nullable=False, default="同学")
    avatar_url = db.Column(db.String(500), nullable=True)

    courses = db.relationship("Course", back_populates="user", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "nickname": self.nickname,
            "avatar_url": self.avatar_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Course(TimestampMixin, db.Model):
    """课程：软删除，删除后不再出现在列表与详情中。"""

    __tablename__ = "courses"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)

    user = db.relationship("User", back_populates="courses")
    documents = db.relationship("Document", back_populates="course", lazy="dynamic")

    def to_dict(self, document_count: int = 0) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "document_count": document_count,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Document(TimestampMixin, db.Model):
    """文档：保存文件路径而非二进制；status 为约定枚举。"""

    __tablename__ = "documents"

    # 约定的四种状态（spec 5 / AGENTS）
    STATUS_UPLOADED = "uploaded"
    STATUS_PARSING = "parsing"
    STATUS_PARSED = "parsed"
    STATUS_FAILED = "failed"
    STATUSES = (STATUS_UPLOADED, STATUS_PARSING, STATUS_PARSED, STATUS_FAILED)

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    course_id = db.Column(BigIntPK, db.ForeignKey("courses.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False, comment="用户原始文件名，仅用于展示")
    file_path = db.Column(db.String(500), nullable=False, comment="UUID 文件名，禁止用原始名落盘")
    file_size = db.Column(db.BigInteger, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=STATUS_UPLOADED, index=True)
    page_count = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True, comment="文档摘要（AI 生成）")
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)

    course = db.relationship("Course", back_populates="documents")
    knowledge_points = db.relationship(
        "KnowledgePoint", back_populates="document", lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self, with_knowledge: bool = False) -> dict:
        data = {
            "id": self.id,
            "course_id": self.course_id,
            "filename": self.filename,
            "file_size": self.file_size,
            "status": self.status,
            "page_count": self.page_count,
            "summary": self.summary,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if with_knowledge:
            data["knowledge_points"] = [kp.to_dict() for kp in self.knowledge_points]
        return data


class KnowledgePoint(TimestampMixin, db.Model):
    """知识点：必须带原文页码范围（AGENTS 工作原则 5）。"""

    __tablename__ = "knowledge_points"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    document_id = db.Column(BigIntPK, db.ForeignKey("documents.id"), nullable=False, index=True)
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text, nullable=True, comment="知识点摘要（AI 生成）")
    page_start = db.Column(db.Integer, nullable=False, default=1)
    page_end = db.Column(db.Integer, nullable=False, default=1)
    section_title = db.Column(db.String(255), nullable=True)

    document = db.relationship("Document", back_populates="knowledge_points")
    questions = db.relationship(
        "Question", back_populates="knowledge_point", lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self, favorited: bool = False) -> dict:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "title": self.title,
            "summary": self.summary,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "section_title": self.section_title,
            "favorited": favorited,
        }


class Question(TimestampMixin, db.Model):
    """题目：四种题型，options 以 JSON 存储（AGENTS 数据库规范）。"""

    __tablename__ = "questions"

    TYPES = ("single", "multiple", "boolean", "fill")
    DIFFICULTIES = ("easy", "medium", "hard")

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    question_type = db.Column(db.String(20), nullable=False, index=True)
    difficulty = db.Column(db.String(10), nullable=False, default="medium")
    question_text = db.Column(db.Text, nullable=False)
    options = db.Column("options_json", db.JSON, nullable=True)
    answer_text = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=True)

    knowledge_point = db.relationship("KnowledgePoint", back_populates="questions")

    def to_dict(self, with_answer: bool = False) -> dict:
        """默认不下发答案，避免练习页直接暴露正确选项。"""
        data = {
            "id": self.id,
            "knowledge_point_id": self.knowledge_point_id,
            "question_type": self.question_type,
            "difficulty": self.difficulty,
            "question_text": self.question_text,
            "options": self.options or [],
        }
        if with_answer:
            data["answer_text"] = self.answer_text
            data["explanation"] = self.explanation
        return data


class AnswerRecord(db.Model):
    """答题记录：错题本通过 is_correct=False 且 removed_at 为空筛出。"""

    __tablename__ = "answer_records"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    question_id = db.Column(BigIntPK, db.ForeignKey("questions.id"), nullable=False, index=True)
    user_answer = db.Column(db.Text, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False, default=False, index=True)
    answered_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    removed_at = db.Column(db.DateTime, nullable=True, comment="错题移除时间（实现补充）")

    question = db.relationship("Question")


class ReviewTask(db.Model):
    """复习任务：简化 SM-2，间隔序列见 review_service.EBBINGHAUS_INTERVALS。"""

    __tablename__ = "review_tasks"

    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_SKIPPED = "skipped"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    due_at = db.Column(db.DateTime, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING, index=True)
    ease_factor = db.Column(db.Numeric(4, 2), nullable=False, default=2.5)
    review_count = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    knowledge_point = db.relationship("KnowledgePoint")

    def to_dict(self, overdue: bool = False) -> dict:
        kp = self.knowledge_point
        return {
            "id": self.id,
            "knowledge_point_id": self.knowledge_point_id,
            "title": kp.title if kp else "",
            "summary": kp.summary if kp else None,
            "page_start": kp.page_start if kp else None,
            "page_end": kp.page_end if kp else None,
            "due_at": self.due_at.isoformat() if self.due_at else None,
            "status": self.status,
            "review_count": self.review_count,
            "ease_factor": float(self.ease_factor or 2.5),
            "overdue": overdue,
        }


class Favorite(db.Model):
    """知识点收藏。"""

    __tablename__ = "favorites"
    __table_args__ = (db.UniqueConstraint("user_id", "knowledge_point_id", name="uq_fav_user_kp"),)

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    knowledge_point = db.relationship("KnowledgePoint")


class Checkin(db.Model):
    """每日打卡：同一用户同一天唯一。"""

    __tablename__ = "checkins"
    __table_args__ = (db.UniqueConstraint("user_id", "checkin_date", name="uq_checkin_user_date"),)

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    checkin_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
