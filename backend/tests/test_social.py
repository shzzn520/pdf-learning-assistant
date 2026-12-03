"""学习与社交激励：打卡积分、好友关系、排行榜。"""

from datetime import timedelta

from app.extensions import db
from app.models import Course, Document, KnowledgePoint, ReviewTask, User, utcnow

API = "/api/v1"


def _user_id(app, nickname):
    with app.app_context():
        return db.session.execute(
            db.select(User.id).where(User.nickname == nickname)
        ).scalar_one()


def _numeric_values(node):
    """递归收集响应中的数值，用于断言他人积分没有出现在任何字段。"""
    if isinstance(node, dict):
        for value in node.values():
            yield from _numeric_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _numeric_values(value)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        yield node


def _make_task(app, nickname):
    """直接建一条待复习任务，避开 AI 解析以便专注测试积分链路。"""
    with app.app_context():
        uid = db.session.execute(
            db.select(User.id).where(User.nickname == nickname)
        ).scalar_one()
        course = Course(user_id=uid, name="积分测试课程")
        db.session.add(course)
        db.session.flush()
        doc = Document(course_id=course.id, filename="demo.pdf", file_path="demo.pdf")
        db.session.add(doc)
        db.session.flush()
        kp = KnowledgePoint(document_id=doc.id, title="测试知识点", content="内容")
        db.session.add(kp)
        db.session.flush()
        task = ReviewTask(
            user_id=uid,
            knowledge_point_id=kp.id,
            due_at=utcnow() + timedelta(days=1),
            status=ReviewTask.STATUS_PENDING,
        )
        db.session.add(task)
        db.session.commit()
        return task.id


def test_checkin_awards_points_once_per_day(client, auth, app):
    """同一天重复打卡：不重复加分，already_checked_in 给出明确状态。"""
    first = client.post(f"{API}/checkin", headers=auth).get_json()["data"]
    assert first["points_earned"] == 10
    assert first["points_total"] == 10
    assert first["already_checked_in"] is False

    second = client.post(f"{API}/checkin", headers=auth).get_json()["data"]
    assert second["already_checked_in"] is True
    assert second["points_earned"] == 0
    assert second["points_total"] == 10

    points = client.get(f"{API}/points", headers=auth).get_json()["data"]
    assert points["points"] == 10
    assert points["today_points"] == 10
    assert len(points["records"]) == 1
    assert points["records"][0]["reason"] == "checkin"

    summary = client.get(f"{API}/statistics/summary", headers=auth).get_json()["data"]
    assert summary["points"] == 10
    assert summary["today_points"] == 10


def test_review_complete_awards_points_and_rejects_repeat(client, auth, app):
    """完成复习自动加分；同一任务状态校验阻止重复加分。"""
    task_id = _make_task(app, "答辩同学")
    done = client.post(
        f"{API}/review/{task_id}/complete", json={"result": "know"}, headers=auth
    ).get_json()
    assert done["code"] == 0
    assert done["data"]["points_earned"] == 10
    assert done["data"]["points_total"] == 10

    repeat = client.post(
        f"{API}/review/{task_id}/complete", json={"result": "know"}, headers=auth
    ).get_json()
    assert repeat["code"] == 1007          # 状态校验：已处理任务不能再完成
    assert client.get(f"{API}/points", headers=auth).get_json()["data"]["points"] == 10


def test_friend_add_search_list_remove_and_validation(client, auth, other_auth, app):
    """好友需对方确认；重复添加、加自己、加不存在用户都有明确错误码。"""
    me = _user_id(app, "答辩同学")
    other = _user_id(app, "另一位同学")

    assert client.post(f"{API}/friends", json={"friend_id": me}, headers=auth).get_json()["code"] == 1013
    missing = client.post(f"{API}/friends", json={"friend_id": 999999}, headers=auth).get_json()
    assert missing["code"] == 1012

    added = client.post(f"{API}/friends", json={"friend_id": other}, headers=auth).get_json()["data"]
    assert added["user_id"] == other
    assert added["status"] == "pending"
    assert "points" not in added and "study_days" not in added
    # 待确认：双方好友列表都为空
    assert client.get(f"{API}/friends", headers=auth).get_json()["data"] == []
    assert client.get(f"{API}/friends", headers=other_auth).get_json()["data"] == []
    # 对方收到 1 条申请，且不含积分；申请人自己没有待确认请求
    requests = client.get(f"{API}/friends/requests", headers=other_auth).get_json()["data"]
    assert len(requests) == 1
    assert requests[0]["user_id"] == me
    assert "points" not in requests[0]
    assert client.get(f"{API}/friends/requests", headers=auth).get_json()["data"] == []

    duplicate = client.post(f"{API}/friends", json={"nickname": "另一位同学"}, headers=auth).get_json()
    assert duplicate["code"] == 1013

    # 搜索结果不得包含积分
    found = client.get(f"{API}/friends/search?keyword=答辩", headers=other_auth).get_json()["data"]
    assert any(item["user_id"] == me for item in found)
    assert all("points" not in item and "study_days" not in item for item in found)

    # 拒绝分支：申请消失，双方仍非好友，重复拒绝报 1012
    rejected = client.post(f"{API}/friends/{me}/reject", headers=other_auth).get_json()["data"]
    assert rejected == {"friend_id": me, "rejected": True}
    assert client.get(f"{API}/friends/requests", headers=other_auth).get_json()["data"] == []
    assert client.get(f"{API}/friends", headers=auth).get_json()["data"] == []
    assert client.get(f"{API}/friends", headers=other_auth).get_json()["data"] == []
    assert client.post(f"{API}/friends/{me}/reject", headers=other_auth).get_json()["code"] == 1012

    # 再次申请并由对方确认后，双方才各有 1 个好友
    client.post(f"{API}/friends", json={"friend_id": other}, headers=auth)
    accepted = client.post(f"{API}/friends/{me}/accept", headers=other_auth).get_json()["data"]
    assert accepted["user_id"] == me
    assert len(client.get(f"{API}/friends", headers=auth).get_json()["data"]) == 1
    assert len(client.get(f"{API}/friends", headers=other_auth).get_json()["data"]) == 1
    found = client.get(f"{API}/friends/search?keyword=另一", headers=auth).get_json()["data"]
    assert all(item["user_id"] != other for item in found)   # 已是好友，不再出现在搜索结果

    removed = client.delete(f"{API}/friends/{other}", headers=auth).get_json()["data"]
    assert removed["removed"] == 2
    assert client.get(f"{API}/friends", headers=auth).get_json()["data"] == []
    assert client.get(f"{API}/friends", headers=other_auth).get_json()["data"] == []


def test_add_friend_accepts_incoming_request(client, auth, other_auth, app):
    """对方先发起申请时，反向添加视为互相同意，双方立即成为好友。"""
    me = _user_id(app, "答辩同学")
    other = _user_id(app, "另一位同学")
    client.post(f"{API}/friends", json={"friend_id": other}, headers=auth)
    mutual = client.post(f"{API}/friends", json={"friend_id": me}, headers=other_auth).get_json()["data"]
    assert mutual["status"] == "accepted"
    assert "points" not in mutual and "study_days" not in mutual
    assert len(client.get(f"{API}/friends", headers=auth).get_json()["data"]) == 1
    assert len(client.get(f"{API}/friends", headers=other_auth).get_json()["data"]) == 1
    assert client.get(f"{API}/friends/requests", headers=other_auth).get_json()["data"] == []


def test_search_results_exclude_points_and_order_by_user_id(client, auth, other_auth, app):
    """搜索结果不含积分，且按 user_id 升序，无法从顺序推断积分高低。"""
    client.post(f"{API}/auth/test-login", json={"nickname": "第三位同学"})
    found = client.get(f"{API}/friends/search?keyword=同学", headers=auth).get_json()["data"]
    ids = [item["user_id"] for item in found]
    assert len(ids) >= 2
    assert ids == sorted(ids)
    assert all("points" not in item and "study_days" not in item for item in found)


def test_search_numeric_keyword_matches_nickname_too(client, auth, app):
    """纯数字关键词应同时匹配用户 ID 与昵称，避免昵称叫「111」的用户搜不到。"""
    client.post(f"{API}/auth/test-login", json={"nickname": "111"})
    with app.app_context():
        numeric = db.session.execute(
            db.select(User).where(User.nickname == "111")
        ).scalar_one()
        numeric_id = numeric.id

    # 按昵称「111」应能搜到（即使它不是任何人的 user_id）
    by_name = client.get(f"{API}/friends/search?keyword=111", headers=auth).get_json()["data"]
    assert any(item["user_id"] == numeric_id for item in by_name)

    # 按该用户的真实 ID 也应能搜到
    by_id = client.get(
        f"{API}/friends/search?keyword={numeric_id}", headers=auth
    ).get_json()["data"]
    assert any(item["user_id"] == numeric_id for item in by_id)


def test_leaderboard_includes_self_and_friends_sorted_by_points(client, auth, other_auth, app):
    """排行榜 rows 只有自己一行，他人积分不出现在任何响应字段。"""
    me_id = _user_id(app, "答辩同学")
    other = _user_id(app, "另一位同学")
    client.post(f"{API}/friends", json={"friend_id": other}, headers=auth)
    # 待确认阶段不计入好友
    pending_board = client.get(f"{API}/leaderboard", headers=auth).get_json()["data"]
    assert pending_board["total"] == 1
    assert pending_board["friend_count"] == 0
    client.post(f"{API}/friends/{me_id}/accept", headers=other_auth)

    # 直接设置余额模拟不同学习进度（测试链路本身另有用例覆盖）
    with app.app_context():
        me = db.session.get(User, me_id)
        friend = db.session.get(User, other)
        me.points = 35
        friend.points = 80
        db.session.commit()

    data = client.get(f"{API}/leaderboard", headers=auth).get_json()["data"]
    assert len(data["rows"]) == 1
    assert data["rows"][0]["user_id"] == me_id
    assert data["friend_count"] == 1
    assert data["total"] == 2
    assert data["me"]["rank"] == 2
    assert data["me"]["points"] == 35
    assert data["me"]["is_self"] is True
    assert data["rows"][0]["rank"] == 2
    assert data["rows"][0]["points"] == 35
    assert 80 not in list(_numeric_values(data))   # 他人积分不泄露

    # 对方视角同样只有自己一行
    other_board = client.get(f"{API}/leaderboard", headers=other_auth).get_json()["data"]
    assert len(other_board["rows"]) == 1
    assert other_board["rows"][0]["user_id"] == other
    assert other_board["total"] == 2
    assert other_board["me"]["rank"] == 1
    assert other_board["me"]["points"] == 80
    assert 35 not in list(_numeric_values(other_board))


def test_leaderboard_does_not_leak_pending_friend_points(client, auth, other_auth, app):
    """单方加好友未确认前，排行榜不得泄露对方积分。"""
    me_id = _user_id(app, "答辩同学")
    other = _user_id(app, "另一位同学")
    with app.app_context():
        me = db.session.get(User, me_id)
        friend = db.session.get(User, other)
        me.points = 12
        friend.points = 999
        db.session.commit()

    client.post(f"{API}/friends", json={"friend_id": other}, headers=auth)
    data = client.get(f"{API}/leaderboard", headers=auth).get_json()["data"]
    assert data["total"] == 1
    assert data["friend_count"] == 0
    assert len(data["rows"]) == 1
    assert data["rows"][0]["user_id"] == me_id
    assert data["me"]["points"] == 12
    assert 999 not in list(_numeric_values(data))


def test_focus_points_enter_unified_ledger(client, auth, app):
    """专注结束后的分钟数同步进统一积分，重复结束不重复加分。"""
    session = client.post(f"{API}/focus", json={"planned_minutes": 25}, headers=auth).get_json()["data"]
    sid = session["active_session"]["id"]
    with app.app_context():
        from app.models import FocusSession
        row = db.session.get(FocusSession, sid)
        row.started_at = utcnow() - timedelta(minutes=3)
        db.session.commit()

    client.post(f"{API}/focus/{sid}/finish", headers=auth)
    points = client.get(f"{API}/points", headers=auth).get_json()["data"]
    assert points["points"] == 3
    assert points["records"][0]["reason"] == "focus"

    client.post(f"{API}/focus/{sid}/finish", headers=auth)
    assert client.get(f"{API}/points", headers=auth).get_json()["data"]["points"] == 3
