"""认证服务：测试登录、账号密码登录/注册与微信登录。"""

import hashlib

from flask import current_app

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import User
from ..security import create_token, hash_password, verify_password


def _issue(user: User) -> dict:
    """签发 token 并返回用户信息。"""
    return {"token": create_token(user.id), "user": user.to_dict()}


def _default_password() -> str:
    return current_app.config.get("DEFAULT_PASSWORD", "123456")


def _find_local_account(nickname: str) -> User | None:
    """按昵称定位本地账号（openid 为空）；微信账号不参与密码登录。"""
    return db.session.execute(
        db.select(User).where(User.openid.is_(None), User.nickname == nickname)
    ).scalar_one_or_none()


def backfill_default_password() -> int:
    """为历史测试账号统一回填初始密码（幂等，仅处理 openid 为空且无密码的账号）。

    应用启动时调用；已设置密码的账号（含注册用户）不覆盖，微信账号不处理。
    """
    password_hash = hash_password(_default_password())
    users = db.session.execute(
        db.select(User).where(User.openid.is_(None), User.password_hash.is_(None))
    ).scalars().all()
    for user in users:
        user.password_hash = password_hash
    if users:
        db.session.commit()
    return len(users)


def test_login(nickname: str) -> dict:
    """测试登录：按昵称复用同一账号，便于答辩连续演示。"""
    if not current_app.config.get("TEST_LOGIN_ENABLED", True):
        raise BizError(ErrorCode.FORBIDDEN, "测试登录已关闭，请使用账号密码登录或微信登录", 403)

    user = _find_local_account(nickname)
    if user is None:
        # 新建测试账号同时写入统一初始密码，之后可用昵称+密码登录
        user = User(nickname=nickname, avatar_url=None, password_hash=hash_password(_default_password()))
        db.session.add(user)
        db.session.commit()
    return _issue(user)


def register(nickname: str, password: str) -> dict:
    """账号注册：昵称即登录标识；已被本地账号占用则拒绝，不改动历史账号。"""
    if _find_local_account(nickname) is not None:
        raise BizError(ErrorCode.USERNAME_TAKEN, "该昵称已注册，请直接登录", 409)
    user = User(nickname=nickname, avatar_url=None, password_hash=hash_password(password))
    db.session.add(user)
    db.session.commit()
    return _issue(user)


def password_login(nickname: str, password: str) -> dict:
    """密码登录：账号不存在或密码错误统一提示，避免枚举账号。"""
    user = _find_local_account(nickname)
    if user is None or not verify_password(user, password):
        raise BizError(ErrorCode.BAD_CREDENTIALS, "账号或密码错误", 401)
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
