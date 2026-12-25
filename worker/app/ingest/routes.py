import asyncio
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated
from uuid import uuid4

from ag_ui.core import (
    BaseEvent,
    CustomEvent,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)
from fastapi import APIRouter, HTTPException, Request, status
from fastapi import Path as PathParam
from fastapi.responses import StreamingResponse
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.api import deps
from app.api.deps import Db
from app.api.mappers import cover_url, to_vault_entry
from app.api.schemas import VaultEntry
from app.chat.schemas import CamelModel
from app.chat.sse import sse_response
from app.db.connect import connect
from app.ingest import images, saving
from app.ingest.models import DraftPayload, IngestKind, IngestLink, IngestRequest, Outcome
from app.ingest.service import process_draft
from app.repo import ingest_repo, vault_repo
from app.repo.ingest_repo import Draft

router = APIRouter(prefix="/api/ingest")
UPLOAD_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_UPLOAD_BYTES = 12_000_000
MAX_IMAGES = 6
MAX_TEXT_CHARS = 20_000
RUN_TIMEOUT_SECONDS = 600.0
MediaId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
DraftId = Annotated[str, PathParam(pattern=r"^[0-9a-f]{32}$")]
Tag = Annotated[str, Field(min_length=1, max_length=40)]
_workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ingest")


class UploadedImage(CamelModel):
    id: str
    url: str
    width: int
    height: int


class IngestIn(CamelModel):
    thread_id: str = Field(min_length=1, max_length=80)
    run_id: str = Field(min_length=1, max_length=80)
    text: str = Field(default="", max_length=MAX_TEXT_CHARS)
    image_ids: list[MediaId] = Field(default_factory=list, max_length=MAX_IMAGES)


class DraftOut(CamelModel):
    draft_id: str
    status: str
    outcome: Outcome
    error: str
    message: str
    duplicate_id: int | None
    kind: IngestKind
    source: str
    url: str
    title: str
    hook: str
    bullets: list[str]
    category: str
    tags: list[str]
    suggested_tags: list[str]
    links: list[IngestLink]
    images: list[UploadedImage]
    cover_url: str | None
    warnings: list[str]
    reading: str


class DraftSaveIn(CamelModel):
    title: str = Field(min_length=1, max_length=300)
    tags: list[Tag] = Field(default_factory=list, max_length=12)
    note: str = Field(default="", max_length=5000)


def uploaded(image: images.StoredImage) -> UploadedImage:
    url = f"/media/ingest/tmp/{image.id}.webp"
    return UploadedImage(id=image.id, url=url, width=image.width, height=image.height)


def draft_out(draft: Draft) -> DraftOut:
    payload: DraftPayload = draft.payload
    shared = payload.model_dump(include=set(DraftOut.model_fields) - {"images", "links"})
    return DraftOut(
        **shared,
        draft_id=draft.id,
        status=draft.status,
        error=draft.error,
        links=payload.links,
        images=[uploaded(image) for image in payload.images],
        cover_url=cover_url(payload.cover_file, 1),
        reading=payload.summary_of_reading,
    )


async def read_upload(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() not in UPLOAD_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "only JPEG, PNG and WebP are accepted")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "image is larger than 12MB")
    return bytes(data)


@router.post("/images", status_code=status.HTTP_201_CREATED)
async def post_image(request: Request) -> UploadedImage:
    data = await read_upload(request)
    try:
        return uploaded(await run_in_threadpool(images.store_upload, deps.get_settings(), data))
    except images.InvalidImage as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def message_events(text: str) -> list[BaseEvent]:
    message_id = uuid4().hex
    return [
        TextMessageStartEvent(message_id=message_id, role="assistant"),
        TextMessageContentEvent(message_id=message_id, delta=text),
        TextMessageEndEvent(message_id=message_id),
    ]


def result_events(draft: Draft) -> list[BaseEvent]:
    if draft.payload.outcome == "notice":
        return message_events(draft.payload.message)
    value = draft_out(draft).model_dump(by_alias=True, mode="json")
    reading = draft.payload.summary_of_reading
    events: list[BaseEvent] = [CustomEvent(name="status", value=reading)]
    return [*events, CustomEvent(name=f"ingest_{draft.payload.outcome}", value=value)]


def create_draft(draft_id: str) -> None:
    with connect(deps.get_settings().db_path) as connection:
        ingest_repo.create_draft(connection, draft_id)


def progress_to(queue: asyncio.Queue[str]) -> Callable[[str], None]:
    loop = asyncio.get_running_loop()
    return lambda text: None if loop.is_closed() else loop.call_soon_threadsafe(queue.put_nowait, text)


async def run_events(body: IngestIn) -> AsyncIterator[BaseEvent]:
    draft_id, queue = images.new_media_id(), asyncio.Queue()
    yield RunStartedEvent(thread_id=body.thread_id, run_id=body.run_id)
    await run_in_threadpool(create_draft, draft_id)
    yield CustomEvent(name="ingest_draft", value={"draftId": draft_id})
    yield CustomEvent(name="status", value="Đang đọc…")
    request = IngestRequest(text=body.text, image_ids=body.image_ids)
    job = _workers.submit(process_draft, deps.get_settings(), draft_id, request, progress_to(queue))
    result = asyncio.wrap_future(job)
    async for text in progress_until(queue, asyncio.shield(result)):
        yield CustomEvent(name="status", value=text)
    draft = await asyncio.shield(result)
    if draft.status == "failed":
        yield RunErrorEvent(message=draft.error, code="ingest")
        return
    for event in result_events(draft):
        yield event
    yield RunFinishedEvent(thread_id=body.thread_id, run_id=body.run_id)


async def progress_until(queue: asyncio.Queue[str], done: asyncio.Future) -> AsyncIterator[str]:
    while not done.done():
        waiting = asyncio.ensure_future(queue.get())
        await asyncio.wait({waiting, done}, return_when=asyncio.FIRST_COMPLETED)
        if waiting.done():
            yield waiting.result()
        else:
            waiting.cancel()


@router.post("", response_class=StreamingResponse)
async def post_ingest(body: IngestIn) -> StreamingResponse:
    if not body.text.strip() and not body.image_ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "nothing to read")
    return sse_response(run_events(body), RUN_TIMEOUT_SECONDS)


def require_draft(connection: Db, draft_id: str) -> Draft:
    draft = ingest_repo.get_draft(connection, draft_id)
    if not draft:
        raise HTTPException(status.HTTP_410_GONE, "draft expired")
    return draft


@router.get("/drafts/{draft_id}")
def get_draft(connection: Db, draft_id: DraftId) -> DraftOut:
    return draft_out(require_draft(connection, draft_id))


@router.post("/drafts/{draft_id}/save")
def save_draft(connection: Db, draft_id: DraftId, body: DraftSaveIn) -> VaultEntry:
    title, note = body.title.strip(), body.note.strip()
    tags = list(dict.fromkeys(tag.strip() for tag in body.tags if tag.strip()))
    if not title:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "title is empty")
    try:
        entry_id = saving.save_draft(deps.get_settings(), connection, draft_id, title, tags, note)
    except saving.DraftExpired as exc:
        raise HTTPException(status.HTTP_410_GONE, "draft expired") from exc
    except saving.DraftNotReady as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, {"reason": "not_ready"}) from exc
    except saving.AlreadySaved as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, {"reason": "duplicate", "vault_id": exc.vault_id}) from exc
    entry = vault_repo.get_entry(connection, entry_id)
    assert entry
    return to_vault_entry(entry)
