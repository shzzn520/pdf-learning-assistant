"""好友聊天功能测试：会话创建、消息收发、未读计数与越权校验。"""

import pytest

from app.errors import ErrorCode


def _make_friends(client, a_auth, other_auth):
    """让两个用户成为好友（互相添加即视为同意）。

    注意：这里的 auth 夹具已经登录过一次，再次调用 test-login 会因昵称复用
    拿到同一个用户（openid IS NULL + nickname 唯一），所以直接用夹具里的
    token 反查用户 id，避免创建出第三个账号。
    """
    def user_of(auth):
        token = auth["Authorization"].split(" ", 1)[1]
        # 通过好友搜索接口反查不方便，这里直接查库
        from app.extensions import db
        from app.models import User
        import jwt
        from flask import current_app
        user_id = int(jwt.decode(token, current_app.config["JWT_SECRET"],
                                 algorithms=[current_app.config["JWT_ALGORITHM"]])["sub"])
        return db.session.get(User, user_id)

    me = user_of(a_auth)
    peer = user_of(other_auth)

    client.post("/api/v1/friends", json={"friend_id": peer.id}, headers=a_auth)
    client.post("/api/v1/friends", json={"friend_id": me.id}, headers=other_auth)
    return me, peer


class TestChatStart:
    """会话创建。"""

    def test_start_creates_conversation(self, client, auth, other_auth):
        me, peer = _make_friends(client, auth, other_auth)
        resp = client.post("/api/v1/chat/start", json={"peer_id": peer.id}, headers=auth)
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["conversation_id"] > 0
        assert data["peer"]["user_id"] == peer.id

    def test_start_is_idempotent(self, client, auth, other_auth):
        """重复发起应复用同一会话，不产生第二条。"""
        _, peer = _make_friends(client, auth, other_auth)
        first = client.post("/api/v1/chat/start", json={"peer_id": peer.id}, headers=auth).get_json()["data"]
        second = client.post("/api/v1/chat/start", json={"peer_id": peer.id}, headers=auth).get_json()["data"]
        assert first["conversation_id"] == second["conversation_id"]

    def test_start_with_non_friend_forbidden(self, client, auth):
        """未成为好友不能发起会话。"""
        stranger = client.post("/api/v1/auth/test-login", json={"nickname": "陌生人"}).get_json()["data"]["user"]
        resp = client.post("/api/v1/chat/start", json={"peer_id": stranger["id"]}, headers=auth)
        assert resp.get_json()["code"] == ErrorCode.NOT_FRIENDS

    def test_start_with_self_rejected(self, client, auth):
        resp = client.post("/api/v1/chat/start", json={"peer_id": 1}, headers=auth)
        assert resp.get_json()["code"] in (ErrorCode.VALIDATION, ErrorCode.NOT_FRIENDS)

    def test_start_requires_login(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        resp = client.post("/api/v1/chat/start", json={"peer_id": peer.id})
        assert resp.get_json()["code"] == ErrorCode.AUTH

    def test_start_missing_peer_id_returns_1007(self, client, auth):
        resp = client.post("/api/v1/chat/start", json={}, headers=auth)
        assert resp.get_json()["code"] == ErrorCode.VALIDATION


class TestChatMessages:
    """消息收发。"""

    def test_send_and_receive(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "这道题怎么用栈实现？"},
            headers=auth,
        )
        assert sent.get_json()["code"] == ErrorCode.OK
        assert sent.get_json()["data"]["is_mine"] is True

        conv_id = sent.get_json()["data"]["conversation_id"]
        got = client.get(f"/api/v1/chat/messages/{conv_id}", headers=other_auth)
        msgs = got.get_json()["data"]["messages"]
        assert len(msgs) == 1
        assert msgs[0]["content"] == "这道题怎么用栈实现？"
        assert msgs[0]["is_mine"] is False

    def test_send_empty_content_rejected(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        resp = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "   "},
            headers=auth,
        )
        assert resp.get_json()["code"] == ErrorCode.VALIDATION

    def test_send_to_non_friend_rejected(self, client, auth):
        stranger = client.post("/api/v1/auth/test-login", json={"nickname": "路人"}).get_json()["data"]["user"]
        resp = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": stranger["id"], "content": "在吗"},
            headers=auth,
        )
        assert resp.get_json()["code"] == ErrorCode.NOT_FRIENDS

    def test_history_ordered_by_time(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        for text in ("第一条", "第二条", "第三条"):
            client.post(
                "/api/v1/chat/messages",
                json={"peer_id": peer.id, "content": text},
                headers=auth,
            )
        conv_id = client.get("/api/v1/chat/conversations", headers=auth).get_json()["data"][0]["conversation_id"]
        msgs = client.get(f"/api/v1/chat/messages/{conv_id}", headers=auth).get_json()["data"]["messages"]
        assert [m["content"] for m in msgs] == ["第一条", "第二条", "第三条"]

    def test_conversation_not_found(self, client, auth):
        resp = client.get("/api/v1/chat/messages/999999", headers=auth)
        assert resp.get_json()["code"] == ErrorCode.CHAT_NOT_FOUND

    def test_cannot_read_others_conversation(self, client, auth, other_auth):
        """第三方不能读取他人会话。"""
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "私密内容"},
            headers=auth,
        )
        conv_id = sent.get_json()["data"]["conversation_id"]
        third = client.post("/api/v1/auth/test-login", json={"nickname": "第三方"}).get_json()["data"]["token"]
        resp = client.get(f"/api/v1/chat/messages/{conv_id}", headers={"Authorization": f"Bearer {third}"})
        assert resp.get_json()["code"] == ErrorCode.FORBIDDEN


class TestChatUnread:
    """未读计数。"""

    def test_unread_increases_then_clears(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "未读消息"},
            headers=auth,
        )
        assert client.get("/api/v1/chat/unread", headers=other_auth).get_json()["data"]["unread"] == 1

        conv_id = client.get("/api/v1/chat/conversations", headers=auth).get_json()["data"][0]["conversation_id"]
        client.get(f"/api/v1/chat/messages/{conv_id}", headers=other_auth)
        assert client.get("/api/v1/chat/unread", headers=other_auth).get_json()["data"]["unread"] == 0

    def test_conversation_list_shows_unread(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "在吗"},
            headers=auth,
        )
        convs = client.get("/api/v1/chat/conversations", headers=other_auth).get_json()["data"]
        assert len(convs) == 1
        assert convs[0]["unread"] == 1
        assert convs[0]["last_message"] == "在吗"
        assert convs[0]["peer"]["nickname"] == "答辩同学"

    def test_conversation_list_empty_initially(self, client, auth):
        assert client.get("/api/v1/chat/conversations", headers=auth).get_json()["data"] == []

    def test_sender_not_counted_as_unread(self, client, auth, other_auth):
        """自己发的消息自己不算未读。"""
        _, peer = _make_friends(client, auth, other_auth)
        client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "我发的"},
            headers=auth,
        )
        assert client.get("/api/v1/chat/unread", headers=auth).get_json()["data"]["unread"] == 0


class TestChatReadStatus:
    """已读状态：发出方能看到对方是否已读。"""

    def test_outgoing_message_is_unread_until_peer_reads(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "已读回执测试"},
            headers=auth,
        ).get_json()["data"]
        assert sent["is_read"] is False  # 刚发出，对方尚未读取
        conv_id = sent["conversation_id"]

        mine_before = client.get(
            f"/api/v1/chat/messages/{conv_id}", headers=auth
        ).get_json()["data"]["messages"]
        assert mine_before[-1]["is_read"] is False

        client.get(f"/api/v1/chat/messages/{conv_id}", headers=other_auth)

        mine_after = client.get(
            f"/api/v1/chat/messages/{conv_id}", headers=auth
        ).get_json()["data"]["messages"]
        assert mine_after[-1]["is_read"] is True

    def test_incoming_message_is_read_on_fetch(self, client, auth, other_auth):
        _, peer = _make_friends(client, auth, other_auth)
        sent = client.post(
            "/api/v1/chat/messages",
            json={"peer_id": peer.id, "content": "对方发来的"},
            headers=auth,
        ).get_json()["data"]
        msgs = client.get(
            f"/api/v1/chat/messages/{sent['conversation_id']}", headers=other_auth
        ).get_json()["data"]["messages"]
        assert msgs[0]["is_mine"] is False
        assert msgs[0]["is_read"] is True  # 接收方拉取即已读
