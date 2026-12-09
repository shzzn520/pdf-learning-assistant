"""轻量 RAG 检索：为模型提供「可引用的原文证据」，抑制假大空与幻觉。

设计取舍（答辩可讲的三条）：
1. **用 BM25 词法检索，不用向量检索**。当前环境没有向量库、没有 embedding 服务，
   且答辩现场要求断网可跑；BM25 纯标准库实现，零依赖、零网络、毫秒级。
2. **中文按「字符二元组 + 英文单词」切词**，不引入 jieba 分词模型。
   学习资料术语密集（如「缓存一致性」「傅里叶变换」），二元组召回足够，
   且不会因为分词错误把专有名词切碎。
3. **检索接口与向量方案同形**（`retrieve()` 返回 Chunk 列表），
   将来换向量库只需替换本模块实现，上层 prompt 构造完全不动。

幻觉抑制的三道闸门：
- 闸门一 · 检索：只把与知识点相关的原文片段塞进 prompt，不让模型自由发挥；
- 闸门二 · 引用：强制模型输出 `evidence_quote`（原文连续片段），不给引用即不合格；
- 闸门三 · 校验：`quote_is_grounded()` 逐字比对原文，引不出原文的题目直接丢弃。
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence

# 句子切分：中英文句末标点与换行
_SENTENCE_RE = re.compile(r"[。！？!?\n]+")

# 英文/数字词：连续字母数字
_LATIN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_\-]*|\d+(?:\.\d+)?")

# 中文连续片段：取其二元组，避免依赖分词器
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

# 归一化时剔除的标点与空白，用于引用逐字比对
_PUNCT_RE = re.compile(r"[\s，,。．.！!？?；;：:、（）()\[\]「」『』“”\"'—\-·…]+")


@dataclass
class Chunk:
    """检索单元：一段原文 + 它的出处坐标。"""

    text: str
    kp_id: Optional[int] = None
    title: str = ""
    page_start: int = 1
    page_end: int = 1
    index: int = 0
    score: float = 0.0
    tokens: List[str] = field(default_factory=list)


def normalize_for_match(text: str) -> str:
    """去掉空白与标点，仅保留字词，用于引用是否真实的逐字比对。

    模型复述原文时常改标点或断行，归一化后再比对可避免误杀真引用。
    """
    return _PUNCT_RE.sub("", text or "")


def tokenize(text: str) -> List[str]:
    """切词：中文取二元组，英文/数字取整词。

    单字中文不成词（「的」「是」无区分度），故只保留长度 2 的滑窗；
    长度不足 2 的中文片段整体保留，避免丢失关键单字术语。
    """
    tokens: List[str] = []
    for run in _CJK_RUN_RE.findall(text or ""):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    tokens.extend(m.group(0).lower() for m in _LATIN_RE.finditer(text or ""))
    return tokens


def split_chunks(text: str, size: int = 240) -> List[str]:
    """按句聚合成不超过 size 字的片段，优先在句末断开，避免一句话被切两半。"""
    sentences = [s.strip() for s in _SENTENCE_RE.split(text or "") if s.strip()]
    if not sentences:
        return []

    chunks: List[str] = []
    buffer = ""
    for sentence in sentences:
        if len(buffer) + len(sentence) + 1 <= size:
            buffer = f"{buffer}{sentence}。" if buffer else f"{sentence}。"
            continue
        if buffer:
            chunks.append(buffer)
        # 单句超长时按硬长度切分，保证每个片段都能进 prompt
        while len(sentence) > size:
            chunks.append(sentence[:size])
            sentence = sentence[size:]
        buffer = f"{sentence}。" if sentence else ""
    if buffer:
        chunks.append(buffer)
    return chunks


class BM25:
    """BM25 打分器：经典参数 k1=1.5 / b=0.75，与 Lucene 默认值一致。"""

    def __init__(self, docs_tokens: Sequence[Sequence[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs = [list(tokens) for tokens in docs_tokens]
        self.doc_len = [len(tokens) for tokens in self.docs]
        self.avg_len = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        self.term_freq = [Counter(tokens) for tokens in self.docs]

        # 文档频率：某个词出现在多少个片段里
        df: Counter = Counter()
        for tokens in self.docs:
            df.update(set(tokens))
        total = len(self.docs)
        # 加 0.5 平滑，避免除以 0；+1 保证 idf 恒正，防止高频词拿到负分
        self.idf: Dict[str, float] = {
            term: math.log(1 + (total - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def score(self, query_tokens: Sequence[str]) -> List[float]:
        """返回每个片段的得分，长度与语料一致。"""
        scores = [0.0] * len(self.docs)
        if not self.docs or not query_tokens:
            return scores

        for i, tf in enumerate(self.term_freq):
            norm = 1 - self.b + self.b * (self.doc_len[i] / self.avg_len if self.avg_len else 1)
            total = 0.0
            for term in query_tokens:
                freq = tf.get(term)
                if not freq:
                    continue
                idf = self.idf.get(term, 0.0)
                total += idf * (freq * (self.k1 + 1)) / (freq + self.k1 * norm)
            scores[i] = total
        return scores


def build_chunks(knowledge_points: Iterable, size: int = 240) -> List[Chunk]:
    """把知识点正文切成片段，并带上页码与所属知识点。

    页码不做按比例估算——估算出的页码一旦与原文不符，引用就变成新的幻觉。
    这里统一标注知识点自身的页码范围，宁可粗一点，也要保证真实。
    """
    chunks: List[Chunk] = []
    for kp in knowledge_points:
        content = getattr(kp, "content", "") or ""
        for i, piece in enumerate(split_chunks(content, size=size)):
            chunks.append(Chunk(
                text=piece,
                kp_id=getattr(kp, "id", None),
                title=getattr(kp, "title", "") or "",
                page_start=int(getattr(kp, "page_start", 1) or 1),
                page_end=int(getattr(kp, "page_end", 1) or 1),
                index=i,
                tokens=tokenize(piece),
            ))
    return chunks


def retrieve(chunks: Sequence[Chunk], query: str, top_k: int = 6) -> List[Chunk]:
    """按 BM25 召回 top_k 片段，得分降序；零分片段不返回。"""
    if not chunks:
        return []

    bm25 = BM25([chunk.tokens for chunk in chunks])
    scores = bm25.score(tokenize(query))

    ranked = [
        Chunk(
            text=chunk.text, kp_id=chunk.kp_id, title=chunk.title,
            page_start=chunk.page_start, page_end=chunk.page_end,
            index=chunk.index, score=scores[i], tokens=chunk.tokens,
        )
        for i, chunk in enumerate(chunks) if scores[i] > 0
    ]
    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked[:max(1, top_k)]


def evidence_block(chunks: Sequence[Chunk]) -> str:
    """把片段格式化为带编号的证据块，编号供模型引用（[E1]、[E2]）。"""
    lines: List[str] = []
    for i, chunk in enumerate(chunks, start=1):
        source = f"第{chunk.page_start}-{chunk.page_end}页"
        if chunk.title:
            source = f"{source}·{chunk.title}"
        lines.append(f"[E{i}]（{source}）{chunk.text}")
    return "\n".join(lines)


def quote_is_grounded(quote: str, evidence_text: str, min_len: int = 8) -> bool:
    """校验模型给出的引用是否真的来自原文（归一化后逐字包含）。"""
    normalized_quote = normalize_for_match(quote)
    if len(normalized_quote) < min_len:
        return False
    return normalized_quote in normalize_for_match(evidence_text)


def token_coverage(text: str, evidence_text: str) -> float:
    """计算文本有多少比例的词能在证据中找到，作为引用缺失时的兜底判据。"""
    tokens = set(tokenize(text))
    if not tokens:
        return 0.0
    evidence_tokens = set(tokenize(evidence_text))
    return len(tokens & evidence_tokens) / len(tokens)


def collect_sources(chunks: Sequence[Chunk], limit: int = 3) -> List[Dict]:
    """把片段页码去重成来源列表，供前端展示「答案依据在哪几页」。"""
    sources: List[Dict] = []
    seen: set = set()
    for chunk in chunks:
        key = (chunk.page_start, chunk.page_end)
        if key in seen:
            continue
        seen.add(key)
        sources.append({"page_start": chunk.page_start, "page_end": chunk.page_end})
        if len(sources) >= limit:
            break
    return sources
