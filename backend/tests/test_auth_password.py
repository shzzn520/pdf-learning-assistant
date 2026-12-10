"""账号密码认证测试：注册、密码登录、历史账号回填与旧登录流程兼容。"""

from app import create_app
from app.config import TestConfig
from app.errors import ErrorCode
from app.extensions import db
from app.models import Course, User
from app.services.auth_service import backfill_default_password


def _json(resp):
    return resp.get_json()


# ---------------------------- 注册 ---------------------------- #

def test_register_success(client):
    """注册返回 token 与用户，密码哈希落库且不明文。"""
    resp = client.post("/api/v1/auth/register", json={"nickname": "小红", "password": "secret1"})
    body = _json(resp)
    assert resp.status_code == 200
    assert body["code"] == ErrorCode.OK
    assert body["data"]["token"]
    assert body["data"]["user"]["nickname"] == "小红"
    with client.application.app_context():
        user = db.session.execute(
            db.select(User).where(User.nickname == "小红")
        ).scalar_one()
        assert user.password_hash and user.password_hash != "secret1"
        assert "secret1" not in user.password_hash


def test_register_duplicate_nickname_rejected(client):
    """昵称已被本地账号占用时拒绝注册，不覆盖原密码。"""
    client.post("/api/v1/auth/register", json={"nickname": "小红", "password": "secret1"})
    resp = client.post("/api/v1/auth/register", json={"nickname": "小红", "password": "other99"})
    assert resp.status_code == 409
    assert _json(resp)["code"] == ErrorCode.USERNAME_TAKEN

    # 原密码仍可登录，未被第二次注册覆盖
    assert _json(client.post("/api/v1/auth/login", json={"nickname": "小红", "password": "secret1"}))["code"] == 0
    assert _json(client.post("/api/v1/auth/login", json={"nickname": "小红", "password": "other99"}))["code"] == ErrorCode.BAD_CREDENTIALS


def test_register_rejects_short_password(client):
    """密码小于 6 位按参数错误返回。"""
    resp = client.post("/api/v1/auth/register", json={"nickname": "A", "password": "123"})
    assert resp.status_code == 422
    assert _json(resp)["code"] == ErrorCode.VALIDATION


# ---------------------------- 密码登录 ---------------------------- #

def test_password_login_success(client):
    """注册后可用昵称+密码登录。"""
    client.post("/api/v1/auth/register", json={"nickname": "小李", "password": "mypwd88"})
    resp = client.post("/api/v1/auth/login", json={"nickname": "小李", "password": "mypwd88"})
    assert _json(resp)["code"] == ErrorCode.OK
    assert _json(resp)["data"]["user"]["nickname"] == "小李"


def test_password_login_wrong_or_missing(client):
    """密码错误与账号不存在统一返回 1017，避免枚举账号。"""
    client.post("/api/v1/auth/register", json={"nickname": "小李", "password": "mypwd88"})
    for nickname, password in [("小李", "wrongpwd"), ("不存在的人", "whatever")]:
        resp = client.post("/api/v1/auth/login", json={"nickname": nickname, "password": password})
        assert resp.status_code == 401
        assert _json(resp)["code"] == ErrorCode.BAD_CREDENTIALS
        assert _json(resp)["message"] == "账号或密码错误"


# ---------------------------- 历史账号回填 ---------------------------- #

def test_backfill_legacy_test_accounts_only(app):
    """仅回填 openid 为空的历史账号，微信账号不处理；幂等。"""
    with app.app_context():
        legacy = User(nickname="历史同学", password_hash=None)
        wx = User(nickname="微信同学", openid="wx_legacy", password_hash=None)
        db.session.add_all([legacy, wx])
        db.session.commit()

        assert backfill_default_password() == 1
        assert legacy.password_hash and not wx.password_hash
        assert backfill_default_password() == 0  # 幂等

    c = app.test_client()
    assert _json(c.post("/api/v1/auth/login", json={"nickname": "历史同学", "password": "123456"}))["code"] == 0


def test_legacy_account_keeps_study_data(app):
    """回填密码后，历史账号的课程等数据仍完整且可访问。"""
    with app.app_context():
        legacy = User(nickname="有课的老王", password_hash=None)
        db.session.add(legacy)
        db.session.commit()
        db.session.add(Course(user_id=legacy.id, name="数据结构与算法"))
        db.session.commit()
        backfill_default_password()

    c = app.test_client()
    body = _json(c.post("/api/v1/auth/login", json={"nickname": "有课的老王", "password": "123456"}))
    headers = {"Authorization": f"Bearer {body['data']['token']}"}
    courses = _json(c.get("/api/v1/courses", headers=headers))["data"]
    assert any(item["name"] == "数据结构与算法" for item in courses)


# ---------------------------- 旧登录流程不受影响 ---------------------------- #

def test_test_login_still_works(client):
    """测试登录仍按昵称复用账号，且新建账号也可用统一密码登录。"""
    body = _json(client.post("/api/v1/auth/test-login", json={"nickname": "答辩演示"}))
    assert body["code"] == 0
    uid = body["data"]["user"]["id"]
    body2 = _json(client.post("/api/v1/auth/test-login", json={"nickname": "答辩演示"}))
    assert body2["data"]["user"]["id"] == uid  # 复用同一账号

    assert _json(client.post("/api/v1/auth/login", json={"nickname": "答辩演示", "password": "123456"}))["code"] == 0


def test_wechat_account_not_touched_by_password_login(client):
    """微信账号（openid 非空）不会被昵称+密码登录命中。"""
    with client.application.app_context():
        db.session.add(User(nickname="同名的微信用户", openid="wx_same", password_hash=None))
        db.session.commit()
        backfill_default_password()

    # 无 openid 为空的同名账号 → 密码登录失败
    resp = client.post("/api/v1/auth/login", json={"nickname": "同名的微信用户", "password": "123456"})
    assert _json(resp)["code"] == ErrorCode.BAD_CREDENTIALS


def test_custom_default_password(app):
    """可通过配置覆盖统一初始密码。"""
    class CustomConfig(TestConfig):
        DEFAULT_PASSWORD = "custom888"

    application = create_app(CustomConfig)
    c = application.test_client()
    assert _json(c.post("/api/v1/auth/test-login", json={"nickname": "自定义密码账号"}))["code"] == 0
    assert _json(c.post("/api/v1/auth/login", json={"nickname": "自定义密码账号", "password": "custom888"}))["code"] == 0
    assert _json(c.post("/api/v1/auth/login", json={"nickname": "自定义密码账号", "password": "123456"}))["code"] == ErrorCode.BAD_CREDENTIALS
