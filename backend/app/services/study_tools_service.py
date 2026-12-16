"""学习工具服务：记忆卡片、知识图谱、模拟考、辅导、笔记与专注。"""

from datetime import timedelta

from ..errors import BizError, ErrorCode
from ..extensions import db
from ..models import (
    AnswerRecord,
    Document,
    DocumentNote,
    Flashcard,
    FocusSession,
    KnowledgePoint,
    MockExam,
    MockExamItem,
    Question,
    TutorMessage,
    TutorSession,
    utcnow,
)
from . import ai_service, grading_service, mastery_service, points_service, review_service
from .course_service import get_owned_course
from .document_service import get_owned_document
from .knowledge_service import get_owned_knowledge

_REVIEW_INTERVALS = (1, 2, 4, 7, 15, 30)
_EASY_INTERVALS = (3, 5, 10, 20, 30, 60)


def _owned_flashcard(card_id: int, user_id: int) -> Flashcard:
    card = db.session.get(Flashcard, card_id)
    if card is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "记忆卡片不存在", 404)
    if card.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权操作这张记忆卡片", 403)
    get_owned_knowledge(card.knowledge_point_id, user_id)
    return card


def _flashcard_dict(card: Flashcard) -> dict:
    kp = card.knowledge_point
    return {
        "id": card.id,
        "knowledge_point_id": kp.id,
        "title": kp.title,
        "front": card.front,
        "back": card.back,
        "page_start": kp.page_start,
        "page_end": kp.page_end,
        "file_format": kp.document.file_format,
        "due_at": card.due_at.isoformat(),
        "due": card.due_at <= utcnow(),
        "repetitions": card.repetitions,
        "interval_days": card.interval_days,
        "last_rating": card.last_rating,
    }


def list_flashcards(course_id: int, user_id: int) -> dict:
    """为课程知识点惰性创建卡片，并返回个人复习队列。"""
    course = get_owned_course(course_id, user_id)
    points = db.session.execute(
        db.select(KnowledgePoint)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .where(
            Document.course_id == course.id,
            Document.deleted_at.is_(None),
            Document.status == Document.STATUS_PARSED,
        )
        .order_by(Document.id.asc(), KnowledgePoint.page_start.asc(), KnowledgePoint.id.asc())
    ).scalars().all()
    point_ids = [kp.id for kp in points]
    existing = {}
    if point_ids:
        existing = {
            row.knowledge_point_id: row
            for row in db.session.execute(
                db.select(Flashcard).where(
                    Flashcard.user_id == user_id,
                    Flashcard.knowledge_point_id.in_(point_ids),
                )
            ).scalars().all()
        }
    created = False
    for kp in points:
        if kp.id in existing:
            continue
        card = Flashcard(
            user_id=user_id,
            knowledge_point_id=kp.id,
            front=f"请解释：{kp.title}",
            back=(kp.summary or kp.content or kp.title)[:2000],
        )
        db.session.add(card)
        existing[kp.id] = card
        created = True
    if created:
        db.session.commit()

    cards = sorted(existing.values(), key=lambda card: (card.due_at, card.id or 0))
    now = utcnow()
    return {
        "course_id": course.id,
        "total": len(cards),
        "due_count": sum(card.due_at <= now for card in cards),
        "cards": [_flashcard_dict(card) for card in cards],
    }


def review_flashcard(card_id: int, user_id: int, rating: str) -> dict:
    """根据自评安排下一次记忆卡片复习。"""
    card = _owned_flashcard(card_id, user_id)
    now = utcnow()
    if rating == "again":
        card.repetitions = 0
        card.interval_days = 0
        card.due_at = now + timedelta(minutes=10)
    else:
        index = min(card.repetitions, len(_REVIEW_INTERVALS) - 1)
        if rating == "hard":
            interval = max(1, round(card.interval_days * 1.2)) if card.interval_days else 1
        elif rating == "easy":
            interval = _EASY_INTERVALS[index]
        else:
            interval = _REVIEW_INTERVALS[index]
        card.repetitions += 1
        card.interval_days = interval
        card.due_at = now + timedelta(days=interval)
    card.last_rating = rating
    mastery_service.record_rating(user_id, card.knowledge_point_id, rating)
    db.session.commit()
    return _flashcard_dict(card)


def course_graph(course_id: int, user_id: int) -> dict:
    """返回可验证的课程→文档→章节→知识点归属图。"""
    course = get_owned_course(course_id, user_id)
    nodes = [{"id": f"course:{course.id}", "type": "course", "label": course.name}]
    edges = []
    documents = db.session.execute(
        db.select(Document)
        .where(
            Document.course_id == course.id,
            Document.deleted_at.is_(None),
            Document.status == Document.STATUS_PARSED,
        )
        .order_by(Document.id.asc())
    ).scalars().all()
    for document in documents:
        doc_node = f"document:{document.id}"
        nodes.append({
            "id": doc_node,
            "type": "document",
            "label": document.filename,
            "document_id": document.id,
        })
        edges.append({"source": f"course:{course.id}", "target": doc_node, "type": "contains"})
        points = db.session.execute(
            db.select(KnowledgePoint)
            .where(KnowledgePoint.document_id == document.id)
            .order_by(KnowledgePoint.page_start.asc(), KnowledgePoint.id.asc())
        ).scalars().all()
        sections = {}
        for kp in points:
            unit = {
                "pdf": "页",
                "docx": "节",
                "md": "节",
                "text": "段",
                "image": "图",
            }.get(document.file_format, "页")
            section_label = kp.section_title or f"第 {kp.page_start} {unit}"
            section_key = (document.id, section_label)
            if section_key not in sections:
                section_node = f"section:{document.id}:{len(sections) + 1}"
                sections[section_key] = section_node
                nodes.append({
                    "id": section_node,
                    "type": "section",
                    "label": section_label,
                    "document_id": document.id,
                })
                edges.append({"source": doc_node, "target": section_node, "type": "contains"})
            kp_node = f"knowledge:{kp.id}"
            nodes.append({
                "id": kp_node,
                "type": "knowledge",
                "label": kp.title,
                "knowledge_point_id": kp.id,
                "page_start": kp.page_start,
                "page_end": kp.page_end,
            })
            edges.append({
                "source": sections[section_key],
                "target": kp_node,
                "type": "contains",
            })
    return {"course_id": course.id, "nodes": nodes, "edges": edges}


def course_mindmap(course_id: int, user_id: int) -> dict:
    """由可验证归属图生成树形思维导图。

    严格复用 course_graph 的 contains 边：只有课程→文档→章节→知识点的归属关系，
    不推断先修关系，不臆造跨文档联系（PRD 红线）。
    """
    graph = course_graph(course_id, user_id)
    node_map = {node["id"]: node for node in graph["nodes"]}
    children = {}
    for edge in graph["edges"]:
        if edge.get("type") != "contains":
            continue
        children.setdefault(edge["source"], []).append(edge["target"])

    def build(node_id: str, depth: int = 0) -> dict:
        node = node_map.get(node_id, {})
        result = {
            "id": node_id,
            "type": node.get("type", "unknown"),
            "label": node.get("label", ""),
        }
        # 只透传前端需要的来源标识，不暴露无关字段
        for key in ("document_id", "knowledge_point_id", "page_start", "page_end"):
            if key in node:
                result[key] = node[key]
        if depth < 4:   # 防御性限制，避免异常数据造成深层递归
            result["children"] = [
                build(child_id, depth + 1)
                for child_id in children.get(node_id, [])
                if child_id in node_map
            ]
        return result

    root = build(f"course:{course_id}")
    return {"course_id": course_id, "root": root}


def create_mock_exam(
    course_id: int, user_id: int, count: int, duration_minutes: int,
    difficulty: str, types: list,
) -> dict:
    """按课程知识点生成并保存一场限时模拟考。"""
    course = get_owned_course(course_id, user_id)
    points = db.session.execute(
        db.select(KnowledgePoint)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .where(
            Document.course_id == course.id,
            Document.deleted_at.is_(None),
            Document.status == Document.STATUS_PARSED,
        )
        .order_by(KnowledgePoint.id.asc())
    ).scalars().all()
    if not points:
        raise BizError(ErrorCode.VALIDATION, "课程中还没有可用于模拟考的知识点", 422)

    generated = []
    for index in range(count):
        kp = points[index % len(points)]
        row = ai_service.generate_questions(kp, 1, difficulty, types)[0]
        generated.append((kp, row))

    exam = MockExam(
        user_id=user_id,
        course_id=course.id,
        duration_minutes=duration_minutes,
        total_count=len(generated),
    )
    db.session.add(exam)
    db.session.flush()
    for index, (kp, row) in enumerate(generated):
        question = Question(
            knowledge_point_id=kp.id,
            question_type=row["question_type"],
            difficulty=row["difficulty"],
            question_text=row["question_text"],
            options=row["options"],
            answer_text=row["answer_text"],
            explanation=row["explanation"],
        )
        db.session.add(question)
        db.session.flush()
        db.session.add(MockExamItem(
            exam_id=exam.id,
            question_id=question.id,
            order_index=index,
        ))
    db.session.commit()
    return get_mock_exam(exam.id, user_id)


def _owned_exam(exam_id: int, user_id: int) -> MockExam:
    exam = db.session.get(MockExam, exam_id)
    if exam is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "模拟考不存在", 404)
    if exam.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权查看这场模拟考", 403)
    get_owned_course(exam.course_id, user_id)
    return exam


def _exam_dict(exam: MockExam) -> dict:
    items = db.session.execute(
        db.select(MockExamItem)
        .where(MockExamItem.exam_id == exam.id)
        .order_by(MockExamItem.order_index.asc())
    ).scalars().all()
    questions = []
    show_answers = exam.status != MockExam.STATUS_IN_PROGRESS
    for item in items:
        question = item.question
        row = question.to_dict(with_answer=show_answers)
        row.update({
            "exam_item_id": item.id,
            "user_answer": item.user_answer if show_answers else None,
            "is_correct": item.is_correct if show_answers else None,
        })
        questions.append(row)
    return {
        "id": exam.id,
        "course_id": exam.course_id,
        "status": exam.status,
        "duration_minutes": exam.duration_minutes,
        "started_at": exam.started_at.isoformat(),
        "finished_at": exam.finished_at.isoformat() if exam.finished_at else None,
        "total_count": exam.total_count,
        "correct_count": exam.correct_count if show_answers else None,
        "score": exam.score if show_answers else None,
        "questions": questions,
    }


def get_mock_exam(exam_id: int, user_id: int) -> dict:
    return _exam_dict(_owned_exam(exam_id, user_id))


def submit_mock_exam(exam_id: int, user_id: int, answers: list) -> dict:
    """判分并把模拟考答题同步写入错题与间隔复习数据。"""
    exam = _owned_exam(exam_id, user_id)
    if exam.status != MockExam.STATUS_IN_PROGRESS:
        return _exam_dict(exam)
    items = db.session.execute(
        db.select(MockExamItem)
        .where(MockExamItem.exam_id == exam.id)
        .order_by(MockExamItem.order_index.asc())
    ).scalars().all()
    item_by_question = {item.question_id: item for item in items}
    answer_map = {answer.question_id: answer.answer for answer in answers}
    if len(answer_map) != len(answers):
        # 重复 question_id 会在字典推导里被静默覆盖，导致漏判题目，必须显式拒绝。
        raise BizError(ErrorCode.VALIDATION, "答题列表中存在重复题目", 422)
    if set(answer_map) - set(item_by_question):
        raise BizError(ErrorCode.VALIDATION, "答题列表包含不属于本场考试的题目", 422)

    # 先校验非空作答的选择题选项是否落在范围内：非法选项（如单选传 "Z"）
    # 直接 422，且不落库、不记错答。空答案表示跳过本题，属合法，不予校验。
    # 与 question_service.answer 的口径一致，避免模拟考成为绕过校验的入口。
    for item in items:
        answer = answer_map.get(item.question_id, "").strip()
        if answer:
            grading_service.validate_answer(item.question, answer)

    correct_count = 0
    # 同一知识点在本场考试中可能对应多题；复习间隔应按「知识点」只推进一次，
    # 否则连续 3 题同知识点会把 review_count 叠加到 3（与 question_service 口径不一致）。
    reviewed_kp_ids: set[int] = set()
    for item in items:
        question = item.question
        answer = answer_map.get(item.question_id, "").strip()
        is_correct = grading_service.judge(question, answer)
        item.user_answer = answer
        item.is_correct = is_correct
        correct_count += int(is_correct)
        db.session.add(AnswerRecord(
            user_id=user_id,
            question_id=question.id,
            user_answer=answer,
            is_correct=is_correct,
            answered_at=utcnow(),
        ))
        if question.knowledge_point_id not in reviewed_kp_ids:
            review_service.schedule_after_answer(
                user_id, question.knowledge_point_id, is_correct
            )
            reviewed_kp_ids.add(question.knowledge_point_id)
        mastery_service.record_answer(user_id, question.knowledge_point_id, is_correct)

    now = utcnow()
    elapsed = (now - exam.started_at).total_seconds()
    exam.correct_count = correct_count
    exam.score = round(correct_count * 100 / max(1, exam.total_count))
    exam.finished_at = now
    exam.status = (
        MockExam.STATUS_TIMED_OUT
        if elapsed > exam.duration_minutes * 60
        else MockExam.STATUS_SUBMITTED
    )
    db.session.commit()
    return _exam_dict(exam)


def create_tutor_session(
    knowledge_point_id: int, user_id: int, reuse: bool = True
) -> dict:
    """创建辅导会话；默认复用同一知识点上最近一次会话。

    这样前端即使在「退出页面 / 换设备 / 清掉本地缓存」后重新点开同一知识点，
    也能直接续上服务端保存的历史对话；需要开新话题时传 reuse=False。
    """
    kp = get_owned_knowledge(knowledge_point_id, user_id)
    if reuse:
        latest = db.session.execute(
            db.select(TutorSession)
            .where(
                TutorSession.user_id == user_id,
                TutorSession.knowledge_point_id == kp.id,
            )
            .order_by(TutorSession.updated_at.desc(), TutorSession.id.desc())
            .limit(1)
        ).scalars().first()
        if latest is not None:
            return get_tutor_session(latest.id, user_id)
    session = TutorSession(
        user_id=user_id,
        knowledge_point_id=kp.id,
    )
    db.session.add(session)
    db.session.commit()
    return get_tutor_session(session.id, user_id)


def _owned_tutor_session(session_id: int, user_id: int) -> TutorSession:
    session = db.session.get(TutorSession, session_id)
    if session is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "辅导会话不存在", 404)
    if session.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权查看这段辅导会话", 403)
    get_owned_knowledge(session.knowledge_point_id, user_id)
    return session


def get_tutor_session(session_id: int, user_id: int) -> dict:
    session = _owned_tutor_session(session_id, user_id)
    messages = db.session.execute(
        db.select(TutorMessage)
        .where(TutorMessage.session_id == session.id)
        .order_by(TutorMessage.id.asc())
    ).scalars().all()
    kp = db.session.get(KnowledgePoint, session.knowledge_point_id)
    return {
        "id": session.id,
        "knowledge_point_id": kp.id,
        "knowledge_title": kp.title,
        "created_at": session.created_at.isoformat(),
        "messages": [
            {"id": message.id, "role": message.role, "content": message.content,
             "created_at": message.created_at.isoformat()}
            for message in messages
        ],
    }


def send_tutor_message(session_id: int, user_id: int, message: str) -> dict:
    session = _owned_tutor_session(session_id, user_id)
    kp = db.session.get(KnowledgePoint, session.knowledge_point_id)
    history = db.session.execute(
        db.select(TutorMessage)
        .where(TutorMessage.session_id == session.id)
        .order_by(TutorMessage.id.desc())
        .limit(8)
    ).scalars().all()
    history.reverse()
    reply = ai_service.socratic_reply(
        kp,
        [{"role": item.role, "content": item.content} for item in history],
        message,
    )
    now = utcnow()
    db.session.add_all([
        TutorMessage(session_id=session.id, role="user", content=message, created_at=now),
        TutorMessage(session_id=session.id, role="assistant", content=reply, created_at=now),
    ])
    session.updated_at = now
    db.session.commit()
    return {"user_message": message, "reply": reply, "session": get_tutor_session(session.id, user_id)}


def _note_dict(note: DocumentNote) -> dict:
    return {
        "id": note.id,
        "document_id": note.document_id,
        "page_start": note.page_start,
        "page_end": note.page_end,
        "quote": note.quote,
        "content": note.content,
        "created_at": note.created_at.isoformat(),
        "updated_at": note.updated_at.isoformat(),
    }


def list_document_notes(document_id: int, user_id: int) -> list:
    get_owned_document(document_id, user_id)
    notes = db.session.execute(
        db.select(DocumentNote)
        .where(DocumentNote.document_id == document_id, DocumentNote.user_id == user_id)
        .order_by(DocumentNote.updated_at.desc(), DocumentNote.id.desc())
    ).scalars().all()
    return [_note_dict(note) for note in notes]


def _validate_note_range(document: Document, page_start: int, page_end: int) -> None:
    if page_end < page_start or page_end > max(1, document.page_count):
        raise BizError(ErrorCode.VALIDATION, "笔记页码/章节范围超出文档范围", 422)


def create_document_note(
    document_id: int, user_id: int, content: str, page_start: int,
    page_end: int, quote: str = None,
) -> dict:
    document = get_owned_document(document_id, user_id)
    _validate_note_range(document, page_start, page_end)
    note = DocumentNote(
        user_id=user_id,
        document_id=document.id,
        page_start=page_start,
        page_end=page_end,
        quote=(quote or "").strip() or None,
        content=content,
    )
    db.session.add(note)
    db.session.commit()
    return _note_dict(note)


def update_document_note(
    document_id: int, note_id: int, user_id: int, content: str,
    page_start: int, page_end: int, quote: str = None,
) -> dict:
    document = get_owned_document(document_id, user_id)
    note = db.session.get(DocumentNote, note_id)
    if note is None or note.document_id != document.id:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "笔记不存在", 404)
    if note.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权修改这条笔记", 403)
    _validate_note_range(document, page_start, page_end)
    note.content = content
    note.page_start = page_start
    note.page_end = page_end
    note.quote = (quote or "").strip() or None
    db.session.commit()
    return _note_dict(note)


def delete_document_note(document_id: int, note_id: int, user_id: int) -> dict:
    document = get_owned_document(document_id, user_id)
    note = db.session.get(DocumentNote, note_id)
    if note is None or note.document_id != document.id:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "笔记不存在", 404)
    if note.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权删除这条笔记", 403)
    db.session.delete(note)
    db.session.commit()
    return {"id": note_id, "deleted": True}


def _focus_dict(session: FocusSession) -> dict:
    return {
        "id": session.id,
        "planned_minutes": session.planned_minutes,
        "duration_seconds": session.duration_seconds,
        "points": session.points,
        "status": session.status,
        "started_at": session.started_at.isoformat(),
        "finished_at": session.finished_at.isoformat() if session.finished_at else None,
    }


def focus_summary(user_id: int) -> dict:
    sessions = db.session.execute(
        db.select(FocusSession)
        .where(FocusSession.user_id == user_id)
        .order_by(FocusSession.started_at.desc())
    ).scalars().all()
    active = next((item for item in sessions if item.status == FocusSession.STATUS_ACTIVE), None)
    finished = [item for item in sessions if item.status != FocusSession.STATUS_ACTIVE]
    # 口径说明（避免与 GET /points 的 points 混淆）：
    # - session_points：仅本场专注会话累计（FocusSession.points 之和），是专注模块内部口径；
    # - points / points_total：统一积分账本余额（users.points），与 GET /points 完全一致。
    # points 键保留以兼容旧前端，含义由「专注累计」改为「统一余额」。
    # points_service 已在模块顶部导入，此处无新增循环依赖。
    session_points = sum(item.points for item in finished)
    points_total = points_service.summary(user_id)["points"]
    total_seconds = sum(item.duration_seconds for item in finished)
    completed = sum(item.status == FocusSession.STATUS_COMPLETED for item in finished)
    badges = []
    if completed >= 1:
        badges.append({"id": "first-focus", "name": "专注初体验"})
    if total_seconds >= 60 * 60:
        badges.append({"id": "one-hour", "name": "专注一小时"})
    if completed >= 5:
        badges.append({"id": "five-sessions", "name": "稳定节奏"})
    return {
        "points": points_total,        # 兼容旧字段：现等于统一账本余额 users.points
        "points_total": points_total,  # 明确口径：与 GET /points 的 points 一致
        "session_points": session_points,  # 本场专注会话累计，非账本余额
        "total_minutes": total_seconds // 60,
        "completed_sessions": completed,
        "active_session": _focus_dict(active) if active else None,
        "badges": badges,
        "recent_sessions": [_focus_dict(item) for item in finished[:10]],
    }


def start_focus_session(user_id: int, planned_minutes: int) -> dict:
    current = db.session.execute(
        db.select(FocusSession)
        .where(
            FocusSession.user_id == user_id,
            FocusSession.status == FocusSession.STATUS_ACTIVE,
        )
        .order_by(FocusSession.id.desc())
    ).scalars().first()
    if current is None:
        current = FocusSession(user_id=user_id, planned_minutes=planned_minutes)
        db.session.add(current)
        db.session.commit()
    return focus_summary(user_id)


def finish_focus_session(session_id: int, user_id: int) -> dict:
    session = db.session.get(FocusSession, session_id)
    if session is None:
        raise BizError(ErrorCode.RECORD_NOT_FOUND, "专注记录不存在", 404)
    if session.user_id != user_id:
        raise BizError(ErrorCode.FORBIDDEN, "无权操作这段专注记录", 403)
    if session.status == FocusSession.STATUS_ACTIVE:
        now = utcnow()
        elapsed = max(0, int((now - session.started_at).total_seconds()))
        session.duration_seconds = min(elapsed, session.planned_minutes * 60)
        session.points = session.duration_seconds // 60
        session.status = (
            FocusSession.STATUS_COMPLETED
            if elapsed >= session.planned_minutes * 60
            else FocusSession.STATUS_STOPPED
        )
        session.finished_at = now
        db.session.commit()
        # 专注分钟数同步进统一积分账本（按会话 ID 去重，重复结束不重复加分）
        points_service.award(
            user_id, points_service.REASON_FOCUS, str(session.id), amount=session.points
        )
    return focus_summary(user_id)
