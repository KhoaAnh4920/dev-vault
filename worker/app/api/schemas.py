from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.llm.schemas import FeedbackReason
from app.repo.published_repo import Lane
from app.sources.models import Kind, Slot

Vote = Literal["like", "skip"]


class Card(BaseModel):
    id: int
    title: str
    hook: str
    source: str
    kind: Kind
    category: str
    lane: Lane
    edition_date: date
    cover_url: str | None
    published_at: datetime | None
    score: int | None
    tags: list[str]
    vote: Vote | None = None
    vote_reason: FeedbackReason | None = None
    saved: bool = False
    vault_id: int | None = None
    has_note: bool = False


class ItemDetail(Card):
    url: str
    original_title: str
    discussion_url: str
    bullets: list[str]
    why_it_matters: str
    vault_note: str = ""


class Edition(BaseModel):
    id: int
    slot: Slot
    date: date
    hero: Card
    rail: list[Card]
    grid: list[Card]


class Feed(BaseModel):
    morning: Edition | None
    evening: Edition | None


class ItemsPage(BaseModel):
    items: list[Card]
    next_cursor: str | None


class FeedbackIn(BaseModel):
    vote: Vote | None
    reason: FeedbackReason | None = None


class VaultIn(BaseModel):
    item_id: int
    note: str | None = Field(default=None, max_length=2000)


class VaultNoteIn(BaseModel):
    item_id: int
    heading: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=20000)


class VaultEntry(BaseModel):
    id: int
    item_id: int | None
    url: str
    title: str
    hook: str
    source: str
    kind: str
    category: str | None
    cover_url: str | None
    note: str
    tags: list[str]
    created_at: datetime


class VaultImageOut(BaseModel):
    url: str
    width: int
    height: int


class VaultLinkOut(BaseModel):
    url: str
    title: str
    kind: str


class VaultDetail(VaultEntry):
    bullets: list[str]
    why_it_matters: str
    source_text: str
    original_title: str
    discussion_url: str
    links: list[VaultLinkOut]
    images: list[VaultImageOut]


class VaultPage(BaseModel):
    entries: list[VaultEntry]
    next_cursor: int | None
    tags: list[str]


class TriggerIn(BaseModel):
    slot: Slot


class TriggerOut(BaseModel):
    status: Literal["started"]
    slot: Slot


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class SessionOut(BaseModel):
    authenticated: bool


class Health(BaseModel):
    status: Literal["ok"]
