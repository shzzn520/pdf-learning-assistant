"""订阅消息服务全链路单测。

用 monkeypatch 替换 wechat_service 的 is_configured / is_reminder_ready /
send_review_reminder，不依赖真实微信接口；数据库沿用 conftest 的内存 SQLite。
"""

from datetime import timedelta

import pytest

from app.clock import local_day_bounds, local_today
from app.errors import BizError, ErrorCode
from app.extensions import db
from app.models import NotifySubscription, ReviewTask, User, utcnow
from app.services import notification_service, wechat_service

TMPL = "test-review-tmpl"


@pytest.fixture()
def configured(app, monkeypatch):
    """配好模板 ID，并让 wechat_service 报告「可下发」。"""
    app.config["WX_REVIEW_TMPL_ID"] = TMPL
    monkeypatch.setattr(wechat_service, "is_configured", lambda: True)
    monkeypatch.setattr(wechat_service, "is_reminder_ready", lambda: True)
    return app


def _make_user(nickname: str, openid=None) -> User:
    user = User(nickname=nickname, openid=openid, points=0)
    db.session.add(user)
    db.session.commit()
    return user


def _get_sub(user_id: int) -> NotifySubscription | None:
    return db.session.execute(
        db.select(NotifySubscription).where(
            NotifySubscription.user_id == user_id,
            NotifySubscription.tmpl_id == TMPL,
        )
    ).scalars().first()


def _add_task(user_id: int, due_at, status: str = ReviewTask.STATUS_PENDING) -> ReviewTask:
    task = ReviewTask(
        user_id=user_id, knowledge_point_id=1, due_at=due_at, status=status
    )
    db.session.add(task)
    db.session.commit()
    return task


# ---------------------------------------------------------------- register

def test_register_without_template_raises(app, monkeypatch):
    """未配置模板（is_reminder_ready=False）时登记额度报 400。"""
    app.config["WX_REVIEW_TMPL_ID"] = ""
    monkeypatch.setattr(wechat_service, "is_reminder_ready", lambda: False)

    with pytest.raises(BizError) as exc:
        notification_service.register(1)

    assert exc.value.code == ErrorCode.VALIDATION
    assert exc.value.http_status == 400
    assert "模板" in exc.value.message


def test_register_creates_then_increments_quota(configured):
    """首次授权新建 quota=1，再次授权累加到 2。"""
    user = _make_user("小明")

    first = notification_service.register(user.id)
    assert first["quota"] == 1
    assert first["tmpl_id"] == TMPL
    assert first["last_subscribed_at"] is not None
    assert _get_sub(user.id).quota == 1

    second = notification_service.register(user.id)
    assert second["quota"] == 2
    assert _get_sub(user.id).quota == 2


# -------------------------------------------------------------- unregister

def test_unregister_clears_existing_quota(configured):
    """已有订阅时额度清零。"""
    user = _make_user("小清")
    notification_service.register(user.id)
    notification_service.register(user.id)

    result = notification_service.unregister(user.id)

    assert result == {"quota": 0, "enabled": False}
    assert _get_sub(user.id).quota == 0


def test_unregister_without_subscription_is_noop(configured):
    """没有订阅记录时返回 0 且不报错。"""
    user = _make_user("无订阅")

    result = notification_service.unregister(user.id)

    assert result == {"quota": 0, "enabled": False}
    assert _get_sub(user.id) is None


# ---------------------------------------------------------------- send_now

def test_send_now_without_quota_raises(configured):
    """没有可用额度时下发报 400。"""
    user = _make_user("无额度")
    notification_service.register(user.id)
    notification_service.unregister(user.id)

    with pytest.raises(BizError) as exc:
        notification_service.send_now(user.id)

    assert exc.value.code == ErrorCode.VALIDATION
    assert exc.value.http_status == 400


def test_send_now_requires_wechat_openid(configured):
    """测试账号（openid 为空）不能下发。"""
    user = _make_user("测试登录账号")
    notification_service.register(user.id)

    with pytest.raises(BizError) as exc:
        notification_service.send_now(user.id)

    assert exc.value.http_status == 400
    assert "微信登录" in exc.value.message
    # 校验失败不扣额度
    assert _get_sub(user.id).quota == 1


def test_send_now_wraps_runtime_error_as_500(configured, monkeypatch):
    """微信接口抛 RuntimeError → 500，且不扣额度。"""
    user = _make_user("微信用户A", openid="o-aaa")
    notification_service.register(user.id)

    def boom(*args, **kwargs):
        raise RuntimeError("微信接口请求失败：timeout")

    monkeypatch.setattr(wechat_service, "send_review_reminder", boom)

    with pytest.raises(BizError) as exc:
        notification_service.send_now(user.id)

    assert exc.value.code == ErrorCode.INTERNAL
    assert exc.value.http_status == 500
    assert _get_sub(user.id).quota == 1


def test_send_now_wx_errcode_returns_400(configured, monkeypatch):
    """微信返回 errcode!=0（如 43101 拒收）→ 400，且不扣额度。"""
    user = _make_user("微信用户B", openid="o-bbb")
    notification_service.register(user.id)
    monkeypatch.setattr(
        wechat_service,
        "send_review_reminder",
        lambda *a, **k: {"errcode": 43101, "errmsg": "user refuse"},
    )

    with pytest.raises(BizError) as exc:
        notification_service.send_now(user.id)

    assert exc.value.http_status == 400
    assert "43101" in exc.value.message
    assert _get_sub(user.id).quota == 1


def test_send_now_success_deducts_quota_and_stamps_time(configured, monkeypatch):
    """下发成功：sent=True、额度 -1、last_sent_at 更新，参数正确传给微信。"""
    user = _make_user("微信用户C", openid="o-ccc")
    notification_service.register(user.id)
    notification_service.register(user.id)  # quota=2

    calls = []

    def fake_send(openid, review_count, overdue_count, note=""):
        calls.append((openid, review_count, overdue_count, note))
        return {"errcode": 0, "errmsg": "ok"}

    monkeypatch.setattr(wechat_service, "send_review_reminder", fake_send)

    result = notification_service.send_now(user.id, note="今天要复习啦")

    assert result["sent"] is True
    assert result["quota"] == 1
    sub = _get_sub(user.id)
    assert sub.quota == 1
    assert sub.last_sent_at is not None
    assert calls[0][0] == "o-ccc"
    assert calls[0][3] == "今天要复习啦"


# ----------------------------------------------------------- pending_counts

def test_pending_counts_splits_overdue_at_local_midnight(app):
    """逾期按本地日（UTC+8）0 点切分：恰好 0 点算今日、昨天算逾期。"""
    user = _make_user("复习用户")
    now = utcnow()
    day_start, _ = local_day_bounds(local_today())

    _add_task(user.id, day_start - timedelta(seconds=1))       # 逾期
    _add_task(user.id, day_start)                              # 今日（边界）
    _add_task(user.id, now + timedelta(days=1))                # 未来，不计入
    _add_task(user.id, day_start - timedelta(days=1), status=ReviewTask.STATUS_COMPLETED)  # 已完成，不计入

    total, overdue = notification_service.pending_counts(user.id)

    assert total == 2
    assert overdue == 1


# ------------------------------------------------------------------ status

def test_status_reflects_quota_and_wechat_config(configured, monkeypatch):
    """enabled 由 quota 决定；configured/reminder_ready 取自 wechat_service。"""
    user = _make_user("状态用户", openid="o-ddd")

    empty = notification_service.status(user.id)
    assert empty["enabled"] is False
    assert empty["quota"] == 0
    assert empty["configured"] is True
    assert empty["reminder_ready"] is True
    assert empty["tmpl_id"] == TMPL

    notification_service.register(user.id)
    enabled = notification_service.status(user.id)
    assert enabled["enabled"] is True
    assert enabled["quota"] == 1

    monkeypatch.setattr(wechat_service, "is_configured", lambda: False)
    monkeypatch.setattr(wechat_service, "is_reminder_ready", lambda: False)
    disabled = notification_service.status(user.id)
    assert disabled["configured"] is False
    assert disabled["reminder_ready"] is False
    # quota 未清零，enabled 仍为 True —— 证明 enabled 只看 quota
    assert disabled["enabled"] is True


# -------------------------------------------------------- users_need_reminder

def test_users_need_reminder_filters_by_quota_openid_and_pending(configured, monkeypatch):
    """只返回有额度、绑定 openid、且有到期未完成任务的用户。"""
    # 业务「逾期」按本地日（UTC+8）零点切分，因此取本地当日零点前一秒：
    # 既算待复习，也落在今天的逾期区间内（此前用 UTC 零点，跨时区口径后不再逾期）
    day_start, _ = local_day_bounds(local_today())
    overdue_at = day_start - timedelta(seconds=1)
    target = _make_user("目标用户", openid="o-ok")
    notification_service.register(target.id)
    _add_task(target.id, overdue_at)

    no_task = _make_user("无待复习", openid="o-notask")
    notification_service.register(no_task.id)

    no_openid = _make_user("测试账号")
    notification_service.register(no_openid.id)
    _add_task(no_openid.id, overdue_at)

    no_quota = _make_user("无额度", openid="o-noquota")
    notification_service.register(no_quota.id)
    notification_service.unregister(no_quota.id)
    _add_task(no_quota.id, overdue_at)

    result = notification_service.users_need_reminder()
    assert [item["user_id"] for item in result] == [target.id]
    assert result[0]["openid"] == "o-ok"
    assert result[0]["count"] == 1
    assert result[0]["overdue"] == 1

    monkeypatch.setattr(wechat_service, "is_reminder_ready", lambda: False)
    assert notification_service.users_need_reminder() == []
