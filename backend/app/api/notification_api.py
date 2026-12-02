"""订阅消息接口：状态查询、开启、关闭、立即发送（联调用）。"""

from flask import Blueprint

from ..security import current_user, login_required
from ..services import notification_service
from .utils import ok

bp = Blueprint("notification", __name__)


@bp.get("/notifications/status")
@login_required
def get_status():
    """GET /notifications/status —— 是否可下发、剩余额度、待复习数量。"""
    return ok(notification_service.status(current_user().id))


@bp.post("/notifications/subscribe")
@login_required
def subscribe():
    """POST /notifications/subscribe —— 用户端同意订阅后登记一次额度。"""
    return ok(notification_service.register(current_user().id))


@bp.post("/notifications/unsubscribe")
@login_required
def unsubscribe():
    """POST /notifications/unsubscribe —— 关闭提醒，额度清零。"""
    return ok(notification_service.unregister(current_user().id))


@bp.post("/notifications/send-now")
@login_required
def send_now():
    """POST /notifications/send-now —— 联调专用：立即下发一条订阅消息。

    注意：本接口仅用于答辩联调时验证微信模板字段是否配对，不面向真实用户开放。
    生产环境应由网关或前端隐藏（个人中心 UI 不应暴露此入口），避免被用户
    频繁触发消耗订阅额度。后端保留该接口仅为演示，不做鉴权之外的额外限制。
    """
    return ok(notification_service.send_now(current_user().id))
