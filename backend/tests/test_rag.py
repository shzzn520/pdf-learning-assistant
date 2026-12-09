"""RAG 检索与引用校验测试：验证「检索召回 → 强制引用 → 逐字校验」三道闸门。"""

from types import SimpleNamespace

import pytest

from app.errors import BizError, ErrorCode
from app.services import ai_service, rag_service

API = "/api/v1"


def _kp(content: str, title: str = "缓存一致性", page_start: int = 2, page_end: int = 3):
    """构造一个未入库的知识点对象。"""
    return SimpleNamespace(
        id=1,
        title=title,
        content=content,
        summary="",
        page_start=page_start,
        page_end=page_end,
    )


# ---------------------------- 切词与片段 ---------------------------- #

def test_tokenize_splits_chinese_bigrams_and_latin_words():
    """中文取二元组、英文取整词，不依赖分词器。"""
    tokens = rag_service.tokenize("缓存一致性与 LRU 算法")
    assert "缓存" in tokens
    assert "一致" in tokens
    assert "lru" in tokens
    # 长度不足 2 的中文片段整体保留，避免丢失单字术语
    assert rag_service.tokenize("钠") == ["钠"]


def test_split_chunks_prefers_sentence_boundary():
    """片段优先在句末断开，且不超过指定长度。"""
    text = "第一句话内容比较短。第二句话内容也比较短。第三句话同样很短。"
    chunks = rag_service.split_chunks(text, size=20)
    assert chunks
    assert all(len(chunk) <= 22 for chunk in chunks)
    assert all(chunk.endswith("。") for chunk in chunks)


def test_build_chunks_uses_knowledge_point_page_range():
    """页码不做比例估算，统一取知识点自身页码范围，避免编造出处。"""
    chunks = rag_service.build_chunks([_kp("内容一。内容二。", page_start=5, page_end=7)])
    assert chunks and all(chunk.page_start == 5 and chunk.page_end == 7 for chunk in chunks)


# ---------------------------- BM25 召回 ---------------------------- #

def test_retrieve_ranks_relevant_chunk_first():
    """查询命中的片段应排在无关片段之前。"""
    kp = _kp(
        "缓存一致性用于保证多个副本的数据一致，常见策略包括写直达与写回。"
        "数据库索引可以加速查询。操作系统负责进程调度与内存管理。"
    )
    chunks = rag_service.build_chunks([kp], size=40)
    hits = rag_service.retrieve(chunks, "缓存一致性用什么策略", top_k=3)
    assert hits
    assert "缓存" in hits[0].text
    assert hits[0].score > 0


def test_retrieve_returns_empty_when_no_token_overlap():
    """查询与正文零重合时返回空列表，不把无关片段当作证据。"""
    chunks = rag_service.build_chunks([_kp("缓存一致性用于保证副本数据一致。")])
    assert rag_service.retrieve(chunks, "量子纠缠与超导材料", top_k=3) == []


# ---------------------------- 引用校验 ---------------------------- #

def test_quote_is_grounded_ignores_punctuation_and_spaces():
    """引用比对忽略标点与空白，避免模型改写标点被误判为编造。"""
    evidence = "[E1]（第2-3页）缓存一致性用于保证多个副本的数据一致。"
    assert rag_service.quote_is_grounded("缓存一致性用于保证多个副本的数据一致", evidence)
    assert rag_service.quote_is_grounded("缓存一致性，用于保证多个副本 的数据一致。", evidence)


def test_quote_is_grounded_rejects_fabricated_text():
    """原文没有的内容必须判为不成立。"""
    evidence = "[E1]（第2-3页）缓存一致性用于保证多个副本的数据一致。"
    assert not rag_service.quote_is_grounded("缓存一致性依赖 Raft 协议实现强一致", evidence)
    # 过短的引用不算有效依据
    assert not rag_service.quote_is_grounded("缓存", evidence)


def test_collect_sources_dedupes_pages():
    """来源按页码去重，且不超过上限。"""
    chunks = [
        rag_service.Chunk(text="a", page_start=2, page_end=3),
        rag_service.Chunk(text="b", page_start=2, page_end=3),
        rag_service.Chunk(text="c", page_start=5, page_end=6),
    ]
    sources = rag_service.collect_sources(chunks, limit=3)
    assert sources == [{"page_start": 2, "page_end": 3}, {"page_start": 5, "page_end": 6}]


# ---------------------------- 接入出题链路 ---------------------------- #

def _chat_returning(payload_text: str):
    """构造一个固定返回指定文本的假模型通道。"""
    return lambda _messages: payload_text


def test_questions_without_grounded_quote_are_dropped(app, monkeypatch):
    """模型给出的引用在原文中找不到 → 该题被丢弃，用原文题补齐数量。"""
    app.config["AI_MODE"] = "workbuddy"
    app.config["RAG_ENABLED"] = True
    kp = _kp("缓存一致性用于保证多个副本的数据一致，常见策略包括写直达与写回。")

    # 第一道题的引用真实存在，第二道题引用的是编造内容
    payload = (
        '[{"question_type":"single","difficulty":"medium",'
        '"question_text":"下列哪项属于缓存一致性策略？",'
        '"options":["写直达","随机置换","进程调度","页面置换"],'
        '"answer_text":"A","explanation":"原文提到写直达",'
        '"evidence_quote":"常见策略包括写直达与写回"},'
        '{"question_type":"single","difficulty":"medium",'
        '"question_text":"缓存一致性依赖什么协议？",'
        '"options":["Raft","写直达","写回","索引"],'
        '"answer_text":"A","explanation":"依赖 Raft",'
        '"evidence_quote":"缓存一致性依赖 Raft 协议实现强一致"}]'
    )
    monkeypatch.setattr(ai_service, "_chat", _chat_returning(payload))

    with app.test_request_context():
        rows = ai_service.generate_questions(kp, 2, "medium", ["single"])

    assert len(rows) == 2, "数量承诺不能缩水"
    texts = [row["question_text"] for row in rows]
    assert not any("Raft" in text for text in texts), "编造的题目必须被丢弃"
    # 补齐的兜底题由原文句子构造，同样有依据
    assert any("缓存一致性" in text for text in texts)


def test_all_questions_fabricated_triggers_fallback(app, monkeypatch):
    """整批题都引不出原文时，抛出 AI_FAILED 让上层回退 Mock。"""
    app.config["AI_MODE"] = "workbuddy"
    app.config["RAG_ENABLED"] = True
    kp = _kp("缓存一致性用于保证多个副本的数据一致。")
    payload = (
        '[{"question_type":"single","difficulty":"medium",'
        '"question_text":"缓存一致性由哪篇论文提出？",'
        '"options":["A 论文","B 论文"],"answer_text":"A",'
        '"explanation":"论文提出","evidence_quote":"该结论由 1998 年图灵奖得主提出"}]'
    )
    app.config["AI_FALLBACK_TO_MOCK"] = False
    monkeypatch.setattr(ai_service, "_chat", _chat_returning(payload))

    with app.test_request_context():
        with pytest.raises(BizError) as exc:
            ai_service.generate_questions(kp, 1, "medium", ["single"])
    assert exc.value.code == ErrorCode.AI_FAILED


def test_rag_disabled_keeps_legacy_behavior(app, monkeypatch):
    """关闭 RAG 后退回整段正文，不要求引用。"""
    app.config["AI_MODE"] = "workbuddy"
    app.config["RAG_ENABLED"] = False
    kp = _kp("缓存一致性用于保证多个副本的数据一致。")
    payload = (
        '[{"question_type":"single","difficulty":"medium",'
        '"question_text":"关于缓存一致性，下列哪项正确？",'
        '"options":["保证副本一致","与主题无关"],"answer_text":"A",'
        '"explanation":"原文要点"}]'
    )
    monkeypatch.setattr(ai_service, "_chat", _chat_returning(payload))

    with app.test_request_context():
        rows = ai_service.generate_questions(kp, 1, "medium", ["single"])
    assert len(rows) == 1
    assert rows[0]["answer_text"] == "A"


# ---------------------------- 接入问答链路 ---------------------------- #

def test_answer_question_returns_sources_from_retrieved_chunks(app, monkeypatch):
    """问答的来源页码来自召回片段，与证据同源。"""
    app.config["AI_MODE"] = "workbuddy"
    app.config["RAG_ENABLED"] = True
    kp = _kp("缓存一致性用于保证多个副本的数据一致，常见策略包括写直达与写回。",
             page_start=4, page_end=6)
    monkeypatch.setattr(
        ai_service, "_chat",
        _chat_returning("缓存一致性的常见策略是写直达与写回。依据：E1"),
    )

    with app.test_request_context():
        answer, sources = ai_service.answer_question(kp, "缓存一致性有哪些策略？")

    assert "写直达" in answer
    assert sources and sources[0] == {"page_start": 4, "page_end": 6}


def test_answer_question_prompt_contains_evidence_block(app, monkeypatch):
    """启用 RAG 后，prompt 里必须出现带编号的证据块，而不是整段正文。"""
    app.config["AI_MODE"] = "workbuddy"
    app.config["RAG_ENABLED"] = True
    kp = _kp("缓存一致性用于保证多个副本的数据一致，常见策略包括写直达与写回。")
    captured = {}

    def _capture(messages):
        captured["content"] = messages[-1]["content"]
        return "依据 E1，策略是写直达与写回。"

    monkeypatch.setattr(ai_service, "_chat", _capture)
    with app.test_request_context():
        ai_service.answer_question(kp, "缓存一致性有哪些策略？")

    assert "[E1]" in captured["content"]
    assert "原文证据" in captured["content"]
