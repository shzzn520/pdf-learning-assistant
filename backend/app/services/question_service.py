"""题目服务：生成、查询、答题判分与复习联动。"""

from typing import List

from ..clock import local_day_bounds, local_today
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import AnswerRecord, KnowledgePoint, Question, utcnow
from . import ai_service, grading_service, mastery_service, question_bank_service, review_service
from .knowledge_service import get_owned_knowledge


def generate(kp_id: int, user_id: int, count: int, difficulty: str, types: List[str]) -> dict:
    """按知识点出题：**真题优先，AI 补足**。

    流程：
    1. 从真题题库按知识点标签检索（同一知识点已出过的真题不重复）；
    2. 数量不足时调用模型生成剩余题目；
    3. 返回 source_breakdown，前端据此标注“真题 / AI 生成”并做统计。
    """
    kp = get_owned_knowledge(kp_id, user_id)

    # 已在练习中出现过的真题不再重复落库，避免同一题反复出现
    existing = question_bank_service.existing_exam_questions(kp.id)
    candidates = question_bank_service.pick_for_knowledge(kp.id, count, difficulty, types)
    selected = [item for item in candidates if item.id not in existing][:count]

    exam_created = question_bank_service.materialize(kp, selected)

    # 真题不足时用 AI 补齐；难度为 mixed 时模型侧按 medium 处理
    remain = max(0, count - len(exam_created))
    ai_created = []
    if remain:
        rows = ai_service.generate_questions(
            kp, remain, difficulty if difficulty != "mixed" else "medium", types
        )
        for row in rows:
            question = Question(
                knowledge_point_id=kp.id,
                question_type=row["question_type"],
                difficulty=row["difficulty"],
                question_text=row["question_text"],
                options=row["options"],
                answer_text=row["answer_text"],
                explanation=row["explanation"],
                source_type="ai",
            )
            db.session.add(question)
            ai_created.append(question)

    db.session.commit()
    created = exam_created + ai_created
    # 返回时不带答案，防止练习页直接拿到正确答案
    return {
        "knowledge_point_id": kp.id,
        "count": len(created),
        "questions": [q.to_dict() for q in created],
        "source_breakdown": {"exam": len(exam_created), "ai": len(ai_created)},
    }


def list_by_knowledge(kp_id: int, user_id: int) -> list:
    """列出该知识点下的题目（不含答案）。

    每题附带当前用户的作答状态（answered / answer_count / last_is_correct），
    供练习页「退出后继续」：题目本身已持久化，未作答的题保留，
    重新进入时可从未答的第一题继续，答过的题展示上次对错。
    """
    kp = get_owned_knowledge(kp_id, user_id)
    questions = db.session.execute(
        db.select(Question)
        .where(Question.knowledge_point_id == kp.id)
        .order_by(Question.id.asc())
    ).scalars().all()

    # 聚合当前用户在本组题目上的作答记录：按题统计次数与最近一次对错
    states: dict = {}
    if questions:
        records = db.session.execute(
            db.select(AnswerRecord)
            .where(
                AnswerRecord.user_id == user_id,
                AnswerRecord.question_id.in_([q.id for q in questions]),
            )
            .order_by(AnswerRecord.answered_at.asc(), AnswerRecord.id.asc())
        ).scalars().all()
        for record in records:
            state = states.setdefault(
                record.question_id, {"count": 0, "last_is_correct": None}
            )
            state["count"] += 1
            state["last_is_correct"] = bool(record.is_correct)

    result = []
    for question in questions:
        data = question.to_dict()
        state = states.get(question.id)
        data["answered"] = bool(state and state["count"])
        data["answer_count"] = state["count"] if state else 0
        data["last_is_correct"] = state["last_is_correct"] if state else None
        result.append(data)
    return result


def answer(question_id: int, user_id: int, user_answer: str) -> dict:
    """提交答案：判分 → 存记录 → 更新复习计划（答错进错题本）。"""
    question = db.session.get(Question, question_id)
    if question is None:
        raise BizError(ErrorCode.QUESTION_NOT_FOUND, "题目不存在", 404)

    kp = db.session.get(KnowledgePoint, question.knowledge_point_id)
    if kp is None:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "题目关联的知识点已删除", 404)
    get_owned_knowledge(kp.id, user_id)          # 归属校验

    # 选择题先校验答案是否在选项范围内，越界直接 422，避免无效输入被记成错答
    grading_service.validate_answer(question, user_answer)

    # 复习间隔按「知识点×本地日」只推进一次：连点提交/网络重试产生的重复作答
    # 仍保留答题历史，但不应把间隔重复拉长（此前会把 1 天间隔叠成 2 天、4 天）。
    # 注意必须先查后落库：count 查询会触发 autoflush，把本次记录算进去就会永远跳过调度。
    today_start, today_end = local_day_bounds(local_today())
    answered_today = db.session.execute(
        db.select(db.func.count(AnswerRecord.id))
        .join(Question, Question.id == AnswerRecord.question_id)
        .where(
            AnswerRecord.user_id == user_id,
            Question.knowledge_point_id == kp.id,
            AnswerRecord.answered_at >= today_start,
            AnswerRecord.answered_at < today_end,
        )
    ).scalar_one()

    is_correct = grading_service.judge(question, user_answer)
    db.session.add(AnswerRecord(
        user_id=user_id,
        question_id=question.id,
        user_answer=str(user_answer)[:2000],
        is_correct=is_correct,
        answered_at=utcnow(),
    ))

    if not answered_today:
        review_service.schedule_after_answer(user_id, kp.id, is_correct)
    mastery_service.record_answer(user_id, kp.id, is_correct)
    db.session.commit()

    return {
        "is_correct": is_correct,
        "correct_answer": grading_service.correct_answer_text(question),
        "explanation": question.explanation or "",
    }
