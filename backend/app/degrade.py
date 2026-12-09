"""AI 降级标记：记录当前请求是否触发过 Mock 回退。

用 Flask g 做请求级隔离（登录态缓存刻意用 request.environ，两者用途不同互不冲突）；
响应层统一从此处读取并附加 degraded 标记，便于前端与答辩演示可观测。
"""

from flask import g, has_app_context


def mark_degraded() -> None:
    """标记当前请求发生过 AI 降级；无请求上下文时静默跳过（如后台任务）。"""
    if has_app_context():
        g.ai_degraded = True


def mark_ai_mode(mode: str) -> None:
    """记录当前响应实际使用的 AI 路径，避免把 Mock 结果伪装成模型输出。"""
    if has_app_context():
        g.ai_mode = mode


def is_degraded() -> bool:
    """读取当前请求的降级标记，默认为 False。"""
    return bool(has_app_context() and getattr(g, "ai_degraded", False))


def current_ai_mode():
    """读取本次请求实际触发的 AI 路径；非 AI 请求返回 None。"""
    return getattr(g, "ai_mode", None) if has_app_context() else None
