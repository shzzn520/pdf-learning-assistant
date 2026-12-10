"""前端契约测试：按 frontend/src/api 的实际调用方式打接口，锁定页面依赖的字段。

页面只依赖这里断言的字段；任何字段改名都会让小程序出现空白或「不支持」，
因此这组用例与前端同源维护（第 2 轮重写后新增）。
"""

import re
from pathlib import Path

from app.errors import ErrorCode
from conftest import make_pdf, upload_pdf

API = "/api/v1"


def _frontend_error_codes():
    """从前端 ERR 常量解析出 {名称: 错误码}，用于与后端单一真源比对。"""
    root = Path(__file__).resolve().parents[2]  # backend/tests -> 项目根
    text = (root / "frontend" / "src" / "api" / "config.ts").read_text(encoding="utf-8")
    block = re.search(r"export const ERR = \{(.*?)\} as const", text, re.S)
    assert block, "前端 config.ts 中未找到 ERR 常量块"
    return {name: int(code) for name, code in re.findall(r"(\w+):\s*(\d+)", block.group(1))}


def _backend_error_codes():
    """从后端 ErrorCode 类解析出 {名称: 错误码}，作为唯一真源。"""
    return {
        name: value
        for name, value in vars(ErrorCode).items()
        if name.isupper() and isinstance(value, int)
    }


def _create_course(client, auth, name="联调课程"):
    resp = client.post(f"{API}/courses", json={"name": name, "description": "契约验证"}, headers=auth)
    assert resp.status_code == 200
    return resp.get_json()["data"]


def _prepare_document(client, auth):
    """课程 + 已解析文档 + 知识点，返回 (course_id, document_id, knowledge_point)。"""
    course = _create_course(client, auth)
    pdf = make_pdf([
        "Cache coherence keeps replicas consistent across nodes.",
        "Write through, write back and invalidation are common strategies.",
    ])
    resp = upload_pdf(client, auth, course["id"], pdf)
    assert resp.status_code == 200
    uploaded = resp.get_json()["data"]
    assert uploaded["status"] == "parsed", uploaded
    assert uploaded["knowledge_count"] >= 1

    knowledge = client.get(
        f"{API}/documents/{uploaded['document_id']}/knowledge", headers=auth
    ).get_json()["data"]
    assert knowledge, "上传后应有知识点"
    return course["id"], uploaded["document_id"], knowledge[0]


def test_login_returns_token_and_user(client):
    """登录页依赖 token + user.nickname。"""
    body = client.post(f"{API}/auth/test-login", json={"nickname": "前端同学"}).get_json()
    assert body["code"] == 0
    data = body["data"]
    assert data["token"]
    assert {"id", "nickname", "avatar_url"} <= set(data["user"])


def test_course_list_fields_used_by_home(client, auth):
    """首页课程行用到 name / description / document_count / updated_at。"""
    _create_course(client, auth, "首页课程")
    items = client.get(f"{API}/courses", headers=auth).get_json()["data"]
    assert items
    assert {"id", "name", "description", "document_count", "updated_at"} <= set(items[0])


def test_course_detail_documents_fields(client, auth):
    """课程详情页文档卡用到 filename / status / page_count / file_size / created_at。"""
    course_id, document_id, _ = _prepare_document(client, auth)
    detail = client.get(f"{API}/courses/{course_id}", headers=auth).get_json()["data"]
    assert detail["documents"], "课程详情应带文档列表"
    doc = detail["documents"][0]
    assert doc["id"] == document_id
    assert {"filename", "status", "page_count", "file_size", "created_at", "error_message"} <= set(doc)


def test_document_detail_and_knowledge_fields(client, auth):
    """文档详情页用到 summary、知识点页码与收藏态。"""
    _, document_id, _ = _prepare_document(client, auth)
    doc = client.get(f"{API}/documents/{document_id}", headers=auth).get_json()["data"]
    assert {"filename", "status", "page_count", "summary", "knowledge_points"} <= set(doc)
    kp = doc["knowledge_points"][0]
    assert {"id", "title", "summary", "page_start", "page_end", "favorited"} <= set(kp)


def test_generate_and_list_do_not_leak_answers(client, auth):
    """练习页先取题、提交后才拿答案：两个读取接口都不能带 answer_text。"""
    _, _, kp = _prepare_document(client, auth)
    gen = client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 5, "difficulty": "medium",
              "types": ["single", "multiple", "boolean"]},
        headers=auth,
    ).get_json()["data"]

    assert gen["count"] == 5
    assert {"knowledge_point_id", "count", "questions"} <= set(gen)
    for question in gen["questions"]:
        assert {"id", "question_type", "difficulty", "question_text", "options"} <= set(question)
        assert "answer_text" not in question and "explanation" not in question

    listed = client.get(f"{API}/questions/{kp['id']}", headers=auth).get_json()["data"]
    assert len(listed) == 5
    assert all("answer_text" not in q for q in listed)


def test_answer_payloads_per_question_type(client, auth):
    """四种题型的提交值格式（字母 / 字母集合 / 选项原文 / 文本）都能被判分接受。"""
    _, _, kp = _prepare_document(client, auth)
    client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 8, "difficulty": "medium",
              "types": ["single", "multiple", "boolean", "fill"]},
        headers=auth,
    )
    questions = client.get(f"{API}/questions/{kp['id']}", headers=auth).get_json()["data"]

    seen = set()
    for question in questions:
        qtype = question["question_type"]
        if qtype == "single":
            answer = "A"
        elif qtype == "multiple":
            answer = "A,B"
        elif qtype == "boolean":
            answer = (question.get("options") or ["正确"])[0]
        else:
            answer = "cache coherence"

        body = client.post(
            f"{API}/questions/{question['id']}/answer", json={"answer": answer}, headers=auth
        ).get_json()
        assert body["code"] == 0
        assert {"is_correct", "correct_answer", "explanation"} == set(body["data"])
        seen.add(qtype)

    assert seen == {"single", "multiple", "boolean", "fill"}, f"未覆盖全部题型：{seen}"


def test_review_flow_result_field(client, auth):
    """复习页用 result=know|unknown；返回下一次间隔供提示文案使用。"""
    _, _, kp = _prepare_document(client, auth)
    client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 1, "difficulty": "easy", "types": ["single"]},
        headers=auth,
    )
    question = client.get(f"{API}/questions/{kp['id']}", headers=auth).get_json()["data"][0]
    client.post(f"{API}/questions/{question['id']}/answer", json={"answer": "A"}, headers=auth)

    today = client.get(f"{API}/review/today", headers=auth).get_json()["data"]
    assert {"today", "overdue", "upcoming", "total"} <= set(today)
    # 首次学习后任务排在次日，属于「即将到期」；完成接口对任务本身不限制到期日
    assert today["upcoming"], "答题后应产生待复习任务"
    task = today["upcoming"][0]
    assert {"id", "title", "summary", "page_start", "page_end", "due_at", "review_count"} <= set(task)

    done = client.post(
        f"{API}/review/{task['id']}/complete", json={"result": "know"}, headers=auth
    ).get_json()["data"]
    assert {"task_id", "status", "next_due_at", "interval_days"} <= set(done)
    assert done["interval_days"] >= 1


def test_favorite_toggle_and_ask_sources(client, auth):
    """收藏是切换接口（无 body），提问必须带页码来源（AC-10）。"""
    _, _, kp = _prepare_document(client, auth)

    first = client.post(f"{API}/knowledge/{kp['id']}/favorite", headers=auth).get_json()["data"]
    assert first == {"knowledge_point_id": kp["id"], "favorited": True}
    second = client.post(f"{API}/knowledge/{kp['id']}/favorite", headers=auth).get_json()["data"]
    assert second["favorited"] is False

    ask = client.post(
        f"{API}/knowledge/{kp['id']}/ask",
        json={"question": "什么是缓存一致性？"},
        headers=auth,
    ).get_json()["data"]
    assert ask["answer"]
    assert ask["sources"] and {"page_start", "page_end"} <= set(ask["sources"][0])


def test_mistakes_shape_and_removal(client, auth):
    """错题本卡片用到 record_id / question_text / wrong_count / knowledge_title。"""
    _, _, kp = _prepare_document(client, auth)
    client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 1, "difficulty": "easy", "types": ["fill"]},
        headers=auth,
    )
    question = client.get(f"{API}/questions/{kp['id']}", headers=auth).get_json()["data"][0]
    client.post(f"{API}/questions/{question['id']}/answer", json={"answer": "一定错误"}, headers=auth)

    mistakes = client.get(f"{API}/mistakes", headers=auth).get_json()["data"]
    assert mistakes
    assert {"record_id", "question_id", "question_type", "question_text",
            "knowledge_title", "wrong_count", "last_answered_at",
            # 题目详情视图依赖这些既有数据字段
            "options", "difficulty", "user_answer", "correct_answer",
            "explanation", "source_type"} <= set(mistakes[0])
    assert mistakes[0]["user_answer"] == "一定错误"

    removed = client.delete(f"{API}/mistakes/{mistakes[0]['record_id']}", headers=auth)
    assert removed.status_code == 200
    remaining = client.get(f"{API}/mistakes", headers=auth).get_json()["data"]
    assert all(item["record_id"] != mistakes[0]["record_id"] for item in remaining)


def test_statistics_summary_fields(client, auth):
    """首页与个人中心共用统计字段。"""
    _prepare_document(client, auth)
    data = client.get(f"{API}/statistics/summary", headers=auth).get_json()["data"]
    assert {"today_review_count", "overdue_count", "checked_in_today", "study_days",
            "streak_days", "answered_today", "total_answered", "correct_rate",
            "favorite_count", "courses"} <= set(data)
    assert data["courses"] and {"course_id", "name", "document_count", "knowledge_count"} <= set(data["courses"][0])

    checked = client.post(f"{API}/checkin", headers=auth).get_json()["data"]
    assert checked["checked_in_today"] is True
    assert {"streak_days", "study_days", "checkin_date"} <= set(checked)


def test_upload_failure_returns_status_not_500(client, auth):
    """课程详情页按 status=failed 展示原因，不能靠 HTTP 500 判断。"""
    course = _create_course(client, auth)
    resp = upload_pdf(client, auth, course["id"], b"%PDF-1.4 broken payload")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["status"] == "failed"
    assert data["error_message"]


def test_error_codes_are_single_source_of_truth():
    """后端 ErrorCode 是唯一真源；前端 ERR 必须逐项对齐，防止新增错误码后提示串号。"""
    backend = _backend_error_codes()
    frontend = _frontend_error_codes()
    assert backend == frontend, (
        f"错误码漂移：后端独有={set(backend) - set(frontend)}，"
        f"前端独有={set(frontend) - set(backend)}，"
        f"值不一致={{{k: (backend[k], frontend[k]) for k in set(backend) & set(frontend) if backend[k] != frontend[k]}}}"
    )
