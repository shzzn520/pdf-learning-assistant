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
    # 按用户聚合：两条记录（今天 + 3 天前）属于同一个人，列表只有一行
    assert checkins["total"] == 1
    assert checkins["checkin_records"] == 2

    friendships = client.get("/api/v1/admin/friendships", headers=KEY).get_json()["data"]
    assert friendships["total"] == 1
    assert friendships["items"][0]["user"] == "甲同学"
    assert friendships["items"][0]["friend"] == "乙同学"


def test_checkin_search_by_user_and_range(client):
    """打卡按用户聚合：一人一行，行上是最近一次；累计/连续仍按全量算。"""
    ids = _seed_details(client)
    uid = ids["u1"]
    today = date.today()
    with client.application.app_context():
        db.session.add_all([
            Checkin(user_id=uid, checkin_date=today - timedelta(days=1)),
            Checkin(user_id=uid, checkin_date=today - timedelta(days=2)),
        ])
        db.session.commit()

    by_user = client.get(f"/api/v1/admin/checkins?user_id={uid}", headers=KEY).get_json()["data"]
    assert by_user["total"] == 1           # 4 条记录 = 1 个人
    assert by_user["checkin_records"] == 4
    row = by_user["items"][0]
    assert row["checkin_date"] == today.isoformat()   # 行上是最近一次
    assert row["checkin_days"] == 4
    assert row["streak"] == 4  # today 起连续 4 天
    assert row["first_date"] == (today - timedelta(days=3)).isoformat()

    other = client.get(f"/api/v1/admin/checkins?user_id={ids['u2']}", headers=KEY).get_json()["data"]
    assert other["total"] == 0

    assert client.get("/api/v1/admin/checkins?range=7d", headers=KEY).get_json()["data"]["total"] == 1
    assert client.get("/api/v1/admin/checkins?range=30d", headers=KEY).get_json()["data"]["total"] == 1
    assert client.get("/api/v1/admin/checkins?range=today", headers=KEY).get_json()["data"]["total"] == 1

    detail = client.get(f"/api/v1/admin/users/{uid}/checkins", headers=KEY).get_json()["data"]
    assert detail["total"] == 4
    assert detail["streak"] == 4
    assert len(detail["recent"]) == 30
    assert sum(1 for day in detail["recent"] if day["checked"]) == 4
    assert detail["recent"][-1]["is_today"] is True
    assert detail["recent"][-1]["checked"] is True

    missing = client.get("/api/v1/admin/users/99999/checkins", headers=KEY).get_json()
    assert missing["code"] != 0


def test_checkin_list_one_row_per_user(client):
    """多人多天打卡：列表每人只出现一行，行上是各自最近一次打卡。"""
    ids = _seed_details(client)
    u1, u2 = ids["u1"], ids["u2"]
    today = date.today()
    with client.application.app_context():
        db.session.add_all([
            Checkin(user_id=u1, checkin_date=today - timedelta(days=1)),
            Checkin(user_id=u2, checkin_date=today),
            Checkin(user_id=u2, checkin_date=today - timedelta(days=2)),
        ])
        db.session.commit()

    data = client.get("/api/v1/admin/checkins", headers=KEY).get_json()["data"]
    assert data["total"] == 2                 # 两个用户
    assert data["checkin_records"] == 5       # u1 三天 + u2 两天
    assert len(data["items"]) == 2

    by_user = {row["user_id"]: row for row in data["items"]}
    assert set(by_user) == {u1, u2}
    assert by_user[u1]["checkin_date"] == today.isoformat()
    assert by_user[u2]["checkin_date"] == today.isoformat()
    assert by_user[u1]["checkin_days"] == 3
    assert by_user[u2]["checkin_days"] == 2

    # 概览的实体条数与列表口径一致（人数），次数另见 checkins
    overview = client.get("/api/v1/admin/overview", headers=KEY).get_json()["data"]
    assert overview["checkin_users"] == 2
    assert overview["checkins"] == 5


def test_checkin_detail_returns_exact_times(client):
    """打卡详情要给出具体打卡时刻（几点打的），而不只是日期。

    列表行只有相对时间，审核时需要精确到分秒的时刻；口径仍是 UTC 存储、
    前端本地化，因此这里只校验确实返回了该条记录的时间戳。
    """
    ids = _seed_details(client)
    uid = ids["u1"]
    moment = datetime(2026, 12, 10, 1, 5, 30)

    with client.application.app_context():
        # 种子已为 u1 建了今天的打卡，这里把它改成确定时刻，避免触发唯一约束
        row = Checkin.query.filter_by(user_id=uid, checkin_date=date.today()).first()
        row.created_at = moment
        db.session.commit()

    detail = client.get(f"/api/v1/admin/users/{uid}/checkins", headers=KEY).get_json()["data"]
    assert detail["records"], "应返回最近打卡时刻列表"
    first = detail["records"][0]
    assert first["date"] == date.today().isoformat()
    # 时间戳带 UTC 标识（Z）；纯日期字段（date / checkin_date）仍为 YYYY-MM-DD
    assert first["checkin_at"] == "2026-12-10T01:05:30Z"
    assert detail["today_at"] == "2026-12-10T01:05:30Z"
    # 最多返回 10 条，避免详情面板无限增长
    assert len(detail["records"]) <= 10


def test_checkin_streak_breaks_when_gap(client):
    """断一天后连续天数只算到断点，不把历史累计当连续。"""
    ids = _seed_details(client)
    uid = ids["u1"]

    # 种子数据只有 today 与 today-3，中间断档
    detail = client.get(f"/api/v1/admin/users/{uid}/checkins", headers=KEY).get_json()["data"]
    assert detail["total"] == 2
    assert detail["streak"] == 1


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


def test_course_detail(client):
    """课程详情：归属用户 + 文档清单（各带知识点/题目/作答量）+ 全课程汇总。"""
    ids = _seed_details(client)
    res = client.get(f"/api/v1/admin/courses/{ids['c1']}", headers=KEY).get_json()
    assert res["code"] == 0
    course = res["data"]
    assert course["name"] == "甲的课程"
    assert course["owner"] == "甲同学"
    assert course["stats"]["documents"] == 1
    assert course["stats"]["knowledge_points"] == 1
    assert course["stats"]["questions"] == 1
    assert course["stats"]["answers"] == 2
    doc = course["documents"][0]
    assert doc["filename"] == "a.pdf"
    assert doc["knowledge_points"] == 1
    assert doc["questions"] == 1
    assert doc["answers"] == 2


def test_knowledge_point_detail(client):
    """知识点详情：正文/来源位置 + 归属链路 + 旗下题目与作答统计。"""
    ids = _seed_details(client)
    res = client.get(f"/api/v1/admin/knowledge-points/{ids['kp']}", headers=KEY).get_json()
    assert res["code"] == 0
    kp = res["data"]
    assert kp["title"] == "光合作用"
    assert kp["content"] == "叶绿体中进行"
    assert kp["content_truncated"] is False
    assert kp["document"]["filename"] == "a.pdf"
    assert kp["course"]["name"] == "甲的课程"
    assert kp["owner"] == "甲同学"
    assert kp["stats"]["questions"] == 1
    assert kp["stats"]["answers"] == 2
    assert kp["stats"]["correct"] == 1
    assert kp["stats"]["wrong"] == 1
    assert kp["stats"]["accuracy"] == 0.5
    assert kp["questions"][0]["question_text"] == "光合作用的场所是？"


def test_remove_knowledge_point_cascades_only_target(client):
    """删除知识点：连带删除旗下题目与答题记录，同文档其它知识点与文档本身不受影响。"""
    ids = _seed_details(client)
    with client.application.app_context():
        other = KnowledgePoint(
            document_id=ids["d1"], title="呼吸作用", content="线粒体中进行", page_start=4, page_end=5
        )
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    res = client.delete(f"/api/v1/admin/knowledge-points/{ids['kp']}", headers=KEY).get_json()
    assert res["code"] == 0
    assert res["data"]["deleted"] is True
    assert res["data"]["questions"] == 1

    with client.application.app_context():
        assert db.session.get(KnowledgePoint, ids["kp"]) is None
        assert db.session.get(KnowledgePoint, other_id) is not None
        assert db.session.query(Question).filter(Question.knowledge_point_id == ids["kp"]).count() == 0
        assert db.session.query(AnswerRecord).count() == 0
        assert db.session.get(Document, ids["d1"]) is not None


def test_course_and_knowledge_detail_require_key_and_handle_missing(client):
    """课程 / 知识点详情与删除同样要求密钥；不存在的资源返回对应错误码。"""
    ids = _seed_details(client)
    assert client.get(f"/api/v1/admin/courses/{ids['c1']}").status_code == 403
    assert client.get(f"/api/v1/admin/knowledge-points/{ids['kp']}").status_code == 403
    assert client.delete(f"/api/v1/admin/knowledge-points/{ids['kp']}").status_code == 403

    missing_course = client.get("/api/v1/admin/courses/99999", headers=KEY)
    assert missing_course.status_code == 404
    assert missing_course.get_json()["code"] == 1001

    missing_kp = client.get("/api/v1/admin/knowledge-points/99999", headers=KEY)
    assert missing_kp.status_code == 404
    assert missing_kp.get_json()["code"] == 1003

    gone = client.delete("/api/v1/admin/knowledge-points/99999", headers=KEY).get_json()
    assert gone["code"] == 0
    assert gone["data"]["deleted"] is False
