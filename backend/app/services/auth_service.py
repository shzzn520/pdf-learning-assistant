"""认证服务：测试登录与微信登录（MVP 占位）。"""

import hashlib

from ..extensions import db
from ..models import User
from ..security import create_token


def _issue(user: User) -> dict:
    """签发 token 并返回用户信息。"""
    return {"token": create_token(user.id), "user": user.to_dict()}


def test_login(nickname: str) -> dict:
    """测试登录：按昵称复用同一账号，便于答辩连续演示。"""
    user = db.session.execute(
        db.select(User).where(User.openid.is_(None), User.nickname == nickname)
    ).scalar_one_or_none()

    if user is None:
        user = User(nickname=nickname, avatar_url=None)
        db.session.add(user)
        db.session.commit()
    return _issue(user)


def wechat_login(code: str, nickname: str = None, avatar_url: str = None) -> dict:
    """微信登录：MVP 不调用微信服务器，用 code 派生稳定 openid。

    生产接入需在服务端配置 AppID/AppSecret，再调用 jscode2session 换真实 openid，
    密钥不得下发小程序（PRD 6 非功能需求）。
    """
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
