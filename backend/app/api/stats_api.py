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


@bp.get("/statistics/checkins")
@login_required
def checkins():
    """GET /statistics/checkins  日历视图：已学习日期列表"""
    user = current_user()
    return ok(stats_service.checkin_dates(user.id))


@bp.get("/statistics/answers")
@login_required
def answers():
    """GET /statistics/answers?date=YYYY-MM-DD  答题明细（默认今天）"""
    user = current_user()
    return ok(stats_service.answer_details(user.id, request.args.get("date")))


@bp.get("/statistics/accuracy")
@login_required
def accuracy():
    """GET /statistics/accuracy  总正确率分解（按课程、知识点）"""
    user = current_user()
    return ok(stats_service.accuracy_detail(user.id))


@bp.post("/checkin")
@login_required
def checkin():
    """POST /checkin  当日打卡，幂等"""
    user = current_user()
    return ok(stats_service.checkin(user.id))
