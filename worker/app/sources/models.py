from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Slot = Literal["morning", "evening"]
Kind = Literal["article", "repo", "video", "discussion", "release"]


class RawItem(BaseModel):
    source: str
    group: str
    kind: Kind = "article"
    title: str
    url: str
    desc: str = ""
    body: str = ""
    signals: str = ""
    discussion_url: str = ""
    comments: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    image_url: str = ""
    meta: dict[str, str] = Field(default_factory=dict)


class SourceError(BaseModel):
    source: str
    error: str


class CollectResult(BaseModel):
    slot: Slot
    collected_at: datetime
    items: list[RawItem]
    errors: list[SourceError]
    stats: dict[str, int]
