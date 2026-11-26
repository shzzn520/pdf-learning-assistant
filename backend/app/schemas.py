"""请求参数模型（Pydantic v2）。

所有入口参数先经此校验，校验失败统一抛 1007，不把 Pydantic 原始堆栈暴露给前端。
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .errors import BizError, ErrorCode

QuestionType = Literal["single", "multiple", "boolean", "fill"]
Difficulty = Literal["easy", "medium", "hard"]

# 字段名 → 中文字段名，用于拼装可读的校验提示
FIELD_LABELS = {
    "nickname": "昵称",
    "code": "登录凭证",
    "name": "课程名称",
    "description": "课程简介",
    "count": "题目数量",
    "difficulty": "难度",
    "types": "题型",
    "answer": "答案",
    "question": "问题",
    "knowledge_point_id": "知识点 ID",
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
    """微信登录：MVP 用 code 换取占位 openid，不调用真实微信接口。"""

    code: str = Field(min_length=1, max_length=128)
    nickname: Optional[str] = Field(default=None, max_length=100)
    avatar_url: Optional[str] = Field(default=None, max_length=500)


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
