import re
import uuid
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt_identity,
    jwt_required,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import (
    AnswerRecord,
    Checkin,
    Course,
    Document,
    Flashcard,
    FlashcardReview,
    KnowledgePoint,
    Question,
    ReviewTask,
    StudySession,
    StudyNote,
    User,
    UserPreference,
    utc_now,
)
from app.services.dashboard_service import build_dashboard
from app.services.pdf_service import PdfParseError, chunk_pages, extract_pages
from app.services.question_service import (
    AIConfigurationError,
    AIServiceError,
    InvalidQuestionOutput,
    QuestionNotGrounded,
    answer_knowledge_question,
    generate_flashcards,
    generate_questions,
)
from app.services.profile_service import (
    build_profile,
    build_weekly_report,
    get_daily_goal_minutes,
)
from app.services.review_service import schedule_review
from app.services.study_plan_service import build_daily_plan

api = Blueprint("api", __name__)


def response(data=None, message="success", code=0, status=200):
    return jsonify({"code": code, "message": message, "data": data}), status


def current_user():
    try:
        user_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None
    return db.session.get(User, user_id)


def owned_course(course_id, user):
    if user is None:
        return None
    return db.session.scalar(
        select(Course).where(
            Course.id == course_id,
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
        )
    )


def owned_document(document_id, user):
    if user is None:
        return None
    return db.session.scalar(
        select(Document)
        .join(Course)
        .where(
            Document.id == document_id,
            Document.deleted_at.is_(None),
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
        )
    )


def owned_knowledge_point(knowledge_point_id, user):
    if user is None:
        return None
    return db.session.scalar(
        select(KnowledgePoint)
        .join(Document)
        .join(Course)
        .where(
            KnowledgePoint.id == knowledge_point_id,
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
            Course.user_id == user.id,
        )
    )


def serialize_question(question, answered=False):
    result = {
        "id": question.id,
        "question_type": question.question_type,
        "difficulty": question.difficulty,
        "question_text": question.question_text,
        "options": question.options,
        "page_start": question.page_start,
        "page_end": question.page_end,
        "answered": answered,
    }
    return result


def serialize_flashcards(study_session, user_id):
    cards = db.session.scalars(
        select(Flashcard)
        .where(Flashcard.study_session_id == study_session.id)
        .order_by(Flashcard.id)
    ).all()
    reviewed_ids = set(
        db.session.scalars(
            select(FlashcardReview.flashcard_id).where(
                FlashcardReview.study_session_id == study_session.id,
                FlashcardReview.user_id == user_id,
            )
        ).all()
    )
    return [
        {
            "id": card.id,
            "front": card.front,
            "back": card.back if card.id in reviewed_ids else None,
            "page_start": card.page_start,
            "page_end": card.page_end,
            "answered": card.id in reviewed_ids,
        }
        for card in cards
    ]


def normalize_answer(value):
    return re.sub(r"\s+", "", value).casefold()


def is_answer_correct(question, submitted):
    if question.question_type == "multiple":
        if not isinstance(submitted, list) or any(
            not isinstance(value, str) for value in submitted
        ):
            return None
        if len(set(submitted)) != len(submitted):
            return None
        expected = question.answer_text
        return {
            normalize_answer(value) for value in submitted
        } == {normalize_answer(value) for value in expected}
    if not isinstance(submitted, str) or not submitted.strip():
        return None
    if question.question_type == "boolean":
        values = {
            "正确": True,
            "对": True,
            "是": True,
            "true": True,
            "错误": False,
            "错": False,
            "否": False,
            "false": False,
        }
        actual = values.get(normalize_answer(submitted))
        expected = values.get(normalize_answer(question.answer_text))
        return actual == expected if actual is not None else False
    if question.question_type == "fill":
        canonical = lambda value: re.sub(
            r"[\s，。！？；：,.!?;:]+", "", value
        ).casefold()
        alternatives = question.answer_text.split("|")
        return canonical(submitted) in {canonical(value) for value in alternatives}
    return normalize_answer(submitted) == normalize_answer(question.answer_text)


def serialize_course(course):
    return {
        "id": course.id,
        "name": course.name,
        "description": course.description,
        "created_at": course.created_at.isoformat(),
        "updated_at": course.updated_at.isoformat(),
    }


def owned_study_note(note_id, user):
    if user is None:
        return None
    return db.session.scalar(
        select(StudyNote).where(
            StudyNote.id == note_id,
            StudyNote.user_id == user.id,
            StudyNote.deleted_at.is_(None),
        )
    )


def serialize_study_note(note):
    point = (
        db.session.get(KnowledgePoint, note.knowledge_point_id)
        if note.knowledge_point_id
        else None
    )
    source = None
    if point:
        document = db.session.get(Document, point.document_id)
        course = db.session.get(Course, document.course_id) if document else None
        if document and course and not document.deleted_at and not course.deleted_at:
            source = {
                "knowledge_point_id": point.id,
                "knowledge_point_title": point.title,
                "page_start": point.page_start,
                "page_end": point.page_end,
            }
    return {
        "id": note.id,
        "title": note.title,
        "content": note.content,
        "source": source,
        "created_at": note.created_at.isoformat(),
        "updated_at": note.updated_at.isoformat(),
    }


def serialize_document(document):
    return {
        "id": document.id,
        "course_id": document.course_id,
        "filename": document.filename,
        "file_size": document.file_size,
        "status": document.status,
        "page_count": document.page_count,
        "error_message": document.error_message,
        "created_at": document.created_at.isoformat(),
    }


def stage_stored_files(documents):
    upload_root = Path(current_app.config["UPLOAD_DIR"]).resolve()
    trash_dir = upload_root / ".trash"
    staged_files = []
    try:
        for document in documents:
            stored_path = Path(document.file_path)
            resolved_path = stored_path.resolve()
            if not resolved_path.is_relative_to(upload_root):
                raise OSError("文件路径不在上传目录中")
            if stored_path.is_symlink():
                raise OSError("拒绝移动符号链接文件")
            if not stored_path.exists():
                continue
            trash_dir.mkdir(parents=True, exist_ok=True)
            staged_path = trash_dir / f"{document.id}-{uuid.uuid4().hex}.pdf"
            stored_path.replace(staged_path)
            staged_files.append((document.id, stored_path, staged_path))
    except OSError:
        restore_staged_files(staged_files)
        raise
    return staged_files


def restore_staged_files(staged_files):
    failures = []
    for document_id, original_path, staged_path in reversed(staged_files):
        try:
            if staged_path.exists():
                original_path.parent.mkdir(parents=True, exist_ok=True)
                staged_path.replace(original_path)
        except OSError:
            failures.append(document_id)
            current_app.logger.exception(
                "恢复课程文件失败，文档 ID：%s", document_id
            )
    return failures


def purge_staged_files(staged_files):
    failures = []
    for document_id, _original_path, staged_path in staged_files:
        try:
            staged_path.unlink(missing_ok=True)
        except OSError:
            failures.append(document_id)
            current_app.logger.exception(
                "清理已删除文档的暂存文件失败，文档 ID：%s", document_id
            )
    return failures


@api.get("/health")
def health():
    return response({"status": "ok"})


@api.get("/users/me")
@jwt_required()
def get_my_profile():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    return response(build_profile(user))


@api.patch("/users/me")
@jwt_required()
def update_my_profile():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload:
        return response(message="请求内容不能为空", code=1001, status=400)
    allowed_fields = {"nickname", "daily_goal_minutes"}
    if set(payload) - allowed_fields:
        return response(message="包含不支持的个人资料字段", code=1001, status=400)

    if "nickname" in payload:
        nickname = payload["nickname"]
        if (
            not isinstance(nickname, str)
            or not nickname.strip()
            or len(nickname.strip()) > 100
        ):
            return response(
                message="昵称不能为空且不能超过 100 个字符",
                code=1001,
                status=400,
            )
        user.nickname = nickname.strip()
    if "daily_goal_minutes" in payload:
        goal = payload["daily_goal_minutes"]
        if (
            not isinstance(goal, int)
            or isinstance(goal, bool)
            or goal not in (5, 10, 15, 20, 25, 30)
        ):
            return response(
                message="每日目标只能选择 5、10、15、20、25 或 30 分钟",
                code=1001,
                status=400,
            )
        preference = db.session.get(UserPreference, user.id)
        if preference is None:
            preference = UserPreference(user_id=user.id)
            db.session.add(preference)
        preference.daily_goal_minutes = goal
    db.session.commit()
    return response(build_profile(user))


@api.get("/users/me/learning-report")
@jwt_required()
def get_my_learning_report():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    return response(build_weekly_report(user.id))


@api.get("/dashboard")
@jwt_required()
def get_dashboard():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    return response(build_dashboard(user))


@api.post("/checkin")
@jwt_required()
def create_daily_checkin():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    today = utc_now().date()
    checkin = db.session.scalar(
        select(Checkin).where(
            Checkin.user_id == user.id,
            Checkin.checkin_date == today,
        )
    )
    if checkin is not None:
        return response(
            {"date": today.isoformat(), "already_checked_in": True}
        )
    db.session.add(Checkin(user_id=user.id, checkin_date=today))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        checkin = db.session.scalar(
            select(Checkin).where(
                Checkin.user_id == user.id,
                Checkin.checkin_date == today,
            )
        )
        if checkin is None:
            current_app.logger.exception("每日签到保存失败，用户 ID：%s", user.id)
            return response(message="签到失败，请稍后重试", code=1005, status=500)
        return response(
            {"date": today.isoformat(), "already_checked_in": True}
        )
    return response(
        {"date": today.isoformat(), "already_checked_in": False},
        status=201,
    )


@api.get("/users/me/notes")
@jwt_required()
def list_my_study_notes():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "20"))
    except ValueError:
        return response(message="分页参数无效", code=1001, status=400)
    if page < 1 or not 1 <= per_page <= 50:
        return response(message="分页参数无效", code=1001, status=400)
    base_query = select(StudyNote).where(
        StudyNote.user_id == user.id,
        StudyNote.deleted_at.is_(None),
    )
    total = db.session.scalar(select(func.count()).select_from(base_query.subquery()))
    notes = db.session.scalars(
        base_query.order_by(StudyNote.updated_at.desc(), StudyNote.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    ).all()
    return response(
        {
            "items": [serialize_study_note(note) for note in notes],
            "page": page,
            "per_page": per_page,
            "total": total,
        }
    )


@api.post("/users/me/notes")
@jwt_required()
def create_my_study_note():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return response(message="请求内容必须为 JSON 对象", code=1001, status=400)
    title = payload.get("title")
    content = payload.get("content")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 200:
        return response(message="笔记标题不能为空且不能超过 200 个字符", code=1001, status=400)
    if not isinstance(content, str) or not content.strip() or len(content) > 20000:
        return response(message="笔记内容不能为空且不能超过 20000 个字符", code=1001, status=400)
    knowledge_point_id = payload.get("knowledge_point_id")
    if knowledge_point_id is not None:
        if (
            not isinstance(knowledge_point_id, int)
            or isinstance(knowledge_point_id, bool)
        ):
            return response(message="知识点编号无效", code=1001, status=400)
        point = owned_knowledge_point(knowledge_point_id, user)
        if point is None:
            return response(message="知识点不存在", code=1004, status=404)
    note = StudyNote(
        user_id=user.id,
        knowledge_point_id=knowledge_point_id,
        title=title.strip(),
        content=content.strip(),
    )
    db.session.add(note)
    db.session.commit()
    return response(serialize_study_note(note), status=201)


@api.route("/users/me/notes/<int:note_id>", methods=["GET", "PATCH", "DELETE"])
@jwt_required()
def manage_my_study_note(note_id):
    user = current_user()
    note = owned_study_note(note_id, user)
    if note is None:
        return response(message="笔记不存在", code=1004, status=404)
    if request.method == "GET":
        return response(serialize_study_note(note))
    if request.method == "PATCH":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not payload:
            return response(message="请求内容不能为空", code=1001, status=400)
        allowed_fields = {"title", "content", "knowledge_point_id"}
        if set(payload) - allowed_fields:
            return response(message="包含不支持的笔记字段", code=1001, status=400)
        if "title" in payload:
            title = payload["title"]
            if (
                not isinstance(title, str)
                or not title.strip()
                or len(title.strip()) > 200
            ):
                return response(
                    message="笔记标题不能为空且不能超过 200 个字符",
                    code=1001,
                    status=400,
                )
            note.title = title.strip()
        if "content" in payload:
            content = payload["content"]
            if (
                not isinstance(content, str)
                or not content.strip()
                or len(content) > 20000
            ):
                return response(
                    message="笔记内容不能为空且不能超过 20000 个字符",
                    code=1001,
                    status=400,
                )
            note.content = content.strip()
        if "knowledge_point_id" in payload:
            knowledge_point_id = payload["knowledge_point_id"]
            if knowledge_point_id is not None:
                if (
                    not isinstance(knowledge_point_id, int)
                    or isinstance(knowledge_point_id, bool)
                ):
                    return response(message="知识点编号无效", code=1001, status=400)
                point = owned_knowledge_point(knowledge_point_id, user)
                if point is None:
                    return response(message="知识点不存在", code=1004, status=404)
            note.knowledge_point_id = knowledge_point_id
        note.updated_at = utc_now()
        db.session.commit()
        return response(serialize_study_note(note))

    note.deleted_at = utc_now()
    db.session.commit()
    return response({"id": note.id})


@api.post("/auth/test-login")
def test_login():
    if not current_app.config["TEST_LOGIN_ENABLED"]:
        return response(
            message="测试登录未启用", code=1003, status=404
        )
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return response(message="请求内容必须为 JSON 对象", code=1001, status=400)
    nickname = payload.get("nickname", "测试用户")
    if not isinstance(nickname, str) or not nickname.strip():
        return response(message="昵称不能为空", code=1001, status=400)
    if len(nickname.strip()) > 100:
        return response(message="昵称不能超过 100 个字符", code=1001, status=400)

    user = User(nickname=nickname.strip())
    db.session.add(user)
    db.session.commit()
    token = create_access_token(identity=str(user.id))
    return response(
        {
            "access_token": token,
            "user": {"id": user.id, "nickname": user.nickname},
        },
        status=201,
    )


@api.get("/courses")
@jwt_required()
def list_courses():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    courses = db.session.scalars(
        select(Course)
        .where(Course.user_id == user.id, Course.deleted_at.is_(None))
        .order_by(Course.updated_at.desc(), Course.id.desc())
    ).all()
    return response([serialize_course(course) for course in courses])


@api.post("/courses")
@jwt_required()
def create_course():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return response(
            message="请求内容必须为 JSON 对象", code=1001, status=400
        )
    name = payload.get("name")
    description = payload.get("description", "")
    if not isinstance(name, str) or not name.strip():
        return response(message="课程名称不能为空", code=1001, status=400)
    if len(name.strip()) > 150:
        return response(
            message="课程名称不能超过 150 个字符", code=1001, status=400
        )
    if not isinstance(description, str) or len(description) > 5000:
        return response(message="课程简介格式不正确", code=1001, status=400)

    course = Course(
        user_id=user.id,
        name=name.strip(),
        description=description.strip(),
    )
    db.session.add(course)
    db.session.commit()
    return response(serialize_course(course), status=201)


@api.route("/courses/<int:course_id>", methods=["GET", "PUT", "DELETE"])
@jwt_required()
def course_detail(course_id):
    course = owned_course(course_id, current_user())
    if course is None:
        return response(message="课程不存在", code=1004, status=404)
    if request.method == "GET":
        return response(serialize_course(course))
    if request.method == "PUT":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not payload:
            return response(message="请求内容不能为空", code=1001, status=400)
        if "name" in payload:
            name = payload["name"]
            if (
                not isinstance(name, str)
                or not name.strip()
                or len(name.strip()) > 150
            ):
                return response(message="课程名称格式不正确", code=1001, status=400)
            course.name = name.strip()
        if "description" in payload:
            description = payload["description"]
            if not isinstance(description, str) or len(description) > 5000:
                return response(message="课程简介格式不正确", code=1001, status=400)
            course.description = description.strip()
        course.updated_at = utc_now()
        db.session.commit()
        return response(serialize_course(course))

    documents = db.session.scalars(
        select(Document).where(
            Document.course_id == course.id, Document.deleted_at.is_(None)
        )
    ).all()
    try:
        staged_files = stage_stored_files(documents)
    except OSError:
        current_app.logger.exception("暂存课程文件失败，课程 ID：%s", course.id)
        return response(message="暂存课程文件失败，未删除课程", code=1005, status=500)
    deleted_at = utc_now()
    for document in documents:
        document.deleted_at = deleted_at
    course.deleted_at = deleted_at
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        restore_failures = restore_staged_files(staged_files)
        current_app.logger.exception("删除课程记录失败，课程 ID：%s", course.id)
        return response(
            {
                "id": course.id,
                "restore_failed_document_ids": restore_failures,
            },
            message="删除课程失败",
            code=1005,
            status=500,
        )
    cleanup_pending = purge_staged_files(staged_files)
    return response({"id": course.id, "cleanup_pending_document_ids": cleanup_pending})


@api.get("/courses/<int:course_id>/documents")
@jwt_required()
def list_course_documents(course_id):
    course = owned_course(course_id, current_user())
    if course is None:
        return response(message="课程不存在", code=1004, status=404)
    documents = db.session.scalars(
        select(Document)
        .where(
            Document.course_id == course.id,
            Document.deleted_at.is_(None),
        )
        .order_by(Document.created_at.desc())
    ).all()
    return response([serialize_document(document) for document in documents])


@api.post("/documents/upload")
@jwt_required()
def upload_document():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    course_id = request.form.get("course_id", type=int)
    course = owned_course(course_id, user) if course_id else None
    if course is None:
        return response(message="课程不存在", code=1004, status=404)
    uploaded_file = request.files.get("file")
    if uploaded_file is None or not uploaded_file.filename:
        return response(message="请选择 PDF 文件", code=1001, status=400)
    if Path(uploaded_file.filename.replace("\\", "/")).suffix.lower() != ".pdf":
        return response(message="仅支持 PDF 文件", code=1001, status=400)

    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    stored_path = upload_dir / f"{uuid.uuid4().hex}.pdf"
    uploaded_file.save(stored_path)
    file_size = stored_path.stat().st_size
    if file_size == 0 or file_size > current_app.config["MAX_UPLOAD_SIZE"]:
        stored_path.unlink(missing_ok=True)
        return response(message="文件为空或超过 20MB 限制", code=1001, status=400)
    with stored_path.open("rb") as file_handle:
        if b"%PDF-" not in file_handle.read(1024):
            stored_path.unlink(missing_ok=True)
            return response(message="文件内容不是有效 PDF", code=1001, status=400)

    original_name = uploaded_file.filename.replace("\\", "/").rsplit("/", 1)[-1]
    display_name = "".join(
        character for character in original_name if character.isprintable()
    )
    display_name = display_name.strip() or "document.pdf"
    document = Document(
        course_id=course.id,
        filename=display_name[:255],
        file_path=str(stored_path.resolve()),
        file_size=file_size,
        status="parsing",
    )
    db.session.add(document)
    db.session.commit()
    try:
        page_count, pages = extract_pages(
            stored_path, max_pages=current_app.config["MAX_PDF_PAGES"]
        )
    except PdfParseError as error:
        document.status = "failed"
        document.error_message = str(error)
        db.session.commit()
        return response(
            {"document_id": document.id, "status": document.status},
            message=str(error),
            code=1002,
            status=422,
        )

    document.page_count = page_count
    document.status = "parsed"
    document.error_message = None
    chunks = chunk_pages(
        pages, max_chars=current_app.config["PDF_CHUNK_SIZE"]
    )
    db.session.add_all(
        [
            KnowledgePoint(
                document_id=document.id,
                title=chunk["title"],
                content=chunk["content"],
                page_start=chunk["page_start"],
                page_end=chunk["page_end"],
            )
            for chunk in chunks
        ]
    )
    db.session.commit()
    return response(serialize_document(document), status=201)


@api.get("/documents/<int:document_id>")
@jwt_required()
def document_detail(document_id):
    document = owned_document(document_id, current_user())
    if document is None:
        return response(message="文档不存在", code=1004, status=404)
    return response(serialize_document(document))


@api.delete("/documents/<int:document_id>")
@jwt_required()
def delete_document(document_id):
    document = owned_document(document_id, current_user())
    if document is None:
        return response(message="文档不存在", code=1004, status=404)
    try:
        staged_files = stage_stored_files([document])
    except OSError:
        current_app.logger.exception("删除文档文件失败，文档 ID：%s", document.id)
        return response(
            message="暂存文档文件失败，未删除文档", code=1005, status=500
        )
    document.deleted_at = utc_now()
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        restore_failures = restore_staged_files(staged_files)
        current_app.logger.exception("删除文档记录失败，文档 ID：%s", document.id)
        return response(
            {
                "id": document.id,
                "restore_failed_document_ids": restore_failures,
            },
            message="删除文档失败",
            code=1005,
            status=500,
        )
    cleanup_pending = purge_staged_files(staged_files)
    return response(
        {
            "id": document.id,
            "cleanup_pending": bool(cleanup_pending),
            "cleanup_pending_document_ids": cleanup_pending,
        }
    )


@api.get("/documents/<int:document_id>/knowledge")
@jwt_required()
def list_knowledge_points(document_id):
    document = owned_document(document_id, current_user())
    if document is None:
        return response(message="文档不存在", code=1004, status=404)
    points = db.session.scalars(
        select(KnowledgePoint)
        .where(KnowledgePoint.document_id == document.id)
        .order_by(KnowledgePoint.page_start, KnowledgePoint.id)
    ).all()
    return response(
        [
            {
                "id": point.id,
                "title": point.title,
                "content": point.content,
                "page_start": point.page_start,
                "page_end": point.page_end,
            }
            for point in points
        ]
    )


@api.post("/knowledge/<int:knowledge_point_id>/generate-questions")
@jwt_required()
def generate_knowledge_questions(knowledge_point_id):
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    point = owned_knowledge_point(knowledge_point_id, user)
    if point is None:
        return response(message="知识点不存在", code=1004, status=404)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return response(message="请求内容必须为 JSON 对象", code=1001, status=400)
    count = payload.get("count", 5)
    difficulty = payload.get("difficulty", "medium")
    question_types = payload.get("types", ["single", "multiple", "boolean", "fill"])
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 20:
        return response(message="题量必须在 1 到 20 之间", code=1001, status=400)
    if difficulty not in ("easy", "medium", "hard"):
        return response(message="难度参数无效", code=1001, status=400)
    allowed_types = {"single", "multiple", "boolean", "fill"}
    if (
        not isinstance(question_types, list)
        or not question_types
        or any(not isinstance(question_type, str) for question_type in question_types)
        or len(set(question_types)) != len(question_types)
        or any(question_type not in allowed_types for question_type in question_types)
    ):
        return response(message="题型列表无效", code=1001, status=400)

    try:
        questions = generate_questions(
            api_key=current_app.config["AI_API_KEY"],
            base_url=current_app.config["AI_BASE_URL"],
            model=current_app.config["AI_MODEL"],
            timeout=current_app.config["AI_TIMEOUT_SECONDS"],
            content=point.content,
            title=point.title,
            page_start=point.page_start,
            page_end=point.page_end,
            count=count,
            allowed_types=question_types,
            difficulty=difficulty,
        )
    except AIConfigurationError as error:
        return response(message=str(error), code=1006, status=503)
    except AIServiceError as error:
        current_app.logger.warning("题目生成服务请求失败：%s", error)
        return response(message=str(error), code=1006, status=502)
    except InvalidQuestionOutput as error:
        current_app.logger.warning("AI 题目未通过结构校验：%s", error)
        return response(message="AI 生成题目格式无效，请重试", code=1006, status=502)

    study_session = StudySession(
        user_id=user.id,
        knowledge_point_id=point.id,
        status="active",
    )
    db.session.add(study_session)
    db.session.flush()
    question_models = [
        Question(study_session_id=study_session.id, **question)
        for question in questions
    ]
    db.session.add_all(question_models)
    db.session.commit()
    return response(
        {
            "study_session_id": study_session.id,
            "questions": [serialize_question(question) for question in question_models],
        },
        status=201,
    )


@api.post("/knowledge/<int:knowledge_point_id>/generate-flashcards")
@jwt_required()
def generate_knowledge_flashcards(knowledge_point_id):
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    point = owned_knowledge_point(knowledge_point_id, user)
    if point is None:
        return response(message="知识点不存在", code=1004, status=404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return response(message="请求内容必须为 JSON 对象", code=1001, status=400)
    count = payload.get("count", 5)
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 20:
        return response(message="闪卡数量必须在 1 到 20 之间", code=1001, status=400)
    try:
        cards = generate_flashcards(
            api_key=current_app.config["AI_API_KEY"],
            base_url=current_app.config["AI_BASE_URL"],
            model=current_app.config["AI_MODEL"],
            timeout=current_app.config["AI_TIMEOUT_SECONDS"],
            content=point.content,
            title=point.title,
            page_start=point.page_start,
            page_end=point.page_end,
            count=count,
        )
    except AIConfigurationError as error:
        return response(message=str(error), code=1006, status=503)
    except AIServiceError as error:
        current_app.logger.warning("闪卡生成服务请求失败：%s", error)
        return response(message=str(error), code=1006, status=502)
    except InvalidQuestionOutput as error:
        current_app.logger.warning("AI 闪卡未通过结构校验：%s", error)
        return response(message="AI 生成闪卡格式无效，请重试", code=1006, status=502)

    study_session = StudySession(
        user_id=user.id,
        knowledge_point_id=point.id,
        session_type="flashcard",
    )
    db.session.add(study_session)
    db.session.flush()
    flashcards = [
        Flashcard(study_session_id=study_session.id, **card)
        for card in cards
    ]
    db.session.add_all(flashcards)
    db.session.commit()
    return response(
        {
            "study_session_id": study_session.id,
            "flashcards": [
                {
                    "id": card.id,
                    "front": card.front,
                    "page_start": card.page_start,
                    "page_end": card.page_end,
                    "answered": False,
                }
                for card in flashcards
            ],
        },
        status=201,
    )


@api.post("/knowledge/<int:knowledge_point_id>/ask")
@jwt_required()
def ask_knowledge_point(knowledge_point_id):
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    point = owned_knowledge_point(knowledge_point_id, user)
    if point is None:
        return response(message="知识点不存在", code=1004, status=404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return response(message="请求内容必须为 JSON 对象", code=1001, status=400)
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip() or len(question.strip()) > 1000:
        return response(message="问题不能为空且不能超过 1000 个字符", code=1001, status=400)
    try:
        answer = answer_knowledge_question(
            api_key=current_app.config["AI_API_KEY"],
            base_url=current_app.config["AI_BASE_URL"],
            model=current_app.config["AI_MODEL"],
            timeout=current_app.config["AI_TIMEOUT_SECONDS"],
            content=point.content,
            title=point.title,
            page_start=point.page_start,
            page_end=point.page_end,
            question=question.strip(),
        )
    except AIConfigurationError as error:
        return response(message=str(error), code=1006, status=503)
    except AIServiceError as error:
        current_app.logger.warning("文档问答服务请求失败：%s", error)
        return response(message=str(error), code=1006, status=502)
    except QuestionNotGrounded as error:
        return response(message=str(error), code=1008, status=422)
    except InvalidQuestionOutput as error:
        current_app.logger.warning("AI 问答未通过来源校验：%s", error)
        return response(message="问答结果或来源页码无效，请重试", code=1006, status=502)

    return response(
        {
            **answer,
            "knowledge_point_id": point.id,
            "note_draft": {
                "title": f"问答：{question.strip()[:180]}",
                "content": (
                    f"问题：{question.strip()}\n\n"
                    f"回答：{answer['answer']}\n\n"
                    f"来源页码："
                    + "、".join(
                        str(source["page_start"])
                        if source["page_start"] == source["page_end"]
                        else f"{source['page_start']}-{source['page_end']}"
                        for source in answer["sources"]
                    )
                ),
                "knowledge_point_id": point.id,
            },
        }
    )


@api.get("/study/sessions/<int:session_id>")
@jwt_required()
def get_study_session(session_id):
    user = current_user()
    study_session = db.session.scalar(
        select(StudySession)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            StudySession.id == session_id,
            StudySession.user_id == user.id if user else False,
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
            Course.user_id == user.id if user else False,
        )
    )
    if study_session is None:
        return response(message="学习记录不存在", code=1004, status=404)
    questions = db.session.scalars(
        select(Question)
        .where(Question.study_session_id == study_session.id)
        .order_by(Question.id)
    ).all()
    answered_ids = set(
        db.session.scalars(
            select(AnswerRecord.question_id).where(
                AnswerRecord.study_session_id == study_session.id,
                AnswerRecord.user_id == user.id,
            )
        ).all()
    )
    return response(
        {
            "id": study_session.id,
            "session_type": study_session.session_type,
            "status": study_session.status,
            "completed_at": (
                study_session.completed_at.isoformat()
                if study_session.completed_at
                else None
            ),
            "questions": (
                [
                    serialize_question(question, question.id in answered_ids)
                    for question in questions
                ]
                if study_session.session_type == "quiz"
                else []
            ),
            "flashcards": (
                serialize_flashcards(study_session, user.id)
                if study_session.session_type == "flashcard"
                else []
            ),
        }
    )


@api.post("/questions/<int:question_id>/answer")
@jwt_required()
def answer_question(question_id):
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    question = db.session.scalar(
        select(Question)
        .join(StudySession)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            Question.id == question_id,
            StudySession.user_id == user.id,
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
            Course.user_id == user.id,
        )
    )
    if question is None:
        return response(message="题目不存在", code=1004, status=404)
    study_session = db.session.get(StudySession, question.study_session_id)
    if study_session.status == "completed":
        return response(message="本次练习已完成", code=1007, status=409)
    if db.session.scalar(
        select(AnswerRecord.id).where(
            AnswerRecord.user_id == user.id,
            AnswerRecord.question_id == question.id,
        )
    ):
        return response(message="该题已提交", code=1007, status=409)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or "answer" not in payload:
        return response(message="请提交答案", code=1001, status=400)
    confidence = payload.get("confidence", 3)
    if (
        not isinstance(confidence, int)
        or isinstance(confidence, bool)
        or not 1 <= confidence <= 5
    ):
        return response(message="信心度必须为 1 到 5", code=1001, status=400)
    correct = is_answer_correct(question, payload["answer"])
    if correct is None:
        return response(message="答案格式不正确", code=1001, status=400)

    answer_record = AnswerRecord(
        user_id=user.id,
        study_session_id=study_session.id,
        question_id=question.id,
        user_answer=payload["answer"],
        confidence=confidence,
        is_correct=correct,
    )
    db.session.add(answer_record)
    db.session.flush()
    session_questions = db.session.scalars(
        select(Question.id).where(Question.study_session_id == study_session.id)
    ).all()
    records = db.session.scalars(
        select(AnswerRecord).where(
            AnswerRecord.study_session_id == study_session.id,
            AnswerRecord.user_id == user.id,
        )
    ).all()
    review = None
    if len(records) == len(session_questions):
        study_session.status = "completed"
        study_session.completed_at = utc_now()
        accuracy = sum(record.is_correct for record in records) / len(records)
        average_confidence = sum(record.confidence for record in records) / len(records)
        point = db.session.get(KnowledgePoint, study_session.knowledge_point_id)
        review = schedule_review(
            user_id=user.id,
            knowledge_point_id=point.id,
            accuracy=accuracy,
            average_confidence=average_confidence,
        )
    db.session.commit()
    result = {
        "is_correct": correct,
        "correct_answer": question.answer_text,
        "explanation": question.explanation,
        "page_start": question.page_start,
        "page_end": question.page_end,
        "session_completed": study_session.status == "completed",
    }
    if review is not None:
        result["next_review_at"] = review.due_at.isoformat()
        result["review_interval_days"] = review.interval_days
    return response(result)


@api.post("/flashcards/<int:flashcard_id>/review")
@jwt_required()
def review_flashcard(flashcard_id):
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    row = db.session.execute(
        select(Flashcard, StudySession)
        .join(StudySession, Flashcard.study_session_id == StudySession.id)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            Flashcard.id == flashcard_id,
            StudySession.user_id == user.id,
            StudySession.session_type == "flashcard",
            Course.user_id == user.id,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
    ).first()
    if row is None:
        return response(message="闪卡不存在", code=1004, status=404)
    card, study_session = row
    if study_session.status == "completed":
        return response(message="本次闪卡复习已完成", code=1007, status=409)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("recalled"), bool):
        return response(message="recalled 必须为布尔值", code=1001, status=400)
    confidence = payload.get("confidence", 3)
    if (
        not isinstance(confidence, int)
        or isinstance(confidence, bool)
        or not 1 <= confidence <= 5
    ):
        return response(message="信心度必须为 1 到 5", code=1001, status=400)
    existing = db.session.scalar(
        select(FlashcardReview.id).where(
            FlashcardReview.user_id == user.id,
            FlashcardReview.flashcard_id == card.id,
        )
    )
    if existing is not None:
        return response(message="该闪卡已完成自评", code=1007, status=409)

    record = FlashcardReview(
        user_id=user.id,
        study_session_id=study_session.id,
        flashcard_id=card.id,
        recalled=payload["recalled"],
        confidence=confidence,
    )
    db.session.add(record)
    db.session.flush()
    cards = db.session.scalars(
        select(Flashcard).where(
            Flashcard.study_session_id == study_session.id
        )
    ).all()
    records = db.session.scalars(
        select(FlashcardReview).where(
            FlashcardReview.study_session_id == study_session.id,
            FlashcardReview.user_id == user.id,
        )
    ).all()
    review = None
    if len(records) == len(cards):
        study_session.status = "completed"
        study_session.completed_at = utc_now()
        accuracy = sum(item.recalled for item in records) / len(records)
        average_confidence = sum(item.confidence for item in records) / len(records)
        review = schedule_review(
            user_id=user.id,
            knowledge_point_id=study_session.knowledge_point_id,
            accuracy=accuracy,
            average_confidence=average_confidence,
        )
    db.session.commit()
    result = {
        "recalled": record.recalled,
        "confidence": record.confidence,
        "answer": card.back,
        "page_start": card.page_start,
        "page_end": card.page_end,
        "session_completed": study_session.status == "completed",
    }
    if review is not None:
        result["next_review_at"] = review.due_at.isoformat()
        result["review_interval_days"] = review.interval_days
    return response(result)


@api.get("/flashcards/<int:flashcard_id>/answer")
@jwt_required()
def reveal_flashcard_answer(flashcard_id):
    user = current_user()
    card = db.session.scalar(
        select(Flashcard)
        .join(StudySession, Flashcard.study_session_id == StudySession.id)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            Flashcard.id == flashcard_id,
            StudySession.user_id == user.id if user else False,
            StudySession.session_type == "flashcard",
            Course.user_id == user.id if user else False,
            Course.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
    )
    if card is None:
        return response(message="闪卡不存在", code=1004, status=404)
    return response(
        {
            "flashcard_id": card.id,
            "answer": card.back,
            "page_start": card.page_start,
            "page_end": card.page_end,
        }
    )


@api.get("/review/today")
@jwt_required()
def list_due_reviews():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    due_tasks = db.session.execute(
        select(ReviewTask, KnowledgePoint)
        .join(KnowledgePoint)
        .join(Document)
        .join(Course)
        .where(
            ReviewTask.user_id == user.id,
            ReviewTask.due_at <= utc_now(),
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .order_by(ReviewTask.due_at, ReviewTask.id)
    ).all()
    return response(
        [
            {
                "id": task.id,
                "knowledge_point_id": point.id,
                "title": point.title,
                "page_start": point.page_start,
                "page_end": point.page_end,
                "due_at": task.due_at.isoformat(),
                "interval_days": task.interval_days,
                "repetitions": task.repetitions,
            }
            for task, point in due_tasks
        ]
    )


@api.get("/study/plan")
@jwt_required()
def get_daily_study_plan():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    if "minutes" not in request.args:
        minutes = get_daily_goal_minutes(user.id)
    else:
        minutes = request.args.get("minutes", type=int)
        if minutes is None:
            return response(message="学习时长格式无效", code=1001, status=400)
    if minutes not in (5, 10, 15, 20, 25, 30):
        return response(
            message="学习时长只能选择 5、10、15、20、25 或 30 分钟",
            code=1001,
            status=400,
        )
    return response(build_daily_plan(user.id, minutes))


@api.get("/mistakes")
@jwt_required()
def list_mistakes():
    user = current_user()
    if user is None:
        return response(message="用户不存在", code=1001, status=401)
    rows = db.session.execute(
        select(AnswerRecord, Question, KnowledgePoint)
        .join(Question, AnswerRecord.question_id == Question.id)
        .join(StudySession, AnswerRecord.study_session_id == StudySession.id)
        .join(KnowledgePoint, StudySession.knowledge_point_id == KnowledgePoint.id)
        .join(Document, KnowledgePoint.document_id == Document.id)
        .join(Course, Document.course_id == Course.id)
        .where(
            AnswerRecord.user_id == user.id,
            AnswerRecord.is_correct.is_(False),
            Document.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .order_by(AnswerRecord.answered_at.desc())
    ).all()
    return response(
        [
            {
                "question_id": question.id,
                "question_text": question.question_text,
                "question_type": question.question_type,
                "user_answer": answer.user_answer,
                "correct_answer": question.answer_text,
                "explanation": question.explanation,
                "knowledge_point_id": point.id,
                "knowledge_point_title": point.title,
                "page_start": question.page_start,
                "page_end": question.page_end,
                "answered_at": answer.answered_at.isoformat(),
            }
            for answer, question, point in rows
        ]
    )
