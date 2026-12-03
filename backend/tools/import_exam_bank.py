"""真题题库导入工具。

支持三种来源格式：
1. jsonl / json：通用格式，字段见 docs/真题题库接入.md（推荐自建或授权题库）；
2. kaoyan-md：考研数学 Markdown 真题（题干/选项/【答案】/【解析】）；
3. xingce-md：公考行测 Markdown 真题（题干/选项/【答案】/【解析】）。

用法（在 backend 目录下）：
    # 预览，不写库
    python tools/import_exam_bank.py --format jsonl --path data/exam_bank/samples.jsonl --dry-run

    # 导入并绑定到某个知识点
    python tools/import_exam_bank.py --format kaoyan-md \
        --path data/exam_bank/raw/2023年考研数学(一)真题.md \
        --exam-type kaoyan --subject 数学一 --year 2023 \
        --license "CC BY-NC-SA 4.0" --tag-kp 12

注意：
- 题库原始数据放在 backend/data/exam_bank/raw/，该目录已被 .gitignore 排除；
- 公考行测整理版仅授权个人学习，禁止二次分发，不要提交到仓库或公开部署；
- 导出的题目默认 verified=false，人工抽检后可用 --verified 标记整批可信。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app                                  # noqa: E402
from app.config import Config                               # noqa: E402
from app.services import question_bank_service              # noqa: E402


def load_json(path: Path):
    """读取 .json（数组）或 .jsonl（每行一个对象）。"""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    return data if isinstance(data, list) else [data]


_QUESTION_SPLIT = re.compile(r"(?m)^\s*(\d{1,3})[.、]\s*")
_OPTION_SPLIT = re.compile(r"(?m)^\s*([A-D])[.、]\s*")
_ANSWER_RE = re.compile(r"(?:【答案】|答案[:：])\s*([^\n]+)")
_EXPLAIN_RE = re.compile(r"(?:【解析】|解析[:：])")


def _section_type(section_title: str, default: str) -> str:
    """按章节标题推断题型：填空题/解答题/选择题。"""
    if "填空" in section_title:
        return "fill"
    if "解答" in section_title or "证明" in section_title:
        return "essay"          # 解答题暂不支持，导入时跳过
    if "选择" in section_title:
        return "single"
    return default


def _extract_options(chunk: str):
    """从题干块中切出 A/B/C/D 选项，返回 (题干, 选项列表)。"""
    matches = list(_OPTION_SPLIT.finditer(chunk))
    if not matches:
        return chunk.strip(), []
    stem = chunk[:matches[0].start()].strip()
    options = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(chunk)
        body = chunk[match.end():end]
        # 选项内可能夹带答案/解析，切掉
        body = re.split(r"(?:【答案】|【解析】|答案[:：]|解析[:：])", body)[0]
        options.append(body.strip())
    return stem, options


def parse_markdown_questions(text: str, default_type: str = "single"):
    """把一份 Markdown 真题拆成题目字典列表。

    兼容两种常见排版：
    - 「## 一、选择题」分节 + `1. 题干` + `A. 选项` + `【答案】B`；
    - 无分节，直接 `1. 题干` 编号。
    """
    items = []
    # 记录每个编号题目所处的最近章节，用于推断题型
    sections = [(m.start(), m.group(0)) for m in re.finditer(
        r"(?m)^#{1,4}\s*([^\n]+)$", text
    )]
    matches = list(_QUESTION_SPLIT.finditer(text))

    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        chunk = text[start:end].strip()
        if not chunk:
            continue

        section_title = ""
        for pos, title in sections:
            if pos < match.start():
                section_title = title
            else:
                break
        qtype = _section_type(section_title, default_type)

        answer_match = _ANSWER_RE.search(chunk)
        if not answer_match:
            continue            # 无答案的题目不可判分，直接跳过
        answer = answer_match.group(1).strip()
        stem_part = chunk[:answer_match.start()]
        stem, options = _extract_options(stem_part)

        explain_match = _EXPLAIN_RE.search(chunk)
        explanation = chunk[explain_match.end():].strip() if explain_match else None

        # 多选：答案含多个字母
        if qtype == "single" and re.fullmatch(r"[A-D]{2,4}", answer.replace(" ", "")):
            qtype = "multiple"
        if qtype == "essay":
            continue

        items.append({
            "question_no": match.group(1),
            "question_type": qtype,
            "question_text": stem,
            "options": options,
            "answer_text": answer,
            "explanation": explanation,
        })
    return items


def guess_year(path: Path):
    """从文件名提取 4 位年份，失败返回 None。"""
    match = re.search(r"(19|20)\d{2}", path.name)
    return int(match.group(0)) if match else None


def main() -> int:
    parser = argparse.ArgumentParser(description="导入真题到题库")
    parser.add_argument("--format", choices=["jsonl", "json", "kaoyan-md", "xingce-md"],
                        required=True)
    parser.add_argument("--path", required=True, help="题库文件或目录")
    parser.add_argument("--exam-type", default="sample",
                        choices=["kaoyan", "guokao", "shengkao", "sample"])
    parser.add_argument("--subject", default="")
    parser.add_argument("--region", default=None)
    parser.add_argument("--paper", default=None)
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--license", default="", help="许可证说明，写入每条题目")
    parser.add_argument("--source-url", default=None)
    parser.add_argument("--tag-kp", type=int, default=None, help="导入后统一绑定到该知识点 ID")
    parser.add_argument("--verified", action="store_true", help="标记整批已人工校验")
    parser.add_argument("--dry-run", action="store_true", help="只解析与统计，不写库")
    parser.add_argument(
        "--db", default=None,
        help="数据库连接串；默认使用 backend/demo.db（与 run_demo.py 一致），"
             "服务器上可传 sqlite:////opt/pdflearning/demo.db",
    )
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"[error] 文件不存在：{path}")
        return 1

    files = [path] if path.is_file() else sorted(path.glob("*"))

    # 用子类覆盖连接串：Config 在导入时已读取 env，事后改环境变量不会生效
    db_uri = args.db or f"sqlite:///{(BASE_DIR / 'demo.db').as_posix()}"
    os.environ["DATABASE_URL"] = db_uri      # 兼容 create_all 之后的其他读取

    class ToolConfig(Config):
        SQLALCHEMY_DATABASE_URI = db_uri

    app = create_app(ToolConfig)
    with app.app_context():
        total = {"created": 0, "updated": 0, "skipped": 0, "files": 0}
        for file in files:
            if file.suffix.lower() not in (".json", ".jsonl", ".md", ".markdown"):
                continue
            if args.format in ("jsonl", "json"):
                items = load_json(file)
            else:
                items = parse_markdown_questions(
                    file.read_text(encoding="utf-8"),
                    default_type="single",
                )

            # 统一补齐来源字段：单个文件可用 --year/--paper 覆盖
            year = args.year or guess_year(file)
            for item in items:
                item.setdefault("exam_type", args.exam_type)
                item.setdefault("subject", args.subject)
                item.setdefault("region", args.region)
                item.setdefault("paper", args.paper)
                item.setdefault("year", year)
                item.setdefault("license", args.license)
                item.setdefault("source_url", args.source_url)
                item.setdefault("verified", args.verified)

            result = question_bank_service.import_items(
                items,
                default_exam_type=args.exam_type,
                default_license=args.license,
                tag_kp_id=args.tag_kp,
                dry_run=args.dry_run,
            )
            total["files"] += 1
            for key in ("created", "updated", "skipped"):
                total[key] += result[key]
            print(f"[file] {file.name}: 解析 {len(items)} 条 → "
                  f"新增 {result['created']} / 跳过 {result['skipped']}")
            for err in result["errors"][:3]:
                print(f"       {err}")

        print(f"[done] 文件 {total['files']} 个，新增 {total['created']}，"
              f"更新 {total['updated']}，跳过 {total['skipped']}"
              f"{'（dry-run 未写库）' if args.dry_run else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
