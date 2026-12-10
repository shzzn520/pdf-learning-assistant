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
    """用户：openid 为微信唯一标识，测试登录时可为空。

    账号密码登录：以 nickname 作为登录标识（历史账号无需迁移即可登录），
    password_hash 用 werkzeug 的 scrypt 哈希存储，绝不明文。
    """

    __tablename__ = "users"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    openid = db.Column(db.String(64), unique=True, nullable=True, comment="微信 openid")
    nickname = db.Column(db.String(100), nullable=False, default="同学",
                         comment="展示昵称，同时作为账号登录标识")
    password_hash = db.Column(db.String(255), nullable=True, comment="登录密码哈希，绝不明文存储")
    avatar_url = db.Column(db.String(500), nullable=True)
    # 统一积分余额：打卡、复习完成、专注等行为的累计积分（流水见 point_ledgers）
    points = db.Column(db.Integer, nullable=False, default=0, index=True)

    courses = db.relationship("Course", back_populates="user", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "nickname": self.nickname,
            "avatar_url": self.avatar_url,
            "points": int(self.points or 0),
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
    file_format = db.Column(db.String(10), nullable=False, default="pdf", index=True,
                            comment="来源格式 pdf/docx/md/text/image；page_count 的含义随格式而定")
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
            "file_format": self.file_format,
            "summary": self.summary,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if with_knowledge:
            data["knowledge_points"] = [kp.to_dict() for kp in self.knowledge_points]
        return data


class ParseJob(TimestampMixin, db.Model):
    """持久化的文档解析任务，供应用内或独立 worker 领取。"""

    __tablename__ = "parse_jobs"

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    document_id = db.Column(
        BigIntPK, db.ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    status = db.Column(db.String(20), nullable=False, default=STATUS_QUEUED, index=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=3)
    next_attempt_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    lease_until = db.Column(db.DateTime, nullable=True, index=True)
    last_error = db.Column(db.String(500), nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    document = db.relationship("Document")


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
    embedding = db.relationship(
        "KnowledgeEmbedding", back_populates="knowledge_point",
        cascade="all, delete-orphan", uselist=False,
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


class KnowledgeEmbedding(db.Model):
    """知识点的可选语义向量；未配置 embedding 服务时仍可用关键词检索。"""

    __tablename__ = "knowledge_embeddings"
    __table_args__ = (
        db.UniqueConstraint("knowledge_point_id", name="uq_embedding_knowledge_point"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    knowledge_point_id = db.Column(
        BigIntPK,
        db.ForeignKey("knowledge_points.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model = db.Column(db.String(120), nullable=False)
    vector = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    knowledge_point = db.relationship("KnowledgePoint", back_populates="embedding")


class KnowledgeMastery(TimestampMixin, db.Model):
    """按用户与知识点记录可解释的掌握证据。"""

    __tablename__ = "knowledge_mastery"
    __table_args__ = (
        db.UniqueConstraint("user_id", "knowledge_point_id", name="uq_mastery_user_knowledge"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    attempts = db.Column(db.Integer, nullable=False, default=0)
    correct_count = db.Column(db.Integer, nullable=False, default=0)
    mastery_score = db.Column(db.Float, nullable=False, default=0.5)
    last_rating = db.Column(db.String(10), nullable=True)
    last_result = db.Column(db.String(10), nullable=True)
    last_studied_at = db.Column(db.DateTime, nullable=True, index=True)

    user = db.relationship("User")
    knowledge_point = db.relationship("KnowledgePoint")


class ExamQuestion(TimestampMixin, db.Model):
    """真题题库条目：与知识点解耦，通过 ExamQuestionTag 关联。

    设计要点：
    - 真题可服务多个课程/知识点，因此不直接挂在 knowledge_point 下；
    - fingerprint 用「考试+年份+卷别+题号+题干」哈希去重，支持重复导入幂等；
    - license_note 记录来源许可证，前端与文档据此标注，避免误分发。
    """

    __tablename__ = "exam_questions"

    EXAM_TYPES = ("kaoyan", "guokao", "shengkao", "sample")

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    exam_type = db.Column(db.String(30), nullable=False, index=True)
    subject = db.Column(db.String(50), nullable=False, default="")
    year = db.Column(db.Integer, nullable=True, index=True)
    region = db.Column(db.String(50), nullable=True)
    paper = db.Column(db.String(100), nullable=True)
    question_no = db.Column(db.String(30), nullable=True)
    question_type = db.Column(db.String(20), nullable=False, index=True)
    difficulty = db.Column(db.String(10), nullable=False, default="medium")
    question_text = db.Column(db.Text, nullable=False)
    options = db.Column("options_json", db.JSON, nullable=True)
    answer_text = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    license_note = db.Column(db.String(120), nullable=True)
    verified = db.Column(db.Boolean, nullable=False, default=False)
    fingerprint = db.Column(db.String(64), nullable=False, unique=True, index=True)

    def source_label(self) -> str:
        """给前端展示的来源标签，如「2023 · 考研数学一 · 第 5 题」。"""
        parts = []
        if self.year:
            parts.append(str(self.year))
        if self.exam_type == "kaoyan":
            parts.append(f"考研{self.subject or '数学'}")
        elif self.exam_type == "guokao":
            parts.append("国考行测")
        elif self.exam_type == "shengkao":
            parts.append(f"{(self.region or '')}省考行测".strip())
        elif self.exam_type == "sample":
            parts.append("题库示例")
        # 卷别与考试名重复时（如 paper=考研数学一）不重复展示
        if self.paper and self.paper not in parts:
            parts.append(self.paper)
        if self.question_no:
            parts.append(f"第 {self.question_no} 题")
        return " · ".join(parts) or "真题"

    def to_source_dict(self) -> dict:
        return {
            "exam_type": self.exam_type,
            "subject": self.subject,
            "year": self.year,
            "region": self.region,
            "paper": self.paper,
            "question_no": self.question_no,
            "label": self.source_label(),
            "license": self.license_note,
            "verified": bool(self.verified),
        }


class ExamQuestionTag(db.Model):
    """真题 ↔ 知识点标签：confidence 支持后续做相关性排序。"""

    __tablename__ = "exam_question_tags"
    __table_args__ = (
        db.UniqueConstraint(
            "exam_question_id", "knowledge_point_id", name="uq_exam_tag_kp",
        ),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    exam_question_id = db.Column(
        BigIntPK, db.ForeignKey("exam_questions.id"), nullable=False, index=True
    )
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    confidence = db.Column(db.Float, nullable=False, default=1.0)
    tagged_by = db.Column(db.String(20), nullable=False, default="manual")


class Question(TimestampMixin, db.Model):
    """题目：四种题型，options 以 JSON 存储（AGENTS 数据库规范）。

    source_type 区分来源：ai（模型生成）/ exam（真题题库落库）。
    """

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
    source_type = db.Column(db.String(10), nullable=False, default="ai", index=True)
    exam_question_id = db.Column(
        BigIntPK, db.ForeignKey("exam_questions.id"), nullable=True, index=True
    )

    knowledge_point = db.relationship("KnowledgePoint", back_populates="questions")
    exam_question = db.relationship("ExamQuestion")

    def to_dict(self, with_answer: bool = False) -> dict:
        """默认不下发答案，避免练习页直接暴露正确选项。"""
        data = {
            "id": self.id,
            "knowledge_point_id": self.knowledge_point_id,
            "question_type": self.question_type,
            "difficulty": self.difficulty,
            "question_text": self.question_text,
            "options": self.options or [],
            "source_type": self.source_type or "ai",
        }
        # 真题才下发来源，避免 AI 题多出无意义字段
        if self.source_type == "exam" and self.exam_question is not None:
            data["source"] = self.exam_question.to_source_dict()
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
        doc = kp.document if kp else None
        return {
            "id": self.id,
            "knowledge_point_id": self.knowledge_point_id,
            "title": kp.title if kp else "",
            "summary": kp.summary if kp else None,
            "page_start": kp.page_start if kp else None,
            "page_end": kp.page_end if kp else None,
            # 来源格式：前端据此把「页」显示为「节」（Word/Markdown）
            "file_format": doc.file_format if doc else None,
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


class Flashcard(db.Model):
    """知识点记忆卡片及个人间隔复习状态。"""

    __tablename__ = "flashcards"
    __table_args__ = (
        db.UniqueConstraint("user_id", "knowledge_point_id", name="uq_flashcard_user_kp"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    due_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    repetitions = db.Column(db.Integer, nullable=False, default=0)
    interval_days = db.Column(db.Integer, nullable=False, default=0)
    last_rating = db.Column(db.String(10), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    knowledge_point = db.relationship("KnowledgePoint")


class MockExam(db.Model):
    """限时模拟考。"""

    __tablename__ = "mock_exams"

    STATUS_IN_PROGRESS = "in_progress"
    STATUS_SUBMITTED = "submitted"
    STATUS_TIMED_OUT = "timed_out"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(BigIntPK, db.ForeignKey("courses.id"), nullable=False, index=True)
    duration_minutes = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default=STATUS_IN_PROGRESS, index=True)
    total_count = db.Column(db.Integer, nullable=False, default=0)
    correct_count = db.Column(db.Integer, nullable=False, default=0)
    score = db.Column(db.Integer, nullable=False, default=0)
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    items = db.relationship("MockExamItem", back_populates="exam", cascade="all, delete-orphan")


class MockExamItem(db.Model):
    """模拟考题目与用户答案。"""

    __tablename__ = "mock_exam_items"
    __table_args__ = (db.UniqueConstraint("exam_id", "question_id", name="uq_exam_question"),)

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    exam_id = db.Column(BigIntPK, db.ForeignKey("mock_exams.id"), nullable=False, index=True)
    question_id = db.Column(BigIntPK, db.ForeignKey("questions.id"), nullable=False, index=True)
    order_index = db.Column(db.Integer, nullable=False)
    user_answer = db.Column(db.Text, nullable=True)
    is_correct = db.Column(db.Boolean, nullable=True)

    exam = db.relationship("MockExam", back_populates="items")
    question = db.relationship("Question")


class TutorSession(db.Model):
    """围绕一个知识点的苏格拉底式辅导会话。"""

    __tablename__ = "tutor_sessions"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        BigIntPK, db.ForeignKey("knowledge_points.id"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class TutorMessage(db.Model):
    """辅导会话中的一条用户或助手消息。"""

    __tablename__ = "tutor_messages"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    session_id = db.Column(
        BigIntPK, db.ForeignKey("tutor_sessions.id"), nullable=False, index=True
    )
    role = db.Column(db.String(10), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class DocumentNote(db.Model):
    """用户在文档页码/章节位置保存的摘录与笔记。"""

    __tablename__ = "document_notes"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    document_id = db.Column(BigIntPK, db.ForeignKey("documents.id"), nullable=False, index=True)
    page_start = db.Column(db.Integer, nullable=False, default=1)
    page_end = db.Column(db.Integer, nullable=False, default=1)
    quote = db.Column(db.Text, nullable=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class FocusSession(db.Model):
    """个人专注计时记录与积分。"""

    __tablename__ = "focus_sessions"

    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_STOPPED = "stopped"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    planned_minutes = db.Column(db.Integer, nullable=False)
    duration_seconds = db.Column(db.Integer, nullable=False, default=0)
    points = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=STATUS_ACTIVE, index=True)
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)


class NotifySubscription(db.Model):
    """微信订阅消息的订阅额度。

    微信的订阅消息是「一次性」的：用户点一次允许，服务端只能下发一条。
    因此这里用一个计数器 quota 记录剩余可下发次数，每发一条减一；
    用户再次在前端点开关并同意授权时，quota 加一（可累加）。
    """

    __tablename__ = "notify_subscriptions"
    __table_args__ = (
        db.UniqueConstraint("user_id", "tmpl_id", name="uq_notify_user_tmpl"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    tmpl_id = db.Column(db.String(64), nullable=False)
    # 剩余可下发次数（一次性订阅每次授权 +1）
    quota = db.Column(db.Integer, nullable=False, default=0)
    last_subscribed_at = db.Column(db.DateTime, nullable=True)
    last_sent_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "tmpl_id": self.tmpl_id,
            "quota": self.quota,
            "last_subscribed_at": self.last_subscribed_at.isoformat() if self.last_subscribed_at else None,
            "last_sent_at": self.last_sent_at.isoformat() if self.last_sent_at else None,
        }


class PointLedger(db.Model):
    """积分流水：记录每一次积分变化，并防止同一事件重复加分。

    (user_id, reason, ref_key) 唯一：打卡按日期、复习完成按任务 ID、专注按会话 ID。
    即使接口被重复调用，余额也只增加一次；前端展示的「+N」来自本表最新一条。
    """

    __tablename__ = "point_ledgers"
    __table_args__ = (
        db.UniqueConstraint("user_id", "reason", "ref_key", name="uq_point_user_reason_ref"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    amount = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(32), nullable=False, index=True)
    ref_key = db.Column(db.String(64), nullable=False)
    # 记账后的余额，便于前端直接展示变化轨迹
    balance_after = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "amount": int(self.amount or 0),
            "reason": self.reason,
            "balance_after": int(self.balance_after or 0),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Friendship(db.Model):
    """好友关系：A 发起申请写入一条 pending 记录，需对方确认后转为 accepted 才生效。

    status 默认 accepted，保证 demo.db 中已有的历史好友关系在迁移后仍可直接使用。
    """

    STATUS_PENDING = "pending"
    STATUS_ACCEPTED = "accepted"

    __tablename__ = "friendships"
    __table_args__ = (
        db.UniqueConstraint("user_id", "friend_id", name="uq_friend_user_friend"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    friend_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default=STATUS_ACCEPTED, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    friend = db.relationship("User", foreign_keys=[friend_id])


class ChatConversation(db.Model):
    """一对好友之间的聊天会话。

    每个好友对只保留一条会话（user_id 固定为发起方，peer_id 为对方），
    因此 (user_id, peer_id) 上有唯一约束，重复发起会复用同一会话。
    """

    __tablename__ = "chat_conversations"
    __table_args__ = (
        db.UniqueConstraint("user_id", "peer_id", name="uq_chat_user_peer"),
    )

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    peer_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    last_message = db.Column(db.String(200), nullable=False, default="")
    last_message_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    peer = db.relationship("User", foreign_keys=[peer_id])


class ChatMessage(db.Model):
    """会话中的一条消息。

    reader_id 记录消息的接收方，用于统计未读数；读取后置为 NULL 表示已读。
    """

    __tablename__ = "chat_messages"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    conversation_id = db.Column(
        BigIntPK, db.ForeignKey("chat_conversations.id"), nullable=False, index=True
    )
    sender_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=False, index=True)
    reader_id = db.Column(BigIntPK, db.ForeignKey("users.id"), nullable=True, index=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)


class ChatModeration(TimestampMixin, db.Model):
    """消息审核态（管理后台专用）。

    无本表记录 = normal；flagged = 标记违规（用户侧仍可见，后台高亮）；
    hidden = 隐藏（用户侧拉取历史时过滤，后台仍可查看与恢复）。
    物理删除消息后保留本表记录用于追溯，因此 message_id 不建外键。
    """

    STATE_NORMAL = "normal"
    STATE_FLAGGED = "flagged"
    STATE_HIDDEN = "hidden"
    STATE_DELETED = "deleted"

    __tablename__ = "chat_moderations"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    message_id = db.Column(BigIntPK, nullable=False, unique=True, index=True)
    conversation_id = db.Column(BigIntPK, nullable=False, index=True)
    state = db.Column(db.String(20), nullable=False, default=STATE_NORMAL, index=True)
    reason = db.Column(db.String(200), nullable=False, default="")
    operator = db.Column(db.String(64), nullable=False, default="管理员")
    key_hint = db.Column(db.String(16), nullable=False, default="")


class InteractionRestriction(TimestampMixin, db.Model):
    """用户互动限制：active=1 时禁止该用户发起会话与发消息。

    每次限制/解除都覆盖同一行的状态，操作流水另见 AdminAuditLog。
    """

    __tablename__ = "interaction_restrictions"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    user_id = db.Column(BigIntPK, nullable=False, unique=True, index=True)
    active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    reason = db.Column(db.String(200), nullable=False, default="")
    operator = db.Column(db.String(64), nullable=False, default="管理员")
    key_hint = db.Column(db.String(16), nullable=False, default="")


class AdminAuditLog(db.Model):
    """管理后台操作留痕：谁、何时、对什么对象、做了什么、前后快照。

    不存储管理员密钥本身，只存 8 位 SHA-256 指纹，用于区分不同密钥来源。
    """

    __tablename__ = "admin_audit_logs"

    id = db.Column(BigIntPK, primary_key=True, autoincrement=True)
    action = db.Column(db.String(40), nullable=False, index=True)
    target_type = db.Column(db.String(24), nullable=False, default="")
    target_id = db.Column(BigIntPK, nullable=True, index=True)
    # 所属会话：消息被物理删除后仍可按会话追溯处理记录
    conversation_id = db.Column(BigIntPK, nullable=True, index=True)
    target_label = db.Column(db.String(200), nullable=False, default="")
    detail = db.Column(db.Text, nullable=False, default="{}")
    operator = db.Column(db.String(64), nullable=False, default="管理员")
    key_hint = db.Column(db.String(16), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

