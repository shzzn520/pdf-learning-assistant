"""学习统计与打卡接口。"""

from flask import Blueprint, request

from ..security import current_user, login_required
from ..services import stats_service
from .utils import ok

bp = Blueprint("stats", __name__)


@bp.get("/statistics/summary")
@login_required
def summary():
    """GET /statistics/summary  首页与个人中心共用"""
    user = current_user()
    return ok(stats_service.summary(user.id))


@bp.get("/statistics/report")
@login_required
def report():
    """GET /statistics/report?days=7  阶段学情报告（纯本地聚合）"""
    user = current_user()
    try:
        days = max(1, int(request.args.get("days", 7)))
    except ValueError:
        days = 7
    return ok(stats_service.report(user.id, days))


@bp.post("/checkin")
@login_required
def checkin():
    """POST /checkin  当日打卡，幂等"""
    user = current_user()
    return ok(stats_service.checkin(user.id))
