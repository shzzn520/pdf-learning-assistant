"""知识点接口：列表、收藏、提问。"""

from flask import Blueprint

from ..schemas import AskIn
from ..security import current_user, login_required
from ..services import knowledge_service
from .utils import json_body, ok

bp = Blueprint("knowledge", __name__)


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
