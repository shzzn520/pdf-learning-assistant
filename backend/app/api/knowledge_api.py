"""知识点接口：列表 / 收藏 / 提问（含页码来源）。"""
from flask import Blueprint, g, request
from pydantic import ValidationError

from ..errors import ERR_NOT_FOUND_DOCUMENT, ERR_NOT_FOUND_KNOWLEDGE, ERR_VALIDATION, ApiError, ok
from ..extensions import db
from ..models import Course, Document, Favorite, KnowledgePoint
from ..schemas import AskIn, FavoriteIn
from ..services import ai_service
from ..services.auth_service import login_required

bp = Blueprint("knowledge", __name__)


def _get_kp(knowledge_id):
    kp = db.session.get(KnowledgePoint, int(knowledge_id))
    if kp is None:
        raise ApiError(ERR_NOT_FOUND_KNOWLEDGE, "知识点不存在")
    doc = db.session.get(Document, kp.document_id)
    course = db.session.get(Course, doc.course_id) if doc else None
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_KNOWLEDGE, "知识点不存在")
    return kp


def _serialize_kp(kp):
    fav = db.session.query(Favorite).filter_by(user_id=g.current_user.id, knowledge_point_id=kp.id).first()
    return {
        "id": kp.id, "title": kp.title, "content": kp.content, "summary": kp.summary,
        "page_start": kp.page_start, "page_end": kp.page_end, "section_title": kp.section_title,
        "favorited": fav is not None,
    }


@bp.get("/documents/<int:document_id>/knowledge")
@login_required
def list_knowledge(document_id):
    doc = db.session.get(Document, int(document_id))
    if doc is None or doc.deleted_at is not None:
        raise ApiError(ERR_NOT_FOUND_DOCUMENT, "文档不存在")
    course = db.session.get(Course, doc.course_id)
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_DOCUMENT, "文档不存在")
    rows = db.session.query(KnowledgePoint).filter_by(document_id=doc.id).order_by(KnowledgePoint.id).all()
    return ok({"summary": doc.summary, "knowledge_points": [_serialize_kp(k) for k in rows]})


@bp.post("/knowledge/<int:knowledge_id>/favorite")
@login_required
def favorite(knowledge_id):
    kp = _get_kp(knowledge_id)
    try:
        data = FavoriteIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError:
        data = FavoriteIn()
    existing = db.session.query(Favorite).filter_by(user_id=g.current_user.id, knowledge_point_id=kp.id).first()
    if data.favorited:
        if existing is None:
            db.session.add(Favorite(user_id=g.current_user.id, knowledge_point_id=kp.id))
            db.session.commit()
        return ok({"favorited": True})
    if existing is not None:
        db.session.delete(existing)
        db.session.commit()
    return ok({"favorited": False})


@bp.post("/knowledge/<int:knowledge_id>/ask")
@login_required
def ask(knowledge_id):
    """spec 4：回答包含 sources 页码来源（AC-10）。知识 id 以路径为准，兼容 body。"""
    kp = _get_kp(knowledge_id)
    try:
        data = AskIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])
    sources = [{"page_start": kp.page_start or 1, "page_end": kp.page_end or kp.page_start or 1}]
    result = ai_service.answer_question(data.question, kp.content or kp.summary or "", sources)
    return ok(result)
