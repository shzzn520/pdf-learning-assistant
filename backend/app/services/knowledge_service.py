"""知识点服务：列表、收藏、提问。"""

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import Favorite, KnowledgePoint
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
