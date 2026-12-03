"""题库自动打标（冷启动）。

按“知识点词汇在题干中的覆盖率”做词面匹配，不调用模型：
- 优点：确定性、可离线、零成本；
- 局限：对同义表述不敏感，导入后应人工抽检高置信标签。

用法（backend 目录下）：
    python tools/tag_exam_bank.py --course-id 1 --dry-run
    python tools/tag_exam_bank.py --course-id 1 --threshold 0.2
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app                                  # noqa: E402
from app.config import Config                               # noqa: E402
from app.services import question_bank_service              # noqa: E402

def main() -> int:
    parser = argparse.ArgumentParser(description="按课程知识点为真题自动打标")
    parser.add_argument("--course-id", type=int, required=True)
    parser.add_argument("--threshold", type=float, default=0.15,
                        help="覆盖率阈值，默认 0.15；越高越保守")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--db", default=None,
        help="数据库连接串；默认 backend/demo.db，服务器可传 sqlite:////opt/pdflearning/demo.db",
    )
    args = parser.parse_args()

    db_uri = args.db or f"sqlite:///{(BASE_DIR / 'demo.db').as_posix()}"

    class ToolConfig(Config):
        SQLALCHEMY_DATABASE_URI = db_uri

    app = create_app(ToolConfig)
    with app.app_context():
        result = question_bank_service.auto_tag_course(
            args.course_id, threshold=args.threshold, dry_run=args.dry_run,
        )
    print(f"[tag] 课程 {result['course_id']}：知识点 {result['knowledge_points']} 个，"
          f"新增标签 {result['tags_created']} 条"
          f"{'（dry-run 未写库）' if result.get('dry_run') else ''}")
    for sample in result.get("samples", []):
        print(f"       kp={sample['knowledge_point_id']} "
              f"question={sample['exam_question_id']} score={sample['score']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
