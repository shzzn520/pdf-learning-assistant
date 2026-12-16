"""好友关系与积分排行榜。

好友需对方确认后生效：A 添加 B 只写入一条 A→B 的 pending 记录，
B 确认（或反向添加视为同意）后双方记录同时置为 accepted，好友关系仅统计 accepted。
隐私约束：搜索结果、好友申请与待确认请求不返回他人积分；排行榜为公开榜单，
返回全站用户的昵称与积分，并以 is_self / is_friend 标记关系。
"""

from typing import List, Optional

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import Checkin, Friendship, User, utcnow


def _study_days(user_id: int) -> int:
    """学习天数：有打卡记录的不同日期数。"""
    return int(db.session.execute(
        db.select(db.func.count(Checkin.id)).where(Checkin.user_id == user_id)
    ).scalar_one() or 0)


def _friend_view(target: User, added_at=None) -> dict:
    """已确认好友视图：含实时积分与学习天数，仅供好友列表等已授权场景使用。"""
    return {
        "user_id": target.id,
        "nickname": target.nickname,
        "avatar_url": target.avatar_url,
        "points": int(target.points or 0),
        "study_days": _study_days(target.id),
        "added_at": added_at.isoformat() if added_at else None,
    }


def _pair_exists(user_id: int, friend_id: int) -> bool:
    return db.session.execute(
        db.select(Friendship.id).where(
            Friendship.user_id == user_id, Friendship.friend_id == friend_id
        )
    ).first() is not None


def add_friend(user_id: int, friend_id: Optional[int] = None, nickname: Optional[str] = None) -> dict:
    """按用户 ID 或精确昵称发起好友申请；重复申请返回 1013。

    只写一条 A→B 的 pending 记录，不再写反向记录。若对方已先发起 pending 申请，
    则视为双方互相同意：将对方记录置 accepted 并补齐本方向 accepted 记录。
    返回值只含基本资料与 status，不含积分/学习天数，避免未确认前越权查看对方数据。
    """
    if friend_id is not None and int(friend_id) == int(user_id):
        raise BizError(ErrorCode.ALREADY_FRIEND, "不能添加自己为好友", 400)

    target = None
    if friend_id is not None:
        target = db.session.get(User, int(friend_id))
    else:
        name = (nickname or "").strip()
        if not name:
            raise BizError(ErrorCode.VALIDATION, "请提供好友 ID 或昵称", 422)
        matches = db.session.execute(
            db.select(User).where(User.nickname == name).order_by(User.id.asc())
        ).scalars().all()
        if len(matches) > 1:
            raise BizError(
                ErrorCode.VALIDATION,
                "昵称不唯一，请让对方告知用户 ID 后再添加",
                422,
            )
        target = matches[0] if matches else None

    if target is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "没有找到该用户，请核对 ID 或昵称", 404)
    if _pair_exists(user_id, target.id):
        raise BizError(ErrorCode.ALREADY_FRIEND, "已经是好友了", 400)

    now = utcnow()
    incoming = db.session.execute(
        db.select(Friendship).where(
            Friendship.user_id == target.id,
            Friendship.friend_id == user_id,
            Friendship.status == Friendship.STATUS_PENDING,
        )
    ).scalars().first()
    if incoming is not None:
        # 对方先加我：本次添加即视为互相同意
        incoming.status = Friendship.STATUS_ACCEPTED
        db.session.add(Friendship(
            user_id=user_id,
            friend_id=target.id,
            status=Friendship.STATUS_ACCEPTED,
            created_at=now,
        ))
        result_status = Friendship.STATUS_ACCEPTED
    else:
        db.session.add(Friendship(
            user_id=user_id,
            friend_id=target.id,
            status=Friendship.STATUS_PENDING,
            created_at=now,
        ))
        result_status = Friendship.STATUS_PENDING
    db.session.commit()
    return {
        "user_id": target.id,
        "nickname": target.nickname,
        "avatar_url": target.avatar_url,
        "status": result_status,
    }


def list_friends(user_id: int) -> List[dict]:
    """好友列表：仅 accepted 关系，按添加时间倒序，附带实时积分与学习天数。"""
    rows = db.session.execute(
        db.select(Friendship, User)
        .join(User, User.id == Friendship.friend_id)
        .where(
            Friendship.user_id == user_id,
            Friendship.status == Friendship.STATUS_ACCEPTED,
        )
        .order_by(Friendship.created_at.desc(), Friendship.id.desc())
    ).all()
    # 一次 group by 取全部好友的学习天数，避免每人一次 COUNT
    friend_ids = [target.id for _friendship, target in rows]
    study_days = {}
    if friend_ids:
        study_days = dict(db.session.execute(
            db.select(Checkin.user_id, db.func.count(Checkin.id))
            .where(Checkin.user_id.in_(friend_ids))
            .group_by(Checkin.user_id)
        ).all())

    result = []
    for friendship, target in rows:
        result.append({
            "user_id": target.id,
            "nickname": target.nickname,
            "avatar_url": target.avatar_url,
            "points": int(target.points or 0),
            "study_days": int(study_days.get(target.id, 0)),
            "added_at": friendship.created_at.isoformat() if friendship.created_at else None,
        })
    return result


def list_requests(user_id: int) -> List[dict]:
    """待确认的好友请求：别人发给我的 pending 记录，不含积分。"""
    rows = db.session.execute(
        db.select(Friendship)
        .where(
            Friendship.friend_id == user_id,
            Friendship.status == Friendship.STATUS_PENDING,
        )
        .order_by(Friendship.created_at.desc(), Friendship.id.desc())
    ).scalars().all()
    result = []
    for row in rows:
        target = db.session.get(User, row.user_id)
        if target is not None:
            result.append({
                "user_id": target.id,
                "nickname": target.nickname,
                "avatar_url": target.avatar_url,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            })
    return result


def accept_friend(user_id: int, friend_id: int) -> dict:
    """确认发给我的好友申请：双向置为 accepted，找不到申请报 1012。"""
    incoming = db.session.execute(
        db.select(Friendship).where(
            Friendship.user_id == friend_id,
            Friendship.friend_id == user_id,
            Friendship.status == Friendship.STATUS_PENDING,
        )
    ).scalars().first()
    if incoming is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "好友申请不存在", 404)

    incoming.status = Friendship.STATUS_ACCEPTED
    outgoing = db.session.execute(
        db.select(Friendship).where(
            Friendship.user_id == user_id, Friendship.friend_id == friend_id
        )
    ).scalars().first()
    if outgoing is None:
        db.session.add(Friendship(
            user_id=user_id,
            friend_id=friend_id,
            status=Friendship.STATUS_ACCEPTED,
            created_at=utcnow(),
        ))
    else:
        outgoing.status = Friendship.STATUS_ACCEPTED
    db.session.commit()
    return _friend_view(db.session.get(User, friend_id), incoming.created_at)


def reject_friend(user_id: int, friend_id: int) -> dict:
    """拒绝发给我的好友申请：删除该 pending 记录，找不到申请报 1012。"""
    incoming = db.session.execute(
        db.select(Friendship).where(
            Friendship.user_id == friend_id,
            Friendship.friend_id == user_id,
            Friendship.status == Friendship.STATUS_PENDING,
        )
    ).scalars().first()
    if incoming is None:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "好友申请不存在", 404)
    db.session.delete(incoming)
    db.session.commit()
    return {"friend_id": friend_id, "rejected": True}


def remove_friend(user_id: int, friend_id: int) -> dict:
    """删除好友时移除双向全部记录（含 pending），避免留下「单边好友」。"""
    rows = db.session.execute(
        db.select(Friendship).where(
            db.or_(
                db.and_(Friendship.user_id == user_id, Friendship.friend_id == friend_id),
                db.and_(Friendship.user_id == friend_id, Friendship.friend_id == user_id),
            )
        )
    ).scalars().all()
    if not rows:
        raise BizError(ErrorCode.FRIEND_NOT_FOUND, "好友关系不存在", 404)
    for row in rows:
        db.session.delete(row)
    db.session.commit()
    return {"friend_id": friend_id, "removed": len(rows)}


def search_users(user_id: int, keyword: str, limit: int = 20) -> List[dict]:
    """按昵称或用户 ID 搜索可添加的用户，排除自己与已有好友，不返回积分。

    纯数字关键词同时匹配「用户 ID 精确相等」和「昵称模糊包含」，两者取并集。
    这样昵称恰为纯数字（如「111」）的用户，按昵称搜索也不会被 ID 精确匹配吞掉。
    """
    key = (keyword or "").strip()
    if not key:
        return []
    # 转义 LIKE 通配符：用户输入 % / _ 不应变成「匹配全部」或「匹配单字符」
    escaped = key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    stmt = db.select(User).where(User.id != user_id)
    if key.isdigit():
        # 数字关键词：ID 精确匹配 OR 昵称模糊匹配，避免纯数字昵称搜不到
        stmt = stmt.where(db.or_(
            User.id == int(key),
            User.nickname.like(pattern, escape="\\"),
        ))
    else:
        stmt = stmt.where(User.nickname.like(pattern, escape="\\"))
    rows = db.session.execute(
        stmt.order_by(User.id.asc()).limit(max(1, min(int(limit), 50)))
    ).scalars().all()
    friends = {
        row.friend_id
        for row in db.session.execute(
            db.select(Friendship).where(Friendship.user_id == user_id)
        ).scalars().all()
    }
    return [
        {
            "user_id": item.id,
            "nickname": item.nickname,
            "avatar_url": item.avatar_url,
            "is_friend": item.id in friends,
        }
        for item in rows
        if item.id not in friends
    ]


def leaderboard(user_id: int) -> dict:
    """全站积分排行榜：所有用户按积分降序，同分按 id 升序，名次为全站名次。

    rows 为完整榜单（含自己与他人），me 指向自己在榜单中的那一行；
    friend_count 只统计 accepted 关系，is_friend 用于前端标记好友。
    学习天数一次性聚合，避免榜单人数增长后出现 N+1 查询。
    """
    uid = int(user_id)
    friend_ids = set(
        db.session.execute(
            db.select(Friendship.friend_id).where(
                Friendship.user_id == uid,
                Friendship.status == Friendship.STATUS_ACCEPTED,
            )
        ).scalars().all()
    )
    # 榜单口径为全站用户：不再局限于「自己 + 好友」
    users = db.session.execute(
        db.select(User).order_by(User.points.desc(), User.id.asc())
    ).scalars().all()
    # 与 _study_days 口径一致（打卡记录条数），一次查询完成聚合
    day_rows = db.session.execute(
        db.select(Checkin.user_id, db.func.count(Checkin.id)).group_by(Checkin.user_id)
    ).all()
    study_days = {int(row_id): int(cnt or 0) for row_id, cnt in day_rows}

    rows = []
    me = None
    for index, item in enumerate(users, start=1):
        row = {
            "rank": index,
            "user_id": item.id,
            "nickname": item.nickname,
            "avatar_url": item.avatar_url,
            "points": int(item.points or 0),
            "study_days": study_days.get(int(item.id), 0),
            "is_self": int(item.id) == uid,
            "is_friend": int(item.id) in friend_ids,
        }
        rows.append(row)
        if int(item.id) == uid:
            me = row

    return {
        "rows": rows,
        "me": me,
        "friend_count": len(friend_ids),
        "total": len(rows),
    }
