"""文档接口：上传 / 详情 / 删除。

上传流程（TechDesign 6）：校验 → 保存 → status=uploaded → 同步解析 → 知识点落库 → parsed/failed。
删除（AC-09）：软删除文档 + 删除文件 + 级联失效关联数据。
"""
from flask import Blueprint, g, request
from werkzeug.utils import secure_filename

from ..errors import (
    ERR_NOT_FOUND_COURSE, ERR_NOT_FOUND_DOCUMENT, ERR_VALIDATION, ApiError, ok,
)
from ..extensions import db
from ..models import AnswerRecord, Course, Document, Favorite, ReviewTask, utcnow
from ..services import document_service, knowledge_service, pdf_service
from ..services.auth_service import login_required

bp = Blueprint("document", __name__)


def _get_document(document_id):
    doc = db.session.get(Document, int(document_id))
    if doc is None or doc.deleted_at is not None:
        raise ApiError(ERR_NOT_FOUND_DOCUMENT, "文档不存在")
    course = db.session.get(Course, doc.course_id)
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_DOCUMENT, "文档不存在")
    return doc


@bp.post("/documents/upload")
@login_required
def upload_document():
    course_id = request.form.get("course_id")
    course = db.session.get(Course, int(course_id)) if course_id and course_id.isdigit() else None
    if course is None or course.deleted_at is not None or course.user_id != g.current_user.id:
        raise ApiError(ERR_NOT_FOUND_COURSE, "课程不存在")

    file = request.files.get("file")
    if file is None:
        raise ApiError(ERR_VALIDATION, "缺少文件字段 file")
    filename = secure_filename(file.filename or "")
    data = file.read()
    document_service.validate_pdf(filename, file.mimetype, data)

    storage_name = document_service.new_storage_name(filename)
    file_path = document_service.save_file(data, storage_name)
    doc = Document(
        course_id=course.id, filename=filename, file_path=file_path,
        file_size=len(data), status="uploaded",
    )
    db.session.add(doc)
    db.session.commit()

    # 同步解析（MVP）；失败保留错误信息与 status=failed（PRD 9 风险兜底）
    try:
        doc.status = "parsing"
        db.session.commit()
        pages = pdf_service.extract_pages(doc.file_path)
        doc.page_count = len(pages)
        from ..services import ai_service
        doc.summary = ai_service.generate_summary(
            "\n".join(p["text"] for p in pages)[:4000], title_hint=filename
        )
        kps = knowledge_service.build_knowledge_from_pdf(doc)
        db.session.add_all(kps)
        doc.status = "parsed"
        doc.error_message = None
    except (pdf_service.PdfParseError, ApiError, Exception) as exc:
        doc.status = "failed"
        doc.error_message = (exc.message if isinstance(exc, ApiError) else str(exc))[:500]
    db.session.commit()

    return ok({"document_id": doc.id, "status": doc.status, "page_count": doc.page_count or 0})


@bp.get("/documents/<int:document_id>")
@login_required
def get_document(document_id):
    doc = _get_document(document_id)
    data = document_service.serialize_document(doc)
    data["knowledge_count"] = sum(1 for _ in doc.knowledge_points)
    return ok(data)


@bp.delete("/documents/<int:document_id>")
@login_required
def delete_document(document_id):
    doc = _get_document(document_id)
    file_path = doc.file_path
    # 级联删除关联数据（TechDesign 9 / AC-09）：答题 → 题目 → 收藏/复习任务 → 知识点
    from ..models import KnowledgePoint, Question
    kp_ids = [kp.id for kp in doc.knowledge_points]
    if kp_ids:
        q_ids = [q.id for q in db.session.query(Question).filter(Question.knowledge_point_id.in_(kp_ids)).all()]
        if q_ids:
            db.session.query(AnswerRecord).filter(AnswerRecord.question_id.in_(q_ids)).delete(synchronize_session=False)
            db.session.query(Question).filter(Question.id.in_(q_ids)).delete(synchronize_session=False)
        db.session.query(Favorite).filter(Favorite.knowledge_point_id.in_(kp_ids)).delete(synchronize_session=False)
        db.session.query(ReviewTask).filter(ReviewTask.knowledge_point_id.in_(kp_ids)).delete(synchronize_session=False)
        db.session.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).delete(synchronize_session=False)
    doc.deleted_at = utcnow()
    doc.file_path = ""  # 清除路径，避免再通过接口访问
    db.session.commit()
    document_service.delete_file(file_path)
    return ok({"deleted": True})
