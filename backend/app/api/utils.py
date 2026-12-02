"""接口层公共工具：统一成功响应体与请求体解析。"""

from flask import jsonify, request

from ..errors import BizError, ErrorCode
from ..schemas import validate_payload


def ok(data=None, message: str = "success"):
    """统一成功响应：{code, message, data}（TechDesign 第 7 节）。"""
    return jsonify({"code": ErrorCode.OK, "message": message, "data": data})


def json_body(schema_cls):
    """解析并校验 JSON 请求体，失败统一 1007。"""
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise BizError(ErrorCode.VALIDATION, "请求体必须是 JSON 对象", 422)
    return validate_payload(schema_cls, payload)
