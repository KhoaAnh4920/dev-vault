import logging
import threading
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api import deps
from app.api.deps import Db
from app.api.guard import CurrentSession
from app.api.mappers import to_card, to_detail, to_edition, to_vault_detail, to_vault_entry
from app.api.schemas import (
    Edition,
    Feed,
    FeedbackIn,
    Health,
    ItemDetail,
    ItemsPage,
    TriggerIn,
    TriggerOut,
    VaultDetail,
    VaultEntry,
    VaultIn,
    VaultNoteIn,
    VaultPage,
)
from app.config import get_settings
from app.ingest.images import remove_media
from app.ingest.vault_view import own_details, stored_details
from app.pipeline.edition import AlreadyRunning, is_running, run_edition
from app.repo import items_repo, runs_repo, settings_repo, vault_repo
from app.repo.published_repo import Lane, PublishedFilter, list_published
from app.repo.settings_repo import Taste
from app.services.weather import Weather, weather_cache
from app.sources.models import Slot

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

MAX_EXCLUDED = 100
Cursor = Annotated[str, Query(pattern=r"^(\d{1,15}\.\d{1,9}\.\d{1,15})?$")]
ExcludedIds = Annotated[str, Query(pattern=rf"^(\d{{1,15}}(,\d{{1,15}}){{0,{MAX_EXCLUDED - 1}}})?$")]
PageLimit = Annotated[int, Query(ge=1, le=50)]


def parse_cursor(cursor: str) -> tuple[int, int, int] | None:
    if not cursor:
        return None
    run_id, rank, item_id = (int(part) for part in cursor.split("."))
    return run_id, rank, item_id


def edition_for(connection: Db, slot: Slot, run_id: int | None, personal: bool) -> Edition | None:
    run = runs_repo.get_run(connection, run_id) if run_id else runs_repo.latest_edition(connection, slot)
    if not run or run["slot"] != slot or run["status"] != "succeeded":
        return None
    return to_edition(run, items_repo.edition_items(connection, run["id"]), personal)


@router.get("/feed", response_model_exclude_unset=True)
def get_feed(connection: Db, session: CurrentSession, morning: int | None = None, evening: int | None = None) -> Feed:
    personal = session is not None
    return Feed(
        morning=edition_for(connection, "morning", morning, personal),
        evening=edition_for(connection, "evening", evening, personal),
    )


def require_item(connection: Db, item_id: int) -> dict:
    row = items_repo.get_item(connection, item_id)
    if not row or not row.get("hook"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "item not found")
    return row


@router.get("/items", response_model_exclude_unset=True)
def get_items(
    connection: Db,
    session: CurrentSession,
    cursor: Cursor = "",
    limit: PageLimit = 20,
    category: str = "",
    lane: Lane | None = None,
    q: str = "",
    exclude_ids: ExcludedIds = "",
) -> ItemsPage:
    filters = PublishedFilter(
        category=category,
        lane=lane,
        query=q.strip()[:200],
        exclude_ids=tuple(int(part) for part in exclude_ids.split(",") if part),
        cursor=parse_cursor(cursor),
    )
    rows, next_cursor = list_published(connection, filters, limit)
    return ItemsPage(items=[to_card(row, personal=session is not None) for row in rows], next_cursor=next_cursor)


@router.get("/items/{item_id}", response_model_exclude_unset=True)
def get_item(connection: Db, session: CurrentSession, item_id: int) -> ItemDetail:
    return to_detail(require_item(connection, item_id), personal=session is not None)


@router.post("/items/{item_id}/feedback", status_code=status.HTTP_204_NO_CONTENT)
def post_feedback(connection: Db, item_id: int, body: FeedbackIn) -> Response:
    require_item(connection, item_id)
    items_repo.set_feedback(connection, item_id, body.vote, body.reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/vault")
def get_vault(connection: Db, q: str = "", tag: str = "", cursor: int | None = None) -> VaultPage:
    rows, next_cursor = vault_repo.search(connection, q.strip()[:200], tag.strip(), cursor)
    entries = [to_vault_entry(row) for row in rows]
    return VaultPage(entries=entries, next_cursor=next_cursor, tags=vault_repo.all_tags(connection))


@router.get("/vault/{entry_id}")
def get_vault_entry(connection: Db, entry_id: int) -> VaultDetail:
    row = vault_repo.get_entry(connection, entry_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "entry not found")
    item = items_repo.get_stored_item(connection, row["item_id"]) if row["item_id"] is not None else None
    return to_vault_detail(row, stored_details(connection, row, item), item)


def saved_entry(connection: Db, entry_id: int) -> VaultEntry:
    entry = vault_repo.get_entry(connection, entry_id)
    assert entry
    return to_vault_entry(entry)


def note_block(heading: str, text: str, moment: datetime) -> str:
    return f"Hỏi AI · {moment:%d/%m/%Y %H:%M} · {heading}\n\n{text}"


@router.post("/vault", status_code=status.HTTP_201_CREATED)
def post_vault(connection: Db, body: VaultIn) -> VaultEntry:
    entry_id = vault_repo.save_item(connection, require_item(connection, body.item_id), body.note)
    return saved_entry(connection, entry_id)


@router.post("/vault/notes", status_code=status.HTTP_201_CREATED)
def post_vault_note(connection: Db, body: VaultNoteIn) -> VaultEntry:
    item = require_item(connection, body.item_id)
    block = note_block(body.heading.strip(), body.text.strip(), datetime.now(ZoneInfo(get_settings().timezone)))
    return saved_entry(connection, vault_repo.append_note(connection, item, body.text.strip(), block))


@router.delete("/vault/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vault(connection: Db, entry_id: int) -> Response:
    media_dir = own_details(vault_repo.get_entry(connection, entry_id)).media_dir
    if not vault_repo.delete_entry(connection, entry_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "entry not found")
    remove_media(deps.get_settings(), media_dir)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/settings/taste")
def get_taste(connection: Db) -> Taste:
    return settings_repo.get_taste(connection)


@router.put("/settings/taste")
def put_taste(connection: Db, body: Taste) -> Taste:
    cleaned = body.model_copy(
        update={
            "boost_topics": [t.strip() for t in body.boost_topics if t.strip()],
            "mute_topics": [t.strip() for t in body.mute_topics if t.strip()],
        }
    )
    return settings_repo.put_taste(connection, cleaned)


@router.get("/weather")
def get_weather() -> Weather:
    weather = weather_cache.get(get_settings())
    if not weather:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "weather unavailable")
    return weather


@router.get("/health")
def get_health(connection: Db) -> Health:
    connection.execute("SELECT 1").fetchone()
    return Health(status="ok")


def run_in_background(slot: Slot) -> None:
    try:
        run_edition(slot, "manual")
    except AlreadyRunning:
        log.info("manual %s run skipped: another run is active", slot)


@router.post("/runs/trigger", status_code=status.HTTP_202_ACCEPTED)
def trigger_run(body: TriggerIn) -> TriggerOut:
    if is_running():
        raise HTTPException(status.HTTP_409_CONFLICT, "a run is already in progress")
    threading.Thread(target=run_in_background, args=(body.slot,), daemon=True).start()
    return TriggerOut(status="started", slot=body.slot)
