"""Pydantic 请求校验（TechDesign：API → Service → Model）。"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class TestLoginIn(BaseModel):
    nickname: Optional[str] = Field(default="测试学生", max_length=100)


class WechatLoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=128)


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None


class QuestionGenerateIn(BaseModel):
    """spec 4：count 1..50；types 非空；题型/难度为约定枚举。"""
    knowledge_point_id: Optional[int] = None  # 兼容 spec 的请求体写法；优先取 URL 路径
    count: int = Field(default=10, ge=1, le=50)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    types: List[Literal["single", "multiple", "boolean", "fill"]] = Field(min_length=1)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1)


class AskIn(BaseModel):
    question: str = Field(min_length=1)
    knowledge_point_id: Optional[int] = None


class FavoriteIn(BaseModel):
    favorited: Optional[bool] = True  # 不传视为收藏；传 false 视为取消收藏


class ReviewCompleteIn(BaseModel):
    is_correct: bool = Field(default=True, description="本次复习自评是否正确，用于艾宾浩斯间隔更新")


class CheckinIn(BaseModel):
    pass


# AI 输出校验模型：AGENTS 4「所有 AI 输出先校验，再写入数据库」
class AIGeneratedQuestion(BaseModel):
    question_type: Literal["single", "multiple", "boolean", "fill"]
    difficulty: Literal["easy", "medium", "hard"]
    question_text: str = Field(min_length=1)
    options: Optional[List[str]] = None
    answer_text: str = Field(min_length=1)
    explanation: Optional[str] = None
    page_start: Optional[int] = None
    page_end: Optional[int] = None


class AIGeneratedKnowledge(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    summary: Optional[str] = None
    page_start: Optional[int] = None
    page_end: Optional[int] = None
    section_title: Optional[str] = None
