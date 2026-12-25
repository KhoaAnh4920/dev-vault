import sqlite3
from typing import Any

from app.db.connect import transaction, utc_now
from app.repo.fts import fts_query
from app.repo.rows import loads, placeholders, url_match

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


def find_by_url(connection: sqlite3.Connection, canonical: str) -> sqlite3.Row | None:
    if not canonical:
        return None
    same_url = url_match("canonical_url", canonical)
    return connection.execute(
        f"SELECT id, note, item_id FROM vault_entries WHERE {same_url} ORDER BY id LIMIT 1",
        (canonical,),
    ).fetchone()


def find_by_item(connection: sqlite3.Connection, item: dict[str, Any]) -> sqlite3.Row | None:
    linked = connection.execute("SELECT id, note FROM vault_entries WHERE item_id = ?", (item["id"],)).fetchone()
    if linked:
        return linked
    same_url = find_by_url(connection, item["canonical_url"])
    if not same_url or same_url["item_id"] is not None:
        return None
    connection.execute("UPDATE vault_entries SET item_id = ? WHERE id = ?", (item["id"], same_url["id"]))
    return same_url


def insert_values(connection: sqlite3.Connection, values: dict[str, Any], tags: list[str]) -> int:
    row = {**values, "tags_text": " ".join(tags), "created_at": utc_now()}
    entry_id = connection.execute(
        f"INSERT INTO vault_entries ({', '.join(row)}) VALUES ({placeholders(len(row))}) RETURNING id",
        list(row.values()),
    ).fetchone()["id"]
    attach_tags(connection, entry_id, tags)
    return entry_id


def item_values(item: dict[str, Any], note: str) -> dict[str, Any]:
    return {
        "item_id": item["id"],
        "url": item["url"],
        "canonical_url": item["canonical_url"],
        "title": item.get("title_vi") or item["title"],
        "hook": item.get("hook") or "",
        "body": entry_body(item),
        "source": item["source"],
        "kind": item["kind"],
        "category": item.get("category"),
        "cover_file": item.get("cover_file"),
        "note": note,
    }


def insert_entry(connection: sqlite3.Connection, item: dict[str, Any], note: str) -> int:
    return insert_values(connection, item_values(item, note), loads(item.get("tags"), []))


def set_note(connection: sqlite3.Connection, entry_id: int, note: str) -> None:
    connection.execute("UPDATE vault_entries SET note = ? WHERE id = ?", (note, entry_id))


def save_item(connection: sqlite3.Connection, item: dict[str, Any], note: str | None = None) -> int:
    text = (note or "").strip()
    with transaction(connection):
        existing = find_by_item(connection, item)
        if not existing:
            return insert_entry(connection, item, text)
        if text:
            set_note(connection, existing["id"], text)
        return existing["id"]


def append_note(connection: sqlite3.Connection, item: dict[str, Any], text: str, block: str) -> int:
    with transaction(connection):
        existing = find_by_item(connection, item)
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
