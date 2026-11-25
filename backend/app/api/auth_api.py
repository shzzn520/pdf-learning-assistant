"""认证接口：测试登录 / 微信登录（TechDesign 7、spec 3）。"""
from flask import Blueprint, current_app, request

from ..errors import ERR_AUTH, ERR_VALIDATION, ApiError, ok
from ..extensions import db
from ..models import User
from ..schemas import TestLoginIn, WechatLoginIn
from ..services.auth_service import issue_token
from pydantic import ValidationError

bp = Blueprint("auth", __name__)


@bp.post("/auth/test-login")
def test_login():
    try:
        data = TestLoginIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])
    nickname = (data.nickname or "测试学生").strip() or "测试学生"
    # 测试账号：用昵称定位/创建，仅用于答辩演示
    user = db.session.query(User).filter(User.openid.is_(None), User.nickname == nickname).first()
    if user is None:
        user = User(nickname=nickname)
        db.session.add(user)
        db.session.commit()
    return ok({"token": issue_token(user.id), "user": {"id": user.id, "nickname": user.nickname}})


@bp.post("/auth/wechat-login")
def wechat_login():
    """微信登录：code → openid。未配置 AppID/Secret 时明确告知不可用，不伪造登录。"""
    try:
        data = WechatLoginIn.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        raise ApiError(ERR_VALIDATION, "参数不合法：" + exc.errors()[0]["msg"])

    appid = current_app.config["WECHAT_APPID"]
    secret = current_app.config["WECHAT_SECRET"]
    if not appid or not secret:
        raise ApiError(ERR_AUTH, "服务端未配置微信登录凭证，请使用测试登录", 503)

    import json
    import urllib.parse
    import urllib.request

    url = "https://api.weixin.qq.com/sns/jscode2session?" + urllib.parse.urlencode({
        "appid": appid, "secret": secret, "js_code": data.code, "grant_type": "authorization_code",
    })
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ApiError(ERR_AUTH, "微信登录服务暂不可用", 502) from exc
    openid = payload.get("openid")
    if not openid:
        raise ApiError(ERR_AUTH, "微信登录失败：" + str(payload.get("errmsg", "无效 code")), 401)

    user = db.session.query(User).filter_by(openid=openid).first()
    if user is None:
        user = User(openid=openid, nickname="微信用户")
        db.session.add(user)
        db.session.commit()
    return ok({"token": issue_token(user.id), "user": {"id": user.id, "nickname": user.nickname}})
