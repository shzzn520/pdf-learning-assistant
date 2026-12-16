"""请求参数模型（Pydantic v2）。

所有入口参数先经此校验，校验失败统一抛 1007，不把 Pydantic 原始堆栈暴露给前端。
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .errors import BizError, ErrorCode

QuestionType = Literal["single", "multiple", "boolean", "fill", "essay"]
Difficulty = Literal["easy", "medium", "hard"]

# 字段名 → 中文字段名，用于拼装可读的校验提示
FIELD_LABELS = {
    "nickname": "昵称",
    "password": "密码",
    "code": "登录凭证",
    "name": "课程名称",
    "description": "课程简介",
    "count": "题目数量",
    "difficulty": "难度",
    "types": "题型",
    "answer": "答案",
    "question": "问题",
    "knowledge_point_id": "知识点 ID",
    "course_id": "课程 ID",
    "duration_minutes": "考试时长",
    "rating": "记忆反馈",
    "message": "辅导消息",
    "content": "笔记内容",
    "page_start": "起始页/节",
    "page_end": "结束页/节",
    "answers": "答题列表",
    "planned_minutes": "专注时长",
    "friend_id": "好友 ID",
    "keyword": "搜索关键词",
}


class BaseSchema(BaseModel):
    """统一忽略多余字段，避免前端多传字段导致 400。"""

    model_config = ConfigDict(extra="ignore")


class TestLoginIn(BaseSchema):
    """测试登录：仅需昵称。"""

    nickname: str = Field(default="同学", max_length=100)

    @field_validator("nickname")
    @classmethod
    def nickname_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("昵称不能为空")
        return value


class WechatLoginIn(BaseSchema):
    """微信登录：配置 AppID/AppSecret 时用 code 调用微信 code2session 换取真实 openid，未配置时降级为本地派生 openid。"""

    code: str = Field(min_length=1, max_length=128)
    nickname: Optional[str] = Field(default=None, max_length=100)
    avatar_url: Optional[str] = Field(default=None, max_length=500)


class RegisterIn(BaseSchema):
    """账号注册：昵称即登录标识 + 自选密码。昵称与 openid 账号互不干扰。"""

    nickname: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=6, max_length=64)

    @field_validator("nickname")
    @classmethod
    def nickname_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("昵称不能为空")
        return value

    @field_validator("password")
    @classmethod
    def password_not_blank(cls, value: str) -> str:
        value = value or ""
        if not value.strip():
            raise ValueError("密码不能为空")
        return value


class PasswordLoginIn(BaseSchema):
    """密码登录：昵称 + 密码。"""

    nickname: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=64)

    @field_validator("nickname")
    @classmethod
    def nickname_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("昵称不能为空")
        return value


class ChangePasswordIn(BaseSchema):
    """修改密码：校验原密码，新密码 6-64 位，与注册规则一致。"""

    old_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=6, max_length=64)


class UpdateNicknameIn(BaseSchema):
    """修改昵称：昵称同时是本地账号登录标识，长度规则与注册一致（1-32）。"""

    nickname: str = Field(min_length=1, max_length=32)

    @field_validator("nickname")
    @classmethod
    def nickname_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("昵称不能为空")
        return value


class CourseCreateIn(BaseSchema):
    name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("课程名称不能为空")
        return value


class CourseUpdateIn(BaseSchema):
    """修改课程：两字段均可选，但不能同时缺省。"""

    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("课程名称不能为空")
        return value


class GenerateQuestionsIn(BaseSchema):
    """生成题目：count 1~50，题型不可为空（spec 4 接口规格）。"""

    knowledge_point_id: Optional[int] = Field(default=None, ge=1)
    count: int = Field(default=10, ge=1, le=50)
    difficulty: Difficulty = "medium"
    types: List[QuestionType] = Field(default_factory=lambda: ["single"])

    @field_validator("types")
    @classmethod
    def types_not_empty(cls, value: List[str]) -> List[str]:
        if not value:
            raise ValueError("题型不能为空")
        # 去重并保持顺序，避免同一题型重复生成
        seen, ordered = set(), []
        for item in value:
            if item not in seen:
                seen.add(item)
                ordered.append(item)
        return ordered


class AnswerIn(BaseSchema):
    """提交答案：单选可传字母（A）或选项全文。"""

    answer: str = Field(min_length=1, max_length=2000)

    @field_validator("answer")
    @classmethod
    def answer_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("答案不能为空")
        return value


class AskIn(BaseSchema):
    """知识点提问：问题必填，知识点 ID 可按路径参数为准。"""

    question: str = Field(min_length=1, max_length=1000)
    knowledge_point_id: Optional[int] = Field(default=None, ge=1)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("问题不能为空")
        return value


class ReviewCompleteIn(BaseSchema):
    """完成/跳过复习：result 决定下一次间隔。"""

    result: Literal["know", "unknown"] = "know"


class FlashcardReviewIn(BaseSchema):
    rating: Literal["again", "hard", "good", "easy"]


class MockExamCreateIn(BaseSchema):
    course_id: int = Field(ge=1)
    count: int = Field(default=10, ge=1, le=30)
    duration_minutes: int = Field(default=15, ge=5, le=120)
    difficulty: Difficulty = "medium"
    types: List[QuestionType] = Field(default_factory=lambda: ["single", "multiple"])

    @field_validator("types")
    @classmethod
    def exam_types_not_empty(cls, value: List[str]) -> List[str]:
        if not value:
            raise ValueError("题型不能为空")
        return list(dict.fromkeys(value))


class ExamAnswerIn(BaseSchema):
    question_id: int = Field(ge=1)
    answer: str = Field(default="", max_length=2000)


class MockExamSubmitIn(BaseSchema):
    answers: List[ExamAnswerIn] = Field(default_factory=list)


class TutorSessionCreateIn(BaseSchema):
    knowledge_point_id: int = Field(ge=1)


class TutorMessageIn(BaseSchema):
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("辅导消息不能为空")
        return value


class DocumentNoteIn(BaseSchema):
    content: str = Field(min_length=1, max_length=4000)
    page_start: int = Field(default=1, ge=1)
    page_end: Optional[int] = Field(default=None, ge=1)
    quote: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("content")
    @classmethod
    def note_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("笔记内容不能为空")
        return value


class FocusSessionStartIn(BaseSchema):
    planned_minutes: Literal[15, 25, 45] = 25


class FriendAddIn(BaseSchema):
    """添加好友：传用户 ID，或传完整昵称（精确匹配，须唯一）。"""

    friend_id: Optional[int] = Field(default=None, ge=1)
    nickname: Optional[str] = Field(default=None, max_length=100)

    @property
    def clean_nickname(self) -> str:
        return (self.nickname or "").strip()


class ChatStartIn(BaseSchema):
    """发起聊天：对方必须是已确认好友。"""

    peer_id: int = Field(ge=1)


class ChatSendIn(BaseSchema):
    """发送消息：内容非空且不超过 500 字。"""

    peer_id: int = Field(ge=1)
    content: str = Field(min_length=1, max_length=500)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("消息内容不能为空")
        return value


class AdminModerateIn(BaseSchema):
    """后台审核消息：标记违规 / 隐藏 / 恢复，原因必填以便追溯。"""

    action: Literal["flag", "hide", "restore"]
    reason: str = Field(default="", max_length=200)

    @field_validator("reason")
    @classmethod
    def reason_required(cls, value: str) -> str:
        return (value or "").strip()


class AdminReasonIn(BaseSchema):
    """后台处置：删除消息、限制互动、解除好友都要求填写原因。"""

    reason: str = Field(default="", max_length=200)

    @field_validator("reason")
    @classmethod
    def reason_required(cls, value: str) -> str:
        return (value or "").strip()


def validate_payload(schema_cls, payload: dict):
    """把 Pydantic 校验错误转成统一的 1007 业务异常。"""
    try:
        return schema_cls.model_validate(payload or {})
    except Exception as exc:  # pydantic.ValidationError
        message = _first_error_message(exc)
        raise BizError(ErrorCode.VALIDATION, message, 422) from exc


def _first_error_message(exc) -> str:
    """取第一条校验错误，拼成中文字段提示。"""
    errors = getattr(exc, "errors", None)
    if callable(errors):
        items = errors()
        if items:
            loc = items[0].get("loc") or ()
            field = loc[-1] if loc else ""
            label = FIELD_LABELS.get(str(field), str(field) or "参数")
            detail = items[0].get("msg", "不合法")
            return f"{label}不合法：{detail}"
    return "请求参数不合法"
