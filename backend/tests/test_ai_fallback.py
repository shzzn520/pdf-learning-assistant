"""AI 运行时降级测试：真实模型失败时回退 Mock，且响应带 degraded 标记。"""

from types import SimpleNamespace

import pytest

from app.errors import BizError, ErrorCode
from app.services import ai_service
from conftest import make_pdf, upload_pdf

API = "/api/v1"


def _fake_kp():
    """构造一个未入库的知识点对象，供出题/问答直接调用服务层。"""
    return SimpleNamespace(
        title="缓存一致性",
        content="缓存一致性用于保证多个副本的数据一致，常见策略包括写直达与写回。",
        summary="保证多副本数据一致的机制",
        page_start=1,
        page_end=1,
    )


def _model_down(*_args, **_kwargs):
    """模拟真实模型调用失败。"""
    raise BizError(ErrorCode.AI_FAILED, "模型服务不可用", 502)


def test_extract_knowledge_falls_back_to_mock(app, monkeypatch):
    """模型抽取失败时返回本地切分的知识点，不中断上传主链路。"""
    app.config["AI_MODE"] = "openai"
    monkeypatch.setattr(ai_service, "_chat", _model_down)
    with app.test_request_context():
        items = ai_service.extract_knowledge([
            "缓存一致性保证副本数据一致。写直达和写回是常见策略。",
        ])
        from flask import g

        assert items and items[0]["title"]
        assert getattr(g, "ai_degraded", False) is True


def test_generate_questions_falls_back_to_mock(app, monkeypatch):
    """模型返回非法内容时，出题链路同样回退 Mock 并通过输出校验。"""
    app.config["AI_MODE"] = "openai"
    monkeypatch.setattr(ai_service, "_chat", lambda _messages: "not a json array")
    with app.test_request_context():
        rows = ai_service.generate_questions(
            _fake_kp(), 3, "medium", ["single", "boolean"]
        )
        assert len(rows) == 3
        assert all(row["answer_text"] for row in rows)


def test_answer_and_tutor_fall_back_to_mock(app, monkeypatch):
    """问答与苏格拉底辅导降级后仍返回带来源的回答。"""
    app.config["AI_MODE"] = "openai"
    monkeypatch.setattr(ai_service, "_chat", _model_down)
    with app.test_request_context():
        answer, sources = ai_service.answer_question(_fake_kp(), "什么是缓存一致性？")
        assert answer and sources == [{"page_start": 1, "page_end": 1}]
        tutor = ai_service.socratic_reply(_fake_kp(), [], "我不太理解")
        assert "先不直接给结论" in tutor


def test_fallback_can_be_disabled(app, monkeypatch):
    """关闭降级开关后保持原有失败行为，便于压测暴露真实故障。"""
    app.config["AI_MODE"] = "openai"
    app.config["AI_FALLBACK_TO_MOCK"] = False
    monkeypatch.setattr(ai_service, "_chat", _model_down)
    with app.test_request_context(), pytest.raises(BizError) as exc:
        ai_service.extract_knowledge(["缓存一致性保证副本数据一致。"])
    assert exc.value.code == ErrorCode.AI_FAILED


def test_api_response_marks_degraded(client, auth, app, monkeypatch):
    """接口层：降级成功后响应体带 degraded=true，且题目可正常生成。"""
    course = client.post(
        f"{API}/courses", json={"name": "降级演示"}, headers=auth
    ).get_json()["data"]
    uploaded = upload_pdf(
        client, auth, course["id"],
        make_pdf(["缓存一致性保证副本数据一致。写回策略延迟写入主存。"]),
    ).get_json()["data"]
    kp = client.get(
        f"{API}/documents/{uploaded['document_id']}/knowledge", headers=auth
    ).get_json()["data"][0]

    app.config["AI_MODE"] = "openai"
    monkeypatch.setattr(ai_service, "_chat", _model_down)
    body = client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 2, "difficulty": "easy",
              "types": ["single"]},
        headers=auth,
    ).get_json()
    assert body["code"] == 0
    assert body["degraded"] is True
    assert len(body["data"]["questions"]) == 2
