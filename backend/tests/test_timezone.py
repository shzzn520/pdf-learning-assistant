"""时区口径回归测试：业务「今天」一律按北京时间（UTC+8）计算。

背景：库中存 naive UTC，旧实现里管理后台用 date.today()（服务器本地日）过滤，
用户端统计用 utcnow().date()，两端在 UTC+8 的 00:00–08:00 之间会错位一天。
本文件把业务时钟固定在「本地 2026-12-10」，任何时刻运行结果一致。
"""

from datetime import date, datetime, timedelta

import pytest

from app import create_app
from app.clock import LOCAL_OFFSET, local_day_bounds
from app.config import TestConfig
from app.extensions import db
from app.models import (
    AnswerRecord, Checkin, Course, Document, KnowledgePoint, Question,
    ReviewTask, User,
)
from app.services import admin_service, stats_service

ADMIN_KEY = "test-admin-key"
FIXED_DAY = date(2026, 12, 10)                       # 本地业务日
LOCAL_MIDNIGHT_UTC = datetime(2026, 12, 9, 16, 0)    # 本地 12-10 00:00 对应的 UTC 时刻


class TZConfig(TestConfig):
    ADMIN_KEY = ADMIN_KEY


@pytest.fixture()
def app():
    application = create_app(TZConfig)
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def frozen_day(monkeypatch):
    """把 admin/stats 的「今天」固定为本地 FIXED_DAY。"""
    monkeypatch.setattr(admin_service, "local_today", lambda: FIXED_DAY)
    monkeypatch.setattr(stats_service, "local_today", lambda: FIXED_DAY)
    return FIXED_DAY


def _login(client, nickname="时区同学"):
    body = client.post("/api/v1/auth/test-login", json={"nickname": nickname}).get_json()
    return {"Authorization": f"Bearer {body['data']['token']}"}, body["data"]["user"]["id"]


def _seed_question(user_id: int):
    """直接落库一题单选（A 为正确项），避免依赖上传与模型。"""
    course = Course(user_id=user_id, name="时区测试课")
    db.session.add(course)
    db.session.flush()

    document = Document(
        course_id=course.id, filename="tz.pdf", file_path="tz.pdf",
        file_size=1, status=Document.STATUS_PARSED, page_count=1, file_format="pdf",
    )
    db.session.add(document)
    db.session.flush()

    kp = KnowledgePoint(document_id=document.id, title="时区知识点", content="内容",
                        summary="摘要", page_start=1, page_end=1, section_title="第 1 页")
    db.session.add(kp)
    db.session.flush()

    question = Question(
        knowledge_point_id=kp.id, question_type="single", difficulty="easy",
        question_text="哪一项正确？", options=["甲", "乙", "丙", "丁"],
        answer_text="A", source_type="ai",
    )
    db.session.add(question)
    db.session.commit()
    return question.id, kp.id


# ------------------------------------------------ 基础换算

def test_local_day_bounds_is_utc_minus_8_hours():
    """本地日区间 = 本地 00:00 往前推 8 小时（UTC 16:00 前一日）。"""
    start, end = local_day_bounds(FIXED_DAY)
    assert start == LOCAL_MIDNIGHT_UTC
    assert end - start == timedelta(days=1)
    assert LOCAL_OFFSET == timedelta(hours=8)


# ------------------------------------------------ 管理后台「今日」

def test_admin_overview_counts_local_midnight_user(client, frozen_day):
    """本地 00:05 注册算今日，本地 23:55（UTC 前一日的 15:55）算昨日。"""
    db.session.add_all([
        User(nickname="零点后注册", created_at=LOCAL_MIDNIGHT_UTC + timedelta(minutes=5)),
        User(nickname="昨晚注册", created_at=LOCAL_MIDNIGHT_UTC - timedelta(minutes=5)),
    ])
    db.session.commit()

    body = client.get("/api/v1/admin/overview", headers={"X-Admin-Key": ADMIN_KEY}).get_json()
    assert body["data"]["users"] == 2
    assert body["data"]["new_users_today"] == 1

    listing = client.get(
        "/api/v1/admin/users?today=1", headers={"X-Admin-Key": ADMIN_KEY}
    ).get_json()["data"]
    assert listing["total"] == 1
    assert listing["items"][0]["nickname"] == "零点后注册"


def test_admin_answers_today_uses_local_day(client, frozen_day):
    """本地 00:10 的答题计入今日，本地 23:50 的不计。"""
    db.session.add(User(nickname="答题用户"))
    db.session.commit()
    user_id = db.session.execute(db.select(User.id)).scalars().first()
    question_id, _ = _seed_question(user_id)

    db.session.add_all([
        AnswerRecord(user_id=user_id, question_id=question_id, user_answer="A",
                     is_correct=True, answered_at=LOCAL_MIDNIGHT_UTC + timedelta(minutes=10)),
        AnswerRecord(user_id=user_id, question_id=question_id, user_answer="B",
                     is_correct=False, answered_at=LOCAL_MIDNIGHT_UTC - timedelta(minutes=10)),
    ])
    db.session.commit()

    body = client.get("/api/v1/admin/answers?today=1",
                      headers={"X-Admin-Key": ADMIN_KEY}).get_json()["data"]
    assert body["total"] == 1
    assert body["items"][0]["is_correct"] is True


# ------------------------------------------------ 打卡与积分

def test_checkin_records_local_date(client, frozen_day):
    """凌晨打卡记录的是本地日期，而不是 UTC 的前一天。"""
    headers, _ = _login(client)
    body = client.post("/api/v1/checkin", headers=headers).get_json()

    assert body["data"]["checkin_date"] == FIXED_DAY.isoformat()
    row = db.session.execute(db.select(Checkin)).scalars().one()
    assert row.checkin_date == FIXED_DAY


def test_summary_answered_today_uses_local_day(client, frozen_day):
    """「今日答题数」按本地日起点统计。"""
    headers, user_id = _login(client)
    question_id, _ = _seed_question(user_id)
    db.session.add_all([
        AnswerRecord(user_id=user_id, question_id=question_id, user_answer="A",
                     is_correct=True, answered_at=LOCAL_MIDNIGHT_UTC + timedelta(minutes=1)),
        AnswerRecord(user_id=user_id, question_id=question_id, user_answer="A",
                     is_correct=True, answered_at=LOCAL_MIDNIGHT_UTC - timedelta(minutes=1)),
    ])
    db.session.commit()

    body = client.get("/api/v1/statistics/summary", headers=headers).get_json()["data"]
    assert body["answered_today"] == 1
    assert body["total_answered"] == 2


# ------------------------------------------------ 答题校验与复习幂等

def test_invalid_option_is_rejected_and_not_recorded(client, frozen_day):
    """单选提交 "Z" 应 422，且不产生答题记录。"""
    headers, user_id = _login(client)
    question_id, _ = _seed_question(user_id)

    resp = client.post(f"/api/v1/questions/{question_id}/answer",
                       json={"answer": "Z"}, headers=headers)

    assert resp.status_code == 422
    assert resp.get_json()["code"] == 1007
    assert db.session.execute(db.select(db.func.count(AnswerRecord.id))).scalar_one() == 0


def test_valid_option_still_accepted(client, frozen_day):
    """回归：合法答案（字母或选项原文）仍能正常判分。"""
    headers, user_id = _login(client)
    question_id, _ = _seed_question(user_id)

    body = client.post(f"/api/v1/questions/{question_id}/answer",
                       json={"answer": "甲"}, headers=headers).get_json()
    assert body["data"]["is_correct"] is True


def test_repeat_answer_advances_review_only_once(client, frozen_day):
    """同一知识点当天重复作答只推进一次复习间隔，但答题历史都保留。"""
    headers, user_id = _login(client)
    question_id, _ = _seed_question(user_id)

    for _ in range(3):
        assert client.post(f"/api/v1/questions/{question_id}/answer",
                           json={"answer": "A"}, headers=headers).status_code == 200

    task = db.session.execute(db.select(ReviewTask)).scalars().one()
    assert task.review_count == 1
    # 三条答题记录都保留，用于统计与错题历史
    assert db.session.execute(db.select(db.func.count(AnswerRecord.id))).scalar_one() == 3


def test_utc_iso_handles_naive_and_aware():
    """序列化统一输出带 Z 的 UTC；带偏移的输入先换算为 UTC，None 原样返回。"""
    from datetime import timezone

    from app.clock import iso_or_date, utc_iso

    assert utc_iso(datetime(2026, 12, 16, 8, 14, 11)) == "2026-12-16T08:14:11Z"
    aware = datetime(2026, 12, 16, 16, 14, 11, tzinfo=timezone(timedelta(hours=8)))
    assert utc_iso(aware) == "2026-12-16T08:14:11Z"
    assert utc_iso(None) is None
    # 纯日期字段不受影响，仍为 YYYY-MM-DD
    assert iso_or_date(date(2026, 12, 16)) == "2026-12-16"


def test_api_timestamps_carry_utc_designator(client):
    """接口返回的时间戳带 UTC 标识 Z，调用方无需猜测时区。"""
    headers, _ = _login(client)
    body = client.get("/api/v1/auth/me", headers=headers).get_json()
    created_at = body["data"]["user"]["created_at"]
    assert created_at.endswith("Z")
    parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    assert parsed.utcoffset() == timedelta(0)
