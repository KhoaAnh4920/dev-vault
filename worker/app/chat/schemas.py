from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

MAX_QUESTION_CHARS = 20000
MAX_CHAT_IMAGES = 6


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class ChatMessage(CamelModel):
    role: str = Field(max_length=20)
    content: str = Field(default="", max_length=60000)


class CitedRef(CamelModel):
    item_id: int
    title: str = Field(max_length=300)


class ForwardedProps(CamelModel):
    item_id: int | None = None
    image_ids: list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]] = Field(
        default_factory=list, max_length=MAX_CHAT_IMAGES
    )
    cited: list[CitedRef] = Field(default_factory=list, max_length=20)


class ChatIn(CamelModel):
    thread_id: str = Field(min_length=1, max_length=80)
    run_id: str = Field(min_length=1, max_length=80)
    messages: list[ChatMessage] = Field(min_length=1, max_length=200)
    forwarded_props: ForwardedProps = Field(default_factory=ForwardedProps)


class CitedCard(CamelModel):
    ref: str
    item_id: int | None
    vault_id: int | None = None
    url: str
    title: str
    source: str
    category: str
    cover_url: str | None
    place: Literal["vault", "news"]
    lane: str | None
    date: str
