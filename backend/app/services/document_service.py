"""文档服务：UUID 文件名、存储抽象（本地/COS 预留）、序列化。"""
import os
import uuid
from datetime import datetime


def new_storage_name(original_filename: str) -> str:
    """UUID 新文件名，绝不使用用户原始文件名作为存储名（TechDesign 9 / spec 4）。"""
    ext = os.path.splitext(original_filename or "")[1].lower() or ".pdf"
    return f"{uuid.uuid4().hex}{ext}"


def validate_pdf(filename: str, mimetype: str, data: bytes) -> None:
    """校验扩展名、MIME、文件结构和大小（TechDesign 9 / spec 4）。"""
    from flask import current_app
    from ..errors import ERR_VALIDATION, ApiError

    ext = os.path.splitext(filename or "")[1].lower()
    if ext != ".pdf":
        raise ApiError(ERR_VALIDATION, "仅接受 PDF 文件")
    if mimetype and "pdf" not in mimetype.lower() and mimetype != "application/octet-stream":
        raise ApiError(ERR_VALIDATION, "文件 MIME 不是 PDF")
    if len(data) == 0:
        raise ApiError(ERR_VALIDATION, "文件为空")
    if len(data) > current_app.config["MAX_CONTENT_LENGTH"]:
        raise ApiError(ERR_VALIDATION, "单文件不能超过 20MB")
    if data[:5] != b"%PDF-":
        raise ApiError(ERR_VALIDATION, "文件结构不是有效 PDF")


def save_file(data: bytes, storage_name: str) -> str:
    """保存到本地目录；生产可在此切换到腾讯云 COS（接口不变）。"""
    from flask import current_app

    folder = current_app.config["UPLOAD_FOLDER"]
    path = os.path.join(folder, storage_name)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def delete_file(file_path: str) -> None:
    try:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
    except OSError:
        pass  # 删除文件失败不阻断数据库软删除


def serialize_document(doc) -> dict:
    return {
        "id": doc.id,
        "filename": doc.filename,
        "status": doc.status,
        "page_count": doc.page_count or 0,
        "file_size": doc.file_size or 0,
        "summary": doc.summary,
        "error_message": doc.error_message,
        "created_at": doc.created_at.isoformat() if getattr(doc, "created_at", None) else None,
    }
