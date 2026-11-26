"""文档服务：保存文件 → 逐页解析 → 抽取知识点 → 落库。

MVP 采用同步解析（TechDesign 6：长任务再接入 Celery），
解析失败不抛异常，而是落 status=failed + error_message，让前端能看到原因。
"""

import os
import uuid

from flask import current_app

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import (
    AnswerRecord,
    Document,
    Favorite,
    KnowledgePoint,
    Question,
    ReviewTask,
    utcnow,
)
from . import ai_service, pdf_service
from .course_service import get_owned_course


def _storage_dir() -> str:
    """上传目录不存在时自动创建。"""
    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    return folder


def create_and_parse(course_id: int, user_id: int, file_storage) -> dict:
    """上传入口：校验 → 落盘（UUID 名）→ 建记录 → 同步解析。"""
    course = get_owned_course(course_id, user_id)

    original_name = (file_storage.filename or "").strip()
    data = file_storage.read()
    pdf_service.validate_upload(
        original_name,
        len(data),
        data[:8],
        current_app.config["MAX_CONTENT_LENGTH"],
    )

    stored_name = f"{uuid.uuid4().hex}.pdf"          # 禁止用原始文件名落盘
    full_path = os.path.join(_storage_dir(), stored_name)
    with open(full_path, "wb") as fp:
        fp.write(data)

    doc = Document(
        course_id=course.id,
        filename=original_name[:255],
        file_path=stored_name,
        file_size=len(data),
        status=Document.STATUS_UPLOADED,
    )
    db.session.add(doc)
    db.session.commit()

    return _parse(doc)


def _parse(doc: Document) -> dict:
    """同步解析：失败时记录错误，不向前端抛 500。"""
    doc.status = Document.STATUS_PARSING
    db.session.commit()

    full_path = os.path.join(current_app.config["UPLOAD_FOLDER"], doc.file_path)
    try:
        pages, page_count = pdf_service.extract_pages(full_path)
        items = ai_service.extract_knowledge(pages)
        if not items:
            raise BizError(ErrorCode.AI_FAILED, "未能从文档中抽取知识点", 422)

        for item in items:
            db.session.add(KnowledgePoint(
                document_id=doc.id,
                title=item["title"][:255],
                content=item["content"],
                summary=item.get("summary"),
                page_start=item["page_start"],
                page_end=item["page_end"],
                section_title=(item.get("section_title") or "")[:255] or None,
            ))

        doc.page_count = page_count
        doc.summary = ai_service.make_summary(
            " ".join(i.get("summary") or "" for i in items[:3]), 160
        )
        doc.status = Document.STATUS_PARSED
        doc.error_message = None
        db.session.commit()
    except BizError as exc:
        _mark_failed(doc, exc.message)
    except Exception as exc:                       # 兜底：不泄露堆栈给前端
        current_app.logger.exception("文档解析异常 doc_id=%s", doc.id)
        _mark_failed(doc, f"解析失败：{exc.__class__.__name__}")

    return {
        "document_id": doc.id,
        "status": doc.status,
        "error_message": doc.error_message,
        "knowledge_count": doc.knowledge_points.count() if doc.status == Document.STATUS_PARSED else 0,
    }


def _mark_failed(doc: Document, message: str) -> None:
    """记录失败原因，保留文档记录供前端展示。"""
    db.session.rollback()
    doc = db.session.get(Document, doc.id)
    doc.status = Document.STATUS_FAILED
    doc.error_message = message[:500]
    db.session.commit()


def get_owned_document(document_id: int, user_id: int) -> Document:
    """取文档并校验归属（经课程间接校验）。"""
    doc = db.session.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise BizError(ErrorCode.DOCUMENT_NOT_FOUND, "文档不存在", 404)
    get_owned_course(doc.course_id, user_id)      # 非本人课程会抛 1006
    return doc


def document_detail(document_id: int, user_id: int) -> dict:
    """文档详情：摘要 + 知识点（含收藏状态）。"""
    doc = get_owned_document(document_id, user_id)
    favorites = set(db.session.execute(
        db.select(Favorite.knowledge_point_id).where(Favorite.user_id == user_id)
    ).scalars().all())

    data = doc.to_dict()
    data["knowledge_points"] = [
        kp.to_dict(favorited=kp.id in favorites) for kp in doc.knowledge_points
    ]
    return data


def delete_document(document_id: int, user_id: int) -> dict:
    """删除文档：软删记录 + 清理文件与所有关联数据（AC-09）。"""
    doc = get_owned_document(document_id, user_id)
    purge_document_related(doc)
    doc.deleted_at = utcnow()
    db.session.commit()
    return {"id": doc.id, "deleted": True}


def purge_document_related(doc: Document) -> None:
    """清理知识点的题目、答题记录、复习任务、收藏，并删除磁盘文件。"""
    kp_ids = [kp.id for kp in doc.knowledge_points]
    if kp_ids:
        question_ids = list(db.session.execute(
            db.select(Question.id).where(Question.knowledge_point_id.in_(kp_ids))
        ).scalars().all())
        if question_ids:
            db.session.execute(
                db.delete(AnswerRecord).where(AnswerRecord.question_id.in_(question_ids))
            )
            db.session.execute(db.delete(Question).where(Question.id.in_(question_ids)))
        db.session.execute(db.delete(ReviewTask).where(ReviewTask.knowledge_point_id.in_(kp_ids)))
        db.session.execute(db.delete(Favorite).where(Favorite.knowledge_point_id.in_(kp_ids)))
        db.session.execute(db.delete(KnowledgePoint).where(KnowledgePoint.id.in_(kp_ids)))

    full_path = os.path.join(current_app.config["UPLOAD_FOLDER"], doc.file_path or "")
    if doc.file_path and os.path.exists(full_path):
        try:
            os.remove(full_path)
        except OSError:
            current_app.logger.warning("删除文件失败：%s", full_path)
