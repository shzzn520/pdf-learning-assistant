"""数据模型（TechDesign.md 第 5 节 + 已确认的 summary 决策）。

约定：
- 主键统一 BIGINT 自增。
- courses / documents 软删除（deleted_at）。
- JSON 字段仅存 options 等结构化易变数据。
- 所有外键与查询字段建立索引。
"""
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Integer
from sqlalchemy.types import TypeDecorator

from .extensions import db


class PKBigInt(TypeDecorator):
    """主键类型：MySQL 用 BIGINT 自增；SQLite（测试）退化为 INTEGER 以支持自增。"""
    impl = BigInteger
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(Integer())
        return dialect.type_descriptor(BigInteger())


def utcnow():
    """统一以 UTC 保存时间（spec 6：所有日期以 UTC 保存，前端本地化）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    openid = db.Column(db.String(64), unique=True, nullable=True, index=True, comment="微信 openid，测试账号为 NULL")
    nickname = db.Column(db.String(100), nullable=False, default="学生")
    avatar_url = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)

    user = db.relationship("User", backref=db.backref("courses", lazy="dynamic"))


class Document(db.Model):
    __tablename__ = "documents"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    course_id = db.Column(db.BigInteger, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False, comment="原始文件名（仅展示）")
    file_path = db.Column(db.String(500), nullable=False, comment="服务端 UUID 存储路径")
    file_size = db.Column(db.BigInteger, nullable=False, default=0)
    status = db.Column(
        db.Enum("uploaded", "parsing", "parsed", "failed", name="document_status"),
        nullable=False,
        default="uploaded",
        index=True,
    )
    page_count = db.Column(db.Integer, nullable=True, default=0)
    summary = db.Column(db.Text, nullable=True, comment="文档摘要（已确认新增字段），AI 生成写入")
    error_message = db.Column(db.Text, nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)

    course = db.relationship("Course", backref=db.backref("documents", lazy="dynamic"))


class KnowledgePoint(db.Model):
    __tablename__ = "knowledge_points"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    document_id = db.Column(db.BigInteger, db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text, nullable=True, comment="知识点摘要（已确认新增字段）")
    page_start = db.Column(db.Integer, nullable=True, comment="原文起始页码（AGENTS：保存页码范围）")
    page_end = db.Column(db.Integer, nullable=True)
    section_title = db.Column(db.String(255), nullable=True, comment="章节标题")

    document = db.relationship("Document", backref=db.backref("knowledge_points", lazy="dynamic"))


class Question(db.Model):
    __tablename__ = "questions"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    knowledge_point_id = db.Column(
        db.BigInteger, db.ForeignKey("knowledge_points.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_type = db.Column(
        db.Enum("single", "multiple", "boolean", "fill", name="question_type"), nullable=False, index=True
    )
    difficulty = db.Column(db.Enum("easy", "medium", "hard", name="difficulty"), nullable=False, default="medium")
    question_text = db.Column(db.Text, nullable=False)
    options_json = db.Column(db.JSON, nullable=True, comment="选项数组；判断题/填空题为 NULL")
    answer_text = db.Column(db.Text, nullable=False, comment="标准答案；多选题为排序后的逗号串")
    explanation = db.Column(db.Text, nullable=True)
    # AGENTS.md 题目格式含 page_start/page_end：AI 输出校验通过后一并落库，便于溯源
    page_start = db.Column(db.Integer, nullable=True)
    page_end = db.Column(db.Integer, nullable=True)

    knowledge_point = db.relationship("KnowledgePoint", backref=db.backref("questions", lazy="dynamic"))


class AnswerRecord(db.Model):
    __tablename__ = "answer_records"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = db.Column(db.BigInteger, db.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_answer = db.Column(db.Text, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False, default=False)
    answered_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    user = db.relationship("User", backref=db.backref("answer_records", lazy="dynamic"))
    question = db.relationship("Question", backref=db.backref("answer_records", lazy="dynamic"))


class ReviewTask(db.Model):
    __tablename__ = "review_tasks"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        db.BigInteger, db.ForeignKey("knowledge_points.id", ondelete="CASCADE"), nullable=False, index=True
    )
    due_at = db.Column(db.DateTime, nullable=False, index=True)
    status = db.Column(
        db.Enum("pending", "completed", "skipped", name="review_status"), nullable=False, default="pending", index=True
    )
    ease_factor = db.Column(db.Numeric(4, 2), nullable=False, default=2.5, comment="简化 SM-2 难度因子")
    review_count = db.Column(db.Integer, nullable=False, default=0, comment="已完成复习次数")

    user = db.relationship("User", backref=db.backref("review_tasks", lazy="dynamic"))
    knowledge_point = db.relationship("KnowledgePoint", backref=db.backref("review_tasks", lazy="dynamic"))


class Favorite(db.Model):
    __tablename__ = "favorites"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_point_id = db.Column(
        db.BigInteger, db.ForeignKey("knowledge_points.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", backref=db.backref("favorites", lazy="dynamic"))
    knowledge_point = db.relationship("KnowledgePoint", backref=db.backref("favorites", lazy="dynamic"))


class Checkin(db.Model):
    __tablename__ = "checkins"

    id = db.Column(PKBigInt, primary_key=True, autoincrement=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    checkin_date = db.Column(db.Date, nullable=False, comment="打卡日期（UTC）")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", backref=db.backref("checkins", lazy="dynamic"))

    __table_args__ = (
        db.UniqueConstraint("user_id", "checkin_date", name="uq_user_checkin_date"),
    )
