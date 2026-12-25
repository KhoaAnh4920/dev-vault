import json
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, field_validator

from app.config import Settings
from app.ingest.reader import LinkDocument
from app.llm.client import JsonLlm
from app.llm.prompts import load_prompt

Category = Literal["security", "ai", "vietnam", "dev", "tools", "guide", "video", "release", "discussion"]
MAX_BULLETS = 5
MAX_TAGS = 5
MAX_OTHER_TAGS = 4


class IngestSummary(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    hook: str = Field(default="", max_length=600)
    bullets: list[str] = Field(min_length=1, max_length=MAX_BULLETS)
    why_it_matters: str = Field(default="", max_length=400)
    category: Category = "dev"
    tags: list[str] = Field(default_factory=list)
    other_tags: list[str] = Field(default_factory=list)

    @field_validator("bullets", mode="before")
    @classmethod
    def trim_bullets(cls, value: object) -> object:
        return [part for part in value if part][:MAX_BULLETS] if isinstance(value, list) else value

    @field_validator("tags", "other_tags", mode="before")
    @classmethod
    def trim_tags(cls, value: object) -> object:
        return (
            [str(tag).strip()[:40] for tag in value if str(tag).strip()][:MAX_TAGS] if isinstance(value, list) else []
        )

    @field_validator("category", mode="before")
    @classmethod
    def known_category(cls, value: object) -> object:
        return value if value in get_args(Category) else "dev"


def document_payload(document: LinkDocument, limit: int) -> dict[str, Any]:
    payload = {
        "kind": document.kind,
        "title": document.title,
        "source": document.source,
        "signals": document.signals,
        "content": document.text[:limit],
    }
    return {key: value for key, value in payload.items() if value}


def edit(
    settings: Settings,
    taste: str,
    known_tags: list[str],
    post: str,
    documents: list[LinkDocument],
) -> IngestSummary:
    main_limit = settings.ingest_link_limit if post else settings.ingest_text_limit
    limits = [main_limit, *[settings.ingest_link_limit] * len(documents)]
    linked = [document_payload(document, limit) for document, limit in zip(documents, limits, strict=False)]
    data = {"post": post[: settings.ingest_text_limit], "links": linked, "existing_tags": known_tags}
    user = json.dumps({key: value for key, value in data.items() if value}, ensure_ascii=False)
    llm = JsonLlm(settings, settings.ingest_model, settings.ingest_thinking)
    summary = llm.complete(load_prompt("ingest").replace("{taste}", taste), user, IngestSummary, temperature=0.5)
    others = [tag for tag in summary.other_tags if tag not in summary.tags]
    return summary.model_copy(update={"other_tags": others[:MAX_OTHER_TAGS]})
