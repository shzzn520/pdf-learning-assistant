"""好友一对一聊天。

设计要点
--------
1. **会话按好友对唯一**：ChatConversation 上有 (user_id, peer_id) 唯一约束，
   A 与 B 之间始终只有一条会话记录，谁先发消息谁就是 user_id（发起方）。
   反向查找时用 (user_id=peer, peer_id=me) 反查同一对。
2. **只有已确认好友能聊**：发送前校验双方存在 accepted 的好友关系，
   否则报 1015，避免陌生人私聊。
3. **未读计数**：ChatMessage.reader_id 指向消息接收方，读取后置为 NULL。
   这样未读数只需 count(reader_id = me) 即可，无需额外字段。
4. **不引入 WebSocket**：轮询足够（见前端 chat 页 3s 间隔），
   答辩现场不依赖长连接，避免演示时断连翻车。
"""

from typing import List, Optional

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import ChatConversation, ChatMessage, Friendship, User, utcnow
from .chat_moderation_service import assert_can_interact, hidden_message_ids

# 单条消息最大长度，与前端输入框限制一致
MAX_CONTENT_LENGTH = 500


def _are_friends(user_id: int, peer_id: int) -> bool:
    """双方是否存在 accepted 的好友关系（任一方向即可）。"""
    return db.session.execute(
        db.select(Friendship.id).where(
            db.or_(
                db.and_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == peer_id,
                    Friendship.status == Friendship.STATUS_ACCEPTED,
                ),
                db.and_(
                    Friendship.user_id == peer_id,
                    Friendship.friend_id == user_id,
                    Friendship.status == Friendship.STATUS_ACCEPTED,
                ),
            )
        )
    ).first() is not None


def _find_peer(user_id: int, peer_id: int) -> Optional[User]:
    return db.session.get(User, peer_id)


def _conversation_between(user_id: int, peer_id: int) -> Optional[ChatConversation]:
    """查找两人之间的会话（双向都查，因为 user_id 固定为发起方）。"""
    return db.session.execute(
        db.select(ChatConversation).where(
            db.or_(
                db.and_(
                    ChatConversation.user_id == user_id,
                    ChatConversation.peer_id == peer_id,
                ),
                db.and_(
                    ChatConversation.user_id == peer_id,
                    ChatConversation.peer_id == user_id,
                ),
            )
        )
    ).scalars().first()


def _ensure_conversation(user_id: int, peer_id: int) -> ChatConversation:
    """拿到或创建会话。已存在则复用，不产生重复会话。"""
    conv = _conversation_between(user_id, peer_id)
    if conv is not None:
        return conv
    conv = ChatConversation(user_id=user_id, peer_id=peer_id)
    db.session.add(conv)
    db.session.flush()
    return conv


def _message_view(msg: ChatMessage, mine: bool) -> dict:
    """消息视图：is_read 表示对方是否已读到这条消息。

    注意：list_messages 必须先构造视图，再清空 reader_id，
    否则本次刚标记已读的消息会被误判为「发出时已读」。
    """
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "content": msg.content,
        "is_mine": bool(mine),
        "is_read": True if not mine else msg.reader_id is None,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


def list_conversations(user_id: int) -> List[dict]:
    """会话列表：每个好友一条，按最后消息时间倒序，附带未读数与最后一条消息预览。"""
    convs = db.session.execute(
        db.select(ChatConversation).where(
            db.or_(
                ChatConversation.user_id == user_id,
                ChatConversation.peer_id == user_id,
            )
        ).order_by(ChatConversation.last_message_at.desc())
    ).scalars().all()

    result = []
    for conv in convs:
        peer_id = conv.peer_id if conv.user_id == user_id else conv.user_id
        peer = db.session.get(User, peer_id)
        if peer is None:
            continue

        # 该会话中「我未读」的消息数：接收方是我且 reader_id 未清空，
        # 同时排除已被后台隐藏的消息（否则角标有数字但点进去看不到内容）。
        hidden = hidden_message_ids(conv.id)
        unread_query = db.select(db.func.count(ChatMessage.id)).where(
            ChatMessage.conversation_id == conv.id,
            ChatMessage.reader_id == user_id,
        )
        if hidden:
            unread_query = unread_query.where(ChatMessage.id.not_in(hidden))
        unread = int(db.session.execute(unread_query).scalar_one() or 0)

        result.append({
            "conversation_id": conv.id,
            "peer": {
                "user_id": peer.id,
                "nickname": peer.nickname,
                "avatar_url": peer.avatar_url,
            },
            "last_message": conv.last_message or "",
            "last_message_at": conv.last_message_at.isoformat() if conv.last_message_at else None,
            "unread": unread,
        })
    return result


def start_conversation(user_id: int, peer_id: int) -> dict:
    """从好友列表点击「聊一聊」时调用：确保会话存在并返回会话信息。"""
    if user_id == peer_id:
        raise BizError(ErrorCode.VALIDATION, "不能和自己聊天")
    peer = _find_peer(user_id, peer_id)
    if peer is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "用户不存在")
    if not _are_friends(user_id, peer_id):
        raise BizError(ErrorCode.NOT_FRIENDS, "只有已确认的好友才能聊天")
    assert_can_interact(user_id, peer_id)

    conv = _ensure_conversation(user_id, peer_id)
    db.session.commit()
    return {
        "conversation_id": conv.id,
        "peer": {
            "user_id": peer.id,
            "nickname": peer.nickname,
            "avatar_url": peer.avatar_url,
        },
    }


def list_messages(user_id: int, conversation_id: int, limit: int = 50) -> dict:
    """拉取历史消息，并把该会话中发给我的消息标记为已读。"""
    conv = db.session.get(ChatConversation, conversation_id)
    if conv is None:
        raise BizError(ErrorCode.CHAT_NOT_FOUND, "会话不存在")
    if user_id not in (conv.user_id, conv.peer_id):
        raise BizError(ErrorCode.FORBIDDEN, "无权查看该会话")

    # 被管理员隐藏的消息不进入用户侧历史，避免"后台隐藏了却还能看到"。
    # flagged 仅后台标记，用户侧保持原样；物理删除的消息本就不存在。
    hidden = hidden_message_ids(conversation_id)
    query = db.select(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
    if hidden:
        query = query.where(ChatMessage.id.not_in(hidden))
    rows = db.session.execute(
        query.order_by(ChatMessage.id.desc()).limit(max(1, min(int(limit), 200)))
    ).scalars().all()

    messages = [_message_view(m, mine=m.sender_id == user_id) for m in reversed(rows)]

    # 标记已读：只更新本次实际拉取到的消息，避免 3 秒轮询反复全表 UPDATE
    returned_ids = [m.id for m in rows if m.sender_id != user_id]
    if returned_ids:
        db.session.execute(
            db.update(ChatMessage)
            .where(
                ChatMessage.id.in_(returned_ids),
                ChatMessage.reader_id == user_id,
            )
            .values(reader_id=None)
        )
    db.session.commit()

    return {
        "conversation_id": conv.id,
        "messages": messages,
    }


def send_message(user_id: int, peer_id: int, content: str) -> dict:
    """发送一条消息。对方必须是已确认好友。"""
    text = (content or "").strip()
    if not text:
        raise BizError(ErrorCode.VALIDATION, "消息内容不能为空")
    if len(text) > MAX_CONTENT_LENGTH:
        raise BizError(ErrorCode.VALIDATION, f"消息最长 {MAX_CONTENT_LENGTH} 字")
    if user_id == peer_id:
        raise BizError(ErrorCode.VALIDATION, "不能给自己发消息")
    if not _are_friends(user_id, peer_id):
        raise BizError(ErrorCode.NOT_FRIENDS, "只有已确认的好友才能聊天")
    assert_can_interact(user_id, peer_id, sending=True)

    peer = _find_peer(user_id, peer_id)
    if peer is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "用户不存在")

    conv = _ensure_conversation(user_id, peer_id)
    msg = ChatMessage(
        conversation_id=conv.id,
        sender_id=user_id,
        reader_id=peer_id,
        content=text,
    )
    db.session.add(msg)

    conv.last_message = text[:200]
    conv.last_message_at = utcnow()
    db.session.commit()

    return _message_view(msg, mine=True)


def unread_total(user_id: int) -> int:
    """我的总未读消息数，用于个人中心展示红点。"""
    query = db.select(db.func.count(ChatMessage.id)).where(
        ChatMessage.reader_id == user_id
    )
    hidden = hidden_message_ids()
    if hidden:
        query = query.where(ChatMessage.id.not_in(hidden))
    return int(db.session.execute(query).scalar_one() or 0)
