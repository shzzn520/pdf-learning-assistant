"""互动审核后台测试：检索、消息处置、互动限制与操作留痕。"""

import pytest

from app import create_app
from app.config import TestConfig
from app.errors import ErrorCode
from app.extensions import db
from app.models import ChatConversation, ChatMessage, Friendship, User, utcnow


class AdminConfig(TestConfig):
    ADMIN_KEY = "moderation-key"


@pytest.fixture()
def client():
    app = create_app(AdminConfig)
    with app.test_client() as c:
        yield c
    with app.app_context():
        db.drop_all()


KEY = {"X-Admin-Key": "moderation-key"}


def _seed(client):
    """两位好友 + 一条会话 + 三条消息。"""
    with client.application.app_context():
        u1 = User(nickname="审核甲")
        u2 = User(nickname="审核乙")
        db.session.add_all([u1, u2])
        db.session.commit()
        db.session.add_all([
            Friendship(user_id=u1.id, friend_id=u2.id, status=Friendship.STATUS_ACCEPTED),
            Friendship(user_id=u2.id, friend_id=u1.id, status=Friendship.STATUS_ACCEPTED),
        ])
        conv = ChatConversation(user_id=u1.id, peer_id=u2.id, last_message="第三句", last_message_at=utcnow())
        db.session.add(conv)
        db.session.commit()
        msgs = [
            ChatMessage(conversation_id=conv.id, sender_id=u1.id, reader_id=u2.id, content="第一句 正常"),
            ChatMessage(conversation_id=conv.id, sender_id=u2.id, reader_id=u1.id, content="第二句 违规内容"),
            ChatMessage(conversation_id=conv.id, sender_id=u1.id, reader_id=u2.id, content="第三句"),
        ]
        db.session.add_all(msgs)
        db.session.commit()
        return {"u1": u1.id, "u2": u2.id, "conv": conv.id, "msgs": [m.id for m in msgs]}


def _token(client, nickname):
    body = client.post("/api/v1/auth/test-login", json={"nickname": nickname}).get_json()
    return {"Authorization": "Bearer " + body["data"]["token"]}


def test_moderation_routes_require_admin_key(client):
    assert client.get("/api/v1/admin/chat/conversations").status_code == 403
    assert client.get("/api/v1/admin/chat/messages", headers=KEY).status_code == 200


def test_conversation_and_message_search(client):
    ids = _seed(client)
    res = client.get("/api/v1/admin/chat/conversations", headers=KEY).get_json()["data"]
    assert res["total"] == 1
    assert res["items"][0]["user"] == "审核甲"
    assert res["items"][0]["messages"] == 3

    by_user = client.get(f"/api/v1/admin/chat/conversations?user_id={ids['u2']}", headers=KEY).get_json()["data"]
    assert by_user["total"] == 1
    by_conv = client.get(f"/api/v1/admin/chat/conversations?conversation_id={ids['conv']}", headers=KEY).get_json()["data"]
    assert by_conv["total"] == 1
    by_keyword = client.get("/api/v1/admin/chat/conversations?keyword=违规", headers=KEY).get_json()["data"]
    assert by_keyword["total"] == 1
    by_range = client.get("/api/v1/admin/chat/conversations?range=7d", headers=KEY).get_json()["data"]
    assert by_range["total"] == 1

    msgs = client.get("/api/v1/admin/chat/messages?keyword=违规", headers=KEY).get_json()["data"]
    assert msgs["total"] == 1
    assert msgs["items"][0]["content"] == "第二句 违规内容"


def test_flag_hide_restore_and_audit(client):
    ids = _seed(client)
    mid = ids["msgs"][1]

    flag = client.post(f"/api/v1/admin/chat/messages/{mid}/moderate",
                       json={"action": "flag", "reason": "含广告"}, headers=KEY).get_json()
    assert flag["code"] == 0 and flag["data"]["state"] == "flagged"

    flagged = client.get("/api/v1/admin/chat/messages?status=flagged", headers=KEY).get_json()["data"]
    assert flagged["total"] == 1

    hide = client.post(f"/api/v1/admin/chat/messages/{mid}/moderate",
                       json={"action": "hide", "reason": "违规内容"}, headers=KEY).get_json()
    assert hide["data"]["state"] == "hidden"

    # 用户侧历史看不到被隐藏的消息
    auth = _token(client, "审核甲")
    history = client.get(f"/api/v1/chat/messages/{ids['conv']}", headers=auth).get_json()["data"]
    assert mid not in [m["id"] for m in history["messages"]]

    # 后台详情仍可见，且带审核态
    detail = client.get(f"/api/v1/admin/chat/conversations/{ids['conv']}", headers=KEY).get_json()["data"]
    assert detail["stats"]["hidden"] == 1
    assert any(m["id"] == mid and m["state"] == "hidden" for m in detail["messages"])
    assert detail["audit_logs"][0]["reason"] == "违规内容"

    restore = client.post(f"/api/v1/admin/chat/messages/{mid}/moderate",
                          json={"action": "restore", "reason": "复核无误"}, headers=KEY).get_json()
    assert restore["data"]["state"] == "normal"
    history = client.get(f"/api/v1/chat/messages/{ids['conv']}", headers=auth).get_json()["data"]
    assert mid in [m["id"] for m in history["messages"]]


def test_delete_message_keeps_audit_snapshot(client):
    ids = _seed(client)
    mid = ids["msgs"][1]
    res = client.delete(f"/api/v1/admin/chat/messages/{mid}",
                        json={"reason": "违法信息"}, headers=KEY).get_json()
    assert res["data"]["deleted"] is True

    detail = client.get(f"/api/v1/admin/chat/conversations/{ids['conv']}", headers=KEY).get_json()["data"]
    assert all(m["id"] != mid for m in detail["messages"])
    log = detail["audit_logs"][0]
    assert log["action"] == "chat.message.delete"
    assert "第二句 违规内容" in log["detail"]


def test_restrict_and_unrestrict_interaction(client):
    ids = _seed(client)
    auth = _token(client, "审核甲")

    res = client.post(f"/api/v1/admin/chat/users/{ids['u1']}/restrict",
                      json={"reason": "刷屏骚扰"}, headers=KEY).get_json()
    assert res["data"]["active"] is True
    send = client.post("/api/v1/chat/messages", json={"peer_id": ids["u2"], "content": "还能发吗"}, headers=auth).get_json()
    assert send["code"] == ErrorCode.FORBIDDEN

    listing = client.get("/api/v1/admin/chat/restrictions", headers=KEY).get_json()["data"]
    assert listing["total"] == 1 and listing["items"][0]["reason"] == "刷屏骚扰"

    client.delete(f"/api/v1/admin/chat/users/{ids['u1']}/restrict",
                  json={"reason": "申诉通过"}, headers=KEY)
    send = client.post("/api/v1/chat/messages", json={"peer_id": ids["u2"], "content": "恢复了吗"}, headers=auth).get_json()
    assert send["code"] == 0

    logs = client.get("/api/v1/admin/audit-logs", headers=KEY).get_json()["data"]
    assert {item["action"] for item in logs["items"]} >= {"chat.user.restrict", "chat.user.unrestrict"}
    assert all(item["key_hint"] for item in logs["items"])


def test_reason_required_and_dissolve_friendship(client):
    ids = _seed(client)
    bad = client.post(f"/api/v1/admin/chat/messages/{ids['msgs'][0]}/moderate",
                      json={"action": "flag", "reason": ""}, headers=KEY).get_json()
    assert bad["code"] == ErrorCode.VALIDATION

    with client.application.app_context():
        fid = db.session.query(Friendship.id).filter(Friendship.user_id == ids["u1"]).first()[0]
    res = client.delete(f"/api/v1/admin/chat/friendships/{fid}",
                        json={"reason": "双方纠纷"}, headers=KEY).get_json()
    assert res["data"]["removed"] == 2  # 双向记录一并解除
    logs = client.get("/api/v1/admin/audit-logs?action=chat.friendship.remove", headers=KEY).get_json()["data"]
    assert logs["total"] == 1


def test_friendship_list_dedup_and_bidirectional_remove(client):
    """A↔B 在库里是两条记录，后台列表只出现一行，解除时双向一起删。"""
    ids = _seed(client)

    listing = client.get("/api/v1/admin/friendships", headers=KEY).get_json()["data"]
    assert listing["total"] == 1
    assert len(listing["items"]) == 1
    row = listing["items"][0]
    assert {row["user_id"], row["friend_id"]} == {ids["u1"], ids["u2"]}
    assert row["records"] == 2
    assert row["conversation_id"] == ids["conv"]
    overview = client.get("/api/v1/admin/overview", headers=KEY).get_json()["data"]
    assert overview["friendships"] == 1

    client.delete(f"/api/v1/admin/chat/friendships/{row['id']}",
                  json={"reason": "双方纠纷"}, headers=KEY)
    with client.application.app_context():
        assert db.session.query(Friendship).count() == 0
    assert client.get("/api/v1/admin/friendships", headers=KEY).get_json()["data"]["total"] == 0

    # 用户侧同样生效：双方好友列表都不再包含对方
    for nickname in ("审核甲", "审核乙"):
        auth = _token(client, nickname)
        friends = client.get("/api/v1/friends", headers=auth).get_json()["data"]
        assert friends == []


def test_pending_friendship_still_listed(client):
    """单向待确认申请不在去重范围内，必须照常出现在后台。"""
    with client.application.app_context():
        u1, u2 = User(nickname="待确认甲"), User(nickname="待确认乙")
        db.session.add_all([u1, u2])
        db.session.commit()
        db.session.add(Friendship(user_id=u2.id, friend_id=u1.id, status=Friendship.STATUS_PENDING))
        db.session.commit()

    listing = client.get("/api/v1/admin/friendships", headers=KEY).get_json()["data"]
    assert listing["total"] == 1
    assert listing["items"][0]["status"] == Friendship.STATUS_PENDING
    assert listing["items"][0]["records"] == 1
