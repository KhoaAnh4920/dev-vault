import sqlite3
from dataclasses import dataclass
from typing import Any, Literal

from app.repo.fts import fts_query
from app.repo.items_repo import CARD_SELECT
from app.repo.rows import placeholders

Lane = Literal["news", "toys"]
LANE_SLOTS: dict[str, str] = {"news": "morning", "toys": "evening"}
PUBLISHED = "i.status = 'selected' AND r.status = 'succeeded'"
NEWEST_FIRST = "ORDER BY i.run_id DESC, i.rank ASC, i.id DESC"


@dataclass(frozen=True)
class PublishedFilter:
    category: str = ""
    lane: Lane | None = None
    query: str = ""
    exclude_ids: tuple[int, ...] = ()
    cursor: tuple[int, int, int] | None = None


def filter_clauses(filters: PublishedFilter) -> tuple[list[str], list[Any]]:
    options: list[tuple[bool, str, list[Any]]] = [
        (bool(filters.category), "i.category = ?", [filters.category]),
        (bool(filters.lane), "r.slot = ?", [LANE_SLOTS.get(filters.lane or "")]),
        (
            bool(filters.query),
            "i.id IN (SELECT rowid FROM items_fts WHERE items_fts MATCH ?)",
            [fts_query(filters.query)],
        ),
        (
            bool(filters.exclude_ids),
            f"i.id NOT IN ({placeholders(len(filters.exclude_ids))})",
            list(filters.exclude_ids),
        ),
        (filters.cursor is not None, "(i.run_id, -i.rank, i.id) < (?, -?, ?)", list(filters.cursor or ())),
    ]
    active = [(clause, params) for enabled, clause, params in options if enabled]
    return [clause for clause, _ in active], [param for _, params in active for param in params]


def list_published(
    connection: sqlite3.Connection, filters: PublishedFilter, limit: int
) -> tuple[list[dict[str, Any]], str | None]:
    if filters.query and not fts_query(filters.query):
        return [], None
    clauses, params = filter_clauses(filters)
    where = " AND ".join([PUBLISHED, *clauses])
    rows = connection.execute(f"{CARD_SELECT} WHERE {where} {NEWEST_FIRST} LIMIT ?", [*params, limit + 1]).fetchall()
    page = [dict(row) for row in rows[:limit]]
    if len(rows) <= limit:
        return page, None
    last = page[-1]
    return page, f"{last['run_id']}.{last['rank']}.{last['id']}"
