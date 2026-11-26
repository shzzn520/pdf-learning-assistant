"""认证接口：测试登录、微信登录。"""

from flask import Blueprint

from ..schemas import TestLoginIn, WechatLoginIn
from ..services import auth_service
from .utils import json_body, ok

bp = Blueprint("auth", __name__)


@bp.post("/auth/test-login")
def test_login():
    """POST /auth/test-login  {nickname}"""
    data = json_body(TestLoginIn)
    return ok(auth_service.test_login(data.nickname))


@bp.post("/auth/wechat-login")
def wechat_login():
    """POST /auth/wechat-login  {code, nickname?, avatar_url?}"""
    data = json_body(WechatLoginIn)
    return ok(auth_service.wechat_login(data.code, data.nickname, data.avatar_url))
