import sqlite3
from dataclasses import dataclass
from typing import Any

from app.db.connect import utc_now
from app.llm.schemas import FeedbackReason, FeedbackSignal, ItemScore, Summary
from app.repo.rows import dumps, loads, placeholders, url_match
from app.sources.models import RawItem

ITEM_COLUMNS = (
    "canonical_url, url, source, source_group, kind, title, description, signals, discussion_url, image_url, "
    "published_at, meta, raw, status, first_seen_at, first_run_id, updated_at"
)


@dataclass(frozen=True)
class KnownItem:
    id: int
    status: str
    first_seen_at: str
    transcript_attempts: int
    raw: RawItem


@dataclass(frozen=True)
class ItemContent:
    text: str
    method: str
    comments: list[str]
    transcript_status: str | None = None


def known_items(connection: sqlite3.Connection, canonical_urls: list[str]) -> dict[str, KnownItem]:
    if not canonical_urls:
        return {}
    rows = connection.execute(
        "SELECT i.id, i.canonical_url, i.status, i.first_seen_at, i.raw, "
        "COALESCE(c.transcript_attempts, 0) AS attempts FROM items i "
        f"LEFT JOIN item_contents c ON c.item_id = i.id WHERE i.canonical_url IN ({placeholders(len(canonical_urls))})",
        canonical_urls,
    )
    return {row["canonical_url"]: known_from_row(row) for row in rows}


def known_from_row(row: sqlite3.Row) -> KnownItem:
    raw = RawItem.model_validate_json(row["raw"])
    return KnownItem(row["id"], row["status"], row["first_seen_at"], row["attempts"], raw)


def held_items(connection: sqlite3.Connection) -> dict[str, KnownItem]:
    rows = connection.execute(
        "SELECT i.id, i.canonical_url, i.status, i.first_seen_at, i.raw, "
        "COALESCE(c.transcript_attempts, 0) AS attempts FROM items i "
        "LEFT JOIN item_contents c ON c.item_id = i.id WHERE i.status = 'held'"
    )
    return {row["canonical_url"]: known_from_row(row) for row in rows}


def item_values(canonical: str, item: RawItem, status: str, run_id: int, now: str) -> tuple[Any, ...]:
    published = item.published_at.isoformat() if item.published_at else None
    return (
        canonical,
        item.url,
        item.source,
        item.group,
        item.kind,
        item.title,
        item.desc,
        item.signals,
        item.discussion_url,
        item.image_url,
        published,
        dumps(item.meta),
        item.model_dump_json(),
        status,
        now,
        run_id,
        now,
    )


def upsert_item(connection: sqlite3.Connection, canonical: str, item: RawItem, status: str, run_id: int) -> int:
    row = connection.execute(
        f"INSERT INTO items ({ITEM_COLUMNS}) VALUES ({placeholders(17)}) "
        "ON CONFLICT (canonical_url) DO UPDATE SET raw = excluded.raw, status = excluded.status, "
        "description = excluded.description, signals = excluded.signals, meta = excluded.meta, "
        "updated_at = excluded.updated_at RETURNING id",
        item_values(canonical, item, status, run_id, utc_now()),
    ).fetchone()
    return row["id"]


def save_score(connection: sqlite3.Connection, item_id: int, score: ItemScore) -> None:
    connection.execute(
        "UPDATE items SET score = ?, score_reason = ?, flags = ?, updated_at = ? WHERE id = ?",
        (score.score, score.reason, dumps(score.flags), utc_now(), item_id),
    )


def save_transcript_attempt(connection: sqlite3.Connection, item_id: int, status: str, attempts: int) -> None:
    connection.execute(
        "INSERT INTO item_contents (item_id, transcript_status, transcript_attempts, fetched_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (item_id) DO UPDATE SET transcript_status = excluded.transcript_status, "
        "transcript_attempts = excluded.transcript_attempts, fetched_at = excluded.fetched_at",
        (item_id, status, attempts, utc_now()),
    )


def save_content(connection: sqlite3.Connection, item_id: int, content: ItemContent) -> None:
    connection.execute(
        "INSERT INTO item_contents (item_id, text, method, comments, transcript_status, fetched_at) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (item_id) DO UPDATE SET text = excluded.text, "
        "method = excluded.method, comments = excluded.comments, "
        "transcript_status = COALESCE(excluded.transcript_status, item_contents.transcript_status), "
        "fetched_at = excluded.fetched_at",
        (item_id, content.text, content.method, dumps(content.comments), content.transcript_status, utc_now()),
    )


def mark_selected(
    connection: sqlite3.Connection, item_id: int, run_id: int, rank: int, category: str, summary: Summary
) -> None:
    connection.execute(
        "UPDATE items SET status = 'selected', run_id = ?, rank = ?, category = ?, title_vi = ?, hook = ?, "
        "bullets = ?, why_it_matters = ?, tags = ?, updated_at = ? WHERE id = ?",
        (
            run_id,
            rank,
            category,
            summary.title_vi,
            summary.hook,
            dumps(summary.bullets),
            summary.why_it_matters,
            dumps(summary.tags),
            utc_now(),
            item_id,
        ),
    )


def set_cover(connection: sqlite3.Connection, item_id: int, cover_file: str | None, tier: int) -> None:
    connection.execute(
        "UPDATE items SET cover_file = ?, cover_tier = ?, updated_at = ? WHERE id = ?",
        (cover_file, tier, utc_now(), item_id),
    )


CARD_SELECT = (
    "SELECT i.*, r.slot AS slot, r.edition_date AS edition_date, f.vote AS vote, f.reason AS vote_reason, "
    "v.id AS vault_id, v.note AS vault_note, v.created_at AS vault_created_at "
    "FROM items i JOIN runs r ON r.id = i.run_id "
    "LEFT JOIN feedback f ON f.item_id = i.id LEFT JOIN vault_entries v ON v.item_id = i.id "
)


def edition_items(connection: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = connection.execute(CARD_SELECT + "WHERE i.run_id = ? AND i.status = 'selected' ORDER BY i.rank", (run_id,))
    return [dict(row) for row in rows]


def get_item(connection: sqlite3.Connection, item_id: int) -> dict[str, Any] | None:
    row = connection.execute(CARD_SELECT + "WHERE i.id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


def find_selected_id(connection: sqlite3.Connection, canonical: str) -> int | None:
    same_url = url_match("canonical_url", canonical)
    row = connection.execute(
        f"SELECT id FROM items WHERE status = 'selected' AND {same_url} LIMIT 1",
        (canonical,),
    ).fetchone()
    return row["id"] if row else None


def get_stored_item(connection: sqlite3.Connection, item_id: int) -> dict[str, Any] | None:
    row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return decode_lists(dict(row)) if row else None


def get_content(connection: sqlite3.Connection, item_id: int) -> str:
    row = connection.execute("SELECT text FROM item_contents WHERE item_id = ?", (item_id,)).fetchone()
    return row["text"] if row else ""


def set_feedback(connection: sqlite3.Connection, item_id: int, vote: str | None, reason: FeedbackReason | None) -> None:
    if vote is None:
        connection.execute("DELETE FROM feedback WHERE item_id = ?", (item_id,))
        return
    now = utc_now()
    connection.execute(
        "INSERT INTO feedback (item_id, vote, reason, created_at, updated_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (item_id) DO UPDATE SET vote = excluded.vote, reason = excluded.reason, "
        "updated_at = excluded.updated_at",
        (item_id, vote, reason if vote == "skip" else None, now, now),
    )


def recent_feedback(connection: sqlite3.Connection, limit: int = 20) -> list[FeedbackSignal]:
    rows = connection.execute(
        "SELECT i.title, i.source, f.vote, f.reason FROM feedback f JOIN items i ON i.id = f.item_id "
        "ORDER BY f.updated_at DESC LIMIT ?",
        (limit,),
    )
    return [FeedbackSignal(title=r["title"], source=r["source"], vote=r["vote"], reason=r["reason"]) for r in rows]


def decode_lists(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, **{key: loads(row.get(key), []) for key in ("bullets", "tags", "flags")}}
