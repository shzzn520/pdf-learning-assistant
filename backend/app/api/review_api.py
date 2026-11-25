"""复习接口：今日任务 / 完成任务（艾宾浩斯间隔更新） / 错题本。"""
from flask import Blueprint, g, request
from pydantic import ValidationError

from ..errors import ERR_NOT_FOUND_TASK, ERR_VALIDATION, ApiError, ok
from ..extensions import db
from ..models import AnswerRecord, KnowledgePoint, Question, ReviewTask, utcnow
from ..schemas import ReviewCompleteIn
from ..services import review_service
from ..services.auth_service import login_required

bp = Blueprint("review", __name__)


def _task_detail(task):
    kp = db.session.get(KnowledgePoint, task.knowledge_point_id)
    return {
        "id": task.id,
        "knowledge_point_id": task.knowledge_point_id,
        "title": kp.title if kp else "",
        "summary": kp.summary if kp else "",
        "page_start": kp.page_start if kp else None,
        "page_end": kp.page_end if kp else None,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "status": task.status,
        "review_count": task.review_count,
        "is_overdue": bool(task.due_at and task.due_at < utcnow()),
    }


@bp.get("/review/today")
@login_required
def today_review():
    now = utcnow()
    rows = db.session.query(ReviewTask).filter(
        ReviewTask.user_id == g.current_user.id,
        ReviewTask.status == "pending",
        ReviewTask.due_at <= now,
    ).order_by(ReviewTask.due_at).all()
    overdue = [t for t in rows if t.due_at.date() < now.date()]
    return ok({"tasks": [_task_detail(t) for t in rows], "overdue_count": len(overdue)})


@bp.post("/review/<int:task_id>/complete")
@login_required
def complete_review(task_id):
    task = db.session.get(ReviewTask, int(task_id))
    if task is None or task.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_TASK, "复习任务不存在")
    try:
        data = ReviewCompleteIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError:
        data = ReviewCompleteIn()
    if data.is_correct:
        next_due, ef, count = review_service.next_due(
            utcnow(), task.review_count, float(task.ease_factor), True
        )
        task.due_at = next_due
        task.ease_factor = ef
        task.review_count = count
        task.status = "pending"  # 完成后生成下一次任务，仍是待办
    else:
        # 答错：按艾宾浩斯规则安排次日复习（review_service.next_due 的答错分支）
        next_due, ef, count = review_service.next_due(
            utcnow(), task.review_count, float(task.ease_factor), False
        )
        task.due_at = next_due
        task.ease_factor = ef
        task.review_count = count
        task.status = "pending"
    db.session.commit()
    return ok({
        "next_due_at": task.due_at.isoformat(),
        "ease_factor": float(task.ease_factor),
        "review_count": task.review_count,
    })


@bp.get("/mistakes")
@login_required
def mistakes():
    """错题本：答错的答题记录，按知识点/文档筛选，含错误次数。"""
    document_id = request.args.get("document_id", type=int)
    knowledge_id = request.args.get("knowledge_point_id", type=int)
    q = db.session.query(AnswerRecord, Question, KnowledgePoint).join(
        Question, AnswerRecord.question_id == Question.id
    ).join(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id).filter(
        AnswerRecord.user_id == g.current_user.id,
        AnswerRecord.is_correct.is_(False),
    )
    if knowledge_id:
        q = q.filter(KnowledgePoint.id == knowledge_id)
    if document_id:
        q = q.filter(KnowledgePoint.document_id == document_id)
    rows = q.order_by(AnswerRecord.answered_at.desc()).all()

    # 统计每个知识点的错误次数
    counts = {}
    for rec, question, kp in rows:
        counts[kp.id] = counts.get(kp.id, 0) + 1
    data = []
    for rec, question, kp in rows:
        data.append({
            "answer_record_id": rec.id,
            "question_id": question.id,
            "knowledge_point_id": kp.id,
            "knowledge_title": kp.title,
            "question_type": question.question_type,
            "question_text": question.question_text,
            "user_answer": rec.user_answer,
            "correct_answer": question.answer_text,
            "explanation": question.explanation,
            "wrong_count": counts[kp.id],
        })
    return ok({"mistakes": data})


@bp.delete("/mistakes/<int:record_id>")
@login_required
def remove_mistake(record_id):
    """实现补充：spec 3 错题本「移除」能力，按答题记录移除。"""
    rec = db.session.get(AnswerRecord, int(record_id))
    if rec is None or rec.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_TASK, "错题记录不存在")
    db.session.delete(rec)
    db.session.commit()
    return ok({"deleted": True})
