"""题目服务：生成、查询、答题判分与复习联动。"""

from typing import List

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import AnswerRecord, KnowledgePoint, Question, utcnow
from . import ai_service, grading_service, review_service
from .knowledge_service import get_owned_knowledge


def generate(kp_id: int, user_id: int, count: int, difficulty: str, types: List[str]) -> dict:
    """按知识点生成题目并入库；先校验归属再调用模型（AGENTS 安全要求）。"""
    kp = get_owned_knowledge(kp_id, user_id)
    rows = ai_service.generate_questions(kp, count, difficulty, types)

    created = []
    for row in rows:
        question = Question(
            knowledge_point_id=kp.id,
            question_type=row["question_type"],
            difficulty=row["difficulty"],
            question_text=row["question_text"],
            options=row["options"],
            answer_text=row["answer_text"],
            explanation=row["explanation"],
        )
        db.session.add(question)
        created.append(question)

    db.session.commit()
    # 返回时不带答案，防止练习页直接拿到正确答案
    return {"knowledge_point_id": kp.id, "count": len(created),
            "questions": [q.to_dict() for q in created]}


def list_by_knowledge(kp_id: int, user_id: int) -> list:
    """列出该知识点下的题目（不含答案）。"""
    kp = get_owned_knowledge(kp_id, user_id)
    questions = db.session.execute(
        db.select(Question)
        .where(Question.knowledge_point_id == kp.id)
        .order_by(Question.id.asc())
    ).scalars().all()
    return [q.to_dict() for q in questions]


def answer(question_id: int, user_id: int, user_answer: str) -> dict:
    """提交答案：判分 → 存记录 → 更新复习计划（答错进错题本）。"""
    question = db.session.get(Question, question_id)
    if question is None:
        raise BizError(ErrorCode.QUESTION_NOT_FOUND, "题目不存在", 404)

    kp = db.session.get(KnowledgePoint, question.knowledge_point_id)
    if kp is None:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "题目关联的知识点已删除", 404)
    get_owned_knowledge(kp.id, user_id)          # 归属校验

    is_correct = grading_service.judge(question, user_answer)
    db.session.add(AnswerRecord(
        user_id=user_id,
        question_id=question.id,
        user_answer=str(user_answer)[:2000],
        is_correct=is_correct,
        answered_at=utcnow(),
    ))
    review_service.schedule_after_answer(user_id, kp.id, is_correct)
    db.session.commit()

    return {
        "is_correct": is_correct,
        "correct_answer": grading_service.correct_answer_text(question),
        "explanation": question.explanation or "",
    }
