"""统计卡详情接口：学习日历、今日答题明细、总正确率分解。"""

from test_report import _prepare_answered

API = "/api/v1"


def test_checkin_dates_returns_marked_days(client, auth):
    """日历接口返回打卡日期，累计与连续天数一致。"""
    client.post(f"{API}/checkin", headers=auth)
    data = client.get(f"{API}/statistics/checkins", headers=auth).get_json()["data"]
    assert data["total"] == 1
    assert data["streak_days"] == 1
    assert len(data["dates"]) == 1
    assert len(data["dates"][0]) == 10


def test_answer_details_and_accuracy(client, auth):
    """答题后详情接口给出明细，正确率聚合与汇总口径一致。"""
    _prepare_answered(client, auth)
    summary = client.get(f"{API}/statistics/summary", headers=auth).get_json()["data"]

    answers = client.get(f"{API}/statistics/answers", headers=auth).get_json()["data"]
    assert answers["total"] == 2
    assert len(answers["items"]) == 2
    assert all(item["course_name"] and item["knowledge_title"] for item in answers["items"])

    accuracy = client.get(f"{API}/statistics/accuracy", headers=auth).get_json()["data"]
    assert accuracy["total"] == summary["total_answered"]
    assert accuracy["correct"] == round(summary["correct_rate"] * summary["total_answered"])
    assert accuracy["by_course"] and accuracy["by_knowledge"]
