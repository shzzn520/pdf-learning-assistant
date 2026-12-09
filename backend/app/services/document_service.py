"""文档服务：保存文件 → 逐页解析 → 抽取知识点 → 落库。

默认后台线程异步解析（PARSE_ASYNC=1）：上传请求只建档并返回 parsing，
前端轮询 parse-status 获取结果；配置关闭时退回同步解析（单测使用）。
解析失败不抛异常，而是落 status=failed + error_message，让前端能看到原因。
"""

import hashlib
import hmac
import mimetypes
import os
import threading
import time
import uuid

from flask import current_app

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import (
    AnswerRecord,
    Document,
    DocumentNote,
    Favorite,
    Flashcard,
    KnowledgePoint,
    MockExam,
    MockExamItem,
    Question,
    ReviewTask,
    TutorMessage,
    TutorSession,
    utcnow,
)
from . import ai_service, document_parser, image_moderation_service
from .course_service import get_owned_course

# 粘贴文本的长度上限（与上传体积限制解耦，防止超大文本拖垮同步解析）
MAX_TEXT_CHARS = 20000


def _storage_dir() -> str:
    """上传目录不存在时自动创建。"""
    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    return folder


# ── 图片原图预览：<image src> 无法携带 Authorization 头，改用短时签名 URL ──
PREVIEW_TTL_SECONDS = 7 * 24 * 3600


def _preview_sig(document_id: int, exp: int) -> str:
    """预览签名 = HMAC(服务端密钥, 文档ID + 过期时间)，防止被枚举下载。"""
    message = f"preview:{document_id}:{exp}".encode("utf-8")
    key = str(current_app.config["SECRET_KEY"]).encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]


def preview_url(document_id: int) -> str:
    """生成详情接口下发的预览地址（相对路径，由前端按当前环境补全域名）。"""
    exp = int(time.time()) + PREVIEW_TTL_SECONDS
    return f"/api/v1/documents/{document_id}/raw?exp={exp}&sig={_preview_sig(document_id, exp)}"


def verify_preview(document_id: int, exp: str, sig: str) -> None:
    """校验预览签名：缺失、过期、签名不符一律 403。"""
    if not exp or not str(exp).isdigit() or not sig:
        raise BizError(ErrorCode.FORBIDDEN, "预览链接无效", 403)
    if int(exp) < int(time.time()):
        raise BizError(ErrorCode.FORBIDDEN, "预览链接已过期，请刷新页面", 403)
    if not hmac.compare_digest(_preview_sig(document_id, int(exp)), sig):
        raise BizError(ErrorCode.FORBIDDEN, "预览链接无效", 403)


def raw_file(document_id: int) -> tuple:
    """返回原图路径、mimetype 与下载名（签名通过后才会调用）。"""
    doc = db.session.get(Document, document_id)
    if doc is None or doc.deleted_at is not None or not doc.file_path:
        raise BizError(ErrorCode.DOCUMENT_NOT_FOUND, "文档不存在或已删除", 404)
    full_path = os.path.join(_storage_dir(), doc.file_path)
    if not os.path.isfile(full_path):
        raise BizError(ErrorCode.DOCUMENT_NOT_FOUND, "原文件已不存在", 404)
    mimetype = mimetypes.guess_type(doc.filename)[0] or "application/octet-stream"
    return full_path, mimetype, doc.filename



# 来源格式 → 知识点来源单位（前端据此显示「第 N 页/节/图/段」）
_UNIT_BY_FORMAT = {
    "pdf": "页",
    "docx": "节",
    "md": "节",
    "image": "图",
    "text": "段",
}


def _unit_of(file_format: str) -> str:
    """取来源单位；未知格式按「节」兜底（与 Word/Markdown 一致）。"""
    return _UNIT_BY_FORMAT.get(file_format, "节")


def _parse_in_background(app, document_id: int, raw_data: bytes) -> None:
    """后台线程入口：自带应用上下文，按 id 重新取文档后执行解析。

    线程内不复用请求上下文的 db session（Flask-SQLAlchemy 按上下文隔离），
    因此只传 document_id 与字节数据，不传 ORM 对象。
    """
    with app.app_context():
        try:
            doc = db.session.get(Document, document_id)
            if doc is not None and doc.deleted_at is None:
                _parse(doc, raw_data)
        except Exception:                          # pragma: no cover - 兜底防线程静默退出
            current_app.logger.exception("后台解析异常 doc_id=%s", document_id)


def _dispatch_parse(doc: Document, raw_data: bytes) -> dict:
    """按配置选择同步或异步解析，返回统一的上传响应体。"""
    if current_app.config.get("PARSE_ASYNC", True):
        # 先落 parsing 状态，前端上传响应即可明确「后台处理中」
        doc.status = Document.STATUS_PARSING
        db.session.commit()
        # 后台线程持有 app 副本；上传请求立即返回，避免 20MB 文件触发 60s 超时
        app = current_app._get_current_object()
        threading.Thread(
            target=_parse_in_background,
            args=(app, doc.id, raw_data),
            name=f"parse-doc-{doc.id}",
            daemon=True,
        ).start()
        return {
            "document_id": doc.id,
            "status": Document.STATUS_PARSING,
            "error_message": None,
            "knowledge_count": 0,
        }
    return _parse(doc, raw_data)


def create_and_parse(course_id: int, user_id: int, file_storage) -> dict:
    """上传入口：校验 → 落盘（UUID 名）→ 建记录 → 按配置解析。"""
    course = get_owned_course(course_id, user_id)

    original_name = _clean_filename(file_storage.filename)
    data = file_storage.read()
    file_format = document_parser.validate_upload(
        original_name,
        len(data),
        data[:8],
        current_app.config["MAX_CONTENT_LENGTH"],
    )

    # 图片上传前置内容审核：低俗色情/无关学习类图片不落盘、不建档。
    if file_format == "image" and not image_moderation_service.check_image(data, original_name):
        raise BizError(
            ErrorCode.IMAGE_REJECTED,
            image_moderation_service.BLOCK_MESSAGE,
            400,
        )

    stored_name = f"{uuid.uuid4().hex}.{file_format}"   # 禁止用原始文件名落盘
    full_path = os.path.join(_storage_dir(), stored_name)
    with open(full_path, "wb") as fp:
        fp.write(data)

    doc = Document(
        course_id=course.id,
        filename=original_name[:255],
        file_path=stored_name,
        file_size=len(data),
        file_format=file_format,
        status=Document.STATUS_UPLOADED,
    )
    db.session.add(doc)
    db.session.commit()

    return _dispatch_parse(doc, data)


def _clean_filename(raw: str) -> str:
    """清洗上传文件名：去掉路径成分（部分客户端会传完整临时路径）。"""
    name = (raw or "").strip().replace("\\", "/")
    if "/" in name:
        name = name.rsplit("/", 1)[-1]
    return name.strip() or "未命名文件"


def create_from_text(course_id: int, user_id: int, content: str) -> dict:
    """纯文本入口：页面粘贴的正文直接建档并抽取知识点。

    与上传文件走同一套解析/抽取链路，但不落盘任何文件——
    file_path 留空（Document.file_path 允许为空，删除时跳过文件清理）。
    """
    course = get_owned_course(course_id, user_id)

    text = (content or "").strip()
    if not text:
        raise BizError(ErrorCode.VALIDATION, "请输入要解析的文本内容", 422)
    if len(text) > MAX_TEXT_CHARS:
        raise BizError(
            ErrorCode.VALIDATION,
            f"文本过长，请控制在 {MAX_TEXT_CHARS // 1000} 千字符以内",
            422,
        )

    doc = Document(
        course_id=course.id,
        filename=(text[:24] + "…") if len(text) > 24 else text,
        file_path="",                     # 无磁盘文件
        file_size=len(text.encode("utf-8")),
        file_format="text",
        status=Document.STATUS_UPLOADED,
    )
    db.session.add(doc)
    db.session.commit()

    return _dispatch_parse(doc, text.encode("utf-8"))


def _parse(doc: Document, raw_data: bytes = None) -> dict:
    """同步解析：失败时记录错误，不向前端抛 500。"""
    doc.status = Document.STATUS_PARSING
    db.session.commit()

    full_path = os.path.join(current_app.config["UPLOAD_FOLDER"], doc.file_path)
    try:
        pages, page_count = document_parser.parse_document(
            full_path, doc.file_format, raw_data=raw_data
        )
        # 来源单位：PDF 有真实页码；docx/md 按章节；图片一「图」；粘贴文本一「段」
        unit = _unit_of(doc.file_format)
        items = ai_service.extract_knowledge(pages, unit)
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


def parse_status(document_id: int, user_id: int) -> dict:
    """解析状态查询：供异步上传后前端轮询，字段与上传响应保持一致。"""
    doc = get_owned_document(document_id, user_id)
    return {
        "document_id": doc.id,
        "status": doc.status,
        "error_message": doc.error_message,
        "knowledge_count": doc.knowledge_points.count() if doc.status == Document.STATUS_PARSED else 0,
        "page_count": doc.page_count,
    }


def document_detail(document_id: int, user_id: int) -> dict:
    """文档详情：摘要 + 知识点（含收藏状态）。"""
    doc = get_owned_document(document_id, user_id)
    favorites = set(db.session.execute(
        db.select(Favorite.knowledge_point_id).where(Favorite.user_id == user_id)
    ).scalars().all())

    data = doc.to_dict()
    # 图片文档附带原图预览地址，前端可直接作为 <image src> 使用（无需带 token）
    if doc.file_format == "image" and doc.file_path:
        data["preview_url"] = preview_url(doc.id)
    data["knowledge_points"] = [
        kp.to_dict(favorited=kp.id in favorites) for kp in doc.knowledge_points
    ]
    return data


def export_markdown(document_id: int, user_id: int) -> dict:
    """导出文档的 Markdown 复习讲义（含摘要、知识点与页码/章节来源）。"""
    doc = get_owned_document(document_id, user_id)
    unit = _unit_of(doc.file_format)
    lines = [
        f"# {doc.filename}",
        "",
        f"- 来源格式：{doc.file_format or 'pdf'}",
        f"- 篇幅：{doc.page_count or 0} {unit}",
    ]
    if doc.summary:
        lines.extend(["", "## 文档摘要", "", doc.summary.strip()])

    kps = list(doc.knowledge_points)
    lines.extend(["", f"## 知识点梳理（共 {len(kps)} 条）"])
    for idx, kp in enumerate(kps, start=1):
        span = (
            f"第 {kp.page_start} {unit}"
            if kp.page_start == kp.page_end
            else f"第 {kp.page_start}-{kp.page_end} {unit}"
        )
        source_note = f"{span} · {kp.section_title}" if kp.section_title else span
        lines.extend([
            "",
            f"### {idx}. {kp.title}",
            "",
            f"> 来源：{source_note}",
        ])
        if kp.summary:
            lines.extend(["", f"**核心要点**：{kp.summary.strip()}"])
        if kp.content:
            lines.extend(["", kp.content.strip()])

    base = os.path.splitext(doc.filename or "study_notes")[0] or "study_notes"
    return {
        "document_id": doc.id,
        "filename": f"{base}-复习讲义.md",
        "markdown": "\n".join(lines).strip() + "\n",
    }


def delete_document(document_id: int, user_id: int) -> dict:
    """删除文档：软删记录 + 清理文件与所有关联数据（AC-09）。"""
    doc = get_owned_document(document_id, user_id)
    purge_document_related(doc)
    doc.deleted_at = utcnow()
    db.session.commit()
    remove_document_file(doc)
    return {"id": doc.id, "deleted": True}


def purge_document_related(doc: Document) -> None:
    """清理知识点的题目、答题记录、复习任务与收藏。"""
    kp_ids = [kp.id for kp in doc.knowledge_points]
    db.session.execute(
        db.delete(DocumentNote).where(DocumentNote.document_id == doc.id)
    )
    if kp_ids:
        question_ids = list(db.session.execute(
            db.select(Question.id).where(Question.knowledge_point_id.in_(kp_ids))
        ).scalars().all())
        if question_ids:
            exam_ids = list(db.session.execute(
                db.select(MockExamItem.exam_id)
                .where(MockExamItem.question_id.in_(question_ids))
                .distinct()
            ).scalars().all())
            if exam_ids:
                db.session.execute(
                    db.delete(MockExamItem).where(MockExamItem.exam_id.in_(exam_ids))
                )
                db.session.execute(db.delete(MockExam).where(MockExam.id.in_(exam_ids)))
            db.session.execute(
                db.delete(AnswerRecord).where(AnswerRecord.question_id.in_(question_ids))
            )
            db.session.execute(db.delete(Question).where(Question.id.in_(question_ids)))
        db.session.execute(db.delete(ReviewTask).where(ReviewTask.knowledge_point_id.in_(kp_ids)))
        db.session.execute(db.delete(Favorite).where(Favorite.knowledge_point_id.in_(kp_ids)))
        db.session.execute(db.delete(Flashcard).where(Flashcard.knowledge_point_id.in_(kp_ids)))
        tutor_ids = db.select(TutorSession.id).where(
            TutorSession.knowledge_point_id.in_(kp_ids)
        )
        db.session.execute(db.delete(TutorMessage).where(TutorMessage.session_id.in_(tutor_ids)))
        db.session.execute(db.delete(TutorSession).where(TutorSession.id.in_(tutor_ids)))
        db.session.execute(db.delete(KnowledgePoint).where(KnowledgePoint.id.in_(kp_ids)))


def remove_document_file(doc: Document) -> None:
    """数据库提交成功后清理文档文件，避免提交失败造成记录指向丢失文件。"""
    if not doc.file_path:
        return
    full_path = os.path.join(current_app.config["UPLOAD_FOLDER"], doc.file_path)
    if os.path.exists(full_path):
        try:
            os.remove(full_path)
        except OSError:
            current_app.logger.warning("删除文件失败：%s", full_path)
