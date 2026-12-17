"""订阅消息服务：额度登记、状态查询、下发扣减。

额度模型：微信订阅消息一次性授权只能下发一条，因此每次前端授权 quota+1，
每成功下发一条 quota-1。quota 归零即表示「需要用户再次授权」。
"""

from datetime import datetime, timedelta

from flask import current_app

from ..clock import local_day_bounds, local_today, utc_iso
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import NotifySubscription, ReviewTask, utcnow
from . import wechat_service


def _current_tmpl() -> str:
    return current_app.config.get("WX_REVIEW_TMPL_ID", "")


def _get_sub(user_id: int, tmpl_id: str) -> NotifySubscription | None:
    if not tmpl_id:
        return None
    return db.session.execute(
        db.select(NotifySubscription).where(
            NotifySubscription.user_id == user_id,
            NotifySubscription.tmpl_id == tmpl_id,
        )
    ).scalars().first()


def pending_counts(user_id: int) -> tuple:
    """返回 (待复习总数, 逾期数)。逾期按本地日（UTC+8）零点切分。"""
    now = utcnow()
    day_start, _ = local_day_bounds(local_today())

    total = db.session.execute(
        db.select(db.func.count(ReviewTask.id)).where(
            ReviewTask.user_id == user_id,
            ReviewTask.status == ReviewTask.STATUS_PENDING,
            ReviewTask.due_at <= now,
        )
    ).scalar_one()

    overdue = db.session.execute(
        db.select(db.func.count(ReviewTask.id)).where(
            ReviewTask.user_id == user_id,
            ReviewTask.status == ReviewTask.STATUS_PENDING,
            ReviewTask.due_at < day_start,
        )
    ).scalar_one()

    return int(total), int(overdue)


def status(user_id: int) -> dict:
    """订阅状态：是否配置、剩余额度、是否处于开启状态。"""
    tmpl = _current_tmpl()
    sub = _get_sub(user_id, tmpl)
    total, overdue = pending_counts(user_id)

    return {
        "configured": wechat_service.is_configured(),
        "reminder_ready": wechat_service.is_reminder_ready(),
        "tmpl_id": tmpl,
        "quota": sub.quota if sub else 0,
        "enabled": bool(sub and sub.quota > 0),
        "last_sent_at": utc_iso(sub.last_sent_at) if sub and sub.last_sent_at else None,
        "pending_review": total,
        "pending_overdue": overdue,
    }


def register(user_id: int) -> dict:
    """用户同意订阅后登记一次额度（每次授权 +1，可累加）。"""
    if not wechat_service.is_reminder_ready():
        raise BizError(ErrorCode.VALIDATION, "服务端未配置订阅消息模板，暂时无法开启提醒", 400)

    tmpl = _current_tmpl()
    sub = _get_sub(user_id, tmpl)
    if sub is None:
        sub = NotifySubscription(user_id=user_id, tmpl_id=tmpl, quota=0)
        db.session.add(sub)

    sub.quota = (sub.quota or 0) + 1
    sub.last_subscribed_at = utcnow()
    db.session.commit()
    return sub.to_dict()


def unregister(user_id: int) -> dict:
    """关闭提醒：把额度清零（微信侧无法撤回已授权的额度，只能不再使用）。"""
    tmpl = _current_tmpl()
    sub = _get_sub(user_id, tmpl)
    if sub is not None:
        sub.quota = 0
        db.session.commit()
    return {"quota": 0, "enabled": False}


def send_now(user_id: int, note: str = "") -> dict:
    """立即下发一条提醒并扣减额度（用于联调与手动触发）。

    返回结构里带上微信侧响应，方便排查 47003（模板字段不匹配）这类问题。
    """
    sub = _get_sub(user_id, _current_tmpl())
    if sub is None or sub.quota <= 0:
        raise BizError(ErrorCode.VALIDATION, "没有可用的订阅额度，请先在小程序内开启提醒", 400)

    from ..models import User

    user = db.session.get(User, user_id)
    if user is None or not user.openid:
        raise BizError(ErrorCode.VALIDATION, "当前账号不是微信登录，无法下发订阅消息", 400)

    total, overdue = pending_counts(user_id)

    try:
        result = wechat_service.send_review_reminder(user.openid, total, overdue, note)
    except RuntimeError as exc:
        raise BizError(ErrorCode.INTERNAL, str(exc), 500) from exc

    if result.get("errcode") != 0:
        # 43101=用户拒收；47003=模板字段不匹配；其余按错误返回
        raise BizError(
            ErrorCode.INTERNAL,
            f"微信下发失败：errcode={result.get('errcode')} {result.get('errmsg')}",
            400,
        )

    sub.quota = max(0, sub.quota - 1)
    sub.last_sent_at = utcnow()
    db.session.commit()

    return {
        "sent": True,
        "quota": sub.quota,
        "pending_review": total,
        "pending_overdue": overdue,
    }


def users_need_reminder() -> list:
    """定时任务用：仍有额度、且当前有待复习任务、绑定了 openid 的用户。"""
    tmpl = _current_tmpl()
    if not wechat_service.is_reminder_ready() or not tmpl:
        return []

    from ..models import User

    rows = db.session.execute(
        db.select(NotifySubscription, User)
        .join(User, User.id == NotifySubscription.user_id)
        .where(
            NotifySubscription.tmpl_id == tmpl,
            NotifySubscription.quota > 0,
            User.openid.is_not(None),
        )
    ).all()

    targets = []
    for sub, user in rows:
        total, overdue = pending_counts(user.id)
        if total > 0:
            targets.append({"user_id": user.id, "openid": user.openid, "count": total, "overdue": overdue})
    return targets
