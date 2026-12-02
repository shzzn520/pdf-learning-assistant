"""课程服务：全部操作都校验资源归属（AGENTS 后端规范）。"""

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import Course, Document, utcnow


def list_courses(user_id: int) -> list:
    """列出未删除课程，附带文档数量，按更新时间倒序。"""
    courses = db.session.execute(
        db.select(Course)
        .where(Course.user_id == user_id, Course.deleted_at.is_(None))
        .order_by(Course.updated_at.desc())
    ).scalars().all()
    if not courses:
        return []

    ids = [c.id for c in courses]
    rows = db.session.execute(
        db.select(Document.course_id, db.func.count(Document.id))
        .where(Document.course_id.in_(ids), Document.deleted_at.is_(None))
        .group_by(Document.course_id)
    ).all()
    counts = {course_id: count for course_id, count in rows}
    return [c.to_dict(document_count=counts.get(c.id, 0)) for c in courses]


def create_course(user_id: int, name: str, description: str = None) -> dict:
    """新建课程：名称必填且去空格。"""
    course = Course(user_id=user_id, name=name.strip(), description=(description or "").strip() or None)
    db.session.add(course)
    db.session.commit()
    return course.to_dict()


def get_owned_course(course_id: int, user_id: int) -> Course:
    """取课程并校验归属；不存在返回 1001，非本人返回 1006。"""
    course = db.session.get(Course, course_id)
    if course is None or course.deleted_at is not None:
        raise BizError(ErrorCode.COURSE_NOT_FOUND, "课程不存在", 404)
    if course.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权访问该课程", 403)
    return course


def course_detail(course_id: int, user_id: int) -> dict:
    """课程详情：含文档列表（不含已删除）。"""
    course = get_owned_course(course_id, user_id)
    documents = db.session.execute(
        db.select(Document)
        .where(Document.course_id == course.id, Document.deleted_at.is_(None))
        .order_by(Document.created_at.desc())
    ).scalars().all()

    data = course.to_dict(document_count=len(documents))
    data["documents"] = [doc.to_dict() for doc in documents]
    return data


def update_course(course_id: int, user_id: int, name: str = None, description: str = None) -> dict:
    """修改课程：至少传一个字段；description 传空串表示清空。"""
    course = get_owned_course(course_id, user_id)
    if name is None and description is None:
        raise BizError(ErrorCode.VALIDATION, "没有需要修改的字段", 422)

    if name is not None:
        course.name = name.strip()
    if description is not None:
        course.description = description.strip() or None
    course.updated_at = utcnow()
    db.session.commit()
    return course.to_dict()


def delete_course(course_id: int, user_id: int) -> dict:
    """删除课程：软删课程与文档，并清理文件与关联数据。"""
    from .document_service import purge_document_related, remove_document_file

    course = get_owned_course(course_id, user_id)
    documents = db.session.execute(
        db.select(Document).where(Document.course_id == course.id, Document.deleted_at.is_(None))
    ).scalars().all()

    for doc in documents:
        purge_document_related(doc)
        doc.deleted_at = utcnow()

    course.deleted_at = utcnow()
    db.session.commit()
    for doc in documents:
        remove_document_file(doc)
    return {"id": course.id, "deleted_documents": len(documents)}
