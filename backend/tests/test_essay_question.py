"""简答题链路测试：生成、校验、判分（关键词兜底 + 语义等价）。"""

from app.services import ai_service, grading_service


class FakeKp:
    """最小知识点对象，供本地 Mock 出题使用。"""

    id = 1
    title = "缓存一致性"
    content = "缓存一致性要求多个副本对外表现一致。写传播策略决定了更新如何扩散。"
    page_start = 3
    page_end = 4


def test_generate_essay_question(app):
    """Mock 出题：essay 题型可独立生成，答案为要点文本且无选项。"""
    rows = ai_service.generate_questions(
        FakeKp(), 1, "medium", ["essay"]
    )
    assert len(rows) == 1
    row = rows[0]
    assert row["question_type"] == "essay"
    assert row["options"] == []
    assert row["answer_text"]


def test_essay_judge_keyword_fallback(app, monkeypatch):
    """模型不可用时：命中要点关键词判对，完全无关判错。"""
    from app.services import ai_service

    app.config["ESSAY_SEMANTIC_JUDGE"] = True

    def boom(_messages):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(ai_service, "_chat", boom)
    q = _essay_question("缓存一致性要求多个副本对外表现一致")
    assert grading_service.judge(q, "多个副本对外表现一致") is True
    assert grading_service.judge(q, "完全无关的答案") is False


def test_essay_judge_semantic(app, monkeypatch):
    """语义判分：关键词命中后由模型裁定等价。"""
    from app.services import ai_service

    app.config["ESSAY_SEMANTIC_JUDGE"] = True
    monkeypatch.setattr(
        ai_service, "_chat", lambda _messages: '{"equivalent": true}'
    )
    q = _essay_question("写传播策略决定更新如何扩散")
    assert grading_service.judge(q, "更新的扩散方式由写传播决定") is True


def test_essay_judge_disabled_semantic(app):
    """关闭语义判分时：关键词覆盖度达标即判对。"""
    app.config["ESSAY_SEMANTIC_JUDGE"] = False
    q = _essay_question("缓存一致性要求多个副本对外表现一致")
    assert grading_service.judge(q, "多个副本对外表现一致") is True


def _essay_question(answer: str):
    """构造简答题干对象。"""
    class Q:
        question_type = "essay"
        options = []
        answer_text = answer
        question_text = "简述核心要点"

    return Q()
