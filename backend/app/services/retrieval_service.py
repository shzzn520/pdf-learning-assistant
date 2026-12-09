"""文档范围检索：关键词匹配为基础，可选 OpenAI-compatible 向量增强。"""

import math
import re
from collections import Counter

from flask import current_app

from ..degrade import mark_degraded
from ..errors import BizError
from ..extensions import db
from ..models import KnowledgeEmbedding, KnowledgePoint
from . import ai_service
from .document_service import get_owned_document

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+", re.IGNORECASE)
_UNIT_BY_FORMAT = {
    "pdf": "页",
    "docx": "节",
    "md": "节",
    "text": "段",
    "image": "图",
}


def _tokens(text: str) -> set:
    """提取英文词与中文二元字片段，避免依赖外部分词服务。"""
    result = set()
    for token in _TOKEN_RE.findall((text or "").lower()):
        if "\u4e00" <= token[0] <= "\u9fff":
            if len(token) == 1:
                result.add(token)
            else:
                result.update(token[index:index + 2] for index in range(len(token) - 1))
        else:
            result.add(token)
    return result


def lexical_score(query: str, text: str) -> float:
    """返回 0~1 的查询覆盖分，便于离线评测和无向量时稳定降级。"""
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0
    content_tokens = _tokens(text)
    matched = len(query_tokens & content_tokens)
    if not matched:
        return 0.0
    coverage = matched / len(query_tokens)
    density = matched / math.sqrt(len(query_tokens) * max(1, len(content_tokens)))
    return 0.8 * coverage + 0.2 * density


def _cosine(left: list, right: list) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def _vector_scores(query: str, points: list) -> dict:
    """按配置懒生成缺失向量；向量服务不可用时记录降级并回到关键词检索。"""
    model = (current_app.config.get("EMBEDDING_MODEL") or "").strip()
    if not model:
        return {}

    point_ids = [point.id for point in points]
    saved = {
        row.knowledge_point_id: row
        for row in db.session.execute(
            db.select(KnowledgeEmbedding).where(
                KnowledgeEmbedding.knowledge_point_id.in_(point_ids)
            )
        ).scalars().all()
    }
    missing = [point for point in points if (
        point.id not in saved or saved[point.id].model != model
    )]

    try:
        texts = [query] + [
            f"{point.title}\n{point.summary or ''}\n{point.content}"
            for point in missing
        ]
        vectors = ai_service.embed_texts(texts)
        if not vectors:
            return {}
        query_vector = vectors[0]
        for point, vector in zip(missing, vectors[1:]):
            row = saved.get(point.id)
            if row is None:
                row = KnowledgeEmbedding(knowledge_point_id=point.id, model=model, vector=vector)
                db.session.add(row)
            else:
                row.model = model
                row.vector = vector
        if missing:
            db.session.commit()
        return {
            point.id: _cosine(query_vector, saved[point.id].vector)
            if point.id in saved and point not in missing else None
            for point in points
        } | {
            point.id: _cosine(query_vector, vector)
            for point, vector in zip(missing, vectors[1:])
        }
    except BizError as exc:
        db.session.rollback()
        current_app.logger.warning("向量检索降级为关键词检索：%s", exc.message)
        mark_degraded()
        return {}


def search_document(document_id: int, user_id: int, query: str, limit: int = 4) -> dict:
    """检索单份文档并返回带原文定位信息的候选片段。"""
    doc = get_owned_document(document_id, user_id)
    points = db.session.execute(
        db.select(KnowledgePoint)
        .where(KnowledgePoint.document_id == doc.id)
        .order_by(KnowledgePoint.page_start.asc(), KnowledgePoint.id.asc())
    ).scalars().all()
    if not points:
        return {"matches": [], "retrieval_mode": "keyword"}

    lexical = {
        point.id: lexical_score(
            query, f"{point.title}\n{point.summary or ''}\n{point.content}"
        )
        for point in points
    }
    vector = _vector_scores(query, points)
    mode = "hybrid" if vector else "keyword"
    max_lexical = max(lexical.values(), default=0.0)
    unit = _UNIT_BY_FORMAT.get(doc.file_format, "页")
    candidates = []

    for point in points:
        lexical_normalized = lexical[point.id] / max_lexical if max_lexical else 0.0
        if point.id in vector and vector[point.id] is not None:
            score = 0.65 * vector[point.id] + 0.35 * lexical_normalized
            relevant = vector[point.id] >= 0.25 or lexical[point.id] > 0
        else:
            score = lexical_normalized
            relevant = lexical[point.id] > 0
        if not relevant:
            continue
        source_label = (
            f"第 {point.page_start} {unit}"
            if point.page_start == point.page_end
            else f"第 {point.page_start}-{point.page_end} {unit}"
        )
        if point.section_title and point.section_title not in source_label:
            source_label = f"{source_label} · {point.section_title}"
        candidates.append({
            "knowledge_point_id": point.id,
            "title": point.title,
            "summary": point.summary or "",
            "content": point.content,
            "page_start": point.page_start,
            "page_end": point.page_end,
            "section_title": point.section_title,
            "source_label": source_label,
            "score": round(score, 4),
        })

    candidates.sort(key=lambda item: (-item["score"], item["page_start"], item["knowledge_point_id"]))
    return {"matches": candidates[:max(1, min(int(limit), 8))], "retrieval_mode": mode}


def ask_document(document_id: int, user_id: int, question: str) -> dict:
    """文档范围提问：先检索，再回答；来源只取自真实知识点记录。"""
    result = search_document(document_id, user_id, question)
    matches = result["matches"]
    answer = ai_service.answer_document_question(question, matches)
    sources = [{
        "knowledge_point_id": item["knowledge_point_id"],
        "title": item["title"],
        "page_start": item["page_start"],
        "page_end": item["page_end"],
        "section_title": item["section_title"],
        "source_label": item["source_label"],
        "excerpt": (item["content"] or "")[:320],
        "score": item["score"],
    } for item in matches]
    return {
        "answer": answer,
        "sources": sources,
        "retrieval_mode": result["retrieval_mode"],
    }
