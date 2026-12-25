import sqlite3
from typing import Any

from app.db.connect import transaction, utc_now
from app.repo.fts import fts_query
from app.repo.rows import loads

PAGE_SIZE = 20
NOTE_SEPARATOR = "\n\n---\n\n"
TAG_FILTER = "v.id IN (SELECT vt.entry_id FROM vault_tags vt JOIN tags t ON t.id = vt.tag_id WHERE t.name = ?)"


def attach_tags(connection: sqlite3.Connection, entry_id: int, names: list[str]) -> None:
    for name in {name.strip() for name in names if name.strip()}:
        connection.execute("INSERT INTO tags (name) VALUES (?) ON CONFLICT (name) DO NOTHING", (name,))
        tag_id = connection.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
        connection.execute(
            "INSERT INTO vault_tags (entry_id, tag_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (entry_id, tag_id)
        )


def entry_body(item: dict[str, Any]) -> str:
    bullets = loads(item.get("bullets"), [])
    return "\n".join([*bullets, item.get("why_it_matters") or "", item.get("title") or ""])


def find_by_item(connection: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return connection.execute("SELECT id, note FROM vault_entries WHERE item_id = ?", (item_id,)).fetchone()


def insert_entry(connection: sqlite3.Connection, item: dict[str, Any], note: str) -> int:
    tags = loads(item.get("tags"), [])
    entry_id = connection.execute(
        "INSERT INTO vault_entries (item_id, url, title, hook, body, source, kind, category, cover_file, note, "
        "tags_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (
            item["id"],
            item["url"],
            item.get("title_vi") or item["title"],
            item.get("hook") or "",
            entry_body(item),
            item["source"],
            item["kind"],
            item.get("category"),
            item.get("cover_file"),
            note,
            " ".join(tags),
            utc_now(),
        ),
    ).fetchone()["id"]
    attach_tags(connection, entry_id, tags)
    return entry_id


def set_note(connection: sqlite3.Connection, entry_id: int, note: str) -> None:
    connection.execute("UPDATE vault_entries SET note = ? WHERE id = ?", (note, entry_id))


def save_item(connection: sqlite3.Connection, item: dict[str, Any], note: str | None = None) -> int:
    text = (note or "").strip()
    with transaction(connection):
        existing = find_by_item(connection, item["id"])
        if not existing:
            return insert_entry(connection, item, text)
        if text:
            set_note(connection, existing["id"], text)
        return existing["id"]


def append_note(connection: sqlite3.Connection, item: dict[str, Any], text: str, block: str) -> int:
    with transaction(connection):
        existing = find_by_item(connection, item["id"])
        if not existing:
            return insert_entry(connection, item, block)
        if text not in existing["note"]:
            set_note(connection, existing["id"], NOTE_SEPARATOR.join(filter(None, [existing["note"], block])))
        return existing["id"]


def delete_entry(connection: sqlite3.Connection, entry_id: int) -> bool:
    return connection.execute("DELETE FROM vault_entries WHERE id = ?", (entry_id,)).rowcount > 0


def get_entry(connection: sqlite3.Connection, entry_id: int) -> dict[str, Any] | None:
    rows = list_rows(connection, "WHERE v.id = ?", [entry_id], 1)
    return rows[0] if rows else None


def list_rows(connection: sqlite3.Connection, where: str, params: list[Any], limit: int) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT v.*, (SELECT group_concat(t.name, '|') FROM vault_tags vt JOIN tags t ON t.id = vt.tag_id "
        f"WHERE vt.entry_id = v.id) AS tag_names FROM vault_entries v {where} ORDER BY v.id DESC LIMIT ?",
        [*params, limit],
    )
    return [{**dict(row), "tags": (row["tag_names"] or "").split("|") if row["tag_names"] else []} for row in rows]


def search(
    connection: sqlite3.Connection, query: str, tag: str, cursor: int | None
) -> tuple[list[dict[str, Any]], int | None]:
    clauses, params = [], []
    if match := fts_query(query):
        clauses.append("v.id IN (SELECT rowid FROM vault_fts WHERE vault_fts MATCH ?)")
        params.append(match)
    if tag:
        clauses.append(TAG_FILTER)
        params.append(tag)
    if cursor:
        clauses.append("v.id < ?")
        params.append(cursor)
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    rows = list_rows(connection, where, params, PAGE_SIZE + 1)
    next_cursor = rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None
    return rows[:PAGE_SIZE], next_cursor


def all_tags(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT t.name FROM tags t JOIN vault_tags vt ON vt.tag_id = t.id GROUP BY t.id ORDER BY count(*) DESC, t.name"
    )
    return [row["name"] for row in rows]
