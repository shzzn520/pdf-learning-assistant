"""学习工具接口：记忆卡片、图谱、模拟考、苏格拉底辅导、笔记和专注。"""

from flask import Blueprint, request

from ..errors import BizError, ErrorCode
from ..schemas import (
    DocumentNoteIn,
    FlashcardReviewIn,
    FocusSessionStartIn,
    MockExamCreateIn,
    MockExamSubmitIn,
    TutorMessageIn,
    TutorSessionCreateIn,
)
from ..security import current_user, login_required
from ..services import study_tools_service
from .utils import json_body, ok

bp = Blueprint("learning_tools", __name__)


@bp.get("/courses/<int:course_id>/flashcards")
@login_required
def flashcards(course_id: int):
    user = current_user()
    return ok(study_tools_service.list_flashcards(course_id, user.id))


@bp.post("/flashcards/<int:card_id>/review")
@login_required
def review_flashcard(card_id: int):
    user = current_user()
    data = json_body(FlashcardReviewIn)
    return ok(study_tools_service.review_flashcard(card_id, user.id, data.rating))


@bp.get("/courses/<int:course_id>/learning-graph")
@login_required
def learning_graph(course_id: int):
    user = current_user()
    return ok(study_tools_service.course_graph(course_id, user.id))


@bp.get("/courses/<int:course_id>/mindmap")
@login_required
def mindmap(course_id: int):
    """GET /courses/{id}/mindmap  可验证归属层级树（不推断先修关系）"""
    user = current_user()
    return ok(study_tools_service.course_mindmap(course_id, user.id))


@bp.post("/courses/<int:course_id>/mock-exams")
@login_required
def create_mock_exam(course_id: int):
    user = current_user()
    data = json_body(MockExamCreateIn)
    if data.course_id != course_id:
        raise BizError(ErrorCode.VALIDATION, "路径课程与请求体不一致", 422)
    return ok(study_tools_service.create_mock_exam(
        course_id,
        user.id,
        data.count,
        data.duration_minutes,
        data.difficulty,
        data.types,
    ))


@bp.get("/mock-exams/<int:exam_id>")
@login_required
def get_mock_exam(exam_id: int):
    user = current_user()
    return ok(study_tools_service.get_mock_exam(exam_id, user.id))


@bp.post("/mock-exams/<int:exam_id>/submit")
@login_required
def submit_mock_exam(exam_id: int):
    user = current_user()
    data = json_body(MockExamSubmitIn)
    return ok(study_tools_service.submit_mock_exam(exam_id, user.id, data.answers))


@bp.post("/knowledge/<int:knowledge_id>/tutor-sessions")
@login_required
def create_tutor_session(knowledge_id: int):
    user = current_user()
    data = json_body(TutorSessionCreateIn)
    if data.knowledge_point_id != knowledge_id:
        raise BizError(ErrorCode.VALIDATION, "路径知识点与请求体不一致", 422)
    # 默认复用该知识点最近一次会话，?new=1 时强制新建（用于“重新开始”）
    reuse = request.args.get("new") not in ("1", "true", "yes")
    return ok(study_tools_service.create_tutor_session(
        knowledge_id, user.id, reuse=reuse
    ))


@bp.get("/tutor-sessions/<int:session_id>")
@login_required
def get_tutor_session(session_id: int):
    user = current_user()
    return ok(study_tools_service.get_tutor_session(session_id, user.id))


@bp.post("/tutor-sessions/<int:session_id>/messages")
@login_required
def send_tutor_message(session_id: int):
    user = current_user()
    data = json_body(TutorMessageIn)
    return ok(study_tools_service.send_tutor_message(
        session_id, user.id, data.message
    ))


@bp.get("/documents/<int:document_id>/notes")
@login_required
def list_document_notes(document_id: int):
    user = current_user()
    return ok(study_tools_service.list_document_notes(document_id, user.id))


@bp.post("/documents/<int:document_id>/notes")
@login_required
def create_document_note(document_id: int):
    user = current_user()
    data = json_body(DocumentNoteIn)
    return ok(study_tools_service.create_document_note(
        document_id,
        user.id,
        data.content,
        data.page_start,
        data.page_end or data.page_start,
        data.quote,
    ))


@bp.put("/documents/<int:document_id>/notes/<int:note_id>")
@login_required
def update_document_note(document_id: int, note_id: int):
    user = current_user()
    data = json_body(DocumentNoteIn)
    return ok(study_tools_service.update_document_note(
        document_id,
        note_id,
        user.id,
        data.content,
        data.page_start,
        data.page_end or data.page_start,
        data.quote,
    ))


@bp.delete("/documents/<int:document_id>/notes/<int:note_id>")
@login_required
def delete_document_note(document_id: int, note_id: int):
    user = current_user()
    return ok(study_tools_service.delete_document_note(
        document_id, note_id, user.id
    ))


@bp.get("/focus")
@login_required
def focus_summary():
    user = current_user()
    return ok(study_tools_service.focus_summary(user.id))


@bp.post("/focus")
@login_required
def start_focus():
    user = current_user()
    data = json_body(FocusSessionStartIn)
    return ok(study_tools_service.start_focus_session(
        user.id, data.planned_minutes
    ))


@bp.post("/focus/<int:session_id>/finish")
@login_required
def finish_focus(session_id: int):
    user = current_user()
    return ok(study_tools_service.finish_focus_session(session_id, user.id))
