"""答题判分（已确认规则）。

- 单选：去空白后精确比对（选项文本或字母 A/B/C/D 均与 answer_text 比对）。
- 多选：答案按逗号拆分为集合后排序比对（顺序无关），如 "A,C" 等价 "C,A"。
- 填空：去所有空白 + 忽略大小写后精确比对。
- 判断：true/false（兼容中文「正确/错误」）。
"""
import re


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).strip()


def _split_multi(s: str) -> list[str]:
    parts = re.split(r"[,，、;；]", str(s or ""))
    return sorted({_norm(p) for p in parts if _norm(p)})


def grade(question_type: str, answer_text: str, user_answer: str) -> bool:
    if question_type == "single":
        return _norm(user_answer) == _norm(answer_text)
    if question_type == "multiple":
        return _split_multi(user_answer) == _split_multi(answer_text)
    if question_type == "fill":
        return _norm(user_answer).casefold() == _norm(answer_text).casefold()
    if question_type == "boolean":
        u = _norm(user_answer).casefold()
        a = _norm(answer_text).casefold()
        truthy = {"true", "1", "正确", "对", "yes", "y"}
        falsy = {"false", "0", "错误", "错", "no", "n"}
        if a in truthy and u in truthy:
            return True
        if a in falsy and u in falsy:
            return True
        return u == a
    return False
