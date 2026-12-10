"""全站管理员后台接口：独立于用户体系的密钥鉴权。

鉴权：请求头 X-Admin-Key 必须与服务端 ADMIN_KEY 完全一致且非空；
未配置 ADMIN_KEY 时所有接口返回 FORBIDDEN（后台整体关闭）。
"""

from functools import wraps

from flask import Blueprint, current_app, request

from ..errors import BizError, ErrorCode
from ..services import admin_service
from .utils import ok

bp = Blueprint("admin", __name__)


def admin_required(view):
    """校验管理员密钥；与登录态无关，不创建/修改任何用户。"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        configured = current_app.config.get("ADMIN_KEY", "")
        provided = request.headers.get("X-Admin-Key", "")
        if not configured or not provided or provided != configured:
            raise BizError(ErrorCode.FORBIDDEN, "管理员密钥无效", 403)
        return view(*args, **kwargs)

    return wrapper


def _paging():
    """读取分页参数，限制在合理范围避免全表扫描。"""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    try:
        size = min(100, max(1, int(request.args.get("size", 20))))
    except ValueError:
        size = 20
    return page, size


def _today():
    """today=1/true 时只看当日数据（供概览「今日」指标下钻）。"""
    return request.args.get("today", "") in ("1", "true", "True")


@bp.get("/admin/overview")
@admin_required
def overview():
    return ok(admin_service.overview())


@bp.get("/admin/users")
@admin_required
def users():
    page, size = _paging()
    return ok(admin_service.users(request.args.get("keyword", "").strip(), page, size, _today()))


@bp.get("/admin/courses")
@admin_required
def courses():
    page, size = _paging()
    return ok(admin_service.courses(request.args.get("keyword", "").strip(), page, size))


@bp.get("/admin/documents")
@admin_required
def documents():
    page, size = _paging()
    return ok(admin_service.documents(request.args.get("keyword", "").strip(), page, size))


@bp.get("/admin/knowledge-points")
@admin_required
def knowledge_points():
    page, size = _paging()
    return ok(admin_service.knowledge_points(request.args.get("keyword", "").strip(), page, size))


@bp.get("/admin/questions")
@admin_required
def questions():
    page, size = _paging()
    return ok(admin_service.questions(request.args.get("keyword", "").strip(), page, size))


@bp.get("/admin/answers")
@admin_required
def answers():
    page, size = _paging()
    # correct=1/0 只看答对/答错；不传则全部
    return ok(
        admin_service.answers(
            request.args.get("keyword", "").strip(),
            page,
            size,
            _today(),
            request.args.get("correct", ""),
        )
    )


@bp.get("/admin/documents/<int:document_id>")
@admin_required
def document_detail(document_id: int):
    return ok(admin_service.document_detail(document_id))


@bp.get("/admin/questions/<int:question_id>")
@admin_required
def question_detail(question_id: int):
    return ok(admin_service.question_detail(question_id))


@bp.get("/admin/questions/<int:question_id>/answers")
@admin_required
def question_answers(question_id: int):
    page, size = _paging()
    return ok(
        admin_service.question_answers(question_id, page, size, request.args.get("correct", ""))
    )


@bp.get("/admin/checkins")
@admin_required
def checkins():
    page, size = _paging()
    return ok(admin_service.checkins(request.args.get("keyword", "").strip(), page, size, _today()))


@bp.get("/admin/friendships")
@admin_required
def friendships():
    page, size = _paging()
    return ok(admin_service.friendships(request.args.get("keyword", "").strip(), page, size))


@bp.delete("/admin/documents/<int:document_id>")
@admin_required
def remove_document(document_id: int):
    return ok(admin_service.remove_document(document_id))


@bp.delete("/admin/courses/<int:course_id>")
@admin_required
def remove_course(course_id: int):
    return ok(admin_service.remove_course(course_id))


@bp.delete("/admin/users/<int:user_id>")
@admin_required
def remove_user(user_id: int):
    return ok(admin_service.remove_user(user_id))
