import sqlite3
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.repo.items_repo import KnownItem, held_items, known_items, save_transcript_attempt, upsert_item
from app.sources.models import RawItem, Slot
from app.sources.text import canonical_url

Candidate = tuple[str, RawItem]


def expired(prior: KnownItem | None, settings: Settings) -> bool:
    if prior is None:
        return False
    first_seen = datetime.fromisoformat(prior.first_seen_at)
    return datetime.now(UTC) - first_seen >= timedelta(hours=settings.transcript_retry_hours)


def should_hold(item: RawItem, prior: KnownItem | None, settings: Settings) -> bool:
    if item.kind != "video" or item.meta.get("transcript_status") != "retry_later":
        return False
    attempts = prior.transcript_attempts if prior else 0
    return attempts < settings.transcript_max_retries and not expired(prior, settings)


def hold(connection: sqlite3.Connection, canonical: str, item: RawItem, prior: KnownItem | None, run_id: int) -> None:
    item_id = upsert_item(connection, canonical, item, "held", run_id)
    attempts = (prior.transcript_attempts if prior else 0) + 1
    save_transcript_attempt(connection, item_id, "retry_later", attempts)


def released_held(connection: sqlite3.Connection, slot: Slot, seen: set[str], settings: Settings) -> list[Candidate]:
    if slot != "morning":
        return []
    waiting = held_items(connection)
    return [(url, prior.raw) for url, prior in waiting.items() if url not in seen and expired(prior, settings)]


def triage(
    connection: sqlite3.Connection, slot: Slot, items: list[RawItem], settings: Settings, run_id: int
) -> tuple[list[Candidate], int]:
    by_url = {canonical_url(item.url): item for item in items}
    known = known_items(connection, list(by_url))
    candidates: list[Candidate] = []
    held = 0
    for canonical, item in by_url.items():
        prior = known.get(canonical)
        if prior and prior.status != "held":
            continue
        if should_hold(item, prior, settings):
            hold(connection, canonical, item, prior, run_id)
            held += 1
            continue
        candidates.append((canonical, item))
    return candidates + released_held(connection, slot, set(by_url), settings), held
