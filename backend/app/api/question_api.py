"""题目接口：生成 / 列表 / 提交答案（判分、错题记录、触发复习任务）。"""
from flask import Blueprint, g, request
from pydantic import ValidationError

from ..errors import ERR_NOT_FOUND_KNOWLEDGE, ERR_NOT_FOUND_QUESTION, ERR_VALIDATION, ApiError, ok
from ..extensions import db
from ..models import (
    AnswerRecord, Course, Document, KnowledgePoint, Question, ReviewTask, utcnow,
)
from ..schemas import AnswerIn, QuestionGenerateIn
from ..services import ai_service, grading_service, review_service
from ..services.auth_service import login_required

bp = Blueprint("question", __name__)


def _get_kp(knowledge_id):
    kp = db.session.get(KnowledgePoint, int(knowledge_id))
    if kp is None:
        raise ApiError(ERR_NOT_FOUND_KNOWLEDGE, "知识点不存在")
    doc = db.session.get(Document, kp.document_id)
    course = db.session.get(Course, doc.course_id) if doc else None
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_KNOWLEDGE, "知识点不存在")
    return kp


def _serialize_question(q, include_answer=False):
    data = {
        "id": q.id, "question_type": q.question_type, "difficulty": q.difficulty,
        "question_text": q.question_text, "options": q.options_json,
        "page_start": q.page_start, "page_end": q.page_end,
    }
    if include_answer:
        data.update({"answer_text": q.answer_text, "explanation": q.explanation})
    return data


@bp.post("/knowledge/<int:knowledge_id>/generate-questions")
@login_required
def generate_questions(knowledge_id):
    """TechDesign 路径参数为准；spec 请求体 knowledge_point_id 兼容（以路径优先）。"""
    kp = _get_kp(knowledge_id)
    try:
        data = QuestionGenerateIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])
    generated = ai_service.generate_questions(
        {"title": kp.title, "content": kp.content, "summary": kp.summary,
         "page_start": kp.page_start, "page_end": kp.page_end},
        count=data.count, difficulty=data.difficulty, types=data.types,
    )
    created = []
    for gq in generated:
        q = Question(
            knowledge_point_id=kp.id, question_type=gq.question_type, difficulty=gq.difficulty,
            question_text=gq.question_text, options_json=gq.options, answer_text=gq.answer_text,
            explanation=gq.explanation, page_start=gq.page_start, page_end=gq.page_end,
        )
        db.session.add(q)
        created.append(q)
    db.session.commit()
    return ok({"count": len(created), "questions": [_serialize_question(q) for q in created]})


@bp.get("/questions/<int:knowledge_id>")
@login_required
def list_questions(knowledge_id):
    """按知识点列出题目（TechDesign 路径语义：/questions/{knowledge_id}）。"""
    kp = _get_kp(knowledge_id)
    rows = db.session.query(Question).filter_by(knowledge_point_id=kp.id).order_by(Question.id).all()
    return ok({"questions": [_serialize_question(q) for q in rows]})


@bp.post("/questions/<int:question_id>/answer")
@login_required
def answer(question_id):
    q = db.session.get(Question, int(question_id))
    if q is None:
        raise ApiError(ERR_NOT_FOUND_QUESTION, "题目不存在")
    kp = _get_kp(q.knowledge_point_id)  # 复用归属校验
    try:
        data = AnswerIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])

    is_correct = grading_service.grade(q.question_type, q.answer_text, data.answer)
    record = AnswerRecord(
        user_id=g.current_user.id, question_id=q.id,
        user_answer=data.answer, is_correct=is_correct,
    )
    db.session.add(record)

    # 答错 → 加入错题本（以错题记录体现）+ 安排次日复习；答对 → 按艾宾浩斯更新任务
    if not is_correct:
        task = ReviewTask(
            user_id=g.current_user.id, knowledge_point_id=kp.id,
            due_at=utcnow(), status="pending", ease_factor=2.5, review_count=0,
        )
        db.session.add(task)
    db.session.commit()

    return ok({
        "is_correct": is_correct, "correct_answer": q.answer_text,
        "explanation": q.explanation or "", "answer_record_id": record.id,
    })
