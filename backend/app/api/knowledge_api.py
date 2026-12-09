"""知识点接口：列表、收藏、提问。"""

from flask import Blueprint, request

from ..schemas import AskIn
from ..security import current_user, login_required
from ..services import knowledge_service, retrieval_service
from .utils import json_body, ok

bp = Blueprint("knowledge", __name__)


@bp.get("/knowledge/favorites")
@login_required
def list_favorites():
    """GET /knowledge/favorites  列出当前用户收藏的全部知识点"""
    user = current_user()
    return ok(knowledge_service.list_favorites(user.id))


@bp.get("/knowledge/search")
@login_required
def search_knowledge():
    """GET /knowledge/search?q=关键词  跨课程检索知识点"""
    user = current_user()
    q = (request.args.get("q") or "").strip()
    return ok(knowledge_service.search(user.id, q))


@bp.get("/documents/<int:document_id>/knowledge")
@login_required
def list_knowledge(document_id: int):
    """GET /documents/{document_id}/knowledge"""
    user = current_user()
    return ok(knowledge_service.list_by_document(document_id, user.id))


@bp.post("/knowledge/<int:knowledge_id>/favorite")
@login_required
def favorite(knowledge_id: int):
    """POST /knowledge/{knowledge_id}/favorite  收藏/取消收藏"""
    user = current_user()
    return ok(knowledge_service.toggle_favorite(knowledge_id, user.id))


@bp.post("/knowledge/<int:knowledge_id>/ask")
@login_required
def ask(knowledge_id: int):
    """POST /knowledge/{knowledge_id}/ask  {question}"""
    user = current_user()
    data = json_body(AskIn)
    return ok(knowledge_service.ask(knowledge_id, user.id, data.question))


@bp.post("/documents/<int:document_id>/ask")
@login_required
def ask_document(document_id: int):
    """POST /documents/{document_id}/ask：检索文档知识点并回答，附可验证来源。"""
    user = current_user()
    data = json_body(AskIn)
    return ok(retrieval_service.ask_document(document_id, user.id, data.question))
