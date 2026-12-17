"""接口层测试：覆盖 spec AC-01~AC-10、鉴权、参数校验与资源归属。"""

from datetime import timedelta

import pytest

from app.clock import utc_iso
from app.errors import ErrorCode
from app.extensions import db
from app.models import Document, KnowledgePoint, Question, ReviewTask, User, utcnow
from conftest import make_pdf, upload_pdf

SAMPLE_TEXT = [
    "Chapter One: Cache coherence means all replicas of a memory block appear consistent to readers. "
    "Write propagation describes how updates spread between nodes in a distributed system.",
    "Chapter Two: Consistency models trade availability for correctness. "
    "Strong consistency requires coordination, while eventual consistency allows temporary divergence.",
]


def _login(client, nickname="答辩同学"):
    """测试登录并返回 (headers, user_id)。"""
    body = client.post("/api/v1/auth/test-login", json={"nickname": nickname}).get_json()
    return {"Authorization": f"Bearer {body['data']['token']}"}, body["data"]["user"]["id"]


def _create_course(client, headers, name="分布式系统"):
    resp = client.post("/api/v1/courses", json={"name": name, "description": "答辩演示课程"},
                       headers=headers)
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()["data"]["id"]


def _prepare(client, headers):
    """建课 + 上传两页文字 PDF，返回 (course_id, document_id, kp_ids)。"""
    course_id = _create_course(client, headers)
    resp = upload_pdf(client, headers, course_id, make_pdf(SAMPLE_TEXT))
    body = resp.get_json()
    assert resp.status_code == 200, body
    assert body["data"]["status"] == "parsed", body

    document_id = body["data"]["document_id"]
    kps = client.get(f"/api/v1/documents/{document_id}/knowledge", headers=headers).get_json()["data"]
    assert kps, "解析后应至少有一个知识点"
    return course_id, document_id, [k["id"] for k in kps]


# ---------------------------- 认证 ---------------------------- #

def test_login_returns_token_and_user(client):
    """测试登录返回 token 与用户信息。"""
    body = client.post("/api/v1/auth/test-login", json={"nickname": "小明"}).get_json()
    assert body["code"] == 0
    assert body["data"]["token"]
    assert body["data"]["user"]["nickname"] == "小明"


def test_login_rejects_blank_nickname(client):
    """空昵称按参数错误返回 1007。"""
    resp = client.post("/api/v1/auth/test-login", json={"nickname": "   "})
    assert resp.status_code == 422
    assert resp.get_json()["code"] == ErrorCode.VALIDATION


def test_protected_api_requires_token(client):
    """无 token 访问业务接口返回 401 + 1000。"""
    resp = client.get("/api/v1/courses")
    assert resp.status_code == 401
    assert resp.get_json()["code"] == ErrorCode.AUTH


# ---------------------------- AC-01 课程 ---------------------------- #

def test_ac01_create_course_appears_in_list(client, auth):
    """AC-01：创建课程后出现在列表中。"""
    course_id = _create_course(client, auth, "操作系统")
    data = client.get("/api/v1/courses", headers=auth).get_json()["data"]
    assert any(item["id"] == course_id for item in data)


def test_update_course_changes_name(client, auth):
    """修改课程：名称与简介可更新（档案新增功能）。"""
    course_id = _create_course(client, auth)
    resp = client.put(f"/api/v1/courses/{course_id}",
                      json={"name": "分布式系统（改）", "description": "新简介"}, headers=auth)
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["name"] == "分布式系统（改）"

    detail = client.get(f"/api/v1/courses/{course_id}", headers=auth).get_json()["data"]
    assert detail["description"] == "新简介"


def test_course_forbidden_for_other_user(client, auth, other_auth):
    """资源归属：他人课程不可访问（1006）。"""
    course_id = _create_course(client, auth)
    resp = client.get(f"/api/v1/courses/{course_id}", headers=other_auth)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == ErrorCode.FORBIDDEN


# ---------------------------- AC-02/03 文档与知识点 ---------------------------- #

def test_ac02_upload_pdf_is_parsed(client, auth):
    """AC-02：上传文字型 PDF 后解析成功。"""
    _, document_id, kp_ids = _prepare(client, auth)
    detail = client.get(f"/api/v1/documents/{document_id}", headers=auth).get_json()["data"]
    assert detail["status"] == Document.STATUS_PARSED
    assert detail["page_count"] == 2
    assert len(kp_ids) >= 1


def test_ac03_knowledge_has_summary_and_page_range(client, auth):
    """AC-03：知识点展示摘要与页码范围。"""
    _, document_id, _ = _prepare(client, auth)
    kps = client.get(f"/api/v1/documents/{document_id}/knowledge", headers=auth).get_json()["data"]
    first = kps[0]
    assert first["summary"]
    assert 1 <= first["page_start"] <= first["page_end"] <= 2
    assert first["title"]


def test_favorite_toggles(client, auth):
    """收藏接口幂等切换。"""
    _, _, kp_ids = _prepare(client, auth)
    first = client.post(f"/api/v1/knowledge/{kp_ids[0]}/favorite", headers=auth).get_json()["data"]
    second = client.post(f"/api/v1/knowledge/{kp_ids[0]}/favorite", headers=auth).get_json()["data"]
    assert first["favorited"] is True
    assert second["favorited"] is False


# ---------------------------- AC-04 出题 ---------------------------- #

def test_ac04_generate_ten_questions(client, auth):
    """AC-04：生成 10 道题，数量与格式符合要求。"""
    _, _, kp_ids = _prepare(client, auth)
    resp = client.post(
        f"/api/v1/knowledge/{kp_ids[0]}/generate-questions",
        json={"count": 10, "difficulty": "medium",
              "types": ["single", "multiple", "boolean", "fill"]},
        headers=auth,
    )
    body = resp.get_json()
    assert body["code"] == 0, body
    assert body["data"]["count"] == 10
    for item in body["data"]["questions"]:
        assert item["question_type"] in ("single", "multiple", "boolean", "fill")
        assert item["question_text"]
        assert item["options"] is not None


def test_generate_questions_rejects_invalid_count(client, auth):
    """count 超出 1~50 视为参数错误。"""
    _, _, kp_ids = _prepare(client, auth)
    resp = client.post(
        f"/api/v1/knowledge/{kp_ids[0]}/generate-questions",
        json={"count": 0, "types": ["single"]}, headers=auth,
    )
    assert resp.status_code == 422
    assert resp.get_json()["code"] == ErrorCode.VALIDATION


def test_generate_questions_rejects_empty_types(client, auth):
    """题型数组不得为空。"""
    _, _, kp_ids = _prepare(client, auth)
    resp = client.post(
        f"/api/v1/knowledge/{kp_ids[0]}/generate-questions",
        json={"count": 3, "types": []}, headers=auth,
    )
    assert resp.status_code == 422
    assert resp.get_json()["code"] == ErrorCode.VALIDATION


def test_questions_list_carries_answer_state(client, auth):
    """题目列表附带当前用户作答状态：未答 answered=False，答后为 True 且记录最近对错；
    不下发答案字段，支持练习页「退出后从未答题继续」。"""
    _, _, kp_ids = _prepare(client, auth)
    qids = _generate_single(client, auth, kp_ids[0], count=2)

    body = client.get(f"/api/v1/questions/{kp_ids[0]}", headers=auth).get_json()
    items = {q["id"]: q for q in body["data"]}
    assert all(items[qid]["answered"] is False for qid in qids)
    assert all(items[qid]["answer_count"] == 0 for qid in qids)
    assert all(items[qid]["last_is_correct"] is None for qid in qids)
    assert all("answer_text" not in items[qid] for qid in qids)

    # 答对第一题后再查：仅该题变为已答且 last_is_correct=True
    correct = db.session.get(Question, qids[0]).answer_text
    resp = client.post(f"/api/v1/questions/{qids[0]}/answer",
                       json={"answer": correct}, headers=auth)
    assert resp.status_code == 200

    body = client.get(f"/api/v1/questions/{kp_ids[0]}", headers=auth).get_json()
    items = {q["id"]: q for q in body["data"]}
    assert items[qids[0]]["answered"] is True
    assert items[qids[0]]["answer_count"] == 1
    assert items[qids[0]]["last_is_correct"] is True
    assert items[qids[1]]["answered"] is False

    # 答错第二题：last_is_correct=False
    wrong = "B" if db.session.get(Question, qids[1]).answer_text != "B" else "C"
    client.post(f"/api/v1/questions/{qids[1]}/answer", json={"answer": wrong}, headers=auth)
    body = client.get(f"/api/v1/questions/{kp_ids[0]}", headers=auth).get_json()
    items = {q["id"]: q for q in body["data"]}
    assert items[qids[1]]["answered"] is True
    assert items[qids[1]]["last_is_correct"] is False


# ---------------------------- AC-05/06 答题与错题 ---------------------------- #

def _generate_single(client, auth, kp_id, count=3):
    """生成单选题并返回题目 ID 列表。"""
    body = client.post(
        f"/api/v1/knowledge/{kp_id}/generate-questions",
        json={"count": count, "types": ["single"]}, headers=auth,
    ).get_json()
    return [q["id"] for q in body["data"]["questions"]]


def test_ac05_correct_answer_is_recorded(client, auth):
    """AC-05：提交正确答案返回正确并保存记录。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]

    correct = db.session.get(Question, qid).answer_text
    body = client.post(f"/api/v1/questions/{qid}/answer",
                       json={"answer": correct}, headers=auth).get_json()
    assert body["data"]["is_correct"] is True
    assert body["data"]["correct_answer"]

    summary = client.get("/api/v1/statistics/summary", headers=auth).get_json()["data"]
    assert summary["total_answered"] == 1
    assert summary["correct_rate"] == 1.0


def test_ac06_wrong_answer_enters_mistakes(client, auth):
    """AC-06：答错后进入错题本。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]

    wrong = "B" if db.session.get(Question, qid).answer_text != "B" else "C"
    body = client.post(f"/api/v1/questions/{qid}/answer",
                       json={"answer": wrong}, headers=auth).get_json()
    assert body["data"]["is_correct"] is False

    mistakes = client.get("/api/v1/mistakes", headers=auth).get_json()["data"]
    assert any(m["question_id"] == qid for m in mistakes)
    assert mistakes[0]["wrong_count"] >= 1


def test_mistake_can_be_removed(client, auth):
    """错题移除（实现补充接口）。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]
    wrong = "B" if db.session.get(Question, qid).answer_text != "B" else "C"
    client.post(f"/api/v1/questions/{qid}/answer", json={"answer": wrong}, headers=auth)

    record_id = client.get("/api/v1/mistakes", headers=auth).get_json()["data"][0]["record_id"]
    assert client.delete(f"/api/v1/mistakes/{record_id}", headers=auth).get_json()["code"] == 0
    assert client.get("/api/v1/mistakes", headers=auth).get_json()["data"] == []


def test_remove_mistake_clears_all_records_of_same_question(client, auth):
    """同一题答错多次时，移除一次必须整题消失（否则旧记录会让它复活）。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]
    wrong = "B" if db.session.get(Question, qid).answer_text != "B" else "C"
    for _ in range(3):
        client.post(f"/api/v1/questions/{qid}/answer", json={"answer": wrong}, headers=auth)

    mistakes = client.get("/api/v1/mistakes", headers=auth).get_json()["data"]
    assert len(mistakes) == 1 and mistakes[0]["wrong_count"] == 3

    record_id = mistakes[0]["record_id"]
    body = client.delete(f"/api/v1/mistakes/{record_id}", headers=auth).get_json()
    assert body["data"]["removed_count"] == 3
    assert client.get("/api/v1/mistakes", headers=auth).get_json()["data"] == []

    # 已移除的记录再次移除按不存在处理
    again = client.delete(f"/api/v1/mistakes/{record_id}", headers=auth)
    assert again.status_code == 404
    assert again.get_json()["code"] == 1011


def test_answer_accepts_displayed_correct_answer(client, auth):
    """接口下发的 correct_answer（"A. 选项全文"）必须能原样提交并判对。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]

    # 先提交一个合法的错误选项，从响应里取回标准答案展示文本
    # （非法选项现在会被 422 拦截，不能再拿来当"探针"）
    question = db.session.get(Question, qid)
    wrong = "B" if question.answer_text != "B" else "C"
    shown = client.post(f"/api/v1/questions/{qid}/answer",
                        json={"answer": wrong}, headers=auth).get_json()["data"]["correct_answer"]
    assert shown.startswith(("A", "B", "C", "D")) and "." in shown

    body = client.post(f"/api/v1/questions/{qid}/answer",
                       json={"answer": shown}, headers=auth).get_json()
    assert body["data"]["is_correct"] is True


# ---------------------------- AC-07/08 复习 ---------------------------- #

def test_ac07_today_review_shows_due_task(client, auth):
    """AC-07：到期任务出现在今日复习；逾期单独标记。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]
    wrong = "B" if db.session.get(Question, qid).answer_text != "B" else "C"
    client.post(f"/api/v1/questions/{qid}/answer", json={"answer": wrong}, headers=auth)

    # 模拟时间推进到次日：把到期时间改到昨天，验证逾期分支
    task = db.session.execute(db.select(ReviewTask)).scalars().first()
    assert task is not None, "答题后应生成复习任务"
    task.due_at = utcnow() - timedelta(days=1)
    db.session.commit()

    data = client.get("/api/v1/review/today", headers=auth).get_json()["data"]
    assert data["total"] >= 1
    assert any(t["id"] == task.id for t in data["overdue"])


def test_ac08_complete_task_updates_next_due(client, auth):
    """AC-08：完成复习后按规则给出下一次到期时间。"""
    _, _, kp_ids = _prepare(client, auth)
    qid = _generate_single(client, auth, kp_ids[0])[0]
    wrong = "B" if db.session.get(Question, qid).answer_text != "B" else "C"
    client.post(f"/api/v1/questions/{qid}/answer", json={"answer": wrong}, headers=auth)

    task = db.session.execute(db.select(ReviewTask)).scalars().first()
    body = client.post(f"/api/v1/review/{task.id}/complete",
                       json={"result": "know"}, headers=auth).get_json()
    assert body["code"] == 0
    assert body["data"]["interval_days"] >= 1
    assert body["data"]["next_due_at"].endswith("Z")
    assert body["data"]["next_due_at"] > utc_iso(utcnow())


# ---------------------------- AC-09 删除文档 ---------------------------- #

def test_ac09_delete_document_cleans_related_data(client, auth, app):
    """AC-09：删除文档后详情不可访问，知识点与文件都被清理。"""
    _, document_id, kp_ids = _prepare(client, auth)
    doc = db.session.get(Document, document_id)
    stored_path = f"{app.config['UPLOAD_FOLDER']}/{doc.file_path}"

    assert client.delete(f"/api/v1/documents/{document_id}", headers=auth).get_json()["code"] == 0

    resp = client.get(f"/api/v1/documents/{document_id}", headers=auth)
    assert resp.status_code == 404
    assert resp.get_json()["code"] == ErrorCode.DOCUMENT_NOT_FOUND

    assert db.session.get(KnowledgePoint, kp_ids[0]) is None
    import os
    assert not os.path.exists(stored_path)


def test_delete_document_keeps_file_when_database_commit_fails(
    client, auth, app, monkeypatch
):
    """数据库删除失败时，原文件仍须可用。"""
    _, document_id, _ = _prepare(client, auth)
    doc = db.session.get(Document, document_id)
    stored_path = f"{app.config['UPLOAD_FOLDER']}/{doc.file_path}"
    user_id = db.session.execute(db.select(User.id)).scalar_one()

    def fail_commit():
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    from app.services import document_service

    with pytest.raises(RuntimeError, match="simulated commit failure"):
        document_service.delete_document(document_id, user_id)

    db.session.rollback()
    import os
    assert os.path.exists(stored_path)


def test_delete_course_cleans_document_files_after_commit(client, auth, app):
    """课程删除提交成功后，应清理其文档文件。"""
    course_id, document_id, _ = _prepare(client, auth)
    doc = db.session.get(Document, document_id)
    stored_path = f"{app.config['UPLOAD_FOLDER']}/{doc.file_path}"

    response = client.delete(f"/api/v1/courses/{course_id}", headers=auth)

    assert response.get_json()["code"] == 0
    import os
    assert not os.path.exists(stored_path)


# ---------------------------- AC-10 提问 ---------------------------- #

def test_ac10_ask_returns_page_sources(client, auth):
    """AC-10：提问返回可用页码来源。"""
    _, _, kp_ids = _prepare(client, auth)
    body = client.post(f"/api/v1/knowledge/{kp_ids[0]}/ask",
                       json={"question": "什么是缓存一致性？"}, headers=auth).get_json()
    assert body["code"] == 0
    assert body["data"]["answer"]
    sources = body["data"]["sources"]
    assert sources and sources[0]["page_start"] >= 1


# ---------------------------- 统计与打卡 ---------------------------- #

def test_checkin_is_idempotent(client, auth):
    """打卡：同一天重复调用不报错，连续天数为 1。"""
    first = client.post("/api/v1/checkin", headers=auth).get_json()["data"]
    second = client.post("/api/v1/checkin", headers=auth).get_json()["data"]
    assert first["checked_in_today"] is True
    assert second["streak_days"] == 1
    assert second["study_days"] == 1

    summary = client.get("/api/v1/statistics/summary", headers=auth).get_json()["data"]
    assert summary["checked_in_today"] is True
