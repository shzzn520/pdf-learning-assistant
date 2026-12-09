"""文档范围检索、引用、权限与离线评测回归。"""

import json
from io import BytesIO
from pathlib import Path

import pytest

from app.extensions import db
from app.errors import BizError, ErrorCode
from app.models import Course, Document, KnowledgePoint, User
from app.services import ai_service, retrieval_service

API = "/api/v1"
EVAL_CASES = Path(__file__).resolve().parents[1] / "evals" / "document_qa_cases.json"


def _document_with_eval_sources(auth):
    user = db.session.execute(db.select(User)).scalars().first()
    course = Course(user_id=user.id, name="检索评测")
    db.session.add(course)
    db.session.flush()
    doc = Document(
        course_id=course.id,
        filename="合成课程资料.txt",
        file_path="",
        file_size=0,
        file_format="text",
        status=Document.STATUS_PARSED,
        page_count=3,
    )
    db.session.add(doc)
    db.session.flush()

    payload = json.loads(EVAL_CASES.read_text(encoding="utf-8"))
    sources = payload["cases"][0]["sources"]
    points = {}
    for index, source in enumerate(sources, start=1):
        point = KnowledgePoint(
            document_id=doc.id,
            title=source["title"],
            content=source["content"],
            summary=source["content"],
            page_start=index,
            page_end=index,
            section_title=f"第 {index} 段",
        )
        db.session.add(point)
        points[source["id"]] = point
    db.session.commit()
    return doc.id, points


def test_document_ask_returns_retrieved_citations(client, auth):
    document_id, points = _document_with_eval_sources(auth)
    payload = json.loads(EVAL_CASES.read_text(encoding="utf-8"))

    for case in payload["cases"]:
        response = client.post(
            f"{API}/documents/{document_id}/ask",
            json={"question": case["query"]},
            headers=auth,
        )
        body = response.get_json()
        assert response.status_code == 200, body
        assert body["data"]["answer"]
        source = body["data"]["sources"][0]
        assert source["knowledge_point_id"] == points[case["expected_source"]].id
        assert source["page_start"] == points[case["expected_source"]].page_start
        assert source["excerpt"]
        assert body["data"]["retrieval_mode"] == "keyword"


def test_document_ask_reports_no_evidence_and_checks_ownership(client, auth, other_auth):
    document_id, _ = _document_with_eval_sources(auth)
    missing = client.post(
        f"{API}/documents/{document_id}/ask",
        json={"question": "量子纠缠与宇宙膨胀有什么关系？"},
        headers=auth,
    ).get_json()["data"]
    assert missing["sources"] == []
    assert "无法可靠回答" in missing["answer"]

    forbidden = client.post(
        f"{API}/documents/{document_id}/ask",
        json={"question": "缓存写回何时更新主存？"},
        headers=other_auth,
    )
    assert forbidden.status_code == 403


def test_hybrid_search_uses_optional_embedding_service(app, auth, monkeypatch):
    document_id, points = _document_with_eval_sources(auth)
    app.config["EMBEDDING_MODEL"] = "test-embedding-model"

    def fake_embeddings(texts):
        return [
            [1.0, 0.0] if index == 0 or "死锁" in text else [0.0, 1.0]
            for index, text in enumerate(texts)
        ]

    monkeypatch.setattr(ai_service, "embed_texts", fake_embeddings)
    result = retrieval_service.search_document(document_id, 1, "资源依赖环", limit=3)
    assert result["retrieval_mode"] == "hybrid"
    assert result["matches"][0]["knowledge_point_id"] == points["deadlock"].id


def test_embedding_failure_falls_back_to_keyword_search(
    app, client, auth, monkeypatch
):
    document_id, _ = _document_with_eval_sources(auth)
    app.config["EMBEDDING_MODEL"] = "test-embedding-model"

    def failed_embeddings(_texts):
        raise BizError(ErrorCode.AI_FAILED, "test embedding failure", 502)

    monkeypatch.setattr(ai_service, "embed_texts", failed_embeddings)
    response = client.post(
        f"{API}/documents/{document_id}/ask",
        json={"question": "缓存写回在什么时候把数据写入主存？"},
        headers=auth,
    )
    body = response.get_json()
    assert response.status_code == 200
    assert body["data"]["retrieval_mode"] == "keyword"
    assert body["data"]["sources"]
    assert body["degraded"] is True


def test_embedding_rejects_malformed_provider_rows(app, monkeypatch):
    app.config.update(
        EMBEDDING_MODEL="test-embedding-model",
        EMBEDDING_API_KEY="test-key",
        EMBEDDING_BASE_URL="https://embeddings.example/v1",
    )
    monkeypatch.setattr(
        ai_service.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: BytesIO(b'{"data":[null]}'),
    )
    with app.app_context(), pytest.raises(BizError, match="无效条目"):
        ai_service.embed_texts(["合成查询"])
