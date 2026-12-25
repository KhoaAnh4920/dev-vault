from typing import Literal

from pydantic import BaseModel, Field

IngestKind = Literal["social_post", "article", "repo", "video"]
Outcome = Literal["preview", "duplicate", "notice"]


class IngestError(RuntimeError):
    pass


class IngestRequest(BaseModel):
    text: str = ""
    image_ids: list[str] = Field(default_factory=list)


class StoredImage(BaseModel):
    id: str
    width: int
    height: int


class VaultImage(BaseModel):
    file: str
    width: int
    height: int


class IngestLink(BaseModel):
    url: str
    title: str
    kind: IngestKind = "article"


class DraftPayload(BaseModel):
    outcome: Outcome = "preview"
    message: str = ""
    duplicate_id: int | None = None
    kind: IngestKind = "article"
    source: str = ""
    url: str = ""
    canonical_url: str = ""
    title: str = ""
    hook: str = ""
    bullets: list[str] = Field(default_factory=list)
    why_it_matters: str = ""
    category: str = "dev"
    tags: list[str] = Field(default_factory=list)
    suggested_tags: list[str] = Field(default_factory=list)
    links: list[IngestLink] = Field(default_factory=list)
    images: list[StoredImage] = Field(default_factory=list)
    cover_file: str | None = None
    source_text: str = ""
    warnings: list[str] = Field(default_factory=list)
    summary_of_reading: str = ""


class VaultDetails(BaseModel):
    bullets: list[str] = Field(default_factory=list)
    why_it_matters: str = ""
    source_text: str = ""
    links: list[IngestLink] = Field(default_factory=list)
    images: list[VaultImage] = Field(default_factory=list)
    media_dir: str = ""
