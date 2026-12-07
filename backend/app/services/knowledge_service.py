"""知识点服务：列表、收藏、提问。"""

from sqlalchemy import or_

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import Course, Document, Favorite, KnowledgePoint
from . import ai_service
from .document_service import get_owned_document


def get_owned_knowledge(kp_id: int, user_id: int) -> KnowledgePoint:
    """取知识点并沿 document → course 校验归属。"""
    kp = db.session.get(KnowledgePoint, kp_id)
    if kp is None:
        raise BizError(ErrorCode.KNOWLEDGE_NOT_FOUND, "知识点不存在", 404)
    get_owned_document(kp.document_id, user_id)
    return kp


def list_by_document(document_id: int, user_id: int) -> list:
    """按文档列出知识点，标注收藏状态。"""
    doc = get_owned_document(document_id, user_id)
    favorites = set(db.session.execute(
        db.select(Favorite.knowledge_point_id).where(Favorite.user_id == user_id)
    ).scalars().all())
    return [kp.to_dict(favorited=kp.id in favorites) for kp in doc.knowledge_points]


def toggle_favorite(kp_id: int, user_id: int) -> dict:
    """收藏/取消收藏：已收藏则取消，未收藏则新增。"""
    kp = get_owned_knowledge(kp_id, user_id)
    fav = db.session.execute(
        db.select(Favorite).where(
            Favorite.user_id == user_id, Favorite.knowledge_point_id == kp.id
        )
    ).scalar_one_or_none()

    if fav is None:
        db.session.add(Favorite(user_id=user_id, knowledge_point_id=kp.id))
        favorited = True
    else:
        db.session.delete(fav)
        favorited = False
    db.session.commit()
    return {"knowledge_point_id": kp.id, "favorited": favorited}


def ask(kp_id: int, user_id: int, question: str) -> dict:
    """针对知识点提问，返回回答与页码来源（AC-10）。"""
    kp = get_owned_knowledge(kp_id, user_id)
    answer, sources = ai_service.answer_question(kp, question)
    return {"answer": answer, "sources": sources}


def _enrich_kp(kp: KnowledgePoint, doc: Document, course: Course, favorited: bool) -> dict:
    """补充所属课程与文档元信息，方便跨课程列表跳转。"""
    item = kp.to_dict(favorited=favorited)
    item["course_id"] = course.id
    item["course_name"] = course.name
    item["document_name"] = doc.filename
    item["file_format"] = doc.file_format or "pdf"
    return item


def list_favorites(user_id: int) -> list:
    """列出当前用户收藏的全部知识点（按收藏时间倒序，排除已删除课程/文档）。"""
    rows = db.session.execute(
        db.select(KnowledgePoint, Document, Course)
        .join(Favorite, Favorite.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            Favorite.user_id == user_id,
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
        .order_by(Favorite.created_at.desc(), Favorite.id.desc())
    ).all()
    return [_enrich_kp(kp, doc, course, True) for kp, doc, course in rows]


def search(user_id: int, query: str, limit: int = 30) -> list:
    """跨课程检索知识点（匹配标题、摘要与正文，排除已删除资源）。"""
    keyword = (query or "").strip()
    if not keyword:
        return []
    safe_limit = max(1, min(int(limit or 30), 50))
    # 转义 LIKE 通配符：用户输入 % / _ 不应变成「匹配全部」或「匹配单字符」
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"

    favorites = set(db.session.execute(
        db.select(Favorite.knowledge_point_id).where(Favorite.user_id == user_id)
    ).scalars().all())

    rows = db.session.execute(
        db.select(KnowledgePoint, Document, Course)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
            or_(
                KnowledgePoint.title.ilike(pattern, escape="\\"),
                KnowledgePoint.summary.ilike(pattern, escape="\\"),
                KnowledgePoint.content.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(KnowledgePoint.id.desc())
        .limit(safe_limit)
    ).all()
    return [_enrich_kp(kp, doc, course, kp.id in favorites) for kp, doc, course in rows]
