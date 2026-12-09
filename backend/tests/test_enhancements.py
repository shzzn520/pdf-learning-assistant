"""新增增强接口测试：全局收藏、跨课程检索、Markdown 讲义导出、错题变式巩固。"""

from conftest import make_pdf, upload_pdf

from app.extensions import db
from app.models import Question


def _seed_doc_with_kp(client, auth, course_name="操作系统", text="Process scheduling and deadlock prevention in OS."):
    c_resp = client.post("/api/v1/courses", json={"name": course_name}, headers=auth)
    course_id = c_resp.get_json()["data"]["id"]
    u_resp = upload_pdf(client, auth, course_id, make_pdf([text]), filename="os_notes.pdf")
    doc_id = u_resp.get_json()["data"]["document_id"]
    k_resp = client.get(f"/api/v1/documents/{doc_id}/knowledge", headers=auth)
    kps = k_resp.get_json()["data"]
    return course_id, doc_id, kps


def test_favorites_and_search(client, auth, other_auth):
    course_id, doc_id, kps = _seed_doc_with_kp(client, auth)
    kp_id = kps[0]["id"]

    # 未收藏时列表为空
    fav_empty = client.get("/api/v1/knowledge/favorites", headers=auth).get_json()["data"]
    assert fav_empty == []

    # 收藏后出现在全局收藏列表中，且携带课程/文档信息
    client.post(f"/api/v1/knowledge/{kp_id}/favorite", headers=auth)
    fav_list = client.get("/api/v1/knowledge/favorites", headers=auth).get_json()["data"]
    assert len(fav_list) == 1
    assert fav_list[0]["id"] == kp_id
    assert fav_list[0]["course_id"] == course_id
    assert fav_list[0]["course_name"] == "操作系统"
    assert fav_list[0]["document_name"] == "os_notes.pdf"
    assert fav_list[0]["favorited"] is True

    # 跨课程检索：命中关键词、空关键词返回空、其他用户不可见
    hit = client.get("/api/v1/knowledge/search?q=deadlock", headers=auth).get_json()["data"]
    assert len(hit) == 1
    assert hit[0]["id"] == kp_id
    assert hit[0]["favorited"] is True

    empty_q = client.get("/api/v1/knowledge/search?q=", headers=auth).get_json()["data"]
    assert empty_q == []

    other_hit = client.get("/api/v1/knowledge/search?q=deadlock", headers=other_auth).get_json()["data"]
    assert other_hit == []

    # 删除文档后，收藏与检索均不再返回
    client.delete(f"/api/v1/documents/{doc_id}", headers=auth)
    assert client.get("/api/v1/knowledge/favorites", headers=auth).get_json()["data"] == []
    assert client.get("/api/v1/knowledge/search?q=deadlock", headers=auth).get_json()["data"] == []


def test_export_markdown(client, auth, other_auth):
    _course_id, doc_id, kps = _seed_doc_with_kp(
        client, auth, course_name="计算机网络", text="TCP three-way handshake and congestion control."
    )

    resp = client.get(f"/api/v1/documents/{doc_id}/export", headers=auth)
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["document_id"] == doc_id
    assert data["filename"].endswith(".md")
    assert "# os_notes.pdf" in data["markdown"]
    assert kps[0]["title"] in data["markdown"]
    assert "第 1 页" in data["markdown"]

    # 越权校验
    forbidden = client.get(f"/api/v1/documents/{doc_id}/export", headers=other_auth)
    assert forbidden.status_code == 403


def test_mistake_variant_generation(client, auth, other_auth):
    _course_id, _doc_id, kps = _seed_doc_with_kp(
        client, auth, course_name="数据结构", text="Binary search tree average lookup time is O(log n)."
    )
    kp_id = kps[0]["id"]

    gen_resp = client.post(
        f"/api/v1/knowledge/{kp_id}/generate-questions",
        json={"knowledge_point_id": kp_id, "count": 1, "difficulty": "medium", "types": ["single"]},
        headers=auth,
    )
    q_id = gen_resp.get_json()["data"]["questions"][0]["id"]

    # 生成错题记录（提交一个合法但错误的选项；非法选项会被 422 拦截）
    question = db.session.get(Question, q_id)
    wrong = "B" if question.answer_text != "B" else "C"
    client.post(f"/api/v1/questions/{q_id}/answer", json={"answer": wrong}, headers=auth)

    # 变式巩固：返回新题且不下发答案（防作弊）
    v_resp = client.post(f"/api/v1/mistakes/{q_id}/variant", headers=auth)
    assert v_resp.status_code == 200
    v_data = v_resp.get_json()["data"]
    variant = v_data["question"]
    assert variant["id"] != q_id
    assert variant["knowledge_point_id"] == kp_id
    assert "answer_text" not in variant
    assert variant["question_text"]

    # 新生成的变式题可正常提交作答
    ans_resp = client.post(
        f"/api/v1/questions/{variant['id']}/answer",
        json={"answer": "A"},
        headers=auth,
    )
    assert ans_resp.status_code == 200
    assert "is_correct" in ans_resp.get_json()["data"]

    # 越权校验
    forbidden = client.post(f"/api/v1/mistakes/{q_id}/variant", headers=other_auth)
    assert forbidden.status_code == 403


def test_mistake_variant_requires_own_wrong_record(client, auth):
    """只有本人的有效错题才能生成变式：未答错的题不应被当作错题触发 AI 生成。"""
    _, _, kps = _seed_doc_with_kp(
        client, auth, course_name="计算机网络",
        text="TCP uses a three-way handshake to establish a reliable connection."
    )
    kp_id = kps[0]["id"]
    gen = client.post(
        f"/api/v1/knowledge/{kp_id}/generate-questions",
        json={"knowledge_point_id": kp_id, "count": 1, "difficulty": "medium", "types": ["single"]},
        headers=auth,
    ).get_json()["data"]["questions"][0]["id"]

    # 该题尚未作答，不存在错题记录
    resp = client.post(f"/api/v1/mistakes/{gen}/variant", headers=auth)
    assert resp.status_code == 404
