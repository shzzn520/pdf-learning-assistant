"""复习与错题接口。"""

from flask import Blueprint, request

from ..schemas import ReviewCompleteIn
from ..security import current_user, login_required
from ..services import review_service
from .utils import json_body, ok

bp = Blueprint("review", __name__)


@bp.get("/review/today")
@login_required
def today():
    """GET /review/today  今日待复习 + 逾期任务 + 未来 7 天即将到期"""
    user = current_user()
    return ok(review_service.today_tasks(user.id))


@bp.post("/review/<int:task_id>/complete")
@login_required
def complete(task_id: int):
    """POST /review/{task_id}/complete  {result: know|unknown}"""
    user = current_user()
    data = json_body(ReviewCompleteIn)
    return ok(review_service.complete_task(task_id, user.id, data.result))


@bp.get("/mistakes")
@login_required
def mistakes():
    """GET /mistakes?course_id=&knowledge_point_id=（实现补充的筛选参数）"""
    user = current_user()
    course_id = _to_int_or_none(request.args.get("course_id"))
    kp_id = _to_int_or_none(request.args.get("knowledge_point_id"))
    page = _to_int_or_none(request.args.get("page")) or 1
    page_size = _to_int_or_none(request.args.get("page_size")) or 0
    return ok(review_service.list_mistakes(user.id, course_id, kp_id, page, page_size))


@bp.post("/mistakes/<int:question_id>/explain")
@login_required
def explain_mistake(question_id: int):
    """POST /mistakes/{question_id}/explain  错因归类与针对性讲解"""
    user = current_user()
    return ok(review_service.explain_mistake(question_id, user.id))


@bp.post("/mistakes/<int:question_id>/variant")
@login_required
def variant_mistake(question_id: int):
    """POST /mistakes/{question_id}/variant  错题举一反三变式题"""
    user = current_user()
    return ok(review_service.generate_variant(question_id, user.id))


@bp.delete("/mistakes/<int:record_id>")
@login_required
def remove_mistake(record_id: int):
    """DELETE /mistakes/{record_id}（实现补充，spec 3 错题本支持移除）"""
    user = current_user()
    return ok(review_service.remove_mistake(record_id, user.id))


def _to_int_or_none(raw):
    """查询参数安全转 int，非法值按未传处理。"""
    raw = (raw or "").strip()
    return int(raw) if raw.isdigit() else None
