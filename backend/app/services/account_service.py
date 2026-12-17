"""账号自助设置：修改密码与头像上传。

头像文件落在 UPLOAD_FOLDER/avatars 下，按 user_id 命名；读取接口公开，
因为 <image> 标签无法附加 Authorization 头，且头像本身是公开展示资料。
"""

import os
import re
import time

from flask import current_app

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import User
from ..security import hash_password, verify_password

MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 头像限制 5MB：开发者工具不会压缩原图，2MB 上限容易误拒
_SAFE_NAME = re.compile(r"^\d+\.[a-z0-9]+$")

# 魔数白名单：不依赖 Pillow，仅按文件头识别，避免把任意文件伪装成图片
_MAGIC = (
    ("jpg", b"\xff\xd8\xff"),
    ("png", b"\x89PNG\r\n\x1a\n"),
    ("gif", b"GIF87a"),
    ("gif", b"GIF89a"),
    ("webp", b"RIFF"),
)


def _avatar_folder() -> str:
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], "avatars")
    os.makedirs(folder, exist_ok=True)
    return folder


def change_password(user_id: int, old_password: str, new_password: str) -> dict:
    """修改密码：先验旧密码，再写入 scrypt 哈希；不使当前 token 失效。"""
    user = db.session.get(User, int(user_id))
    if user is None:
        raise BizError(ErrorCode.AUTH, "登录已失效，请重新登录", 401)
    if not user.password_hash:
        raise BizError(ErrorCode.FORBIDDEN, "当前账号未设置密码，无法修改", 403)
    if not verify_password(user, old_password):
        raise BizError(ErrorCode.BAD_CREDENTIALS, "当前密码不正确", 401)
    user.password_hash = hash_password(new_password)
    db.session.commit()
    # 不返回任何哈希字段
    return {"user": user.to_dict()}


def update_nickname(user_id: int, nickname: str) -> dict:
    """修改昵称：昵称是本地账号登录标识，须唯一；返回最新资料供前端同步。

    校验不含空白字符由 schema 层完成（strip + 非空 + 长度 1-32）；
    此处负责唯一性：其他账号（本地或微信）已占用则拒绝，避免排行榜/登录串号。
    """
    uid = int(user_id)
    user = db.session.get(User, uid)
    if user is None:
        raise BizError(ErrorCode.AUTH, "登录已失效，请重新登录", 401)

    # 与旧昵称相同：无需写库，直接返回
    if user.nickname == nickname:
        return {"user": user.to_dict()}

    taken = db.session.execute(
        db.select(User.id).where(User.nickname == nickname, User.id != uid)
    ).scalar_one_or_none()
    if taken is not None:
        raise BizError(ErrorCode.USERNAME_TAKEN, "该昵称已被使用，请换一个", 409)

    user.nickname = nickname
    db.session.commit()
    # 不返回哈希；token 只绑定 user_id，改昵称后当前登录保持有效
    return {"user": user.to_dict()}


def save_avatar(user_id: int, filename: str, stream) -> dict:
    """保存头像：校验大小与图片魔数，按 user_id 覆盖，返回带版本号的 URL。"""
    uid = int(user_id)
    data = stream.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        raise BizError(ErrorCode.FILE_TOO_LARGE, "头像不能超过 5MB", 413)

    # 原文件名只用于日志语义，落盘名完全由 user_id 生成，杜绝路径穿越
    extension = None
    for ext, magic in _MAGIC:
        if data.startswith(magic):
            if ext == "webp" and data[8:12] != b"WEBP":
                continue
            extension = ext
            break
    if extension is None:
        raise BizError(ErrorCode.VALIDATION, "仅支持 JPG / PNG / GIF / WebP 图片", 422)

    folder = _avatar_folder()
    # 清理同一用户的旧文件（含历史扩展名），避免残留
    for name in os.listdir(folder):
        if _SAFE_NAME.match(name) and name.split(".", 1)[0] == str(uid):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass

    target = os.path.join(folder, f"{uid}.{extension}")
    with open(target, "wb") as handle:
        handle.write(data)

    user = db.session.get(User, uid)
    if user is None:
        raise BizError(ErrorCode.AUTH, "登录已失效，请重新登录", 401)
    # 时间戳做版本号，浏览器与 CDN 在换头像后立即取新图
    user.avatar_url = f"/api/v1/avatars/{uid}?v={int(time.time() * 1000)}"
    db.session.commit()
    return {"avatar_url": user.avatar_url}


def avatar_file(user_id: int):
    """按 user_id 查找头像文件，返回 (绝对路径, MIME) 或 None。"""
    folder = _avatar_folder()
    for name in os.listdir(folder):
        if not _SAFE_NAME.match(name) or name.split(".", 1)[0] != str(int(user_id)):
            continue
        path = os.path.join(folder, name)
        ext = name.rsplit(".", 1)[1].lower()
        mimetype = {
            "jpg": "image/jpeg",
            "png": "image/png",
            "gif": "image/gif",
            "webp": "image/webp",
        }.get(ext)
        if mimetype and os.path.isfile(path):
            return path, mimetype
    return None
