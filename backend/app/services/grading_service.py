"""判分服务：五种题型各自一套比对规则（档案「判分规则」决策）。

- 单选：精确比对（支持传字母 A 或选项全文）
- 多选：排序后比对集合
- 填空：归一化 + 别名表 + 可选 AI 语义等价判定
- 判断：正确/错误归一化后比对
- 简答：语义等价判定（默认开启），模型不可用时按关键词覆盖度兜底
"""

import re
import unicodedata
from typing import List

from flask import current_app, has_app_context

_TRUE_WORDS = {"正确", "对", "是", "true", "t", "1", "yes"}
_FALSE_WORDS = {"错误", "错", "否", "false", "f", "0", "no"}
_PUNCT_RE = re.compile(r"[\s，,。.；;：:、\"'“”‘’()（）\[\]【】!！?？-]")


# 语义等价别名表：处理「微软/Microsoft」「北京/北京市」这类常见中英与后缀差异。
# 键与值都需经过 _norm 归一化后使用，新增别名无需改动判分主流程。
_ALIASES = {
    "微软": "microsoft",
    "北京市": "北京",
    "中华人民共和国": "中国",
    "人工智能": "ai",
}

# 单位别名：去掉空格后仍可能因书写方式不同而不等，如 5kg / 5千克
_UNIT_ALIASES = (("千克", "kg"), ("公里", "km"), ("米每秒", "ms"))


def _apply_alias(text: str) -> str:
    """把已知别名与单位统一到同一写法，仅用于填空判分。"""
    for src, dst in _ALIASES.items():
        if text == _norm(src):
            return _norm(dst)
    for src, dst in _UNIT_ALIASES:
        text = text.replace(_norm(src), _norm(dst))
    return text


def _norm(text) -> str:
    """全半角/大小写/标点归一化，用于宽松比对。"""
    value = unicodedata.normalize("NFKC", str(text or ""))
    return _PUNCT_RE.sub("", value).lower()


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


def _fill_equal(correct: str, user_answer: str, question) -> bool:
    """填空判分：精确归一化 → 别名 → 可选 AI 语义等价。"""
    expected = _apply_alias(_norm(correct))
    actual = _apply_alias(_norm(user_answer))
    if expected and expected == actual:
        return True
    # 默认关闭 AI 语义判分：按需开启且仅在精确失配时调用，控制延迟与成本
    if not (has_app_context() and current_app.config.get("FILL_SEMANTIC_JUDGE", False)):
        return False
    return _semantic_equal(correct, user_answer, question)


def _semantic_equal(correct: str, user_answer: str, question, kind: str = "填空") -> bool:
    """调用模型判定语义等价；只接受严格 JSON true，失败按不准确处理。"""
    from . import ai_service      # 延迟导入，避免服务层循环依赖

    prompt = (
        f"判断学生的{kind}题答案与标准答案是否语义等价（同义、简称、表述不同但要点一致均可）。"
        "只输出 JSON：{\"equivalent\": true 或 false}。\n"
        f"题目：{getattr(question, 'question_text', '')}\n"
        f"标准答案：{correct}\n学生答案：{user_answer}"
    )
    try:
        raw = ai_service._chat([{"role": "user", "content": prompt}])
        data = ai_service._loads_json(raw)
    except Exception:
        return False
    return isinstance(data, dict) and data.get("equivalent") is True


def validate_answer(question, user_answer: str) -> None:
    """选择题答案必须落在选项范围内；否则抛 422，不落库、不记为错答。

    背景：此前单选传 "Z" 也会被判定为「答错」并写入答题记录，
    既污染正确率，也让错题本出现无法解释的条目。
    填空/简答/判断是自由文本或固定词表，不在此校验。
    """
    from ..errors import BizError, ErrorCode     # 延迟导入，避免与错误类循环依赖

    qtype = question.question_type
    options = question.options or []
    if qtype not in ("single", "multiple") or not options:
        return

    letters = _letters_of(user_answer, options)
    limit = min(len(options), 8)
    if not letters:
        raise BizError(ErrorCode.VALIDATION, "答案不在选项范围内", 422)
    if qtype == "single" and len(letters) != 1:
        raise BizError(ErrorCode.VALIDATION, "单选题只能提交一个选项", 422)
    if any("ABCDEFGH".index(letter) >= limit for letter in letters):
        raise BizError(ErrorCode.VALIDATION, "答案不在选项范围内", 422)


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
    if qtype == "essay":
        return _essay_equal(correct, user_answer, question)
    return _fill_equal(correct, user_answer, question)   # fill


def _essay_equal(correct: str, user_answer: str, question) -> bool:
    """简答判分：关键词覆盖度初筛 → 可选 AI 语义等价。

    简答题答案是自由文本，无法精确匹配，因此以语义判分为主。
    配置 ESSAY_SEMANTIC_JUDGE 默认开启；模型不可用时按要点关键词覆盖度兜底，
    避免演示环境因模型故障把所有作答判错。
    """
    coverage = _keyword_coverage(correct, user_answer)
    if coverage < 0.3:
        return False
    enabled = not has_app_context() or current_app.config.get("ESSAY_SEMANTIC_JUDGE", True)
    if not enabled:
        return True
    semantic = _semantic_equal(correct, user_answer, question, kind="简答")
    # 模型判定为不等价时按覆盖率兜底：要点高度覆盖仍算对，避免模型故障误判
    return semantic or coverage >= 0.6


def _keyword_coverage(correct: str, user_answer: str) -> float:
    """要点覆盖度：中文无空格，按 2 字滑窗切分标准答案，统计学生答案命中的比例。

    例如标准答案「缓存一致性要求多个副本对外表现一致」，
    学生答「多个副本对外表现一致」可命中约 60% 的 2-gram，判定为相关。
    """
    expected = _norm_keep_space(correct)
    actual = _norm_keep_space(user_answer)
    if len(expected) < 2:
        return 1.0 if expected and expected in actual else 0.0
    grams = {expected[i:i + 2] for i in range(len(expected) - 1)}
    if not grams:
        return 1.0
    hit = sum(1 for gram in grams if gram in actual)
    return hit / len(grams)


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
