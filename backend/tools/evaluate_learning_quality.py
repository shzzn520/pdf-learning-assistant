"""运行脱敏检索回归集：python tools/evaluate_learning_quality.py。"""

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from app.services.retrieval_service import lexical_score


def evaluate(cases: list, top_k: int = 3) -> dict:
    """计算 Recall@k 与 MRR；不调用外部模型，结果可重复。"""
    reciprocal_ranks = []
    hits = 0
    for case in cases:
        ranked = sorted(
            case["sources"],
            key=lambda source: (
                -lexical_score(case["query"], f"{source['title']}\n{source['content']}"),
                source["id"],
            ),
        )
        expected = case["expected_source"]
        if any(source["id"] == expected for source in ranked[:top_k]):
            hits += 1
        rank = next(
            (index for index, source in enumerate(ranked, start=1) if source["id"] == expected),
            None,
        )
        reciprocal_ranks.append(1 / rank if rank else 0)
    count = len(cases)
    return {
        "cases": count,
        f"recall_at_{top_k}": round(hits / count, 4) if count else 0.0,
        "mrr": round(sum(reciprocal_ranks) / count, 4) if count else 0.0,
    }


def main() -> int:
    fixture = BASE_DIR / "evals" / "document_qa_cases.json"
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    result = evaluate(payload.get("cases") or [])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["cases"] and result["recall_at_3"] == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
