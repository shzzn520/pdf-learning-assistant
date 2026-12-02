"""好友聊天接口。

路由约定：
    GET    /chat/conversations            会话列表（含未读数）
    POST   /chat/start                    确保会话存在并返回会话信息
    POST   /chat/messages                 发送消息
    GET    /chat/messages/<conversation_id>  拉取历史消息（并标记已读）
    GET    /chat/unread                   我的总未读数
"""

from flask import Blueprint, request

from ..schemas import ChatSendIn, ChatStartIn
from ..security import current_user, login_required
from ..services import chat_service
from .utils import json_body, ok

bp = Blueprint("chat", __name__)


@bp.get("/chat/conversations")
@login_required
def conversations():
    """GET /chat/conversations  我与各好友的会话列表。"""
    user = current_user()
    return ok(chat_service.list_conversations(user.id))


@bp.post("/chat/start")
@login_required
def start():
    """POST /chat/start  {peer_id}  确保会话存在（好友列表点击「聊一聊」时调用）。"""
    user = current_user()
    data = json_body(ChatStartIn)
    return ok(chat_service.start_conversation(user.id, data.peer_id))


@bp.post("/chat/messages")
@login_required
def send_message():
    """POST /chat/messages  {peer_id, content}  发送一条消息。"""
    user = current_user()
    data = json_body(ChatSendIn)
    return ok(chat_service.send_message(user.id, data.peer_id, data.content))


@bp.get("/chat/messages/<int:conversation_id>")
@login_required
def list_messages(conversation_id: int):
    """GET /chat/messages/{conversation_id}  历史消息，读取后自动标记已读。"""
    user = current_user()
    limit = request.args.get("limit", type=int, default=50)
    return ok(chat_service.list_messages(user.id, conversation_id, limit))


@bp.get("/chat/unread")
@login_required
def unread():
    """GET /chat/unread  我的总未读消息数。"""
    user = current_user()
    return ok({"unread": chat_service.unread_total(user.id)})
