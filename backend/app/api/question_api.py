"""题目接口：生成、查询、答题。"""

from flask import Blueprint

from ..errors import BizError, ErrorCode
from ..schemas import AnswerIn, GenerateQuestionsIn
from ..security import current_user, login_required
from ..services import question_service
from .utils import json_body, ok

bp = Blueprint("question", __name__)


@bp.post("/knowledge/<int:knowledge_id>/generate-questions")
@login_required
def generate(knowledge_id: int):
    """POST /knowledge/{knowledge_id}/generate-questions
    {count, difficulty, types[], knowledge_point_id?}
    知识点 ID 以路径参数为准，请求体中的同名字段仅作兼容（档案「接口形态差异」）。
    """
    user = current_user()
    data = json_body(GenerateQuestionsIn)
    if data.knowledge_point_id and data.knowledge_point_id != knowledge_id:
        raise BizError(ErrorCode.VALIDATION, "路径知识点与请求体不一致", 422)

    return ok(question_service.generate(
        knowledge_id, user.id, data.count, data.difficulty, data.types
    ))


@bp.get("/questions/<int:knowledge_id>")
@login_required
def list_questions(knowledge_id: int):
    """GET /questions/{knowledge_id}  不带答案，防止练习页直接拿到正确选项"""
    user = current_user()
    return ok(question_service.list_by_knowledge(knowledge_id, user.id))


@bp.post("/questions/<int:question_id>/answer")
@login_required
def answer(question_id: int):
    """POST /questions/{question_id}/answer  {answer}"""
    user = current_user()
    data = json_body(AnswerIn)
    return ok(question_service.answer(question_id, user.id, data.answer))
