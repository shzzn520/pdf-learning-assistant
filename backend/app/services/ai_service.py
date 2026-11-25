"""AI 生成服务（TechDesign 2/6，PRD 9，AGENTS 4）。

- 走 OpenAI-compatible REST API，密钥只在服务端读取环境变量。
- 提示词限定 JSON Schema；输出用 Pydantic 校验；格式错误/空内容自动重试。
- AI_MOCK=1 或未提供 key 时使用确定性 Mock，保证端到端可演示与 pytest 可测。
"""
import json
import re
from typing import Any

from ..errors import ERR_AI, ApiError
from ..schemas import AIGeneratedKnowledge, AIGeneratedQuestion

MAX_RETRY = 2


def _extract_json(text: str) -> Any:
    """从可能带 ```json 包裹的输出中提取 JSON。"""
    if not text or not text.strip():
        raise ValueError("AI 返回空内容")
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.+?)\s*```", cleaned, re.S)
    if fenced:
        cleaned = fenced.group(1)
    start, end = cleaned.find("["), cleaned.rfind("]")
    if start == -1 or end == -1:
        start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("AI 输出中未找到 JSON 结构")
    return json.loads(cleaned[start:end + 1])


def _call_model(messages: list[dict]) -> str:
    """调用 OpenAI-compatible /chat/completions；返回 content 文本。"""
    from flask import current_app
    import urllib.request

    base = current_app.config["AI_API_BASE"].rstrip("/")
    key = current_app.config["AI_API_KEY"]
    if not key:
        raise ApiError(ERR_AI, "服务端未配置 AI_API_KEY", 500)
    payload = json.dumps({
        "model": current_app.config["AI_MODEL"],
        "messages": messages,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=current_app.config["AI_TIMEOUT"]) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"]
    except Exception as exc:
        raise ApiError(ERR_AI, f"AI 服务调用失败：{type(exc).__name__}", 502) from exc


def _use_mock() -> bool:
    from flask import current_app
    return bool(current_app.config.get("AI_MOCK")) or not current_app.config.get("AI_API_KEY")


def generate_summary(text: str, title_hint: str = "") -> str:
    """生成文档/知识点摘要。"""
    if _use_mock():
        body = re.sub(r"\s+", " ", text).strip()
        return (body[:120] + "…") if len(body) > 120 else (body or title_hint or "暂无摘要")
    prompt = (
        "你是学习资料整理助手。请用中文为以下内容生成一段不超过120字的摘要，"
        "只输出 JSON：{\"summary\": \"...\"}。\n\n" + text[:6000]
    )
    for _ in range(MAX_RETRY):
        try:
            data = _extract_json(_call_model([{"role": "user", "content": prompt}]))
            summary = str(data["summary"]).strip()
            if summary:
                return summary
        except (ValueError, KeyError, TypeError, ApiError):
            continue
    raise ApiError(ERR_AI, "AI 摘要生成失败（格式错误或空内容）", 502)


def generate_knowledge(chunks: list[dict]) -> list[AIGeneratedKnowledge]:
    """把分段文本生成知识点列表；输出经 Pydantic 校验。"""
    if _use_mock():
        result = []
        for i, chunk in enumerate(chunks[:50], start=1):
            body = re.sub(r"\s+", " ", chunk["text"]).strip()
            result.append(AIGeneratedKnowledge(
                title=chunk.get("section_title") or f"知识点 {i}",
                content=body[:1500],
                summary=(body[:100] + "…") if len(body) > 100 else body,
                page_start=chunk["page_start"],
                page_end=chunk["page_end"],
                section_title=chunk.get("section_title"),
            ))
        return result

    prompt = (
        "从教材文本中提取知识点。只输出 JSON 数组，每个元素字段："
        "title,content,summary,page_start,page_end,section_title。"
        "page_start/page_end 必须与输入页码一致，不得编造。\n\n"
        + json.dumps(chunks[:20], ensure_ascii=False)[:12000]
    )
    for _ in range(MAX_RETRY):
        try:
            raw = _extract_json(_call_model([{"role": "user", "content": prompt}]))
            items = [AIGeneratedKnowledge.model_validate(x) for x in raw]
            if items:
                return items
        except (ValueError, KeyError, TypeError, ApiError, Exception):
            # Pydantic ValidationError 亦归入重试
            continue
    raise ApiError(ERR_AI, "AI 知识点生成失败（格式错误或空内容）", 502)


def generate_questions(
    knowledge: dict,
    count: int,
    difficulty: str,
    types: list[str],
) -> list[AIGeneratedQuestion]:
    """按知识点生成题目；严格校验题型/选项/答案/解析与页码。"""
    if _use_mock():
        return [_mock_question(knowledge, i, t, difficulty) for i, t in enumerate(_spread_types(types, count), start=1)]

    schema_hint = (
        "只输出 JSON 数组，每个元素严格为："
        '{"question_type":"single|multiple|boolean|fill","difficulty":"easy|medium|hard",'
        '"question_text":"题干","options":["A...","B..."],"answer_text":"答案",'
        '"explanation":"解析","page_start":1,"page_end":2}。'
        "单选题答案必须是 options 中的一项；多选题 answer_text 用逗号分隔的选项字母；"
        "判断题 answer_text 为 true 或 false；填空题 answer_text 为参考答案；"
        "options 对判断题/填空题可为 null。page 必须与给定知识点一致，不得编造。"
    )
    prompt = (
        schema_hint + "\n知识点：" + json.dumps(knowledge, ensure_ascii=False)[:4000]
        + f"\n请生成 {count} 道题，难度 {difficulty}，题型限定 {types}。"
    )
    for _ in range(MAX_RETRY):
        try:
            raw = _extract_json(_call_model([{"role": "user", "content": prompt}]))
            items = [AIGeneratedQuestion.model_validate(x) for x in raw][:count]
            items = [q for q in items if q.question_type in types]
            if items:
                return items
        except Exception:
            continue
    raise ApiError(ERR_AI, "AI 出题失败（格式错误或空内容）", 502)


def answer_question(question: str, context: str, sources: list[dict]) -> dict:
    """知识点/全文提问；返回答案与页码来源。"""
    if _use_mock():
        brief = re.sub(r"\s+", " ", context).strip()[:160] or "该知识点"
        return {"answer": f"根据资料：{brief}。（针对问题：{question}）", "sources": sources[:5]}

    prompt = (
        "你是学习助教，仅依据给定资料回答问题，尽量引用页码。"
        "只输出 JSON：{\"answer\":\"...\",\"sources\":[{\"page_start\":1,\"page_end\":2}]}。"
        f"\n资料：{context[:6000]}\n问题：{question}"
    )
    for _ in range(MAX_RETRY):
        try:
            data = _extract_json(_call_model([{"role": "user", "content": prompt}]))
            answer = str(data["answer"]).strip()
            if answer:
                src = data.get("sources") or sources[:5]
                cleaned = []
                for s in src:
                    ps, pe = int(s.get("page_start", 0)), int(s.get("page_end", 0))
                    if ps > 0:
                        cleaned.append({"page_start": ps, "page_end": pe or ps})
                return {"answer": answer, "sources": cleaned}
        except Exception:
            continue
    raise ApiError(ERR_AI, "AI 问答失败（格式错误或空内容）", 502)


def _spread_types(types: list[str], count: int) -> list[str]:
    return [types[i % len(types)] for i in range(count)]


def _mock_question(knowledge: dict, idx: int, qtype: str, difficulty: str) -> AIGeneratedQuestion:
    title = knowledge.get("title") or "该知识点"
    ps, pe = knowledge.get("page_start"), knowledge.get("page_end")
    base = {"difficulty": difficulty, "explanation": f"依据资料《{title}》第 {ps}-{pe} 页。",
            "page_start": ps, "page_end": pe}
    if qtype == "single":
        return AIGeneratedQuestion(
            question_type="single", question_text=f"关于「{title}」，以下哪项正确？（题 {idx}）",
            options=["选项 A 正确", "选项 B", "选项 C", "选项 D"], answer_text="选项 A 正确", **base)
    if qtype == "multiple":
        return AIGeneratedQuestion(
            question_type="multiple", question_text=f"关于「{title}」，哪些说法正确？（题 {idx}）",
            options=["A 正确", "B 正确", "C 错误", "D 错误"], answer_text="A 正确,B 正确", **base)
    if qtype == "boolean":
        return AIGeneratedQuestion(
            question_type="boolean", question_text=f"「{title}」出自资料第 {ps} 页。（题 {idx}）",
            options=None, answer_text="true", **base)
    return AIGeneratedQuestion(
        question_type="fill", question_text=f"请填写与「{title}」相关的关键词。（题 {idx}）",
        options=None, answer_text=title, **base)
