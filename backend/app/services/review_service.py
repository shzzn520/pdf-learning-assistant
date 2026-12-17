"""复习与错题服务：简化 SM-2 + 艾宾浩斯天级序列。"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from ..clock import local_day_bounds, local_today, utc_iso
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import AnswerRecord, Document, KnowledgePoint, Question, ReviewTask, utcnow
from . import grading_service, points_service
from .knowledge_service import get_owned_knowledge

# 已确认决策：天级序列 1/2/4/7/15/30；答错次日复习
EBBINGHAUS_INTERVALS = [1, 2, 4, 7, 15, 30]


def _interval_days(review_count: int, ease_factor: float) -> int:
    """按复习次数取基准间隔，用 ease_factor 微调，最小 1 天。"""
    index = max(0, min(review_count - 1, len(EBBINGHAUS_INTERVALS) - 1))
    base = EBBINGHAUS_INTERVALS[index]
    days = round(base * float(ease_factor) / 2.5)
    return max(1, days)


def schedule_after_answer(user_id: int, kp_id: int, is_correct: bool) -> Optional[ReviewTask]:
    """答题后更新复习计划：答错次日重来，答对按序列延长。"""
    task = db.session.execute(
        db.select(ReviewTask)
        .where(
            ReviewTask.user_id == user_id,
            ReviewTask.knowledge_point_id == kp_id,
            ReviewTask.status == ReviewTask.STATUS_PENDING,
        )
        .order_by(ReviewTask.id.desc())
    ).scalars().first()

    if task is None:
        task = ReviewTask(
            user_id=user_id,
            knowledge_point_id=kp_id,
            due_at=utcnow() + timedelta(days=1),
            status=ReviewTask.STATUS_PENDING,
            ease_factor=2.5,
            review_count=0,
        )
        db.session.add(task)

    ease = float(task.ease_factor or 2.5)
    if is_correct:
        task.review_count = int(task.review_count or 0) + 1
        task.ease_factor = min(3.0, round(ease + 0.05, 2))
        days = _interval_days(task.review_count, float(task.ease_factor))
    else:
        # 答错：重置进度，次日必须复习
        task.review_count = 0
        task.ease_factor = max(1.3, round(ease - 0.2, 2))
        days = 1

    task.due_at = utcnow() + timedelta(days=days)
    task.status = ReviewTask.STATUS_PENDING
    return task


def today_tasks(user_id: int) -> Dict[str, List[dict]]:
    """今日待复习 + 已逾期任务 + 即将到期（未来 7 天）。

    首次学习后任务按艾宾浩斯排到次日，因此「今日」为空是正常状态；
    额外返回 upcoming，让前端能展示「明天/3 天后要复习什么」，
    避免用户以为复习计划没有生效（AC-07 的可解释性）。
    """
    # 「今日/逾期/即将到期」必须按北京时间（UTC+8）的自然日切分。
    # 此前用 utcnow() 的 UTC 零点，在 UTC+8 的 00:00–08:00 之间会把
    # 本地次日的复习任务误判进「今日」，与 clock.py 的既定口径不一致。
    day_start, day_end = local_day_bounds(local_today())
    horizon = day_end + timedelta(days=6)

    tasks = db.session.execute(
        db.select(ReviewTask)
        .where(
            ReviewTask.user_id == user_id,
            ReviewTask.status == ReviewTask.STATUS_PENDING,
            ReviewTask.due_at < horizon,
        )
        .order_by(ReviewTask.due_at.asc())
    ).scalars().all()

    today, overdue, upcoming = [], [], []
    for task in tasks:
        if task.due_at < day_start:
            overdue.append(task.to_dict(overdue=True))
        elif task.due_at < day_end:
            today.append(task.to_dict(overdue=False))
        else:
            upcoming.append(task.to_dict(overdue=False))
    return {
        "today": today,
        "overdue": overdue,
        "upcoming": upcoming,
        "total": len(today) + len(overdue),
    }


def complete_task(task_id: int, user_id: int, result: str = "know") -> dict:
    """完成/跳过复习：更新状态并算出下一次到期时间（AC-08）。"""
    task = db.session.get(ReviewTask, task_id)
    if task is None:
        raise BizError(ErrorCode.TASK_NOT_FOUND, "复习任务不存在", 404)
    if task.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权操作该任务", 403)
    # 状态校验：同一任务只能完成一次，避免重复点击生成多条后续任务
    if task.status != ReviewTask.STATUS_PENDING:
        raise BizError(ErrorCode.VALIDATION, "该复习任务已处理，不能重复完成", 400)

    if result == "unknown":
        task.status = ReviewTask.STATUS_SKIPPED
        task.review_count = 0
        days = 1
    else:
        task.status = ReviewTask.STATUS_COMPLETED
        task.review_count = int(task.review_count or 0) + 1
        task.ease_factor = min(3.0, round(float(task.ease_factor or 2.5) + 0.05, 2))
        days = _interval_days(task.review_count, float(task.ease_factor))

    next_due = utcnow() + timedelta(days=days)

    # 为后续复习建一条新的待办，保证任务链不断
    db.session.add(ReviewTask(
        user_id=user_id,
        knowledge_point_id=task.knowledge_point_id,
        due_at=next_due,
        status=ReviewTask.STATUS_PENDING,
        ease_factor=task.ease_factor,
        review_count=task.review_count,
    ))
    db.session.commit()

    # 完成即加分：掌握与「再看看」给不同分值，流水以任务 ID 去重
    reason = (
        points_service.REASON_REVIEW_KNOW if result == "know"
        else points_service.REASON_REVIEW_UNKNOWN
    )
    points = points_service.award(user_id, reason, str(task.id))
    return {
        "task_id": task.id,
        "status": task.status,
        "next_due_at": utc_iso(next_due),
        "interval_days": days,
        "points_earned": int(points["amount"]),
        "points_total": int(points["points_total"]),
        "reason_label": points["reason_label"],
    }


def list_mistakes(
    user_id: int, course_id: int = None, kp_id: int = None,
    page: int = 1, page_size: int = 0,
) -> List[dict]:
    """错题本：同一题聚合错误次数，按最近答错时间倒序。

    一次 join 取出题目/知识点/文档，消除逐条 db.session.get 的 N+1；
    page_size>0 时按页码切片，默认 0 保持旧行为（返回全部）。
    """
    stmt = (
        db.select(AnswerRecord, Question, KnowledgePoint, Document)
        .join(Question, AnswerRecord.question_id == Question.id)
        .join(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .where(
            AnswerRecord.user_id == user_id,
            AnswerRecord.is_correct.is_(False),
            AnswerRecord.removed_at.is_(None),
        )
        .order_by(AnswerRecord.answered_at.desc())
    )
    if kp_id:
        stmt = stmt.where(Question.knowledge_point_id == kp_id)
    if course_id:
        stmt = stmt.where(Document.course_id == course_id)
    stmt = stmt.where(Document.deleted_at.is_(None))

    rows = db.session.execute(stmt).all()

    grouped: Dict[int, dict] = {}
    for record, question, kp, _doc in rows:
        item = grouped.get(question.id)
        if item is None:
            # 错题按 answered_at desc 排序，首条即最近一次答错，用它填充详情字段。
            # 用户答案与正确答案均为已有数据：AnswerRecord.user_answer / Question.answer_text。
            source_type = question.source_type or "ai"
            source = (
                question.exam_question.to_source_dict()
                if source_type == "exam" and question.exam_question is not None
                else None
            )
            grouped[question.id] = {
                "record_id": record.id,
                "question_id": question.id,
                "question_text": question.question_text,
                "question_type": question.question_type,
                "options": question.options or [],
                "difficulty": question.difficulty,
                "knowledge_point_id": question.knowledge_point_id,
                "knowledge_title": kp.title,
                "user_answer": record.user_answer or "",
                "correct_answer": grading_service.correct_answer_text(question),
                "explanation": question.explanation or "",
                "source_type": source_type,
                "source": source,
                "wrong_count": 1,
                "last_answered_at": utc_iso(record.answered_at),
            }
        else:
            item["wrong_count"] += 1

    result = list(grouped.values())
    if page_size > 0:
        start = (max(1, int(page)) - 1) * int(page_size)
        result = result[start:start + int(page_size)]
    return result


def explain_mistake(question_id: int, user_id: int) -> dict:
    """错题针对性讲解：错因归类 + 一步式提示，绑定原文来源。

    复用 ai_service 的降级链路；Mock 模式返回模板化讲解，保证离线可演示。
    """
    from . import ai_service

    record = db.session.execute(
        db.select(AnswerRecord).where(
            AnswerRecord.question_id == question_id,
            AnswerRecord.user_id == user_id,
            AnswerRecord.is_correct.is_(False),
            AnswerRecord.removed_at.is_(None),
        ).order_by(AnswerRecord.answered_at.desc()).limit(1)
    ).scalars().first()
    if record is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "错题记录不存在", 404)

    question = db.session.get(Question, question_id)
    kp = db.session.get(KnowledgePoint, question.knowledge_point_id)
    if kp is None:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "知识点不存在", 404)
    sources = [{
        "page_start": kp.page_start,
        "page_end": kp.page_end,
        "knowledge_point_id": kp.id,
        "title": kp.title,
    }]

    categories = ["概念混淆", "计算失误", "审题偏差", "记忆遗忘"]
    if not ai_service._use_real_model():
        # 模板兜底：按题型给出可执行的复习动作，不编造具体错因
        hint = (
            f"回到第 {kp.page_start}-{kp.page_end} 页，重读「{kp.title}」相关段落，"
            "先写出关键结论，再对照自己的作答找出差异。"
        )
        return {
            "question_id": question_id,
            "category": "待归类",
            "explanation": hint,
            "sources": sources,
        }

    prompt = (
        "你是学习导师。针对这道错题，先判断错因属于"
        "「概念混淆/计算失误/审题偏差/记忆遗忘」中的哪一类，"
        "再给出一步式提示与同类题复习建议。不要直接公布最终答案。\n"
        f"题目：{question.question_text}\n"
        f"学生答案：{record.user_answer}\n"
        f"资料（第 {kp.page_start}-{kp.page_end} 页）：{kp.content[:2000]}\n\n"
        "只输出 JSON：{\"category\": \"...\", \"explanation\": \"...\"}。"
    )
    raw = ai_service._with_mock_fallback(
        lambda: ai_service._chat([{"role": "user", "content": prompt}]),
        lambda: '{"category": "待归类", "explanation": "请回看原文并重新推导。"}',
    )
    data = ai_service._loads_json(raw)
    category = str(data.get("category") or "待归类")
    if category not in categories:
        category = "待归类"
    return {
        "question_id": question_id,
        "category": category,
        "explanation": str(data.get("explanation") or "请回看原文并重新推导。"),
        "sources": sources,
    }


def generate_variant(question_id: int, user_id: int) -> dict:
    """错题举一反三：基于错题所属知识点生成 1 道同类巩固变式题（不下发答案）。"""
    from . import ai_service

    question = db.session.get(Question, question_id)
    if question is None:
        raise BizError(ErrorCode.QUESTION_NOT_FOUND, "题目不存在", 404)
    kp = db.session.get(KnowledgePoint, question.knowledge_point_id)
    if kp is None:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "知识点不存在", 404)
    get_owned_knowledge(kp.id, user_id)
    # 与错因讲解保持一致：只有调用者本人的有效错题才能生成变式，
    # 否则传入他人题目 ID 时仍可能借自己的知识点越权触发 AI 生成。
    record = db.session.execute(
        db.select(AnswerRecord).where(
            AnswerRecord.question_id == question_id,
            AnswerRecord.user_id == user_id,
            AnswerRecord.is_correct.is_(False),
            AnswerRecord.removed_at.is_(None),
        ).order_by(AnswerRecord.answered_at.desc()).limit(1)
    ).scalars().first()
    if record is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "错题记录不存在", 404)

    qtype = question.question_type or "single"
    diff = question.difficulty or "medium"
    rows = ai_service.generate_questions(kp, 1, diff, [qtype])
    if not rows:
        raise BizError(ErrorCode.AI_FAILED, "变式题生成失败，请稍后重试", 502)

    row = rows[0]
    variant = Question(
        knowledge_point_id=kp.id,
        question_type=row["question_type"],
        difficulty=row["difficulty"],
        question_text=row["question_text"],
        options=row["options"],
        answer_text=row["answer_text"],
        explanation=row["explanation"],
        source_type="ai",
    )
    db.session.add(variant)
    db.session.commit()
    return {
        "source_question_id": question_id,
        "knowledge_point_id": kp.id,
        "question": variant.to_dict(),
    }


def remove_mistake(record_id: int, user_id: int) -> dict:
    """从错题本移除：软标记，保留答题记录用于统计。

    注意：错题本按「题」聚合（同一题答错多次只显示一条），
    所以移除时要把该题所有未移除的错误记录一起标记，
    否则删掉最新一条后旧记录会让这道题立刻「复活」。
    """
    record = db.session.get(AnswerRecord, record_id)
    if record is None or record.user_id != user_id or record.removed_at is not None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "错题记录不存在或已移除", 404)

    now = utcnow()
    siblings = db.session.execute(
        db.select(AnswerRecord).where(
            AnswerRecord.user_id == user_id,
            AnswerRecord.question_id == record.question_id,
            AnswerRecord.is_correct.is_(False),
            AnswerRecord.removed_at.is_(None),
        )
    ).scalars().all()
    for item in siblings:
        item.removed_at = now
    db.session.commit()
    return {"record_id": record.id, "question_id": record.question_id, "removed": True, "removed_count": len(siblings)}
