"""真题题库服务：导入、去重、按知识点检索、落库为练习题。

设计边界（与 PRD 的关系）：
- 真题只作为「题目来源」，不推断知识点之间的先修关系；
- 题库数据不随仓库分发：导入源放在 backend/data/exam_bank/ 下并由 .gitignore 排除；
- 每条真题保留 license_note 与 source_url，前端展示来源，便于版权追溯。

检索策略（P0，纯 SQL + 标签）：
1. 按 ExamQuestionTag 精确命中知识点；
2. 题型必须匹配本次请求；
3. 难度匹配（difficulty=mixed 时不过滤）；
4. 排序：人工校验优先 → 年份新优先 → id 稳定排序。
后续可把标签换成向量检索，接口保持不变。
"""

import hashlib
import re
from typing import Dict, Iterable, List, Optional, Sequence

from sqlalchemy import case, func

from ..extensions import db
from ..models import Document, ExamQuestion, ExamQuestionTag, KnowledgePoint, Question


def build_fingerprint(
    exam_type: str, year: Optional[int], paper: Optional[str],
    question_no: Optional[str], question_text: str,
) -> str:
    """生成去重指纹：同一道题重复导入时保持幂等。"""
    raw = "|".join([
        (exam_type or "").strip(),
        str(year or ""),
        (paper or "").strip(),
        (question_no or "").strip(),
        re.sub(r"\s+", "", question_text or ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def import_items(
    items: Iterable[Dict],
    default_exam_type: str = "sample",
    default_license: str = "",
    tag_kp_id: Optional[int] = None,
    dry_run: bool = False,
) -> Dict:
    """批量导入真题条目。

    items 的字段约定见 docs/真题题库接入.md；缺失字段用默认值兜底，
    但 question_text / answer_text 为必填，缺失条目会被计入 skipped。
    """
    created = updated = skipped = 0
    errors: List[str] = []

    for index, raw in enumerate(items, start=1):
        text = (raw.get("question_text") or "").strip()
        answer = str(raw.get("answer_text") or "").strip()
        if not text or not answer:
            skipped += 1
            errors.append(f"第 {index} 条：缺少 question_text 或 answer_text")
            continue

        exam_type = (raw.get("exam_type") or default_exam_type).strip()
        year = raw.get("year")
        year = int(year) if str(year or "").isdigit() else None
        paper = (raw.get("paper") or "").strip() or None
        question_no = str(raw.get("question_no") or "").strip() or None
        fingerprint = build_fingerprint(exam_type, year, paper, question_no, text)

        existing = db.session.execute(
            db.select(ExamQuestion).where(ExamQuestion.fingerprint == fingerprint)
        ).scalar_one_or_none()

        if existing is not None:
            # 已存在则默认跳过；显式 update=True 时刷新答案/解析（用于修正错题）
            if raw.get("update"):
                existing.answer_text = answer
                existing.explanation = raw.get("explanation") or existing.explanation
                existing.verified = bool(raw.get("verified", existing.verified))
                updated += 1
            else:
                skipped += 1
            continue

        question = ExamQuestion(
            exam_type=exam_type,
            subject=(raw.get("subject") or "").strip(),
            year=year,
            region=(raw.get("region") or "").strip() or None,
            paper=paper,
            question_no=question_no,
            question_type=(raw.get("question_type") or "single").strip(),
            difficulty=(raw.get("difficulty") or "medium").strip(),
            question_text=text,
            options=raw.get("options") or [],
            answer_text=answer,
            explanation=raw.get("explanation"),
            source_url=raw.get("source_url"),
            license_note=raw.get("license") or default_license or None,
            verified=bool(raw.get("verified", False)),
            fingerprint=fingerprint,
        )
        db.session.add(question)
        db.session.flush()      # 拿到 id 以建立标签

        if tag_kp_id:
            db.session.add(ExamQuestionTag(
                exam_question_id=question.id,
                knowledge_point_id=tag_kp_id,
                confidence=1.0,
                tagged_by="manual",
            ))
        created += 1

    if dry_run:
        db.session.rollback()
    else:
        db.session.commit()

    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:20],
        "dry_run": dry_run,
    }


def _difficulty_clause(difficulty: str):
    """mixed / all 视为不限难度，其余精确匹配。"""
    if not difficulty or difficulty in ("mixed", "all"):
        return None
    return ExamQuestion.difficulty == difficulty


def _year_desc_nulls_last():
    """构造「年份降序，NULL 年份排最后」的跨库排序表达式。

    背景：原先使用 SQLAlchemy 的 ``.nullslast()``，它会生成
    ``ORDER BY year DESC NULLS LAST``——这是 **SQLite 专有语法**，
    MySQL 8 不支持，会直接报 1064 语法错误导致出题接口 500。
    这里改用标准的 ``CASE WHEN year IS NULL THEN 1 ELSE 0 END ASC``，
    SQLite 与 MySQL 都能生成合法 SQL 且语义完全一致。
    """
    return case((ExamQuestion.year.is_(None), 1), else_=0).asc()


def pick_for_knowledge(
    knowledge_point_id: int,
    count: int,
    difficulty: str,
    types: Sequence[str],
) -> List[ExamQuestion]:
    """按知识点标签检索可用真题，返回条数不超过 count。"""
    if count <= 0 or not types:
        return []

    stmt = (
        db.select(ExamQuestion)
        .join(ExamQuestionTag, ExamQuestionTag.exam_question_id == ExamQuestion.id)
        .where(
            ExamQuestionTag.knowledge_point_id == knowledge_point_id,
            ExamQuestion.question_type.in_(list(types)),
        )
        .order_by(
            ExamQuestion.verified.desc(),
            _year_desc_nulls_last(),
            ExamQuestion.year.desc(),
            ExamQuestion.id.asc(),
        )
        .limit(count)
    )
    difficulty_clause = _difficulty_clause(difficulty)
    if difficulty_clause is not None:
        stmt = stmt.where(difficulty_clause)

    items = list(db.session.execute(stmt).scalars().all())
    if items:
        return items

    # 难度不匹配时退一步：同考点同题型但不限难度，避免“真题明明有却出不来”
    if difficulty_clause is not None:
        fallback = (
            db.select(ExamQuestion)
            .join(ExamQuestionTag, ExamQuestionTag.exam_question_id == ExamQuestion.id)
            .where(
                ExamQuestionTag.knowledge_point_id == knowledge_point_id,
                ExamQuestion.question_type.in_(list(types)),
            )
            .order_by(
                ExamQuestion.verified.desc(),
                _year_desc_nulls_last(),
                ExamQuestion.year.desc(),
                ExamQuestion.id.asc(),
            )
            .limit(count)
        )
        return list(db.session.execute(fallback).scalars().all())
    return []


def materialize(kp: KnowledgePoint, items: Sequence[ExamQuestion]) -> List[Question]:
    """把真题复制为本次练习的题目记录（保留 source 关联，便于追溯）。"""
    created: List[Question] = []
    for item in items:
        question = Question(
            knowledge_point_id=kp.id,
            question_type=item.question_type,
            difficulty=item.difficulty,
            question_text=item.question_text,
            options=item.options or [],
            answer_text=item.answer_text,
            explanation=item.explanation,
            source_type="exam",
            exam_question_id=item.id,
        )
        db.session.add(question)
        created.append(question)
    return created


def existing_exam_questions(kp_id: int) -> Dict[int, Question]:
    """该知识点下已经落库过的真题，避免重复生成同一道题。"""
    rows = db.session.execute(
        db.select(Question).where(
            Question.knowledge_point_id == kp_id,
            Question.exam_question_id.is_not(None),
        )
    ).scalars().all()
    return {row.exam_question_id: row for row in rows}


def tag_stats(course_id: Optional[int] = None) -> Dict:
    """题库覆盖度：按考试类型统计题目数与已打标数，供演示页/命令行核对。"""
    stmt = db.select(
        ExamQuestion.exam_type,
        func.count(ExamQuestion.id),
    ).group_by(ExamQuestion.exam_type)
    rows = db.session.execute(stmt).all()

    tagged_total = db.session.execute(
        db.select(func.count(func.distinct(ExamQuestionTag.exam_question_id)))
    ).scalar() or 0

    return {
        "by_exam_type": {exam_type: int(total) for exam_type, total in rows},
        "total": sum(int(total) for _, total in rows),
        "tagged": int(tagged_total),
        "course_id": course_id,
    }


# ---------- 本地自动打标（不调用模型，纯词面匹配） ----------

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+\-]{1,}|[\u4e00-\u9fff]{2,}")


def _tokens(text: str) -> set:
    """粗粒度分词：英文按单词，中文按二元字组，够用于标签召回。"""
    text = text or ""
    tokens = {m.group(0).lower() for m in _TOKEN_RE.finditer(text) if len(m.group(0)) <= 20}
    chinese = re.findall(r"[\u4e00-\u9fff]+", text)
    for chunk in chinese:
        for i in range(len(chunk) - 1):
            tokens.add(chunk[i:i + 2])
    return tokens


def auto_tag_course(course_id: int, threshold: float = 0.15, dry_run: bool = False) -> Dict:
    """按词面重合度为课程知识点打标，作为人工标注前的冷启动。

    分数 = |题干 ∩ 知识点| / |知识点词集|，即“知识点词汇有多少出现在题干里”。
    真题题干通常远长于知识点摘要，用该口径比 Jaccard 更稳。

    分母只取「标题 + 摘要」而非全文：知识点正文动辄数百字，
    会把分数整体稀释到 0.02 量级，导致永远打不上标签。
    """
    kps = db.session.execute(
        db.select(KnowledgePoint)
        .join(Document, Document.id == KnowledgePoint.document_id)
        .where(Document.course_id == course_id, Document.deleted_at.is_(None))
    ).scalars().all()
    if not kps:
        return {"course_id": course_id, "knowledge_points": 0, "tags_created": 0}

    questions = db.session.execute(db.select(ExamQuestion)).scalars().all()
    existing = {
        (row.exam_question_id, row.knowledge_point_id)
        for row in db.session.execute(db.select(ExamQuestionTag)).scalars().all()
    }

    created = 0
    details = []
    for kp in kps:
        kp_tokens = _tokens(f"{kp.title} {kp.summary or ''}")
        if not kp_tokens:
            continue
        for item in questions:
            key = (item.id, kp.id)
            if key in existing:
                continue
            matched = kp_tokens & _tokens(item.question_text)
            overlap = len(matched)
            score = overlap / max(1, len(kp_tokens))
            if score < threshold:
                continue
            # 只重合一个泛词（如“数据”“结构”）不足以判定同一考点
            if overlap < 2 and score < 0.34:
                continue
            db.session.add(ExamQuestionTag(
                exam_question_id=item.id,
                knowledge_point_id=kp.id,
                confidence=round(min(1.0, score), 3),
                tagged_by="auto",
            ))
            existing.add(key)
            created += 1
            if len(details) < 10:
                details.append({
                    "knowledge_point_id": kp.id,
                    "exam_question_id": item.id,
                    "score": round(score, 3),
                })

    if dry_run:
        db.session.rollback()
    else:
        db.session.commit()
    return {
        "course_id": course_id,
        "knowledge_points": len(kps),
        "tags_created": created,
        "samples": details,
        "dry_run": dry_run,
    }
