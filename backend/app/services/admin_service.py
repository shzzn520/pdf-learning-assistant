"""全站管理服务：跨用户聚合统计与级联删除。

设计原则
--------
* 只读聚合直接用 ORM count；删除按外键依赖顺序执行，避免 SQLite 外键约束报错。
* 删除课程/文档时用 relationship 的 cascade（KnowledgePoint→Question 等）自动清理子表，
  再手动删除无 cascade 的用户维度记录；删除用户复用 clean_test_users.py 的依赖顺序。
* 任何删除都不修改其它用户数据，物理文件删除失败只记日志、不影响数据库一致性。
"""

import os
from datetime import timedelta

from flask import current_app

from ..clock import iso_or_date, local_day_bounds, local_today
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import (
    AdminAuditLog,
    AnswerRecord,
    ChatConversation,
    ChatMessage,
    ChatModeration,
    Checkin,
    Course,
    Document,
    ExamQuestionTag,
    Favorite,
    Flashcard,
    FocusSession,
    Friendship,
    InteractionRestriction,
    KnowledgeEmbedding,
    KnowledgeMastery,
    KnowledgePoint,
    MockExam,
    MockExamItem,
    NotifySubscription,
    PointLedger,
    Question,
    ReviewTask,
    TutorMessage,
    TutorSession,
    User,
    DocumentNote,
)


def _iso(value):
    """datetime 输出带 Z 的 UTC 时间戳；date 保持 YYYY-MM-DD（打卡日等纯日期字段）。"""
    return iso_or_date(value) if value else None


def _bool_arg(value: str) -> str:
    """把 correct 查询参数归一化为 '1' / '0' / ''（空表示不过滤）。

    同时兼容 true/false 写法，避免前端传参风格不一致导致静默失效。
    """
    text = (value or "").strip().lower()
    if text in ("1", "true", "yes"):
        return "1"
    if text in ("0", "false", "no"):
        return "0"
    return ""


def _like_pattern(keyword: str) -> str:
    """把关键词转成安全的 LIKE 模式，转义 % / _ 通配符。

    否则管理员在搜索框输入 % 会命中全部记录，失去筛选意义。
    """
    escaped = (keyword or "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _preview_url(document_id: int) -> str:
    """延迟导入文档服务，避免模块循环引用；失败时返回空串不影响详情主体。"""
    from . import document_service

    try:
        return document_service.preview_url(document_id)
    except Exception:  # noqa: BLE001 - 预览地址属于增强信息，异常不应拖垮详情
        return ""


def overview() -> dict:
    """全站概览：实体总数 + 今日活跃。"""
    # 今日新增用户 / 答题 / 打卡：按本地日（UTC+8）换算成 UTC 区间再比较，
    # 避免"存 UTC、按服务器本地日过滤"在凌晨 0–8 点错位一天。
    today = local_today()
    day_start, day_end = local_day_bounds(today)
    from sqlalchemy import func
    count = lambda model: int(db.session.query(func.count(model.id)).scalar() or 0)

    new_users_today = int(
        db.session.query(func.count(User.id)).filter(
            User.created_at >= day_start, User.created_at < day_end
        ).scalar() or 0
    )
    answers_today = int(
        db.session.query(func.count(AnswerRecord.id)).filter(
            AnswerRecord.answered_at >= day_start, AnswerRecord.answered_at < day_end
        ).scalar() or 0
    )
    checkins_today = int(
        db.session.query(func.count(Checkin.id)).filter(Checkin.checkin_date == today).scalar() or 0
    )
    total_points = int(db.session.query(func.coalesce(func.sum(User.points), 0)).scalar() or 0)
    correct = int(db.session.query(func.count(AnswerRecord.id)).filter(AnswerRecord.is_correct.is_(True)).scalar() or 0)
    answered = count(AnswerRecord)

    return {
        "users": count(User),
        "courses": count(Course),
        "documents": count(Document),
        "knowledge_points": count(KnowledgePoint),
        "questions": count(Question),
        "answer_records": answered,
        "review_tasks": count(ReviewTask),
        "checkins": count(Checkin),
        # 打卡列表按用户聚合，概览也给出「打过卡的人数」，避免与列表数字对不上
        "checkin_users": int(
            db.session.query(func.count(func.distinct(Checkin.user_id))).scalar() or 0
        ),
        "favorites": count(Favorite),
        "friendships": _friendship_pair_count(),
        "chat_conversations": count(ChatConversation),
        "chat_messages": count(ChatMessage),
        "chat_flagged": int(db.session.query(func.count(ChatModeration.id)).filter(
            ChatModeration.state == ChatModeration.STATE_FLAGGED
        ).scalar() or 0),
        "chat_hidden": int(db.session.query(func.count(ChatModeration.id)).filter(
            ChatModeration.state == ChatModeration.STATE_HIDDEN
        ).scalar() or 0),
        "restricted_users": int(db.session.query(func.count(InteractionRestriction.id)).filter(
            InteractionRestriction.active.is_(True)
        ).scalar() or 0),
        "audit_logs": count(AdminAuditLog),
        "tutor_sessions": count(TutorSession),
        "mock_exams": count(MockExam),
        "total_points": total_points,
        "new_users_today": new_users_today,
        "answers_today": answers_today,
        "checkins_today": checkins_today,
        "correct_rate": round(correct / answered, 4) if answered else 0,
    }


def users(keyword: str = "", page: int = 1, size: int = 20, today: bool = False) -> dict:
    """用户列表：附带各用户数据量，按积分降序；today 只看今日注册。"""
    from sqlalchemy import func, or_

    query = db.session.query(User)
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(or_(User.nickname.like(like, escape="\\"), func.cast(User.id, db.String).like(like, escape="\\")))
    if today:
        start, end = local_day_bounds(local_today())
        query = query.filter(User.created_at >= start, User.created_at < end)
    total = query.count()
    rows = query.order_by(User.points.desc(), User.id.asc()).offset((page - 1) * size).limit(size).all()

    items = []
    for u in rows:
        course_ids = [c.id for c in db.session.query(Course.id).filter(Course.user_id == u.id, Course.deleted_at.is_(None))]
        doc_count = 0
        if course_ids:
            doc_count = db.session.query(func.count(Document.id)).filter(
                Document.course_id.in_(course_ids), Document.deleted_at.is_(None)
            ).scalar() or 0
        items.append({
            "id": u.id,
            "nickname": u.nickname,
            "has_openid": bool(u.openid),
            "points": int(u.points or 0),
            "courses": len(course_ids),
            "documents": int(doc_count),
            "answers": db.session.query(func.count(AnswerRecord.id)).filter(AnswerRecord.user_id == u.id).scalar() or 0,
            "checkins": db.session.query(func.count(Checkin.id)).filter(Checkin.user_id == u.id).scalar() or 0,
            "restricted": db.session.query(func.count(InteractionRestriction.id)).filter(
                InteractionRestriction.user_id == u.id, InteractionRestriction.active.is_(True)
            ).scalar() > 0,
            "created_at": _iso(u.created_at),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def courses(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    """全站课程列表（含已软删除），显示所属用户与文档数。"""
    from sqlalchemy import func, or_

    query = db.session.query(Course, User.nickname.label("owner")).join(User, Course.user_id == User.id)
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(or_(Course.name.like(like, escape="\\"), User.nickname.like(like, escape="\\")))
    total = query.count()
    rows = query.order_by(Course.id.desc()).offset((page - 1) * size).limit(size).all()
    items = []
    for course, owner in rows:
        items.append({
            "id": course.id,
            "name": course.name,
            "owner": owner,
            "user_id": course.user_id,
            "documents": db.session.query(func.count(Document.id)).filter(
                Document.course_id == course.id, Document.deleted_at.is_(None)
            ).scalar() or 0,
            "deleted": bool(course.deleted_at),
            "created_at": _iso(course.created_at),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def documents(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    """全站文档列表，显示课程与所属用户。"""
    from sqlalchemy import or_

    query = (
        db.session.query(Document, Course.name.label("course_name"), User.nickname.label("owner"))
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
    )
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(or_(Document.filename.like(like, escape="\\"), Course.name.like(like, escape="\\"), User.nickname.like(like, escape="\\")))
    total = query.count()
    rows = query.order_by(Document.id.desc()).offset((page - 1) * size).limit(size).all()
    items = []
    for doc, course_name, owner in rows:
        items.append({
            "id": doc.id,
            "filename": doc.filename,
            "course_id": doc.course_id,
            "course_name": course_name,
            "owner": owner,
            "status": doc.status,
            "file_format": doc.file_format,
            "page_count": doc.page_count,
            "deleted": bool(doc.deleted_at),
            "created_at": _iso(doc.created_at),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def knowledge_points(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    """全站知识点列表：所属文档 / 课程 / 用户 + 题目数。"""
    from sqlalchemy import func, or_

    query = (
        db.session.query(KnowledgePoint, Document.filename, Document.id, Course.name, User.nickname)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
    )
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(
            or_(
                KnowledgePoint.title.like(like, escape="\\"),
                Document.filename.like(like, escape="\\"),
                Course.name.like(like, escape="\\"),
                User.nickname.like(like, escape="\\"),
            )
        )
    total = query.count()
    rows = query.order_by(KnowledgePoint.id.desc()).offset((page - 1) * size).limit(size).all()

    kp_ids = [row[0].id for row in rows]
    q_counts = {}
    if kp_ids:
        q_counts = dict(
            db.session.query(Question.knowledge_point_id, func.count(Question.id))
            .filter(Question.knowledge_point_id.in_(kp_ids))
            .group_by(Question.knowledge_point_id)
            .all()
        )

    items = []
    for kp, filename, document_id, course_name, owner in rows:
        items.append({
            "id": kp.id,
            "title": kp.title,
            "document_id": document_id,
            "filename": filename,
            "course_name": course_name,
            "owner": owner,
            "questions": int(q_counts.get(kp.id, 0)),
            "page_start": kp.page_start,
            "page_end": kp.page_end,
        })
    return {"items": items, "total": total, "page": page, "size": size}


def questions(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    """全站题目列表：题型 / 难度 / 所属知识点与用户，题干截断避免响应过大。"""
    from sqlalchemy import or_

    query = (
        db.session.query(Question, KnowledgePoint.title, Document.filename, User.nickname)
        .join(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
    )
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(
            or_(
                Question.question_text.like(like, escape="\\"),
                KnowledgePoint.title.like(like, escape="\\"),
                Document.filename.like(like, escape="\\"),
                User.nickname.like(like, escape="\\"),
            )
        )
    total = query.count()
    rows = query.order_by(Question.id.desc()).offset((page - 1) * size).limit(size).all()
    items = []
    for q, kp_title, filename, owner in rows:
        text = (q.question_text or "").replace("\n", " ").strip()
        items.append({
            "id": q.id,
            "question_type": q.question_type,
            "difficulty": q.difficulty,
            "question_text": text[:120] + ("…" if len(text) > 120 else ""),
            "knowledge_point": kp_title,
            "filename": filename,
            "owner": owner,
            "source_type": q.source_type,
        })
    return {"items": items, "total": total, "page": page, "size": size}


def answers(keyword: str = "", page: int = 1, size: int = 20, today: bool = False, correct: str = "") -> dict:
    """全站答题记录：谁、什么题型、对错、所属知识点；today 只看今日，correct 筛选对/错。"""
    from sqlalchemy import func, or_

    query = (
        db.session.query(AnswerRecord, User.nickname, Question.question_type, Question.question_text, KnowledgePoint.title)
        .join(User, AnswerRecord.user_id == User.id)
        .join(Question, AnswerRecord.question_id == Question.id)
        .join(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id)
    )
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(
            or_(
                User.nickname.like(like, escape="\\"),
                Question.question_text.like(like, escape="\\"),
                KnowledgePoint.title.like(like, escape="\\"),
            )
        )
    if today:
        start, end = local_day_bounds(local_today())
        query = query.filter(AnswerRecord.answered_at >= start, AnswerRecord.answered_at < end)
    # 正确/错误筛选：'1' 只看答对，'0' 只看答错，空串不过滤
    flag = _bool_arg(correct)
    if flag == "1":
        query = query.filter(AnswerRecord.is_correct.is_(True))
    elif flag == "0":
        query = query.filter(AnswerRecord.is_correct.is_(False))
    total = query.count()
    rows = query.order_by(AnswerRecord.id.desc()).offset((page - 1) * size).limit(size).all()
    items = []
    for record, nickname, qtype, qtext, kp_title in rows:
        text = (qtext or "").replace("\n", " ").strip()
        items.append({
            "id": record.id,
            "user_id": record.user_id,
            "nickname": nickname,
            "question_id": record.question_id,
            "question_type": qtype,
            "question_text": text[:80] + ("…" if len(text) > 80 else ""),
            "knowledge_point": kp_title,
            "user_answer": record.user_answer,
            "is_correct": bool(record.is_correct),
            "answered_at": _iso(record.answered_at),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def document_detail(document_id: int) -> dict:
    """单个文档详情：基础信息 + 知识点列表（含各点题量）+ 题量/答题量汇总。"""
    from sqlalchemy import func

    row = (
        db.session.query(Document, Course, User)
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
        .filter(Document.id == document_id)
        .first()
    )
    if not row:
        raise BizError(ErrorCode.DOCUMENT_NOT_FOUND, "文档不存在", 404)
    doc, course, owner = row

    kps = (
        db.session.query(KnowledgePoint)
        .filter(KnowledgePoint.document_id == document_id)
        .order_by(KnowledgePoint.page_start.asc(), KnowledgePoint.id.asc())
        .all()
    )
    kp_ids = [kp.id for kp in kps]
    question_counts = {}
    answer_counts = {}
    if kp_ids:
        question_counts = dict(
            db.session.query(Question.knowledge_point_id, func.count(Question.id))
            .filter(Question.knowledge_point_id.in_(kp_ids))
            .group_by(Question.knowledge_point_id)
            .all()
        )
        answer_counts = dict(
            db.session.query(Question.knowledge_point_id, func.count(AnswerRecord.id))
            .join(AnswerRecord, AnswerRecord.question_id == Question.id)
            .filter(Question.knowledge_point_id.in_(kp_ids))
            .group_by(Question.knowledge_point_id)
            .all()
        )

    return {
        "id": doc.id,
        "filename": doc.filename,
        "course_id": course.id,
        "course_name": course.name,
        "owner": owner.nickname,
        "owner_id": owner.id,
        "status": doc.status,
        "file_format": doc.file_format,
        "file_size": doc.file_size,
        "page_count": doc.page_count,
        "summary": doc.summary,
        "error_message": doc.error_message,
        "deleted": bool(doc.deleted_at),
        "created_at": _iso(doc.created_at),
        # 图片类文档下发短时签名的原图地址，后台可直接预览（其它格式为空）
        "preview_url": (
            _preview_url(doc.id)
            if doc.file_format == "image" and not doc.deleted_at
            else ""
        ),
        "knowledge_points": [
            {
                "id": kp.id,
                "title": kp.title,
                "page_start": kp.page_start,
                "page_end": kp.page_end,
                "questions": int(question_counts.get(kp.id, 0)),
                "answers": int(answer_counts.get(kp.id, 0)),
            }
            for kp in kps
        ],
        "question_total": sum(question_counts.values()),
        "answer_total": sum(answer_counts.values()),
    }


def question_detail(question_id: int) -> dict:
    """单题详情：完整题干/选项/答案/解析 + 所属知识点文档课程 + 作答统计。"""
    from sqlalchemy import case, func

    row = (
        db.session.query(Question, KnowledgePoint, Document, Course, User)
        .join(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
        .filter(Question.id == question_id)
        .first()
    )
    if not row:
        raise BizError(ErrorCode.QUESTION_NOT_FOUND, "题目不存在", 404)
    question, kp, doc, course, owner = row

    stats = db.session.query(
        func.count(AnswerRecord.id),
        func.coalesce(func.sum(case((AnswerRecord.is_correct.is_(True), 1), else_=0)), 0),
        func.count(func.distinct(AnswerRecord.user_id)),
    ).filter(AnswerRecord.question_id == question_id).first()
    total, correct_count, user_count = (int(stats[0] or 0), int(stats[1] or 0), int(stats[2] or 0))

    return {
        "id": question.id,
        "question_type": question.question_type,
        "difficulty": question.difficulty,
        "question_text": question.question_text,
        "options": question.options or [],
        "answer_text": question.answer_text,
        "explanation": question.explanation,
        "source_type": question.source_type,
        "knowledge_point": {"id": kp.id, "title": kp.title, "page_start": kp.page_start, "page_end": kp.page_end},
        "document": {"id": doc.id, "filename": doc.filename},
        "course": {"id": course.id, "name": course.name},
        "owner": owner.nickname,
        "stats": {
            "answers": total,
            "correct": correct_count,
            "wrong": total - correct_count,
            "accuracy": round(correct_count / total, 4) if total else 0.0,
            "users": user_count,
        },
    }


def question_answers(question_id: int, page: int = 1, size: int = 20, correct: str = "") -> dict:
    """某题的答题记录：支持 correct=1/0 只看答对/答错，用于后台核对作答情况。"""
    exists = db.session.get(Question, question_id)
    if not exists:
        raise BizError(ErrorCode.QUESTION_NOT_FOUND, "题目不存在", 404)

    query = (
        db.session.query(AnswerRecord, User.nickname)
        .join(User, AnswerRecord.user_id == User.id)
        .filter(AnswerRecord.question_id == question_id)
    )
    flag = _bool_arg(correct)
    if flag == "1":
        query = query.filter(AnswerRecord.is_correct.is_(True))
    elif flag == "0":
        query = query.filter(AnswerRecord.is_correct.is_(False))
    total = query.count()
    rows = query.order_by(AnswerRecord.id.desc()).offset((page - 1) * size).limit(size).all()

    items = [
        {
            "id": record.id,
            "user_id": record.user_id,
            "nickname": nickname,
            "user_answer": record.user_answer,
            "is_correct": bool(record.is_correct),
            "answered_at": _iso(record.answered_at),
        }
        for record, nickname in rows
    ]
    return {"items": items, "total": total, "page": page, "size": size, "correct": flag}


def course_detail(course_id: int) -> dict:
    """课程详情：归属用户 + 文档清单（含各文档知识点/题目/作答量）+ 全课程汇总。"""
    from sqlalchemy import func

    row = (
        db.session.query(Course, User)
        .join(User, Course.user_id == User.id)
        .filter(Course.id == course_id)
        .first()
    )
    if not row:
        raise BizError(ErrorCode.COURSE_NOT_FOUND, "课程不存在", 404)
    course, owner = row

    docs = (
        db.session.query(Document)
        .filter(Document.course_id == course_id)
        .order_by(Document.id.desc())
        .all()
    )
    doc_ids = [doc.id for doc in docs]

    # 知识点 → 文档映射，用于把题目/作答量回摊到每个文档上
    kp_doc = {}
    if doc_ids:
        kp_doc = dict(
            db.session.query(KnowledgePoint.id, KnowledgePoint.document_id)
            .filter(KnowledgePoint.document_id.in_(doc_ids))
            .all()
        )
    kp_ids = list(kp_doc)

    doc_kp_counts: dict[int, int] = {}
    doc_question_counts: dict[int, int] = {}
    doc_answer_counts: dict[int, int] = {}
    if doc_ids:
        doc_kp_counts = {
            doc_id: int(count)
            for doc_id, count in db.session.query(KnowledgePoint.document_id, func.count(KnowledgePoint.id))
            .filter(KnowledgePoint.document_id.in_(doc_ids))
            .group_by(KnowledgePoint.document_id)
            .all()
        }
    if kp_ids:
        for kp_id, count in (
            db.session.query(Question.knowledge_point_id, func.count(Question.id))
            .filter(Question.knowledge_point_id.in_(kp_ids))
            .group_by(Question.knowledge_point_id)
            .all()
        ):
            doc_question_counts[kp_doc[kp_id]] = doc_question_counts.get(kp_doc[kp_id], 0) + int(count)
        for kp_id, count in (
            db.session.query(Question.knowledge_point_id, func.count(AnswerRecord.id))
            .join(AnswerRecord, AnswerRecord.question_id == Question.id)
            .filter(Question.knowledge_point_id.in_(kp_ids))
            .group_by(Question.knowledge_point_id)
            .all()
        ):
            doc_answer_counts[kp_doc[kp_id]] = doc_answer_counts.get(kp_doc[kp_id], 0) + int(count)

    mock_exams = int(
        db.session.query(func.count(MockExam.id)).filter(MockExam.course_id == course_id).scalar() or 0
    )

    return {
        "id": course.id,
        "name": course.name,
        "description": course.description,
        "deleted": bool(course.deleted_at),
        "created_at": _iso(course.created_at),
        "owner": owner.nickname,
        "owner_id": owner.id,
        "documents": [
            {
                "id": doc.id,
                "filename": doc.filename,
                "status": doc.status,
                "file_format": doc.file_format,
                "page_count": doc.page_count,
                "deleted": bool(doc.deleted_at),
                "created_at": _iso(doc.created_at),
                "knowledge_points": doc_kp_counts.get(doc.id, 0),
                "questions": doc_question_counts.get(doc.id, 0),
                "answers": doc_answer_counts.get(doc.id, 0),
            }
            for doc in docs
        ],
        "stats": {
            "documents": len(docs),
            "knowledge_points": sum(doc_kp_counts.values()),
            "questions": sum(doc_question_counts.values()),
            "answers": sum(doc_answer_counts.values()),
            "mock_exams": mock_exams,
        },
    }


# 知识点正文可能很长（整章原文），后台详情只下发前若干字符，避免响应过大
KP_CONTENT_LIMIT = 8000


def knowledge_point_detail(knowledge_point_id: int) -> dict:
    """知识点详情：正文/摘要/来源位置 + 归属链路 + 旗下题目与作答统计。"""
    from sqlalchemy import case, func

    row = (
        db.session.query(KnowledgePoint, Document, Course, User)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .join(User, Course.user_id == User.id)
        .filter(KnowledgePoint.id == knowledge_point_id)
        .first()
    )
    if not row:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "知识点不存在", 404)
    kp, doc, course, owner = row

    questions = (
        db.session.query(Question)
        .filter(Question.knowledge_point_id == knowledge_point_id)
        .order_by(Question.id.desc())
        .all()
    )
    q_ids = [q.id for q in questions]

    answer_stats: dict[int, tuple[int, int]] = {}
    total_answers = 0
    total_correct = 0
    user_count = 0
    if q_ids:
        for q_id, answers, correct in (
            db.session.query(
                AnswerRecord.question_id,
                func.count(AnswerRecord.id),
                func.coalesce(func.sum(case((AnswerRecord.is_correct.is_(True), 1), else_=0)), 0),
            )
            .filter(AnswerRecord.question_id.in_(q_ids))
            .group_by(AnswerRecord.question_id)
            .all()
        ):
            answer_stats[q_id] = (int(answers or 0), int(correct or 0))
        totals = db.session.query(
            func.count(AnswerRecord.id),
            func.coalesce(func.sum(case((AnswerRecord.is_correct.is_(True), 1), else_=0)), 0),
            func.count(func.distinct(AnswerRecord.user_id)),
        ).filter(AnswerRecord.question_id.in_(q_ids)).first()
        total_answers, total_correct, user_count = (
            int(totals[0] or 0),
            int(totals[1] or 0),
            int(totals[2] or 0),
        )

    count_of = lambda model: int(
        db.session.query(func.count(model.id))
        .filter(model.knowledge_point_id == knowledge_point_id)
        .scalar() or 0
    )

    content = kp.content or ""
    return {
        "id": kp.id,
        "title": kp.title,
        "section_title": kp.section_title,
        "summary": kp.summary,
        "content": content[:KP_CONTENT_LIMIT],
        "content_truncated": len(content) > KP_CONTENT_LIMIT,
        "page_start": kp.page_start,
        "page_end": kp.page_end,
        "created_at": _iso(kp.created_at),
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "file_format": doc.file_format,
            "page_count": doc.page_count,
        },
        "course": {"id": course.id, "name": course.name},
        "owner": owner.nickname,
        "owner_id": owner.id,
        "questions": [
            {
                "id": q.id,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
                "source_type": q.source_type,
                "question_text": (q.question_text or "").replace("\n", " ").strip()[:120],
                "answers": answer_stats.get(q.id, (0, 0))[0],
                "correct": answer_stats.get(q.id, (0, 0))[1],
            }
            for q in questions
        ],
        "stats": {
            "questions": len(questions),
            "answers": total_answers,
            "correct": total_correct,
            "wrong": total_answers - total_correct,
            "accuracy": round(total_correct / total_answers, 4) if total_answers else 0.0,
            "users": user_count,
            "favorites": count_of(Favorite),
            "flashcards": count_of(Flashcard),
            "review_tasks": count_of(ReviewTask),
            "tutor_sessions": count_of(TutorSession),
        },
    }


def _checkin_range(range_key: str = "", today: bool = False):
    """打卡日期区间：today / 7d / 30d，返回 (start, end) 闭区间；None 表示不限。"""
    key = (range_key or "").strip().lower()
    if today or key in ("today", "1"):
        day = local_today()
        return day, day
    if key in ("7d", "week"):
        return local_today() - timedelta(days=6), local_today()
    if key in ("30d", "month"):
        return local_today() - timedelta(days=29), local_today()
    return None, None


def _checkin_streak(days) -> int:
    """连续打卡天数：从今天（今天未打卡则从昨天）往前数，断一天即止。"""
    if not days:
        return 0
    today = local_today()
    cursor = today if today in days else today - timedelta(days=1)
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def checkins(keyword: str = "", page: int = 1, size: int = 20, today: bool = False,
             user_id: int = 0, range_key: str = "") -> dict:
    """全站打卡：一个用户一行，展示其最近一次打卡；点开再看历史时刻。

    同一用户每天一条记录，按记录平铺会让同一个人重复出现（如 4 天 = 4 行），
    后台真正关心的是「谁在坚持、最后一次几点打的」，因此按用户聚合：
    * `total` 是**用户数**（分页口径），`checkin_records` 才是打卡总次数；
    * 行上的日期/时刻取该用户最近一次记录（筛选范围内有记录时必然落在范围内）；
    * `checkin_days` / `streak` / `first_date` 仍按全量记录算，不受筛选影响。
    """
    from sqlalchemy import func

    conds = []
    if keyword:
        conds.append(User.nickname.like(_like_pattern(keyword), escape="\\"))
    try:
        uid = max(0, int(user_id or 0))
    except (TypeError, ValueError):
        uid = 0
    if uid:
        conds.append(Checkin.user_id == uid)
    start, end = _checkin_range(range_key, today)
    if start and end:
        conds.append(Checkin.checkin_date >= start)
        conds.append(Checkin.checkin_date <= end)

    base = db.session.query(Checkin.user_id).join(User, Checkin.user_id == User.id).filter(*conds)
    total = base.group_by(Checkin.user_id).count()      # 用户数
    checkin_records = base.count()                       # 打卡次数

    page_rows = (
        db.session.query(Checkin.user_id, func.max(Checkin.checkin_date).label("last_day"))
        .join(User, Checkin.user_id == User.id)
        .filter(*conds)
        .group_by(Checkin.user_id)
        .order_by(func.max(Checkin.checkin_date).desc(), func.max(Checkin.id).desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    user_ids = [row[0] for row in page_rows]
    if not user_ids:
        return {
            "items": [], "total": 0, "checkin_records": 0,
            "page": page, "size": size,
        }

    # 本页用户的所有记录一次取回：最新一条做行内容，日期集合算累计/连续
    latest = {}
    day_sets = {}
    for record in (
        db.session.query(Checkin)
        .filter(Checkin.user_id.in_(user_ids))
        .order_by(Checkin.checkin_date.desc(), Checkin.id.desc())
    ):
        latest.setdefault(record.user_id, record)
        day_sets.setdefault(record.user_id, set()).add(record.checkin_date)
    names = dict(
        db.session.query(User.id, User.nickname).filter(User.id.in_(user_ids)).all()
    )

    items = []
    for user_id_value, _last_day in page_rows:
        record = latest[user_id_value]
        days = day_sets.get(user_id_value) or set()
        items.append({
            "id": record.id,
            "user_id": user_id_value,
            "nickname": names.get(user_id_value) or "",
            "checkin_date": _iso(record.checkin_date),
            "created_at": _iso(record.created_at),
            "checkin_days": len(days),
            "streak": _checkin_streak(days),
            "first_date": _iso(min(days)) if days else None,
        })
    return {
        "items": items, "total": total, "checkin_records": checkin_records,
        "page": page, "size": size,
    }


def checkin_detail(user_id: int, days: int = 30) -> dict:
    """单个用户的打卡详情：累计 / 连续 / 本月 + 最近 N 天逐日打卡状态 + 具体打卡时刻。

    「哪天打的」由 checkin_date 决定，而「几点打的」只有 created_at 知道；
    后台审核时需要看到具体时刻（例如凌晨 00:05 打卡与 23:59 打卡含义不同），
    因此额外返回最近 10 次的打卡时刻，回调统一遵循 UTC 存储、前端本地化。
    """
    user = db.session.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.VALIDATION, "用户不存在")
    rows = db.session.query(Checkin.checkin_date).filter(Checkin.user_id == user_id).all()
    days_all = sorted({row[0] for row in rows})
    day_set = set(days_all)
    today = local_today()
    span = max(7, min(int(days or 30), 90))
    start = today - timedelta(days=span - 1)
    month_start = today.replace(day=1)

    # 最近 10 次打卡的具体时刻（含本次列表行所在那一天）
    recent_times = (
        db.session.query(Checkin.checkin_date, Checkin.created_at)
        .filter(Checkin.user_id == user_id)
        .order_by(Checkin.checkin_date.desc(), Checkin.id.desc())
        .limit(10)
        .all()
    )
    records = [
        {"date": _iso(day), "checkin_at": _iso(at)}
        for day, at in recent_times
    ]
    today_at = next((at for day, at in recent_times if day == today), None)
    return {
        "user_id": user.id,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "total": len(days_all),
        "streak": _checkin_streak(day_set),
        "month_count": sum(1 for day in days_all if day >= month_start),
        "first_date": _iso(days_all[0]) if days_all else None,
        "last_date": _iso(days_all[-1]) if days_all else None,
        "window": {"start": _iso(start), "end": _iso(today), "days": span},
        "records": records,
        "today_at": _iso(today_at),
        "recent": [
            {
                "date": _iso(start + timedelta(days=offset)),
                "checked": (start + timedelta(days=offset)) in day_set,
                "is_today": (start + timedelta(days=offset)) == today,
            }
            for offset in range(span)
        ],
    }


def _friendship_pair_filter():
    """好友对去重条件：A↔B 在 friendships 里是双向两条记录，列表只留一条代表行。

    生效的关系两边各有一条 accepted 记录，只取 user_id 较小的那条作为代表；
    若反向没有 accepted 记录（历史单边数据、对方尚未确认），则保留当前行，
    避免去重把真实存在的单向关系连同待确认申请一起藏掉。
    """
    from sqlalchemy import and_, or_
    from sqlalchemy.orm import aliased

    reverse = aliased(Friendship)
    reverse_accepted = db.select(reverse.id).where(
        reverse.user_id == Friendship.friend_id,
        reverse.friend_id == Friendship.user_id,
        reverse.status == Friendship.STATUS_ACCEPTED,
    ).exists()
    return or_(
        ~reverse_accepted,
        and_(
            Friendship.status == Friendship.STATUS_ACCEPTED,
            Friendship.user_id < Friendship.friend_id,
        ),
    )


def _friendship_pair_count() -> int:
    """好友对数量：按 (min(id), max(id)) 去重，与列表 total 口径一致。"""
    from sqlalchemy import case, func

    low = case(
        (Friendship.user_id < Friendship.friend_id, Friendship.user_id),
        else_=Friendship.friend_id,
    )
    high = case(
        (Friendship.user_id < Friendship.friend_id, Friendship.friend_id),
        else_=Friendship.user_id,
    )
    pairs = db.session.query(low.label("low"), high.label("high")).distinct().subquery()
    return int(db.session.query(func.count()).select_from(pairs).scalar() or 0)


def friendships(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    """全站好友关系：发起方 / 对方 / 状态；A↔B 的双向记录合并为一行。"""
    from sqlalchemy import or_
    from sqlalchemy.orm import aliased

    owner = aliased(User)
    friend = aliased(User)
    query = (
        db.session.query(Friendship, owner.nickname, friend.nickname, owner.id, friend.id)
        .join(owner, Friendship.user_id == owner.id)
        .join(friend, Friendship.friend_id == friend.id)
    )
    if keyword:
        like = _like_pattern(keyword)
        query = query.filter(or_(owner.nickname.like(like, escape="\\"), friend.nickname.like(like, escape="\\")))
    query = query.filter(_friendship_pair_filter())
    total = query.count()
    rows = query.order_by(Friendship.id.desc()).offset((page - 1) * size).limit(size).all()
    items = []
    for record, owner_name, friend_name, owner_id, friend_id in rows:
        # 好友行直接带会话 ID，后台可一键进入对话详情（无会话则为 0）
        conv_id = db.session.query(ChatConversation.id).filter(
            db.or_(
                db.and_(ChatConversation.user_id == owner_id, ChatConversation.peer_id == friend_id),
                db.and_(ChatConversation.user_id == friend_id, ChatConversation.peer_id == owner_id),
            )
        ).first()
        # 该好友对在库里的记录条数：2 表示双向已互认，1 表示只有单边（待确认）
        pair_records = int(db.session.query(db.func.count(Friendship.id)).filter(
            db.or_(
                db.and_(Friendship.user_id == owner_id, Friendship.friend_id == friend_id),
                db.and_(Friendship.user_id == friend_id, Friendship.friend_id == owner_id),
            )
        ).scalar() or 0)
        items.append({
            "id": record.id,
            "user_id": owner_id,
            "user": owner_name,
            "friend_id": friend_id,
            "friend": friend_name,
            "status": record.status,
            "records": pair_records,
            "conversation_id": int(conv_id[0]) if conv_id else 0,
            "created_at": _iso(record.created_at),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def _delete_knowledge_point_rows(kp_ids):
    """按依赖顺序物理删除知识点及其题目、答题记录与用户维度引用。"""
    if not kp_ids:
        return
    q_ids = [r[0] for r in db.session.query(Question.id).filter(Question.knowledge_point_id.in_(kp_ids))]
    if q_ids:
        for model, col in (
            (AnswerRecord, "question_id"),
            (MockExamItem, "question_id"),
        ):
            db.session.query(model).filter(getattr(model, col).in_(q_ids)).delete(synchronize_session=False)
        db.session.query(Question).filter(Question.id.in_(q_ids)).delete(synchronize_session=False)
    # 辅导消息按会话删除：必须先取会话 ID，再删会话，否则消息会变成孤儿
    session_ids = [r[0] for r in db.session.query(TutorSession.id).filter(TutorSession.knowledge_point_id.in_(kp_ids))]
    if session_ids:
        db.session.query(TutorMessage).filter(TutorMessage.session_id.in_(session_ids)).delete(synchronize_session=False)
    for model in (ReviewTask, Favorite, Flashcard, TutorSession, KnowledgeEmbedding, KnowledgeMastery, ExamQuestionTag):
        db.session.query(model).filter(model.knowledge_point_id.in_(kp_ids)).delete(synchronize_session=False)
    db.session.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).delete(synchronize_session=False)


def _delete_document_rows(document_ids):
    """按依赖顺序物理删除文档及其知识点、题目与用户维度引用。"""
    if not document_ids:
        return
    kp_ids = [r[0] for r in db.session.query(KnowledgePoint.id).filter(KnowledgePoint.document_id.in_(document_ids))]
    _delete_knowledge_point_rows(kp_ids)
    for model in (DocumentNote,):
        db.session.query(model).filter(model.document_id.in_(document_ids)).delete(synchronize_session=False)
    # 记录待删文件路径，提交后再删物理文件
    paths = [r[0] for r in db.session.query(Document.file_path).filter(Document.id.in_(document_ids))]
    db.session.query(Document).filter(Document.id.in_(document_ids)).delete(synchronize_session=False)
    return paths


def remove_knowledge_point(knowledge_point_id: int) -> dict:
    """删除单个知识点及其题目、答题记录与用户维度引用；不影响同文档的其它知识点。"""
    kp = db.session.get(KnowledgePoint, knowledge_point_id)
    if not kp:
        return {"deleted": False, "reason": "知识点不存在"}
    question_count = int(
        db.session.query(Question.id).filter(Question.knowledge_point_id == knowledge_point_id).count()
    )
    _delete_knowledge_point_rows([knowledge_point_id])
    db.session.commit()
    return {"deleted": True, "id": knowledge_point_id, "questions": question_count}


def remove_document(document_id: int) -> dict:
    doc = db.session.get(Document, document_id)
    if not doc:
        return {"deleted": False, "reason": "文档不存在"}
    paths = _delete_document_rows([document_id])
    db.session.commit()
    _remove_files(paths or [])
    return {"deleted": True, "id": document_id}


def remove_course(course_id: int) -> dict:
    course = db.session.get(Course, course_id)
    if not course:
        return {"deleted": False, "reason": "课程不存在"}
    doc_ids = [r[0] for r in db.session.query(Document.id).filter(Document.course_id == course_id)]
    paths = _delete_document_rows(doc_ids)
    db.session.query(MockExamItem).filter(
        MockExamItem.exam_id.in_([r[0] for r in db.session.query(MockExam.id).filter(MockExam.course_id == course_id)])
    ).delete(synchronize_session=False)
    db.session.query(MockExam).filter(MockExam.course_id == course_id).delete(synchronize_session=False)
    db.session.delete(course)
    db.session.commit()
    _remove_files(paths or [])
    return {"deleted": True, "id": course_id, "documents": len(doc_ids)}


def remove_user(user_id: int) -> dict:
    """删除用户及其全部业务数据；禁止删除唯一管理员账号由接口层校验。"""
    user = db.session.get(User, user_id)
    if not user:
        return {"deleted": False, "reason": "用户不存在"}

    # 1) 聊天：先删消息，再删会话（会话可能是对方发起、本用户为 peer）
    conv_ids = [
        r[0] for r in db.session.query(ChatConversation.id).filter(
            (ChatConversation.user_id == user_id) | (ChatConversation.peer_id == user_id)
        )
    ]
    if conv_ids:
        db.session.query(ChatModeration).filter(
            ChatModeration.conversation_id.in_(conv_ids)
        ).delete(synchronize_session=False)
        db.session.query(ChatMessage).filter(ChatMessage.conversation_id.in_(conv_ids)).delete(synchronize_session=False)
        db.session.query(ChatConversation).filter(ChatConversation.id.in_(conv_ids)).delete(synchronize_session=False)
    # 审核记录随用户删除；审计日志保留（仅存 ID 与快照，用于追溯）
    db.session.query(InteractionRestriction).filter(
        InteractionRestriction.user_id == user_id
    ).delete(synchronize_session=False)
    db.session.query(ChatMessage).filter(
        (ChatMessage.sender_id == user_id) | (ChatMessage.reader_id == user_id)
    ).delete(synchronize_session=False)

    # 2) 用户维度直引用表
    for model, col in (
        (AnswerRecord, "user_id"),
        (Checkin, "user_id"),
        (FocusSession, "user_id"),
        (PointLedger, "user_id"),
        (ReviewTask, "user_id"),
        (NotifySubscription, "user_id"),
        (Favorite, "user_id"),
        (Flashcard, "user_id"),
        (DocumentNote, "user_id"),
    ):
        db.session.query(model).filter(getattr(model, col) == user_id).delete(synchronize_session=False)
    for model in (Friendship,):
        db.session.query(model).filter(
            (model.user_id == user_id) | (model.friend_id == user_id)
        ).delete(synchronize_session=False)

    # 3) 模拟考
    exam_ids = [r[0] for r in db.session.query(MockExam.id).filter(MockExam.user_id == user_id)]
    if exam_ids:
        db.session.query(MockExamItem).filter(MockExamItem.exam_id.in_(exam_ids)).delete(synchronize_session=False)
        db.session.query(MockExam).filter(MockExam.id.in_(exam_ids)).delete(synchronize_session=False)

    # 4) 辅导会话与消息
    sess_ids = [r[0] for r in db.session.query(TutorSession.id).filter(TutorSession.user_id == user_id)]
    if sess_ids:
        db.session.query(TutorMessage).filter(TutorMessage.session_id.in_(sess_ids)).delete(synchronize_session=False)
        db.session.query(TutorSession).filter(TutorSession.id.in_(sess_ids)).delete(synchronize_session=False)

    # 5) 课程链：课程 → 文档 → 知识点 → 题目 → 答题记录
    course_ids = [r[0] for r in db.session.query(Course.id).filter(Course.user_id == user_id)]
    paths = []
    if course_ids:
        doc_ids = [r[0] for r in db.session.query(Document.id).filter(Document.course_id.in_(course_ids))]
        paths = _delete_document_rows(doc_ids) or []
        exam_ids = [r[0] for r in db.session.query(MockExam.id).filter(MockExam.course_id.in_(course_ids))]
        if exam_ids:
            db.session.query(MockExamItem).filter(MockExamItem.exam_id.in_(exam_ids)).delete(synchronize_session=False)
            db.session.query(MockExam).filter(MockExam.id.in_(exam_ids)).delete(synchronize_session=False)
        db.session.query(Course).filter(Course.id.in_(course_ids)).delete(synchronize_session=False)

    db.session.delete(user)
    db.session.commit()
    _remove_files(paths)
    return {"deleted": True, "id": user_id, "courses": len(course_ids)}


def _remove_files(paths):
    """删除上传的物理文件；失败不回滚数据库，仅记录日志。"""
    if not paths:
        return
    folder = current_app.config.get("UPLOAD_FOLDER", "")
    for name in paths:
        if not name:
            continue
        try:
            path = name if os.path.isabs(name) else os.path.join(folder, os.path.basename(name))
            if os.path.isfile(path):
                os.remove(path)
        except OSError as exc:
            current_app.logger.warning("删除上传文件失败 %s：%s", name, exc)
