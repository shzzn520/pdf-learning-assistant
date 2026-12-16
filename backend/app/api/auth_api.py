"""认证接口：测试登录、账号密码登录/注册、微信登录、账号自助设置。"""

from flask import Blueprint, abort, request, send_file

from ..errors import BizError, ErrorCode
from ..schemas import ChangePasswordIn, PasswordLoginIn, RegisterIn, TestLoginIn, UpdateNicknameIn, WechatLoginIn
from ..security import current_user, login_required
from ..services import account_service, auth_service
from .utils import json_body, ok

bp = Blueprint("auth", __name__)


@bp.post("/auth/test-login")
def test_login():
    """POST /auth/test-login  {nickname}"""
    data = json_body(TestLoginIn)
    return ok(auth_service.test_login(data.nickname))


@bp.post("/auth/register")
def register():
    """POST /auth/register  {nickname, password}"""
    data = json_body(RegisterIn)
    return ok(auth_service.register(data.nickname, data.password))


@bp.post("/auth/login")
def password_login():
    """POST /auth/login  {nickname, password}"""
    data = json_body(PasswordLoginIn)
    return ok(auth_service.password_login(data.nickname, data.password))


@bp.post("/auth/wechat-login")
def wechat_login():
    """POST /auth/wechat-login  {code, nickname?, avatar_url?}"""
    data = json_body(WechatLoginIn)
    return ok(auth_service.wechat_login(data.code, data.nickname, data.avatar_url))


@bp.get("/auth/me")
@login_required
def me():
    """GET /auth/me  当前用户资料：供个人中心同步头像等资料，避免缓存陈旧。"""
    return ok({"user": current_user().to_dict()})


@bp.post("/auth/change-password")
@login_required
def change_password():
    """POST /auth/change-password  {old_password, new_password}：验旧改新。"""
    data = json_body(ChangePasswordIn)
    return ok(account_service.change_password(current_user().id, data.old_password, data.new_password))


@bp.post("/auth/nickname")
@login_required
def update_nickname():
    """POST /auth/nickname  {nickname}：改展示昵称（本地账号同时是登录标识）。"""
    data = json_body(UpdateNicknameIn)
    return ok(account_service.update_nickname(current_user().id, data.nickname))


@bp.post("/auth/avatar")
@login_required
def upload_avatar():
    """POST /auth/avatar  multipart: file → {avatar_url}。"""
    upload = request.files.get("file")
    if upload is None:
        raise BizError(ErrorCode.VALIDATION, "请选择头像文件", 422)
    return ok(account_service.save_avatar(current_user().id, upload.filename, upload.stream))


@bp.get("/avatars/<int:user_id>")
def avatar(user_id: int):
    """GET /avatars/<user_id>  公开读取头像：<image> 无法带 Authorization。"""
    found = account_service.avatar_file(user_id)
    if not found:
        abort(404)
    path, mimetype = found
    return send_file(path, mimetype=mimetype, conditional=True, max_age=86400)
