"""全站管理员后台接口测试：鉴权、聚合统计、级联删除。"""

from datetime import date, datetime, timedelta

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import (
    AnswerRecord,
    Checkin,
    Course,
    Document,
    Friendship,
    KnowledgePoint,
    Question,
    User,
)


class AdminTestConfig(TestConfig):
    ADMIN_KEY = "test-admin-key"


class NoKeyConfig(AdminTestConfig):
    ADMIN_KEY = ""


@pytest.fixture()
def client():
    app = create_app(AdminTestConfig)
    with app.test_client() as c:
        yield c
    with app.app_context():
        db.drop_all()


@pytest.fixture()
def no_key_client():
    app = create_app(NoKeyConfig)
    with app.test_client() as c:
        yield c
    with app.app_context():
        db.drop_all()


KEY = {"X-Admin-Key": "test-admin-key"}


def _seed(client):
    """通过测试登录接口建立两套用户数据，模拟全站多用户场景。"""
    from app import create_app

    with client.application.app_context():
        u1 = User(nickname="甲同学")
        u2 = User(nickname="乙同学")
        db.session.add_all([u1, u2])
        db.session.commit()
        c1 = Course(user_id=u1.id, name="甲的课程")
        c2 = Course(user_id=u2.id, name="乙的课程")
        db.session.add_all([c1, c2])
        db.session.commit()
        d1 = Document(course_id=c1.id, filename="a.pdf", file_path="a.pdf", file_size=10)
        d2 = Document(course_id=c2.id, filename="b.pdf", file_path="b.pdf", file_size=10)
        db.session.add_all([d1, d2])
        db.session.commit()
        return {"u1": u1.id, "u2": u2.id, "c1": c1.id, "c2": c2.id, "d1": d1.id, "d2": d2.id}


def test_admin_routes_require_key(client):
    assert client.get("/api/v1/admin/overview").status_code == 403
    assert client.get("/api/v1/admin/overview", headers={"X-Admin-Key": "wrong"}).status_code == 403


def test_admin_disabled_when_no_key(no_key_client):
    resp = no_key_client.get("/api/v1/admin/overview", headers={"X-Admin-Key": "anything"})
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1006


def test_overview_and_lists_are_global(client):
    ids = _seed(client)
    overview = client.get("/api/v1/admin/overview", headers=KEY).get_json()
    assert overview["code"] == 0
    assert overview["data"]["users"] == 2
    assert overview["data"]["courses"] == 2
    assert overview["data"]["documents"] == 2

    users = client.get("/api/v1/admin/users", headers=KEY).get_json()
    assert [u["nickname"] for u in users["data"]["items"]] == ["甲同学", "乙同学"]
    assert users["data"]["items"][0]["courses"] == 1

    courses = client.get("/api/v1/admin/courses", headers=KEY).get_json()
    assert {c["name"] for c in courses["data"]["items"]} == {"甲的课程", "乙的课程"}
    assert all(c["owner"] for c in courses["data"]["items"])

    docs = client.get("/api/v1/admin/documents", headers=KEY).get_json()
    assert {d["filename"] for d in docs["data"]["items"]} == {"a.pdf", "b.pdf"}


def test_keyword_filter(client):
    _seed(client)
    res = client.get("/api/v1/admin/users?keyword=甲", headers=KEY).get_json()
    assert res["data"]["total"] == 1
    assert res["data"]["items"][0]["nickname"] == "甲同学"


def _seed_details(client):
    """在基础数据上补充知识点、题目、答题、打卡、好友，覆盖明细列表接口。"""
    ids = _seed(client)
    with client.application.app_context():
        kp = KnowledgePoint(
            document_id=ids["d1"], title="光合作用", content="叶绿体中进行", page_start=1, page_end=3
        )
        db.session.add(kp)
        db.session.commit()
        q = Question(
            knowledge_point_id=kp.id,
            question_type="single",
            difficulty="easy",
            question_text="光合作用的场所是？",
            answer_text="A",
            options=["叶绿体", "线粒体"],
        )
        db.session.add(q)
        db.session.commit()
        today = date.today()
        db.session.add_all([
            # 今日 + 历史各一条，用于验证 today 过滤
            AnswerRecord(user_id=ids["u1"], question_id=q.id, user_answer="A", is_correct=True),
            AnswerRecord(
                user_id=ids["u1"],
                question_id=q.id,
                user_answer="B",
                is_correct=False,
                answered_at=datetime(2026, 1, 1, 9, 0, 0),
            ),
            Checkin(user_id=ids["u1"], checkin_date=today),
            Checkin(user_id=ids["u1"], checkin_date=today - timedelta(days=3)),
            Friendship(user_id=ids["u1"], friend_id=ids["u2"], status="accepted"),
        ])
        db.session.commit()
        return {**ids, "kp": kp.id, "q": q.id}


def test_detail_lists(client):
    ids = _seed_details(client)

    kps = client.get("/api/v1/admin/knowledge-points", headers=KEY).get_json()["data"]
    assert kps["total"] == 1
    assert kps["items"][0]["title"] == "光合作用"
    assert kps["items"][0]["questions"] == 1
    assert kps["items"][0]["owner"] == "甲同学"

    questions = client.get("/api/v1/admin/questions", headers=KEY).get_json()["data"]
    assert questions["total"] == 1
    assert questions["items"][0]["question_type"] == "single"
    assert questions["items"][0]["knowledge_point"] == "光合作用"

    answers = client.get("/api/v1/admin/answers", headers=KEY).get_json()["data"]
    assert answers["total"] == 2
    assert sum(1 for a in answers["items"] if a["is_correct"]) == 1

    checkins = client.get("/api/v1/admin/checkins", headers=KEY).get_json()["data"]
    assert checkins["total"] == 2

    friendships = client.get("/api/v1/admin/friendships", headers=KEY).get_json()["data"]
    assert friendships["total"] == 1
    assert friendships["items"][0]["user"] == "甲同学"
    assert friendships["items"][0]["friend"] == "乙同学"


def test_today_filter(client):
    _seed_details(client)
    # 用户均为今日创建（默认 created_at），旧数据只在答题/打卡里
    users = client.get("/api/v1/admin/users?today=1", headers=KEY).get_json()["data"]
    assert users["total"] == 2

    answers = client.get("/api/v1/admin/answers?today=1", headers=KEY).get_json()["data"]
    assert answers["total"] == 1
    assert answers["items"][0]["is_correct"] is True

    checkins = client.get("/api/v1/admin/checkins?today=1", headers=KEY).get_json()["data"]
    assert checkins["total"] == 1
    assert checkins["items"][0]["checkin_date"] == date.today().isoformat()


def test_detail_lists_require_key(client):
    _seed_details(client)
    for path in ("knowledge-points", "questions", "answers", "checkins", "friendships"):
        assert client.get(f"/api/v1/admin/{path}").status_code == 403


def test_remove_course_cascades_only_target(client):
    ids = _seed(client)
    res = client.delete(f"/api/v1/admin/courses/{ids['c1']}", headers=KEY).get_json()
    assert res["code"] == 0 and res["data"]["deleted"] is True
    with client.application.app_context():
        assert db.session.get(Course, ids["c1"]) is None
        assert db.session.get(Course, ids["c2"]) is not None
        assert db.session.query(Document).filter(Document.course_id == ids["c1"]).count() == 0
        assert db.session.query(Document).filter(Document.course_id == ids["c2"]).count() == 1


def test_remove_user_cascades_all(client):
    ids = _seed(client)
    res = client.delete(f"/api/v1/admin/users/{ids['u1']}", headers=KEY).get_json()
    assert res["code"] == 0 and res["data"]["deleted"] is True
    with client.application.app_context():
        assert db.session.get(User, ids["u1"]) is None
        assert db.session.get(User, ids["u2"]) is not None
        assert db.session.get(Course, ids["c1"]) is None
        assert db.session.get(Course, ids["c2"]) is not None
        assert db.session.query(Document).count() == 1


def test_document_detail(client):
    """文档详情：基础信息、知识点列表与题量/答题量汇总。"""
    ids = _seed_details(client)
    res = client.get(f"/api/v1/admin/documents/{ids['d1']}", headers=KEY).get_json()
    assert res["code"] == 0
    doc = res["data"]
    assert doc["filename"] == "a.pdf"
    assert doc["course_name"] == "甲的课程"
    assert doc["owner"] == "甲同学"
    assert doc["question_total"] == 1
    assert doc["answer_total"] == 2
    assert doc["knowledge_points"][0]["title"] == "光合作用"
    assert doc["knowledge_points"][0]["questions"] == 1


def test_question_detail(client):
    """题目详情：完整题干/选项 + 知识点/文档/课程归属 + 作答统计。"""
    ids = _seed_details(client)
    res = client.get(f"/api/v1/admin/questions/{ids['q']}", headers=KEY).get_json()
    assert res["code"] == 0
    q = res["data"]
    assert q["question_text"] == "光合作用的场所是？"
    assert q["options"] == ["叶绿体", "线粒体"]
    assert q["knowledge_point"]["title"] == "光合作用"
    assert q["document"]["filename"] == "a.pdf"
    assert q["stats"]["answers"] == 2
    assert q["stats"]["correct"] == 1
    assert q["stats"]["wrong"] == 1
    assert q["stats"]["accuracy"] == 0.5


def test_question_answers_filter_by_correct(client):
    """某题答题记录：correct=1/0 分别只看正确与错误。"""
    ids = _seed_details(client)
    path = f"/api/v1/admin/questions/{ids['q']}/answers"

    all_rows = client.get(path, headers=KEY).get_json()["data"]
    assert all_rows["total"] == 2

    right = client.get(f"{path}?correct=1", headers=KEY).get_json()["data"]
    assert right["total"] == 1
    assert right["items"][0]["is_correct"] is True
    assert right["correct"] == "1"

    wrong = client.get(f"{path}?correct=0", headers=KEY).get_json()["data"]
    assert wrong["total"] == 1
    assert wrong["items"][0]["is_correct"] is False
    assert wrong["items"][0]["user_answer"] == "B"


def test_answers_list_filter_by_correct(client):
    """全站答题记录同样支持 correct 筛选。"""
    _seed_details(client)
    right = client.get("/api/v1/admin/answers?correct=1", headers=KEY).get_json()["data"]
    assert right["total"] == 1 and right["items"][0]["is_correct"] is True
    wrong = client.get("/api/v1/admin/answers?correct=0", headers=KEY).get_json()["data"]
    assert wrong["total"] == 1 and wrong["items"][0]["is_correct"] is False


def test_detail_endpoints_require_key_and_handle_missing(client):
    ids = _seed_details(client)
    assert client.get(f"/api/v1/admin/documents/{ids['d1']}").status_code == 403
    assert client.get(f"/api/v1/admin/questions/{ids['q']}").status_code == 403

    missing_doc = client.get("/api/v1/admin/documents/99999", headers=KEY)
    assert missing_doc.status_code == 404
    assert missing_doc.get_json()["code"] == 1002

    missing_q = client.get("/api/v1/admin/questions/99999", headers=KEY)
    assert missing_q.status_code == 404
    assert missing_q.get_json()["code"] == 1004

    missing_answers = client.get("/api/v1/admin/questions/99999/answers", headers=KEY)
    assert missing_answers.status_code == 404


def test_document_detail_preview_url_only_for_image(client):
    """文档详情：图片类文档下发签名预览地址，非图片为空串。"""
    ids = _seed_details(client)
    with client.application.app_context():
        img = Document(
            course_id=ids["c1"], filename="shot.png", file_path="shot.png",
            file_size=123, file_format="image", status="parsed",
        )
        db.session.add(img)
        db.session.commit()
        img_id = img.id

    image_doc = client.get(f"/api/v1/admin/documents/{img_id}", headers=KEY).get_json()["data"]
    assert image_doc["preview_url"].startswith(f"/api/v1/documents/{img_id}/raw?exp=")
    assert "sig=" in image_doc["preview_url"]

    pdf_doc = client.get(f"/api/v1/admin/documents/{ids['d1']}", headers=KEY).get_json()["data"]
    assert pdf_doc["preview_url"] == ""
