"""业务异常与错误码。

错误码与前端 frontend/src/api/config.js 的 ERR 常量一一对应，
新增错误码必须同步前端，避免提示串号。
"""


class ErrorCode:
    """全局业务错误码。"""

    OK = 0
    AUTH = 1000              # 未登录 / token 失效
    COURSE_NOT_FOUND = 1001
    DOCUMENT_NOT_FOUND = 1002
    KNOWLEDGE_NOT_FOUND = 1003
    QUESTION_NOT_FOUND = 1004
    TASK_NOT_FOUND = 1005
    FORBIDDEN = 1006         # 资源不属于当前用户
    VALIDATION = 1007        # 参数校验失败
    PDF_INVALID = 1008       # PDF 格式/解析失败
    AI_FAILED = 1009         # 模型调用或输出校验失败
    FILE_TOO_LARGE = 1010    # 超过 20MB
    RECORD_NOT_FOUND = 1011  # 错题记录不存在
    FRIEND_NOT_FOUND = 1012  # 要添加的用户不存在
    ALREADY_FRIEND = 1013    # 已是好友 / 不能加自己
    CHAT_NOT_FOUND = 1014    # 会话不存在
    NOT_FRIENDS = 1015       # 对方不是好友，不能聊天
    IMAGE_REJECTED = 1016    # 图片内容不符合学习资料规范
    BAD_CREDENTIALS = 1017   # 账号或密码错误（不区分账号是否存在，防枚举）
    USERNAME_TAKEN = 1018    # 昵称已被注册
    INTERNAL = 1500          # 未预期异常（不泄露堆栈）


class BizError(Exception):
    """可直接映射为 HTTP 响应的业务异常，不向前端泄露堆栈。"""

    def __init__(self, code: int, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
