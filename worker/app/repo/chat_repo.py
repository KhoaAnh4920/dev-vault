import sqlite3
from dataclasses import dataclass
from typing import Any

from app.repo.fts import fts_any_query, fts_query
from app.repo.items_repo import CARD_SELECT, decode_lists
from app.repo.published_repo import LANE_SLOTS, PUBLISHED, Lane
from app.repo.rows import loads

ITEM_RANK = "ORDER BY bm25(items_fts, 5, 2, 1, 3, 1)"
ITEM_NEWEST = "ORDER BY r.edition_date DESC, i.score DESC, i.id DESC"
VAULT_RANK = "ORDER BY bm25(vault_fts, 5, 2, 1, 2, 3)"
VAULT_NEWEST = "ORDER BY v.created_at DESC, v.id DESC"
MATCHERS = (fts_query, fts_any_query)


@dataclass(frozen=True)
class ItemSearch:
    query: str = ""
    since: str | None = None
    category: str | None = None
    lane: Lane | None = None


def item_filters(search: ItemSearch) -> tuple[list[str], list[Any]]:
    options = [
        (search.since, "r.edition_date >= ?", search.since),
        (search.category, "i.category = ?", search.category),
        (search.lane, "r.slot = ?", LANE_SLOTS.get(search.lane or "")),
    ]
    active = [(clause, value) for enabled, clause, value in options if enabled]
    return [PUBLISHED, *(clause for clause, _ in active)], [value for _, value in active]


def ranked_rows(
    connection: sqlite3.Connection, sql: str, query: str, params: list[Any], limit: int
) -> list[dict[str, Any]]:
    for matcher in MATCHERS:
        rows = connection.execute(sql, [matcher(query), *params, limit]).fetchall()
        if rows:
            return [dict(row) for row in rows]
    return []


def search_items(connection: sqlite3.Connection, search: ItemSearch, limit: int) -> list[dict[str, Any]]:
    clauses, params = item_filters(search)
    where = " AND ".join(clauses)
    if not fts_query(search.query):
        sql = f"{CARD_SELECT} WHERE {where} {ITEM_NEWEST} LIMIT ?"
        return [dict(row) for row in connection.execute(sql, [*params, limit])]
    join = "JOIN items_fts ON items_fts.rowid = i.id"
    sql = f"{CARD_SELECT} {join} WHERE items_fts MATCH ? AND {where} {ITEM_RANK} LIMIT ?"
    return ranked_rows(connection, sql, search.query, params, limit)


def search_vault(connection: sqlite3.Connection, query: str, since: str | None, limit: int) -> list[dict[str, Any]]:
    recent, params = ("v.created_at >= ?", [since]) if since else ("1 = 1", [])
    if not fts_query(query):
        sql = f"SELECT v.* FROM vault_entries v WHERE {recent} {VAULT_NEWEST} LIMIT ?"
        return [dict(row) for row in connection.execute(sql, [*params, limit])]
    join = "JOIN vault_fts ON vault_fts.rowid = v.id"
    sql = f"SELECT v.* FROM vault_entries v {join} WHERE vault_fts MATCH ? AND {recent} {VAULT_RANK} LIMIT ?"
    return ranked_rows(connection, sql, query, params, limit)


def item_document(connection: sqlite3.Connection, item_id: int) -> dict[str, Any] | None:
    item = connection.execute(f"{CARD_SELECT} WHERE i.id = ? AND {PUBLISHED}", (item_id,)).fetchone()
    if not item:
        return None
    content = connection.execute(
        "SELECT text, method, comments FROM item_contents WHERE item_id = ?", (item_id,)
    ).fetchone()
    stored = dict(content) if content else {"text": "", "method": "", "comments": "[]"}
    body = {"text": stored["text"], "method": stored["method"], "comments": loads(stored["comments"], [])}
    return {**decode_lists(dict(item)), **body}
