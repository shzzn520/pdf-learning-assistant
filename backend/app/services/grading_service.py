"""判分服务：四种题型各自一套比对规则（档案「判分规则」决策）。

- 单选：精确比对（支持传字母 A 或选项全文）
- 多选：排序后比对集合
- 填空：去空白 + 忽略大小写精确比对
- 判断：正确/错误归一化后比对
"""

import re
from typing import List

_TRUE_WORDS = {"正确", "对", "是", "true", "t", "1", "yes"}
_FALSE_WORDS = {"错误", "错", "否", "false", "f", "0", "no"}
_PUNCT_RE = re.compile(r"[\s，,。.；;：:、\"'“”‘’()（）\[\]【】!！?？-]")


def _norm(text) -> str:
    """统一大小写与标点，用于宽松比对。"""
    return _PUNCT_RE.sub("", str(text or "")).lower()


def _norm_keep_space(text) -> str:
    """仅压缩空白，用于需要保留词边界的比对。"""
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _letters_of(answer: str, options: List[str]) -> List[str]:
    """把答案解析为字母集合。

    需要兼容四种前端可能提交的形态：
    - 字母："A"
    - 字母组："A,C"
    - 选项原文："第一章 二叉树的遍历"
    - 本接口自己下发的展示文本："A. 第一章 二叉树的遍历" / "A. 甲；B. 乙"

    最后一种最容易被忽略，但 `correct_answer_text` 就是这种格式，
    前端把它原样回传时必须判对，否则「标准答案提交即判错」。
    """
    text = str(answer or "").strip()
    if not text:
        return []

    # 1) 整串就是某个选项原文
    if text in options:
        return ["ABCDEFGH"[options.index(text)]]

    # 2) 字母前缀形态："A. 文本"、"A、文本"、"A: 文本"，多段用 ；;、 分隔
    parts = [p for p in re.split(r"[；;]", text) if p.strip()]
    prefix_re = re.compile(r"^([A-H])\s*[.、:：．)）]\s*")
    if parts and all(prefix_re.match(p.strip()) for p in parts):
        return sorted({prefix_re.match(p.strip()).group(1) for p in parts}, key="ABCDEFGH".index)

    # 3) 裸字母或逗号分隔字母
    tokens = [t for t in re.split(r"[,，\s]+", text) if t]
    letters = []
    for token in tokens:
        if len(token) == 1 and token.upper() in "ABCDEFGH":
            letters.append(token.upper())
        elif token in options:
            letters.append("ABCDEFGH"[options.index(token)])
    return sorted(set(letters), key="ABCDEFGH".index)


def _option_text(letter: str, options: List[str]) -> str:
    """字母 → 选项文本。"""
    idx = "ABCDEFGH".index(letter)
    return options[idx] if idx < len(options) else ""


def judge(question, user_answer: str) -> bool:
    """返回本次作答是否正确。"""
    qtype = question.question_type
    options = question.options or []
    correct = str(question.answer_text or "")

    if qtype == "single":
        return _judge_single(correct, user_answer, options)
    if qtype == "multiple":
        return _judge_multiple(correct, user_answer, options)
    if qtype == "boolean":
        return _judge_boolean(correct, user_answer)
    return _norm(correct) == _norm(user_answer)      # fill


def _judge_single(correct: str, user_answer: str, options: List[str]) -> bool:
    """单选：字母与文本双向兼容。"""
    user_letters = _letters_of(user_answer, options)
    correct_letters = _letters_of(correct, options)
    if user_letters and correct_letters:
        return user_letters[0] == correct_letters[0]
    # 退化为文本比对
    return _norm(correct) == _norm(user_answer)


def _judge_multiple(correct: str, user_answer: str, options: List[str]) -> bool:
    """多选：集合相等才算对，顺序无关。"""
    user_set = set(_letters_of(user_answer, options))
    correct_set = set(_letters_of(correct, options))
    if user_set and correct_set:
        return user_set == correct_set
    return _norm(correct) == _norm(user_answer)


def _judge_boolean(correct: str, user_answer: str) -> bool:
    """判断：先归一到 True/False 再比较。"""
    def to_bool(value: str):
        lowered = str(value or "").strip().lower()
        if lowered in _TRUE_WORDS:
            return True
        if lowered in _FALSE_WORDS:
            return False
        return None

    expected = to_bool(correct)
    actual = to_bool(user_answer)
    if expected is None or actual is None:
        return _norm(correct) == _norm(user_answer)
    return expected == actual


def correct_answer_text(question) -> str:
    """返回给前端展示的正确答案：单选/多选转成选项全文更易读。"""
    correct = str(question.answer_text or "")
    options = question.options or []
    if question.question_type in ("single", "multiple") and options:
        letters = _letters_of(correct, options)
        if letters:
            return "；".join(f"{l}. {_option_text(l, options)}" for l in letters)
    return correct
