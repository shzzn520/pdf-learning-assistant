"""课程接口：列表 / 创建 / 详情 / 修改（确认新增） / 删除（软删除）。"""
from flask import Blueprint, g, request
from pydantic import ValidationError

from ..errors import ERR_NOT_FOUND_COURSE, ERR_VALIDATION, ApiError, ok
from ..extensions import db
from ..models import Course
from ..schemas import CourseIn
from ..services.auth_service import login_required
from ..services import document_service

bp = Blueprint("course", __name__)


def _get_course(course_id):
    course = db.session.get(Course, int(course_id))
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_COURSE, "课程不存在")
    return course


@bp.get("/courses")
@login_required
def list_courses():
    rows = db.session.query(Course).filter(
        Course.user_id == g.current_user.id, Course.deleted_at.is_(None)
    ).order_by(Course.id.desc()).all()
    data = []
    for c in rows:
        docs = [d for d in c.documents if d.deleted_at is None]
        data.append({
            "id": c.id, "name": c.name, "description": c.description,
            "document_count": len(docs), "parsed_count": sum(1 for d in docs if d.status == "parsed"),
        })
    return ok({"courses": data})


@bp.post("/courses")
@login_required
def create_course():
    try:
        data = CourseIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])
    course = Course(user_id=g.current_user.id, name=data.name, description=data.description)
    db.session.add(course)
    db.session.commit()
    return ok({"id": course.id, "name": course.name, "description": course.description})


@bp.get("/courses/<int:course_id>")
@login_required
def get_course(course_id):
    c = _get_course(course_id)
    docs = [d for d in c.documents if d.deleted_at is None]
    return ok({
        "id": c.id, "name": c.name, "description": c.description,
        "documents": [document_service.serialize_document(d) for d in docs],
    })


@bp.put("/courses/<int:course_id>")
@login_required
def update_course(course_id):
    """已确认新增：满足 PRD 4.1「修改课程」。"""
    c = _get_course(course_id)
    try:
        data = CourseIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])
    c.name = data.name
    c.description = data.description
    db.session.commit()
    return ok({"id": c.id, "name": c.name, "description": c.description})


@bp.delete("/courses/<int:course_id>")
@login_required
def delete_course(course_id):
    from ..models import utcnow
    c = _get_course(course_id)
    c.deleted_at = utcnow()  # 软删除（AGENTS 数据库规范）
    db.session.commit()
    return ok({"deleted": True})
