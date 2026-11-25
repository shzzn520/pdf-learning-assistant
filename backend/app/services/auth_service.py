"""认证：JWT 签发与解析（TechDesign 9：JWT Bearer）。"""
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import current_app, g, request

from ..errors import ERR_AUTH, ApiError
from ..extensions import db


def issue_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"uid": user_id, "exp": now + timedelta(days=30), "iat": now}
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def _load_user(user_id: int):
    from ..models import User  # 延迟导入，避免与 models 的初始化顺序耦合

    return db.session.get(User, user_id)


def current_user():
    """从 Authorization: Bearer <token> 解析当前用户。"""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError(ERR_AUTH, "请先登录", 401)
    token = header[7:].strip()
    try:
        payload = jwt.decode(token, current_app.config["JWT_SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError(ERR_AUTH, "登录已过期，请重新登录", 401)
    except jwt.InvalidTokenError:
        raise ApiError(ERR_AUTH, "无效的登录凭证", 401)

    user = _load_user(int(payload["uid"]))
    if user is None:
        raise ApiError(ERR_AUTH, "用户不存在，请重新登录", 401)
    return user


def login_required(fn):
    """把当前用户注入 g.current_user。"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        g.current_user = current_user()
        return fn(*args, **kwargs)
    return wrapper


def owns(resource_user_id: int) -> bool:
    """资源归属校验（AGENTS 后端规范 / TechDesign 9）。"""
    return int(resource_user_id) == int(g.current_user.id)
