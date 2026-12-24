from typing import Literal

from pydantic import BaseModel, Field, field_validator

FeedbackReason = Literal["pr_ad", "off_topic", "already_known", "too_thin"]


class ItemScore(BaseModel):
    id: str
    score: int = Field(ge=1, le=10)
    reason: str = Field(max_length=200)
    flags: list[FeedbackReason] = Field(default_factory=list)


class ScoreBatch(BaseModel):
    scores: list[ItemScore]


class Summary(BaseModel):
    title_vi: str = Field(min_length=5, max_length=140)
    hook: str = Field(min_length=20, max_length=400)
    bullets: list[str] = Field(min_length=2, max_length=4)
    why_it_matters: str = Field(min_length=10, max_length=300)
    tags: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("bullets", "tags", mode="before")
    @classmethod
    def trim_lists(cls, value: object) -> object:
        return value[:4] if isinstance(value, list) and value and isinstance(value[0], str) else value


class FeedbackSignal(BaseModel):
    title: str
    source: str
    vote: Literal["like", "skip"]
    reason: FeedbackReason | None = None
