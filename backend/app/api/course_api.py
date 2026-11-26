"""课程接口：列表、创建、详情、修改、删除。"""

from flask import Blueprint

from ..schemas import CourseCreateIn, CourseUpdateIn
from ..security import current_user, login_required
from ..services import course_service
from .utils import json_body, ok

bp = Blueprint("course", __name__)


@bp.get("/courses")
@login_required
def list_courses():
    """GET /courses"""
    user = current_user()
    return ok(course_service.list_courses(user.id))


@bp.post("/courses")
@login_required
def create_course():
    """POST /courses  {name, description?}"""
    user = current_user()
    data = json_body(CourseCreateIn)
    return ok(course_service.create_course(user.id, data.name, data.description))


@bp.get("/courses/<int:course_id>")
@login_required
def course_detail(course_id: int):
    """GET /courses/{course_id}"""
    user = current_user()
    return ok(course_service.course_detail(course_id, user.id))


@bp.put("/courses/<int:course_id>")
@login_required
def update_course(course_id: int):
    """PUT /courses/{course_id}  {name?, description?}"""
    user = current_user()
    data = json_body(CourseUpdateIn)
    return ok(course_service.update_course(course_id, user.id, data.name, data.description))


@bp.delete("/courses/<int:course_id>")
@login_required
def delete_course(course_id: int):
    """DELETE /courses/{course_id}"""
    user = current_user()
    return ok(course_service.delete_course(course_id, user.id))
