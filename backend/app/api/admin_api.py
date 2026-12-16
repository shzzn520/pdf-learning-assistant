"""全站管理员后台接口：独立于用户体系的密钥鉴权。

鉴权：请求头 X-Admin-Key 必须与服务端 ADMIN_KEY 完全一致且非空；
未配置 ADMIN_KEY 时所有接口返回 FORBIDDEN（后台整体关闭）。
"""

import hmac
from functools import wraps

from flask import Blueprint, current_app, request

from ..errors import BizError, ErrorCode
from ..schemas import AdminModerateIn, AdminReasonIn
from ..services import admin_service, chat_moderation_service
from .utils import json_body, ok

bp = Blueprint("admin", __name__)


def admin_required(view):
    """校验管理员密钥；与登录态无关，不创建/修改任何用户。"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        configured = current_app.config.get("ADMIN_KEY", "")
        provided = request.headers.get("X-Admin-Key", "")
        # 常量时间比较防时序侧信道；统一按 UTF-8 字节比较，含非 ASCII 字符时不会抛 TypeError
        if (
            not configured
            or not provided
            or not hmac.compare_digest(provided.encode("utf-8"), configured.encode("utf-8"))
        ):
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


def _operator():
    """操作人与密钥指纹：操作人只取可选请求头，密钥原文只用于生成指纹。"""
    key = request.headers.get("X-Admin-Key", "")
    operator = request.headers.get("X-Admin-Operator", "管理员").strip() or "管理员"
    return operator[:64], chat_moderation_service.key_hint(key)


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


@bp.get("/admin/courses/<int:course_id>")
@admin_required
def course_detail(course_id: int):
    return ok(admin_service.course_detail(course_id))


@bp.get("/admin/knowledge-points/<int:knowledge_point_id>")
@admin_required
def knowledge_point_detail(knowledge_point_id: int):
    return ok(admin_service.knowledge_point_detail(knowledge_point_id))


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
    """打卡记录检索：昵称 / 用户 ID / 时间范围（today、7d、30d）。"""
    page, size = _paging()
    return ok(admin_service.checkins(
        request.args.get("keyword", "").strip(), page, size, _today(),
        user_id=request.args.get("user_id", ""),
        range_key=request.args.get("range", ""),
    ))


@bp.get("/admin/users/<int:user_id>/checkins")
@admin_required
def user_checkins(user_id: int):
    """单用户打卡详情：累计、连续、本月与最近 30 天逐日状态。"""
    return ok(admin_service.checkin_detail(user_id))


@bp.get("/admin/friendships")
@admin_required
def friendships():
    page, size = _paging()
    return ok(admin_service.friendships(request.args.get("keyword", "").strip(), page, size))


# ---------------------------------------------------------------- 互动审核

@bp.get("/admin/chat/conversations")
@admin_required
def chat_conversations():
    """会话检索：用户 ID / 会话 ID / 时间范围 / 关键词（昵称、内容、会话号）。"""
    page, size = _paging()
    return ok(chat_moderation_service.conversations(
        request.args.get("keyword", "").strip(), page, size,
        user_id=request.args.get("user_id", ""),
        conversation_id=request.args.get("conversation_id", ""),
        range_key=request.args.get("range", ""),
    ))


@bp.get("/admin/chat/conversations/<int:conversation_id>")
@admin_required
def chat_conversation_detail(conversation_id: int):
    """会话详情：参与双方、全部消息（含隐藏）、审核态与处理记录。"""
    return ok(chat_moderation_service.conversation_detail(conversation_id))


@bp.get("/admin/chat/messages")
@admin_required
def chat_messages():
    """消息检索：跨会话按用户、会话、时间、关键词与审核状态过滤。"""
    page, size = _paging()
    return ok(chat_moderation_service.messages(
        request.args.get("keyword", "").strip(), page, size,
        user_id=request.args.get("user_id", ""),
        conversation_id=request.args.get("conversation_id", ""),
        range_key=request.args.get("range", ""),
        status=request.args.get("status", ""),
    ))


@bp.post("/admin/chat/messages/<int:message_id>/moderate")
@admin_required
def moderate_message(message_id: int):
    """标记违规 / 隐藏 / 恢复消息，必填原因并写入审计记录。"""
    data = json_body(AdminModerateIn)
    operator, hint = _operator()
    return ok(chat_moderation_service.moderate_message(
        message_id, data.action, data.reason, operator, hint
    ))


@bp.delete("/admin/chat/messages/<int:message_id>")
@admin_required
def remove_chat_message(message_id: int):
    """物理删除消息；原文进入审计日志，会话预览同步刷新。"""
    data = json_body(AdminReasonIn)
    operator, hint = _operator()
    return ok(chat_moderation_service.delete_message(message_id, data.reason, operator, hint))


@bp.get("/admin/chat/restrictions")
@admin_required
def chat_restrictions():
    return ok(chat_moderation_service.restrictions(
        request.args.get("keyword", "").strip(), *_paging()
    ))


@bp.post("/admin/chat/users/<int:user_id>/restrict")
@admin_required
def restrict_user(user_id: int):
    data = json_body(AdminReasonIn)
    operator, hint = _operator()
    return ok(chat_moderation_service.set_restriction(
        user_id, True, data.reason, operator, hint
    ))


@bp.delete("/admin/chat/users/<int:user_id>/restrict")
@admin_required
def unrestrict_user(user_id: int):
    data = json_body(AdminReasonIn)
    operator, hint = _operator()
    return ok(chat_moderation_service.set_restriction(
        user_id, False, data.reason, operator, hint
    ))


@bp.delete("/admin/chat/friendships/<int:friendship_id>")
@admin_required
def remove_friendship(friendship_id: int):
    data = json_body(AdminReasonIn)
    operator, hint = _operator()
    return ok(chat_moderation_service.dissolve_friendship(
        friendship_id, data.reason, operator, hint
    ))


@bp.get("/admin/audit-logs")
@admin_required
def audit_logs():
    """处理记录：全部后台审核动作的时间线，可追溯操作人与密钥指纹。"""
    page, size = _paging()
    return ok(chat_moderation_service.audit_logs(
        request.args.get("keyword", "").strip(), page, size,
        action=request.args.get("action", ""),
        range_key=request.args.get("range", ""),
    ))


@bp.delete("/admin/documents/<int:document_id>")
@admin_required
def remove_document(document_id: int):
    return ok(admin_service.remove_document(document_id))


@bp.delete("/admin/courses/<int:course_id>")
@admin_required
def remove_course(course_id: int):
    return ok(admin_service.remove_course(course_id))


@bp.delete("/admin/knowledge-points/<int:knowledge_point_id>")
@admin_required
def remove_knowledge_point(knowledge_point_id: int):
    return ok(admin_service.remove_knowledge_point(knowledge_point_id))


@bp.delete("/admin/users/<int:user_id>")
@admin_required
def remove_user(user_id: int):
    return ok(admin_service.remove_user(user_id))
