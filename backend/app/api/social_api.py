"""积分、好友与排行榜接口（学习激励）。"""

from flask import Blueprint, request

from ..schemas import FriendAddIn
from ..security import current_user, login_required
from ..services import friend_service, points_service
from .utils import json_body, ok

bp = Blueprint("social", __name__)


@bp.get("/points")
@login_required
def points():
    """GET /points  积分余额、今日获得与最近流水。"""
    user = current_user()
    return ok(points_service.summary(user.id))


@bp.get("/friends")
@login_required
def friends():
    """GET /friends  已确认好友列表（含实时积分）。"""
    user = current_user()
    return ok(friend_service.list_friends(user.id))


@bp.post("/friends")
@login_required
def add_friend():
    """POST /friends  {friend_id} 或 {nickname}；发起好友申请，对方确认后生效。"""
    user = current_user()
    data = json_body(FriendAddIn)
    return ok(friend_service.add_friend(
        user.id, friend_id=data.friend_id, nickname=data.clean_nickname
    ))


@bp.get("/friends/requests")
@login_required
def friend_requests():
    """GET /friends/requests  发给我的待确认好友申请（不含积分）。"""
    user = current_user()
    return ok(friend_service.list_requests(user.id))


@bp.post("/friends/<int:friend_id>/accept")
@login_required
def accept_friend(friend_id: int):
    """POST /friends/{friend_id}/accept  确认好友申请，双方建立好友关系。"""
    user = current_user()
    return ok(friend_service.accept_friend(user.id, friend_id))


@bp.post("/friends/<int:friend_id>/reject")
@login_required
def reject_friend(friend_id: int):
    """POST /friends/{friend_id}/reject  拒绝好友申请。"""
    user = current_user()
    return ok(friend_service.reject_friend(user.id, friend_id))


@bp.delete("/friends/<int:friend_id>")
@login_required
def remove_friend(friend_id: int):
    """DELETE /friends/{friend_id}  移除双方的已确认好友关系。"""
    user = current_user()
    return ok(friend_service.remove_friend(user.id, friend_id))


@bp.get("/friends/search")
@login_required
def search_friends():
    """GET /friends/search?keyword=  按昵称或 ID 搜索用户，不返回积分。"""
    user = current_user()
    keyword = (request.args.get("keyword") or "").strip()
    return ok(friend_service.search_users(user.id, keyword))


@bp.get("/leaderboard")
@login_required
def leaderboard():
    """GET /leaderboard  排行榜：rows 仅自己一行，不泄露他人积分。"""
    user = current_user()
    return ok(friend_service.leaderboard(user.id))
