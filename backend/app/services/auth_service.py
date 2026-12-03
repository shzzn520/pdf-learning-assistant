"""认证服务：测试登录与微信登录（MVP 占位）。"""

import hashlib

from flask import current_app

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import User
from ..security import create_token


def _issue(user: User) -> dict:
    """签发 token 并返回用户信息。"""
    return {"token": create_token(user.id), "user": user.to_dict()}


def test_login(nickname: str) -> dict:
    """测试登录：按昵称复用同一账号，便于答辩连续演示。"""
    if not current_app.config.get("TEST_LOGIN_ENABLED", True):
        raise BizError(ErrorCode.FORBIDDEN, "测试登录已关闭，请使用微信登录", 403)

    user = db.session.execute(
        db.select(User).where(User.openid.is_(None), User.nickname == nickname)
    ).scalar_one_or_none()

    if user is None:
        user = User(nickname=nickname, avatar_url=None)
        db.session.add(user)
        db.session.commit()
    return _issue(user)


def wechat_login(code: str, nickname: str = None, avatar_url: str = None) -> dict:
    """微信登录：配置完整时走真实 code2session，失败显式报错，绝不降级派生 openid。

    真实 openid 是下发订阅消息的前提，且降级派生会让同一微信用户分裂成多个账号，
    因此配置了 AppID/AppSecret 时 code2session 失败直接抛 401，由前端提示重试；
    未配置时（答辩演示、单元测试）才用 code 派生稳定值，保证同一 code 复用同一账号，
    登录流程与后续接口都不受影响。session_key 只留在服务端，不进 token（PRD 6）。
    """
    from . import wechat_service

    openid = None
    if wechat_service.is_configured():
        # 真实配置下必须拿到真实 openid；失败显式报错，禁止降级派生（避免账号分裂）
        try:
            openid = wechat_service.code2session(code)["openid"]
        except RuntimeError as exc:
            raise BizError(ErrorCode.AUTH, "微信登录失败，请稍后重试", 401) from exc

    if not openid:
        openid = "wx_" + hashlib.sha256(code.encode("utf-8")).hexdigest()[:24]

    user = db.session.execute(
        db.select(User).where(User.openid == openid)
    ).scalar_one_or_none()

    if user is None:
        user = User(
            openid=openid,
            nickname=(nickname or "微信用户")[:100],
            avatar_url=avatar_url,
        )
        db.session.add(user)
        db.session.commit()
    elif nickname or avatar_url:
        # 已有账号时补齐资料
        user.nickname = (nickname or user.nickname)[:100]
        user.avatar_url = avatar_url or user.avatar_url
        db.session.commit()
    return _issue(user)
