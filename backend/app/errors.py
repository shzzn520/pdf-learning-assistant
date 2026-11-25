"""统一响应格式与错误处理（TechDesign 7 / spec 4）。

成功：{"code":0,"message":"success","data":{}}
错误：{"code":1001,"message":"课程不存在","data":null}
异常不向前端泄露堆栈（AGENTS 后端规范）。
"""
from flask import jsonify


def ok(data=None, message="success"):
    return jsonify({"code": 0, "message": message, "data": {} if data is None else data})


def fail(code, message, http_status=400):
    return jsonify({"code": code, "message": message, "data": None}), http_status


class ApiError(Exception):
    """业务异常，携带错误码与 HTTP 状态。"""

    def __init__(self, code, message, http_status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# 错误码表（供前端统一处理；与 spec 示例 1001 对齐）
ERR_AUTH = 1000
ERR_NOT_FOUND_COURSE = 1001
ERR_NOT_FOUND_DOCUMENT = 1002
ERR_NOT_FOUND_KNOWLEDGE = 1003
ERR_NOT_FOUND_QUESTION = 1004
ERR_NOT_FOUND_TASK = 1005
ERR_FORBIDDEN = 1006
ERR_VALIDATION = 1007
ERR_PDF = 1008
ERR_AI = 1009
