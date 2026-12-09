"""接口层公共工具：统一成功响应体与请求体解析。"""

from flask import jsonify, request

from ..degrade import current_ai_mode, is_degraded
from ..errors import BizError, ErrorCode
from ..schemas import validate_payload


def ok(data=None, message: str = "success"):
    """统一成功响应：{code, message, data}（TechDesign 第 7 节）。

    AI 降级时额外附 degraded=true，便于前端提示与演示观测；未降级时保持原响应形状。
    """
    body = {"code": ErrorCode.OK, "message": message, "data": data}
    ai_mode = current_ai_mode()
    if ai_mode:
        body["ai_mode"] = ai_mode
    if is_degraded():
        body["degraded"] = True
    return jsonify(body)


def json_body(schema_cls):
    """解析并校验 JSON 请求体，失败统一 1007。"""
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise BizError(ErrorCode.VALIDATION, "请求体必须是 JSON 对象", 422)
    return validate_payload(schema_cls, payload)
