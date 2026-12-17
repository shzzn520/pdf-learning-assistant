"""管理后台：用户互动（好友聊天）审核、限制与操作留痕。

设计约束
--------
1. **不改用户端表结构**：审核态放在独立 chat_moderations 表，
   无记录即 normal；hidden 由用户侧拉取历史时过滤，flagged 仅后台高亮。
2. **操作必留痕**：标记/隐藏/删除/恢复/限制/解除都写 admin_audit_logs，
   记录操作人、密钥指纹、原因与前后状态；原消息物理删除时保留内容快照。
3. **权限单一入口**：所有接口由 admin_api 的 X-Admin-Key 校验后才可调用，
   本模块不自行判断权限，但绝不信任前端传入的操作人字段。
"""

import hashlib
import json
from datetime import timedelta
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import cast, func, or_, select, String
from sqlalchemy.orm import aliased

from ..clock import iso_or_date, local_day_bounds, local_today
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import (
    AdminAuditLog,
    ChatConversation,
    ChatMessage,
    ChatModeration,
    InteractionRestriction,
    User,
)

ACTIVE_STATES = (ChatModeration.STATE_FLAGGED, ChatModeration.STATE_HIDDEN)


def key_hint(key: str) -> str:
    """密钥指纹：只用于区分操作来源，绝不存储或回传密钥原文。"""
    return hashlib.sha256((key or "").encode("utf-8")).hexdigest()[:8]


def _iso(value):
    """datetime 输出带 Z 的 UTC 时间戳；date 保持 YYYY-MM-DD。"""
    return iso_or_date(value) if value else None


def _range_bounds(range_key: str) -> Tuple[Optional[object], Optional[object]]:
    """把前端的时间范围映射为 UTC 区间；空串表示不限时间。"""
    key = (range_key or "").strip().lower()
    today = local_today()
    end = local_day_bounds(today)[1]
    if key in ("today", "1"):
        return local_day_bounds(today)
    if key in ("7d", "week"):
        return local_day_bounds(today - timedelta(days=6))[0], end
    if key in ("30d", "month"):
        return local_day_bounds(today - timedelta(days=29))[0], end
    return None, None


def _int_arg(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _log(action: str, target_type: str, target_id: int, target_label: str,
         detail: dict, operator: str, hint: str,
         conversation_id: Optional[int] = None) -> None:
    """写一条审计记录；调用方负责 commit。"""
    db.session.add(AdminAuditLog(
        action=action,
        target_type=target_type,
        target_id=target_id,
        conversation_id=conversation_id,
        target_label=(target_label or "")[:200],
        detail=json.dumps(detail or {}, ensure_ascii=False),
        operator=(operator or "管理员")[:64],
        key_hint=(hint or "")[:16],
    ))


def moderation_rows(message_ids: List[int]) -> Dict[int, ChatModeration]:
    if not message_ids:
        return {}
    rows = db.session.execute(
        select(ChatModeration).where(ChatModeration.message_id.in_(message_ids))
    ).scalars().all()
    return {row.message_id: row for row in rows}


def hidden_message_ids(conversation_id: Optional[int] = None) -> Set[int]:
    query = select(ChatModeration.message_id).where(
        ChatModeration.state == ChatModeration.STATE_HIDDEN
    )
    if conversation_id:
        query = query.where(ChatModeration.conversation_id == conversation_id)
    return set(db.session.execute(query).scalars().all())


def is_restricted(user_id: int) -> bool:
    row = db.session.execute(
        select(InteractionRestriction).where(
            InteractionRestriction.user_id == user_id,
            InteractionRestriction.active.is_(True),
        )
    ).scalars().first()
    return row is not None


def assert_can_interact(user_id: int, peer_id: int, sending: bool = False) -> None:
    """用户侧调用：被限制的一方不能发起会话或发消息。"""
    if is_restricted(user_id):
        raise BizError(ErrorCode.FORBIDDEN, "你的互动功能已被限制，请联系管理员")
    if sending and is_restricted(peer_id):
        raise BizError(ErrorCode.FORBIDDEN, "对方暂不可接收消息")


def refresh_last_message(conversation_id: int) -> None:
    """隐藏/删除/恢复消息后重算会话预览，避免预览仍显示被隐藏的内容。"""
    conv = db.session.get(ChatConversation, conversation_id)
    if conv is None:
        return
    hidden = hidden_message_ids(conversation_id)
    query = select(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
    if hidden:
        query = query.where(ChatMessage.id.not_in(hidden))
    latest = db.session.execute(query.order_by(ChatMessage.id.desc()).limit(1)).scalars().first()
    conv.last_message = (latest.content[:200] if latest else "")
    conv.last_message_at = latest.created_at if latest else conv.created_at


def conversations(keyword: str = "", page: int = 1, size: int = 20,
                  user_id: int = 0, conversation_id: int = 0,
                  range_key: str = "") -> dict:
    """会话列表：参与双方、消息量、审核状态与限制状态，支持用户/会话/时间检索。"""
    owner = aliased(User)
    peer = aliased(User)
    query = (
        select(ChatConversation, owner.nickname.label("owner_name"), peer.nickname.label("peer_name"))
        .join(owner, ChatConversation.user_id == owner.id)
        .join(peer, ChatConversation.peer_id == peer.id)
    )
    if _int_arg(user_id):
        uid = _int_arg(user_id)
        query = query.where(or_(
            ChatConversation.user_id == uid, ChatConversation.peer_id == uid
        ))
    if _int_arg(conversation_id):
        query = query.where(ChatConversation.id == _int_arg(conversation_id))
    if keyword:
        like = f"%{keyword}%"
        msg_ids = select(ChatMessage.conversation_id).where(ChatMessage.content.like(like))
        query = query.where(or_(
            cast(ChatConversation.id, String).like(like),
            ChatConversation.last_message.like(like),
            owner.nickname.like(like),
            peer.nickname.like(like),
            ChatConversation.id.in_(msg_ids),
        ))
    start, end = _range_bounds(range_key)
    if start and end:
        query = query.where(
            ChatConversation.last_message_at >= start, ChatConversation.last_message_at < end
        )

    total = int(db.session.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = db.session.execute(
        query.order_by(ChatConversation.last_message_at.desc())
        .offset((page - 1) * size).limit(size)
    ).all()

    items = []
    for conv, owner_name, peer_name in rows:
        counts = dict(db.session.execute(
            select(ChatModeration.state, func.count(ChatModeration.id))
            .where(ChatModeration.conversation_id == conv.id)
            .group_by(ChatModeration.state)
        ).all())
        msg_count = int(db.session.execute(
            select(func.count(ChatMessage.id)).where(ChatMessage.conversation_id == conv.id)
        ).scalar_one())
        items.append({
            "id": conv.id,
            "user_id": conv.user_id,
            "user": owner_name,
            "peer_id": conv.peer_id,
            "peer": peer_name,
            "last_message": conv.last_message,
            "last_message_at": _iso(conv.last_message_at),
            "created_at": _iso(conv.created_at),
            "messages": msg_count,
            "flagged": int(counts.get(ChatModeration.STATE_FLAGGED, 0)),
            "hidden": int(counts.get(ChatModeration.STATE_HIDDEN, 0)),
            "owner_restricted": is_restricted(conv.user_id),
            "peer_restricted": is_restricted(conv.peer_id),
        })
    return {"items": items, "total": total, "page": page, "size": size}


def conversation_detail(conversation_id: int) -> dict:
    """会话详情：双方信息 + 全部消息（含已隐藏）+ 本会话操作记录。"""
    row = db.session.execute(
        select(ChatConversation, User.nickname)
        .join(User, ChatConversation.user_id == User.id)
        .where(ChatConversation.id == conversation_id)
    ).first()
    if not row:
        raise BizError(ErrorCode.CHAT_NOT_FOUND, "会话不存在", 404)
    conv, owner_name = row
    peer = db.session.get(User, conv.peer_id)

    messages = db.session.execute(
        select(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.asc())
    ).scalars().all()
    states = moderation_rows([m.id for m in messages])

    message_items = []
    for msg in messages:
        mod = states.get(msg.id)
        message_items.append({
            "id": msg.id,
            "sender_id": msg.sender_id,
            "sender": owner_name if msg.sender_id == conv.user_id else (peer.nickname if peer else "已注销用户"),
            "content": msg.content,
            "created_at": _iso(msg.created_at),
            "state": mod.state if mod else ChatModeration.STATE_NORMAL,
            "reason": mod.reason if mod else "",
            "operator": mod.operator if mod else "",
        })

    flagged = sum(1 for m in message_items if m["state"] == ChatModeration.STATE_FLAGGED)
    hidden = sum(1 for m in message_items if m["state"] == ChatModeration.STATE_HIDDEN)

    # 审计记录：本会话的消息操作 + 参与双方的互动限制操作
    participant_ids = [conv.user_id, conv.peer_id]
    msg_ids = [m.id for m in messages]
    conditions = [
        (AdminAuditLog.conversation_id == conversation_id),
        (AdminAuditLog.target_type == "chat_conversation") & (AdminAuditLog.target_id == conversation_id),
        (AdminAuditLog.target_type == "chat_message") & (AdminAuditLog.target_id.in_(msg_ids)),
        (AdminAuditLog.target_type == "interaction_user") & (AdminAuditLog.target_id.in_(participant_ids)),
    ]
    logs = db.session.execute(
        select(AdminAuditLog).where(or_(*conditions)).order_by(AdminAuditLog.id.desc()).limit(50)
    ).scalars().all()

    return {
        "id": conv.id,
        "user_id": conv.user_id,
        "user": owner_name,
        "peer_id": conv.peer_id,
        "peer": peer.nickname if peer else "已注销用户",
        "created_at": _iso(conv.created_at),
        "last_message_at": _iso(conv.last_message_at),
        "messages": message_items,
        "stats": {
            "total": len(message_items),
            "flagged": flagged,
            "hidden": hidden,
        },
        "participants": [
            {"user_id": conv.user_id, "nickname": owner_name, "restricted": is_restricted(conv.user_id)},
            {"user_id": conv.peer_id, "nickname": peer.nickname if peer else "已注销用户",
             "restricted": is_restricted(conv.peer_id)},
        ],
        "audit_logs": [_audit_view(log) for log in logs],
    }


def messages(keyword: str = "", page: int = 1, size: int = 20,
             user_id: int = 0, conversation_id: int = 0,
             range_key: str = "", status: str = "") -> dict:
    """消息检索：跨会话按用户、会话、时间、关键词与审核状态检索。"""
    sender = aliased(User)
    owner = aliased(User)
    peer = aliased(User)
    query = (
        select(ChatMessage, sender.nickname.label("sender_name"),
               owner.nickname.label("owner_name"), peer.nickname.label("peer_name"))
        .join(sender, ChatMessage.sender_id == sender.id)
        .join(ChatConversation, ChatMessage.conversation_id == ChatConversation.id)
        .join(owner, ChatConversation.user_id == owner.id)
        .join(peer, ChatConversation.peer_id == peer.id)
    )
    if _int_arg(user_id):
        uid = _int_arg(user_id)
        query = query.where(ChatMessage.sender_id == uid)
    if _int_arg(conversation_id):
        query = query.where(ChatMessage.conversation_id == _int_arg(conversation_id))
    if keyword:
        like = f"%{keyword}%"
        query = query.where(or_(
            ChatMessage.content.like(like),
            sender.nickname.like(like),
            owner.nickname.like(like),
            peer.nickname.like(like),
            cast(ChatConversation.id, String).like(like),
        ))
    start, end = _range_bounds(range_key)
    if start and end:
        query = query.where(ChatMessage.created_at >= start, ChatMessage.created_at < end)

    status = (status or "").strip().lower()
    flagged_ids = select(ChatModeration.message_id).where(
        ChatModeration.state.in_(ACTIVE_STATES)
    )
    if status in ACTIVE_STATES:
        wanted = select(ChatModeration.message_id).where(ChatModeration.state == status)
        query = query.where(ChatMessage.id.in_(wanted))
    elif status == ChatModeration.STATE_NORMAL:
        query = query.where(ChatMessage.id.not_in(flagged_ids))

    total = int(db.session.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = db.session.execute(
        query.order_by(ChatMessage.id.desc()).offset((page - 1) * size).limit(size)
    ).all()
    states = moderation_rows([row[0].id for row in rows])

    items = []
    for msg, sender_name, owner_name, peer_name in rows:
        mod = states.get(msg.id)
        items.append({
            "id": msg.id,
            "conversation_id": msg.conversation_id,
            "sender_id": msg.sender_id,
            "sender": sender_name,
            "participants": f"{owner_name} ↔ {peer_name}",
            "content": msg.content,
            "created_at": _iso(msg.created_at),
            "state": mod.state if mod else ChatModeration.STATE_NORMAL,
            "reason": mod.reason if mod else "",
        })
    return {"items": items, "total": total, "page": page, "size": size, "status": status}


def _get_moderation(message_id: int) -> Optional[ChatModeration]:
    return db.session.execute(
        select(ChatModeration).where(ChatModeration.message_id == message_id)
    ).scalars().first()


def _upsert_moderation(message_id: int, conversation_id: int, state: str,
                       reason: str, operator: str, hint: str) -> str:
    mod = _get_moderation(message_id)
    previous = mod.state if mod else ChatModeration.STATE_NORMAL
    if mod is None:
        mod = ChatModeration(message_id=message_id, conversation_id=conversation_id)
        db.session.add(mod)
    mod.conversation_id = conversation_id
    mod.state = state
    mod.reason = (reason or "")[:200]
    mod.operator = (operator or "管理员")[:64]
    mod.key_hint = (hint or "")[:16]
    return previous


def moderate_message(message_id: int, action: str, reason: str,
                     operator: str, hint: str) -> dict:
    """标记违规 / 隐藏 / 恢复一条消息；所有变更写入审计日志。"""
    msg = db.session.get(ChatMessage, message_id)
    if msg is None:
        raise BizError(ErrorCode.CHAT_NOT_FOUND, "消息不存在或已被删除", 404)
    mapping = {
        "flag": ChatModeration.STATE_FLAGGED,
        "hide": ChatModeration.STATE_HIDDEN,
        "restore": ChatModeration.STATE_NORMAL,
    }
    state = mapping.get(action or "")
    if not state:
        raise BizError(ErrorCode.VALIDATION, "不支持的审核操作")
    reason = (reason or "").strip()
    if action != "restore" and not reason:
        raise BizError(ErrorCode.VALIDATION, "请填写处理原因，便于追溯")

    previous = _upsert_moderation(message_id, msg.conversation_id, state, reason, operator, hint)
    if action in ("hide", "restore"):
        db.session.flush()
        refresh_last_message(msg.conversation_id)
    _log(
        action=f"chat.message.{action}",
        target_type="chat_message",
        target_id=message_id,
        target_label=f"#{message_id} {(msg.content or '')[:40]}",
        detail={"from": previous, "to": state, "reason": reason,
                "conversation_id": msg.conversation_id},
        operator=operator, hint=hint, conversation_id=msg.conversation_id,
    )
    db.session.commit()
    return {"id": message_id, "state": state, "reason": reason}


def delete_message(message_id: int, reason: str, operator: str, hint: str) -> dict:
    """物理删除消息；删除前把原文写入审计日志，审核态保留为 deleted。"""
    msg = db.session.get(ChatMessage, message_id)
    if msg is None:
        raise BizError(ErrorCode.CHAT_NOT_FOUND, "消息不存在或已被删除", 404)
    reason = (reason or "").strip()
    if not reason:
        raise BizError(ErrorCode.VALIDATION, "请填写删除原因，便于追溯")
    conv_id = msg.conversation_id
    snapshot = {
        "from": (_get_moderation(message_id).state if _get_moderation(message_id)
                 else ChatModeration.STATE_NORMAL),
        "to": ChatModeration.STATE_DELETED,
        "reason": reason,
        "conversation_id": conv_id,
        "sender_id": msg.sender_id,
        "content": msg.content,
        "created_at": _iso(msg.created_at),
    }
    _upsert_moderation(message_id, conv_id, ChatModeration.STATE_DELETED, reason, operator, hint)
    db.session.delete(msg)
    db.session.flush()
    refresh_last_message(conv_id)
    _log(
        action="chat.message.delete",
        target_type="chat_message",
        target_id=message_id,
        target_label=f"#{message_id} {(snapshot['content'] or '')[:40]}",
        detail=snapshot,
        operator=operator, hint=hint, conversation_id=conv_id,
    )
    db.session.commit()
    return {"id": message_id, "deleted": True}


def set_restriction(user_id: int, active: bool, reason: str,
                    operator: str, hint: str) -> dict:
    """限制 / 解除用户互动；reason 必填，审计记录保留完整原因。"""
    user = db.session.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.VALIDATION, "用户不存在")
    reason = (reason or "").strip()
    if not reason:
        raise BizError(ErrorCode.VALIDATION, "请填写处理原因，便于追溯")
    row = db.session.execute(
        select(InteractionRestriction).where(InteractionRestriction.user_id == user_id)
    ).scalars().first()
    if row is None:
        row = InteractionRestriction(user_id=user_id)
        db.session.add(row)
    row.active = bool(active)
    row.reason = reason[:200]
    row.operator = (operator or "管理员")[:64]
    row.key_hint = (hint or "")[:16]
    _log(
        action="chat.user.restrict" if active else "chat.user.unrestrict",
        target_type="interaction_user",
        target_id=user_id,
        target_label=f"#{user_id} {user.nickname}",
        detail={"active": bool(active), "reason": reason},
        operator=operator, hint=hint,
    )
    db.session.commit()
    return {"user_id": user_id, "active": bool(active), "reason": reason}


def restrictions(keyword: str = "", page: int = 1, size: int = 20) -> dict:
    query = select(InteractionRestriction, User.nickname).join(
        User, InteractionRestriction.user_id == User.id
    )
    if keyword:
        like = f"%{keyword}%"
        query = query.where(or_(
            User.nickname.like(like), cast(InteractionRestriction.user_id, String).like(like)
        ))
    total = int(db.session.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = db.session.execute(
        query.order_by(InteractionRestriction.active.desc(), InteractionRestriction.id.desc())
        .offset((page - 1) * size).limit(size)
    ).all()
    return {
        "items": [{
            "id": row.id,
            "user_id": row.user_id,
            "nickname": nickname,
            "active": bool(row.active),
            "reason": row.reason,
            "operator": row.operator,
            "key_hint": row.key_hint,
            "updated_at": _iso(row.updated_at),
        } for row, nickname in rows],
        "total": total, "page": page, "size": size,
    }


def _audit_view(log: AdminAuditLog) -> dict:
    return {
        "id": log.id,
        "action": log.action,
        "target_type": log.target_type,
        "target_id": log.target_id,
        "target_label": log.target_label,
        "conversation_id": log.conversation_id,
        "reason": (json.loads(log.detail or "{}") or {}).get("reason", ""),
        "detail": log.detail,
        "operator": log.operator,
        "key_hint": log.key_hint,
        "created_at": _iso(log.created_at),
    }


def audit_logs(keyword: str = "", page: int = 1, size: int = 20,
               action: str = "", range_key: str = "") -> dict:
    """处理记录：全部后台审核操作的时间线，可按动作与关键词过滤。"""
    query = select(AdminAuditLog)
    if action:
        query = query.where(AdminAuditLog.action == action)
    if keyword:
        like = f"%{keyword}%"
        query = query.where(or_(
            AdminAuditLog.target_label.like(like),
            AdminAuditLog.detail.like(like),
            AdminAuditLog.operator.like(like),
            AdminAuditLog.key_hint.like(like),
        ))
    start, end = _range_bounds(range_key)
    if start and end:
        query = query.where(
            AdminAuditLog.created_at >= start, AdminAuditLog.created_at < end
        )
    total = int(db.session.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = db.session.execute(
        query.order_by(AdminAuditLog.id.desc()).offset((page - 1) * size).limit(size)
    ).scalars().all()
    return {
        "items": [_audit_view(log) for log in rows],
        "total": total, "page": page, "size": size,
    }


def dissolve_friendship(friendship_id: int, reason: str,
                        operator: str, hint: str) -> dict:
    """解除好友关系：双向记录一并删除，双方需重新申请才能再互动。

    列表已按 A↔B 去重只展示一条，所以这里不能只删传入的那一行——
    父级记录留着会让对方的好友列表仍显示关系，等于没解除。
    """
    from ..models import Friendship

    row = db.session.get(Friendship, friendship_id)
    if row is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "好友关系不存在", 404)
    reason = (reason or "").strip()
    if not reason:
        raise BizError(ErrorCode.VALIDATION, "请填写处理原因，便于追溯")
    pair_filter = db.or_(
        db.and_(Friendship.user_id == row.user_id, Friendship.friend_id == row.friend_id),
        db.and_(Friendship.user_id == row.friend_id, Friendship.friend_id == row.user_id),
    )
    label = f"#{row.user_id} ↔ #{row.friend_id}"
    removed = 0
    for item in db.session.execute(db.select(Friendship).where(pair_filter)).scalars().all():
        db.session.delete(item)
        removed += 1
    _log(
        action="chat.friendship.remove",
        target_type="chat_friendship",
        target_id=friendship_id,
        target_label=label,
        detail={"reason": reason, "removed": removed, "pair": label},
        operator=operator, hint=hint,
    )
    db.session.commit()
    return {"id": friendship_id, "removed": removed, "bidirectional": True}
