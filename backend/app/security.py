"""认证与鉴权：JWT 签发/解析 + 登录态装饰器。

小程序只持有 token，AI Key、数据库口令一律留在服务端（AGENTS 禁止事项）。
"""

from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import current_app, request
from werkzeug.security import check_password_hash, generate_password_hash

from .errors import BizError, ErrorCode
from .extensions import db
from .models import User


def hash_password(password: str) -> str:
    """生成密码哈希（werkzeug 默认 scrypt，加盐），绝不明文存储。"""
    return generate_password_hash(password)


def verify_password(user: User, password: str) -> bool:
    """校验密码：账号未设置密码（历史/微信账号）或无密码时返回 False。"""
    if not user.password_hash or not password:
        return False
    return check_password_hash(user.password_hash, password)


def create_token(user_id: int) -> str:
    """签发 JWT，sub 存用户 ID（字符串，符合 RFC 7519）。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(days=current_app.config["JWT_EXPIRE_DAYS"]),
    }
    return jwt.encode(
        payload,
        current_app.config["JWT_SECRET"],
        algorithm=current_app.config["JWT_ALGORITHM"],
    )


def decode_token(token: str) -> int:
    """解析 token 并返回用户 ID，失败统一抛 1000。"""
    try:
        payload = jwt.decode(
            token,
            current_app.config["JWT_SECRET"],
            algorithms=[current_app.config["JWT_ALGORITHM"]],
        )
        return int(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise BizError(ErrorCode.AUTH, "登录已过期，请重新登录", 401) from exc
    except Exception as exc:  # 签名错误、格式错误
        raise BizError(ErrorCode.AUTH, "登录状态无效", 401) from exc


def current_user() -> User:
    """取当前登录用户；未登录直接 401。

    缓存挂在 request.environ 而不是 flask.g：g 的生命周期跟随应用上下文，
    测试或某些部署方式会预推应用上下文，用 g 会把上一个请求的用户带到下一个请求。
    """
    cached = request.environ.get("app.current_user")
    if cached is not None:
        return cached

    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise BizError(ErrorCode.AUTH, "请先登录", 401)

    user_id = decode_token(header[7:].strip())
    user = db.session.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.AUTH, "用户不存在或已注销", 401)

    request.environ["app.current_user"] = user
    return user


def login_required(view):
    """接口装饰器：校验 Bearer token 并缓存用户到 g。"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        current_user()
        return view(*args, **kwargs)

    return wrapper
