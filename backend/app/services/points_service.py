"""统一积分账本：打卡、复习完成、专注等行为共用一个余额与流水。

设计要点：
- 余额存 users.points，流水存 point_ledgers，两者在同一次事务里更新；
- (user_id, reason, ref_key) 唯一约束保证同一事件不会重复加分；
- 允许并发/重复调用：唯一冲突时回滚并返回 already_awarded=True，不报错；
- 规则集中在 DEFAULT_POINTS，改分值不用碰业务服务。
"""

from typing import Optional

from sqlalchemy.exc import IntegrityError

from ..clock import local_day_bounds, local_today
from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import PointLedger, User, utcnow

REASON_CHECKIN = "checkin"
REASON_REVIEW_KNOW = "review_know"
REASON_REVIEW_UNKNOWN = "review_unknown"
REASON_FOCUS = "focus"

REASON_LABELS = {
    REASON_CHECKIN: "每日打卡",
    REASON_REVIEW_KNOW: "复习已掌握",
    REASON_REVIEW_UNKNOWN: "复习再看看",
    REASON_FOCUS: "专注学习",
}

DEFAULT_POINTS = {
    REASON_CHECKIN: 10,
    REASON_REVIEW_KNOW: 10,
    REASON_REVIEW_UNKNOWN: 5,
}


def _result(user_id: int, amount: int, total: int, reason: str, awarded: bool, ledger=None) -> dict:
    return {
        "user_id": user_id,
        "reason": reason,
        "reason_label": REASON_LABELS.get(reason, reason),
        "amount": amount,
        "balance_after": int(ledger.balance_after) if ledger is not None else int(total),
        "points_total": int(total),
        "awarded": awarded,
    }


def award(user_id: int, reason: str, ref_key: str, amount: Optional[int] = None) -> dict:
    """记一次积分；同一 (用户, 原因, 事件) 只加一次。

    ref_key 示例：打卡用日期 '2026-11-27'，复习用任务 ID，专注用会话 ID。
    """
    user = db.session.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.AUTH, "用户不存在", 401)

    value = DEFAULT_POINTS.get(reason) if amount is None else int(amount)
    total = int(user.points or 0)

    existing = db.session.execute(
        db.select(PointLedger).where(
            PointLedger.user_id == user_id,
            PointLedger.reason == reason,
            PointLedger.ref_key == str(ref_key),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _result(user_id, 0, total, reason, False, existing)
    if value <= 0:
        # 专注不足 1 分钟时不产生流水，避免排行榜里出现一堆 0 分记录
        return _result(user_id, 0, total, reason, False)

    balance = total + value
    user.points = balance
    ledger = PointLedger(
        user_id=user_id,
        amount=value,
        reason=reason,
        ref_key=str(ref_key),
        balance_after=balance,
    )
    db.session.add(ledger)
    try:
        db.session.commit()
    except IntegrityError:
        # 并发下唯一约束兜底：回滚后按已记账处理
        db.session.rollback()
        existing = db.session.execute(
            db.select(PointLedger).where(
                PointLedger.user_id == user_id,
                PointLedger.reason == reason,
                PointLedger.ref_key == str(ref_key),
            )
        ).scalar_one_or_none()
        user = db.session.get(User, user_id)
        return _result(user_id, 0, int(user.points or 0) if user else 0, reason, False, existing)
    return _result(user_id, value, balance, reason, True, ledger)


def summary(user_id: int, limit: int = 20) -> dict:
    """积分总览：当前余额、今日获得、最近流水。"""
    user = db.session.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.AUTH, "用户不存在", 401)

    # 「今日获得」按本地日（UTC+8）起点换算成 UTC 时间，避免凌晨 0–8 点统计到昨天
    day_start, _ = local_day_bounds(local_today())
    today_points = db.session.execute(
        db.select(db.func.coalesce(db.func.sum(PointLedger.amount), 0)).where(
            PointLedger.user_id == user_id,
            PointLedger.created_at >= day_start,
        )
    ).scalar_one()
    rows = db.session.execute(
        db.select(PointLedger)
        .where(PointLedger.user_id == user_id)
        .order_by(PointLedger.created_at.desc(), PointLedger.id.desc())
        .limit(max(1, min(int(limit), 50)))
    ).scalars().all()
    return {
        "points": int(user.points or 0),
        "today_points": int(today_points or 0),
        "records": [row.to_dict() | {"reason_label": REASON_LABELS.get(row.reason, row.reason)} for row in rows],
    }
