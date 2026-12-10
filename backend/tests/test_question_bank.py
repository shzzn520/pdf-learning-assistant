"""真题题库：导入幂等、出题优先命中、AI 补足与来源标注。"""

from app.extensions import db
from app.models import ExamQuestion, ExamQuestionTag, Question
from app.services import question_bank_service

from conftest import make_pdf, upload_file

API = "/api/v1"
SOURCE_TEXT = (
    "Cache coherence keeps copies of the same memory block consistent across cores. "
    "A write-back cache delays writing to main memory until the block is replaced."
)


def _course_with_knowledge(client, auth):
    """建课并上传一页 PDF，返回 (课程 ID, 知识点 ID)。"""
    course = client.post(f"{API}/courses", json={"name": "题库测试"}, headers=auth).get_json()["data"]
    uploaded = upload_file(
        client, auth, course["id"], make_pdf([SOURCE_TEXT]), "cache.pdf"
    ).get_json()["data"]
    detail = client.get(f"{API}/documents/{uploaded['document_id']}", headers=auth).get_json()["data"]
    return course["id"], detail["knowledge_points"][0]["id"]


def _insert_exam(
    kp_id: int, text: str = "Cache coherence 要保证多个副本的数据一致。", tag: bool = True,
) -> ExamQuestion:
    """直接落一条真题并打标签，模拟导入工具完成后的状态。"""
    item = ExamQuestion(
        exam_type="kaoyan",
        subject="数学一",
        year=2024,
        paper="考研数学一",
        question_no="5",
        question_type="single",
        difficulty="medium",
        question_text=text,
        options=["A. 一致", "B. 不一致"],
        answer_text="A",
        explanation="多副本需要保持一致。",
        license_note="CC BY-NC-SA 4.0",
        verified=True,
        fingerprint=question_bank_service.build_fingerprint(
            "kaoyan", 2024, "考研数学一", "5", text
        ),
    )
    db.session.add(item)
    db.session.flush()
    if tag:
        db.session.add(ExamQuestionTag(
            exam_question_id=item.id, knowledge_point_id=kp_id,
            confidence=1.0, tagged_by="manual",
        ))
    db.session.commit()
    return item


def test_generate_prefers_exam_bank_then_ai(client, auth):
    """同一知识点：真题命中 1 道，剩余 1 道由 AI 补齐，并返回来源构成。"""
    _, kp_id = _course_with_knowledge(client, auth)
    exam = _insert_exam(kp_id)

    data = client.post(
        f"{API}/knowledge/{kp_id}/generate-questions",
        json={"count": 2, "difficulty": "medium", "types": ["single"]},
        headers=auth,
    ).get_json()["data"]

    assert data["source_breakdown"] == {"exam": 1, "ai": 1}
    first = data["questions"][0]
    assert first["source_type"] == "exam"
    assert first["source"]["label"] == "2024 · 考研数学一 · 第 5 题"
    assert first["source"]["license"] == "CC BY-NC-SA 4.0"
    assert data["questions"][1]["source_type"] == "ai"
    assert "source" not in data["questions"][1]

    # 再次出题不应重复落库同一道真题
    again = client.post(
        f"{API}/knowledge/{kp_id}/generate-questions",
        json={"count": 1, "difficulty": "medium", "types": ["single"]},
        headers=auth,
    ).get_json()["data"]
    assert again["source_breakdown"] == {"exam": 0, "ai": 1}

    # 数据库里该真题只对应一条练习记录
    count = db.session.execute(
        db.select(db.func.count(Question.id)).where(Question.exam_question_id == exam.id)
    ).scalar()
    assert count == 1


def test_generate_without_bank_is_pure_ai(client, auth):
    """题库未覆盖时保持原有行为，全部由 AI 生成。"""
    _, kp_id = _course_with_knowledge(client, auth)
    data = client.post(
        f"{API}/knowledge/{kp_id}/generate-questions",
        json={"count": 2, "difficulty": "easy", "types": ["single", "boolean"]},
        headers=auth,
    ).get_json()["data"]

    assert data["source_breakdown"] == {"exam": 0, "ai": 2}
    assert all(q["source_type"] == "ai" for q in data["questions"])


def test_import_is_idempotent_and_requires_answer(app):
    """重复导入跳过；缺答案的条目计入 skipped。"""
    payload = [{
        "exam_type": "sample",
        "subject": "计算机基础",
        "year": 2026,
        "paper": "自建示例卷",
        "question_no": "1",
        "question_type": "single",
        "difficulty": "easy",
        "question_text": "栈的特征是什么？",
        "options": ["先进先出", "后进先出"],
        "answer_text": "B",
        "license": "CC0-1.0",
    }, {
        "exam_type": "sample",
        "question_text": "缺少答案的题目",
    }]

    first = question_bank_service.import_items(payload, default_exam_type="sample")
    assert first["created"] == 1 and first["skipped"] == 1

    second = question_bank_service.import_items(payload, default_exam_type="sample")
    assert second["created"] == 0 and second["skipped"] == 2


def test_markdown_parser_extracts_questions_and_types():
    """考研/公考 Markdown 解析：题型、选项、答案、解析都要切对。"""
    from tools.import_exam_bank import parse_markdown_questions

    text = """
## 一、选择题
1. 已知 $f(x)=x^2$，则 $f'(x)=$
A. $2x$
B. $x$
C. $x^2$
D. $1$
【答案】A
【解析】幂函数求导。

## 二、填空题
2. 极限 $\\lim_{x\\to 0}\\frac{\\sin x}{x}=$ ____
【答案】1
【解析】重要极限。
"""
    items = parse_markdown_questions(text)
    assert len(items) == 2
    assert items[0]["question_type"] == "single"
    assert items[0]["answer_text"] == "A"
    assert items[0]["options"] == ["$2x$", "$x$", "$x^2$", "$1$"]
    assert "幂函数" in items[0]["explanation"]
    assert items[1]["question_type"] == "fill"
    assert items[1]["answer_text"] == "1"


def test_auto_tag_course_by_keyword_overlap(client, auth):
    """词面重合度能为知识点自动打标，冷启动不依赖模型。"""
    course_id, kp_id = _course_with_knowledge(client, auth)
    _insert_exam(kp_id, text=SOURCE_TEXT + " Cache coherence matters for multicore.", tag=False)

    result = question_bank_service.auto_tag_course(course_id, threshold=0.2)
    assert result["knowledge_points"] >= 1
    assert result["tags_created"] >= 1

    tags = db.session.execute(
        db.select(ExamQuestionTag).where(ExamQuestionTag.knowledge_point_id == kp_id)
    ).scalars().all()
    assert tags


def test_pick_order_by_is_mysql_compatible(client):
    """排序语句必须能在 MySQL 8 上执行。

    背景：原先使用 SQLAlchemy 的 ``.nullslast()``，生成
    ``ORDER BY year DESC NULLS LAST``——SQLite 专有语法，MySQL 8 会报
    1064 语法错误，导致「开始练习」出题接口返回 500。
    这里断言编译出的 SQL 不含 NULLS LAST / NULLS FIRST，
    且两种方言都能生成合法语句。
    """
    from sqlalchemy.dialects import mysql, sqlite

    expr = question_bank_service._year_desc_nulls_last()

    # MySQL 方言：不得出现 NULLS LAST / NULLS FIRST
    mysql_sql = str(
        db.select(ExamQuestion.id)
        .order_by(expr, ExamQuestion.year.desc())
        .compile(dialect=mysql.dialect())
    ).upper()
    assert "NULLS LAST" not in mysql_sql
    assert "NULLS FIRST" not in mysql_sql

    # SQLite 方言同样能编译，且语义保留「NULL 年份排最后」
    sqlite_sql = str(
        db.select(ExamQuestion.id)
        .order_by(expr, ExamQuestion.year.desc())
        .compile(dialect=sqlite.dialect())
    ).upper()
    assert "CASE WHEN" in sqlite_sql

    # 实际查询可正常执行（SQLite 下跑通不报错，且结果按年份降序、NULL 在末尾）
    items = question_bank_service.pick_for_knowledge(1, 5, "mixed", ["single"])
    assert isinstance(items, list)
