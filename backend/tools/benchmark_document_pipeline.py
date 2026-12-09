"""用本地 Mock AI 基准测量 PDF 上传、解析与知识点抽取。"""

import argparse
import io
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import pymupdf

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.config import TestConfig
from app.extensions import db


def _make_pdf(page_count: int) -> bytes:
    document = pymupdf.open()
    sentence = (
        "Document processing extracts learning concepts while preserving "
        "the source page and original meaning."
    )
    for page_number in range(1, page_count + 1):
        page = document.new_page()
        for line_number in range(22):
            page.insert_text(
                (42, 42 + line_number * 28),
                f"Page {page_number}, line {line_number}: {sentence}",
                fontsize=9,
            )
    data = document.tobytes()
    document.close()
    return data


def _upload(client, headers, course_id: int, pdf_bytes: bytes) -> dict:
    response = client.post(
        "/api/v1/documents/upload",
        data={
            "course_id": str(course_id),
            "file": (io.BytesIO(pdf_bytes), "benchmark.pdf"),
        },
        headers=headers,
        content_type="multipart/form-data",
    )
    body = response.get_json()
    if response.status_code != 200 or not body or body.get("code") != 0:
        raise RuntimeError(f"Benchmark upload failed: {body!r}")
    return body["data"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=250)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.pages < 1 or args.warmups < 0 or args.repeats < 1:
        parser.error("pages/repeats must be positive and warmups cannot be negative")

    pdf_bytes = _make_pdf(args.pages)
    with tempfile.TemporaryDirectory(prefix="pdf-learning-benchmark-") as temp_dir:
        config = type(
            "BenchmarkConfig",
            (TestConfig,),
            {"UPLOAD_FOLDER": str(Path(temp_dir) / "uploads")},
        )
        app = create_app(config)
        try:
            with app.test_client() as client:
                login = client.post(
                    "/api/v1/auth/test-login", json={"nickname": "性能基准"}
                ).get_json()
                headers = {"Authorization": f"Bearer {login['data']['token']}"}
                course = client.post(
                    "/api/v1/courses",
                    json={"name": "文档流水线基准"},
                    headers=headers,
                ).get_json()["data"]

                for _ in range(args.warmups):
                    _upload(client, headers, course["id"], pdf_bytes)

                durations = []
                knowledge_count = 0
                for _ in range(args.repeats):
                    started = time.perf_counter()
                    result = _upload(client, headers, course["id"], pdf_bytes)
                    durations.append((time.perf_counter() - started) * 1000)
                    knowledge_count = result["knowledge_count"]

            print(json.dumps({
                "scenario": "PDF upload + synchronous parse + local mock extraction",
                "pages_per_document": args.pages,
                "warmups": args.warmups,
                "repeats": args.repeats,
                "median_ms": round(statistics.median(durations), 2),
                "min_ms": round(min(durations), 2),
                "max_ms": round(max(durations), 2),
                "knowledge_count": knowledge_count,
            }, ensure_ascii=False, indent=2))
        finally:
            with app.app_context():
                db.session.remove()
                db.drop_all()


if __name__ == "__main__":
    main()
