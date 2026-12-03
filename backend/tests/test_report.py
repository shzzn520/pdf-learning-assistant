"""学情报告测试：按天趋势、薄弱知识点与复习完成率聚合。"""

from app.services import stats_service
from conftest import make_pdf, upload_pdf

API = "/api/v1"


def _prepare_answered(client, auth):
    """课程 + 文档 + 题目，并答错一题，形成可统计的数据。"""
    course = client.post(
        f"{API}/courses", json={"name": "报告课程"}, headers=auth
    ).get_json()["data"]
    uploaded = upload_pdf(client, auth, course["id"], make_pdf([
        "缓存一致性保证副本数据一致。写回策略延迟写入主存。",
    ])).get_json()["data"]
    kp = client.get(
        f"{API}/documents/{uploaded['document_id']}/knowledge", headers=auth
    ).get_json()["data"][0]
    client.post(
        f"{API}/knowledge/{kp['id']}/generate-questions",
        json={"knowledge_point_id": kp["id"], "count": 2, "difficulty": "easy",
              "types": ["single", "fill"]},
        headers=auth,
    )
    for question in client.get(f"{API}/questions/{kp['id']}", headers=auth).get_json()["data"]:
        answer = "A" if question["question_type"] == "single" else "错误答案"
        client.post(f"{API}/questions/{question['id']}/answer", json={"answer": answer}, headers=auth)
    return kp


def test_report_api_aggregates_answers(client, auth):
    """报告接口返回按天趋势、正确率与薄弱知识点。"""
    kp = _prepare_answered(client, auth)
    data = client.get(f"{API}/statistics/report?days=7", headers=auth).get_json()["data"]
    assert data["days"] == 7
    assert len(data["daily"]) == 7
    assert sum(item["answered"] for item in data["daily"]) == 2
    assert data["weak_points"], "答错的知识点应进入薄弱列表"
    assert data["weak_points"][0]["knowledge_point_id"] == kp["id"]
    assert data["range"]["end"] >= data["range"]["start"]


def test_report_days_are_clamped(app, client, auth):
    """天数非法时兜底 7，上限 90，避免构造过大的趋势数组。"""
    for raw, expected in (("abc", 7), ("0", 1), ("999", 90)):
        data = client.get(f"{API}/statistics/report?days={raw}", headers=auth).get_json()["data"]
        assert data["days"] == expected
        assert len(data["daily"]) == expected


def test_explain_mistake_returns_sources(client, auth):
    """错题讲解接口返回错因归类与原文来源（Mock 模式模板兜底）。"""
    _prepare_answered(client, auth)
    mistakes = client.get(f"{API}/mistakes", headers=auth).get_json()["data"]
    assert mistakes
    body = client.post(
        f"{API}/mistakes/{mistakes[0]['question_id']}/explain", headers=auth
    ).get_json()
    assert body["code"] == 0
    data = body["data"]
    assert data["category"]
    assert data["explanation"]
    assert data["sources"] and {"page_start", "page_end"} <= set(data["sources"][0])
