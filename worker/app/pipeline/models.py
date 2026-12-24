from datetime import datetime

from pydantic import BaseModel, Field

from app.llm.client import LlmUsage
from app.llm.schemas import ItemScore, Summary
from app.sources.models import RawItem, Slot, SourceError


class ScoredItem(BaseModel):
    id: str
    item: RawItem
    score: ItemScore | None = None


class SummarizedItem(BaseModel):
    id: str
    item: RawItem
    score: ItemScore
    text_method: str
    text_chars: int
    comment_count: int = 0
    text: str = Field(default="", exclude=True)
    comments: list[str] = Field(default_factory=list, exclude=True)
    summary: Summary | None = None
    error: str | None = None


class RunArtifact(BaseModel):
    label: str
    slot: Slot
    model: str
    raw_file: str
    started_at: datetime
    seconds: float
    collect_errors: list[SourceError]
    stats: dict[str, int]
    scored: list[ScoredItem]
    selected: list[SummarizedItem]
    stage_errors: list[str] = Field(default_factory=list)
    usage: LlmUsage
    stage_usage: dict[str, LlmUsage] = Field(default_factory=dict)
    cost_usd: float
