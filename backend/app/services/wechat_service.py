"""微信服务端接口：code2session、access_token 缓存、订阅消息下发。

全部基于标准库 urllib 实现，不引入额外依赖（与 ai_service 保持一致）。
未配置 AppID/AppSecret/模板 ID 时函数直接抛 RuntimeError，由调用方决定降级，
不会让「没填配置」变成整个应用起不来。

关于订阅消息的硬限制（务必了解）：
微信的订阅消息是**一次性**的——用户点一次「允许」，服务端只能下发一条。
想再发必须让用户再次授权。所谓「每天自动提醒」需要长期订阅模板，
仅对特定行业类目开放，个人主体一般申请不到。因此本模块用「剩余额度」模型：
每次前端授权 +1，每下发一次 -1。
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from flask import current_app

API_BASE = "https://api.weixin.qq.com"
TIMEOUT = 8

# access_token 进程内缓存：微信有效期 7200s，提前 5 分钟过期以避开边界
_token_lock = threading.Lock()
_token_cache = {"value": "", "expires_at": 0.0}


def _request(path: str, params: dict, payload: dict | None = None) -> dict:
    """微信接口统一用 GET，消息下发用 POST，返回 JSON。"""
    url = f"{API_BASE}{path}?{urllib.parse.urlencode(params)}"
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"微信接口请求失败：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("微信接口返回了非 JSON 内容") from exc


def _credentials() -> tuple:
    cfg = current_app.config
    return (
        cfg.get("WX_APPID", ""),
        cfg.get("WX_APP_SECRET", ""),
        cfg.get("WX_REVIEW_TMPL_ID", ""),
    )


def is_configured() -> bool:
    """是否具备调用微信服务端接口的最小配置（AppID + AppSecret）。"""
    appid, secret, _ = _credentials()
    return bool(appid and secret)


def is_reminder_ready() -> bool:
    """是否具备下发复习提醒的完整配置（再加上模板 ID）。"""
    appid, secret, tmpl = _credentials()
    return bool(appid and secret and tmpl)


def code2session(code: str) -> dict:
    """用 wx.login 拿到的 code 换 openid / session_key。

    注意：session_key 只能留在服务端，绝不能返回给小程序。
    """
    appid, secret, _ = _credentials()
    if not (appid and secret):
        raise RuntimeError("未配置 WX_APPID / WX_APP_SECRET")

    data = _request(
        "/sns/jscode2session",
        {
            "appid": appid,
            "secret": secret,
            "js_code": code,
            "grant_type": "authorization_code",
        },
    )
    if data.get("errcode"):
        raise RuntimeError(f"code2session 失败：{data.get('errcode')} {data.get('errmsg')}")
    if not data.get("openid"):
        raise RuntimeError("code2session 未返回 openid")
    return data


def get_access_token(force: bool = False) -> str:
    """获取接口调用凭证，带进程内缓存。"""
    appid, secret, _ = _credentials()
    if not (appid and secret):
        raise RuntimeError("未配置 WX_APPID / WX_APP_SECRET")

    with _token_lock:
        now = time.time()
        if not force and _token_cache["value"] and _token_cache["expires_at"] > now:
            return _token_cache["value"]

        data = _request(
            "/cgi-bin/token",
            {
                "grant_type": "client_credential",
                "appid": appid,
                "secret": secret,
            },
        )
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"获取 access_token 失败：{data.get('errcode')} {data.get('errmsg')}")

        _token_cache["value"] = token
        _token_cache["expires_at"] = now + int(data.get("expires_in", 7200)) - 300
        return token


def send_review_reminder(openid: str, review_count: int, overdue_count: int, note: str = "") -> dict:
    """下发一条复习提醒，返回微信原始响应（errcode=0 为成功）。

    模板字段说明：thing1 / number2 / time3 必须与你申请到的模板关键词**一一对应**
    （字段名由模板关键词类型+序号决定，例如「提醒事项」是 thing1、「数量」是 number2）。
    对不上时微信会返回 47003（参数不合法），此时改这里的 key 即可。
    """
    appid, secret, tmpl = _credentials()
    if not (appid and secret and tmpl):
        raise RuntimeError("未配置订阅消息模板 WX_REVIEW_TMPL_ID")

    page = current_app.config.get("WX_REMINDER_PAGE", "pages/review/index")
    state = current_app.config.get("WX_MINIPROGRAM_STATE", "developer")

    payload = {
        "touser": openid,
        "template_id": tmpl,
        "page": page,
        "miniprogram_state": state,
        "lang": "zh_CN",
        "data": {
            "thing1": {"value": (note or "今天有复习任务待完成")[:20]},
            "number2": {"value": review_count},
            # 项目时间统一用 UTC（见 docs/API.md「两条必须知道的约定」），
            # 不用 time.localtime()，否则模板时间与后端其它时间戳相差 8 小时。
            "time3": {"value": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")},
        },
    }
    if overdue_count > 0:
        # 超额部分不计入模板，仅用于服务端判断是否值得打扰
        payload["data"]["thing1"]["value"] = f"含过期 {overdue_count} 项"[:20]

    token = get_access_token()
    result = _request("/cgi-bin/message/subscribe/send", {"access_token": token}, payload)

    # 40001/42001：token 失效，强刷一次重试
    if result.get("errcode") in (40001, 42001):
        token = get_access_token(force=True)
        result = _request("/cgi-bin/message/subscribe/send", {"access_token": token}, payload)

    return result
