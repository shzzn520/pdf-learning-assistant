"""文档接口：上传并解析、粘贴纯文本、详情、删除。"""

from flask import Blueprint, request, send_file

from ..errors import BizError, ErrorCode
from ..security import current_user, login_required
from ..services import document_service
from .utils import ok

bp = Blueprint("document", __name__)


@bp.post("/documents/upload")
@login_required
def upload():
    """POST /documents/upload  multipart: course_id + file"""
    user = current_user()

    course_id_raw = (request.form.get("course_id") or request.args.get("course_id") or "").strip()
    if not course_id_raw.isdigit():
        raise BizError(ErrorCode.VALIDATION, "缺少有效的 course_id", 422)

    upload_file = request.files.get("file")
    if upload_file is None:
        raise BizError(ErrorCode.VALIDATION, "缺少上传文件 file", 422)

    return ok(document_service.create_and_parse(int(course_id_raw), user.id, upload_file))


@bp.post("/documents/text")
@login_required
def create_from_text():
    """POST /documents/text  json: { course_id, content }"""
    user = current_user()
    payload = request.get_json(silent=True)
    # 请求体必须是 JSON 对象；传数组/字符串会让 payload.get 抛 AttributeError → 500。
    if not isinstance(payload, dict):
        raise BizError(ErrorCode.VALIDATION, "请求体必须是 JSON 对象", 422)

    course_id_raw = str(payload.get("course_id") or "").strip()
    if not course_id_raw.isdigit():
        raise BizError(ErrorCode.VALIDATION, "缺少有效的 course_id", 422)

    content = payload.get("content")
    if not isinstance(content, str):
        raise BizError(ErrorCode.VALIDATION, "缺少文本内容 content", 422)

    return ok(document_service.create_from_text(int(course_id_raw), user.id, content))


@bp.get("/documents/<int:document_id>")
@login_required
def detail(document_id: int):
    """GET /documents/{document_id}"""
    user = current_user()
    return ok(document_service.document_detail(document_id, user.id))


@bp.get("/documents/<int:document_id>/raw")
def raw(document_id: int):
    """GET /documents/{id}/raw：原图预览（短时签名鉴权）。

    不走 login_required：浏览器/小程序的 <image src> 无法附加 Authorization 头，
    因此由详情接口下发带 exp+sig 的地址；过期后重新拉取详情即可。
    """
    document_service.verify_preview(
        document_id, request.args.get("exp", ""), request.args.get("sig", "")
    )
    path, mimetype, download_name = document_service.raw_file(document_id)
    return send_file(path, mimetype=mimetype, download_name=download_name, conditional=True)


@bp.get("/documents/<int:document_id>/parse-status")
@login_required
def get_parse_status(document_id: int):
    """GET /documents/{document_id}/parse-status：异步解析状态轮询。"""
    user = current_user()
    return ok(document_service.parse_status(document_id, user.id))


@bp.post("/documents/<int:document_id>/retry-parse")
@login_required
def retry_parse(document_id: int):
    """POST /documents/{document_id}/retry-parse：重新排队解析失败的文档。"""
    user = current_user()
    return ok(document_service.retry_parse(document_id, user.id))


@bp.get("/documents/<int:document_id>/export")
@login_required
def export_markdown(document_id: int):
    """GET /documents/{document_id}/export：导出 Markdown 复习讲义。"""
    user = current_user()
    return ok(document_service.export_markdown(document_id, user.id))


@bp.delete("/documents/<int:document_id>")
@login_required
def delete(document_id: int):
    """DELETE /documents/{document_id}"""
    user = current_user()
    return ok(document_service.delete_document(document_id, user.id))
