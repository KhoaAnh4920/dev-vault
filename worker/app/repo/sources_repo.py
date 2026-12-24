import sqlite3
from collections.abc import Iterable

from app.db.connect import utc_now
from app.sources.models import Slot


def sync_sources(connection: sqlite3.Connection, specs: Iterable[tuple[str, str, Slot]]) -> None:
    connection.executemany(
        "INSERT INTO sources (key, name, slot) VALUES (?, ?, ?) ON CONFLICT (key) DO NOTHING",
        list(specs),
    )


def enabled_keys(connection: sqlite3.Connection, slot: Slot) -> set[str]:
    rows = connection.execute("SELECT key FROM sources WHERE slot = ? AND enabled = 1", (slot,))
    return {row["key"] for row in rows}


def ensure_source(connection: sqlite3.Connection, key: str) -> None:
    slot, name = key.split(":", 1)
    connection.execute(
        "INSERT INTO sources (key, name, slot) VALUES (?, ?, ?) ON CONFLICT (key) DO NOTHING", (key, name, slot)
    )


def record_success(connection: sqlite3.Connection, key: str, count: int) -> None:
    ensure_source(connection, key)
    connection.execute(
        "UPDATE sources SET consecutive_failures = 0, last_ok_at = ?, last_item_count = ? WHERE key = ?",
        (utc_now(), count, key),
    )


def record_failure(connection: sqlite3.Connection, key: str, error: str) -> int:
    ensure_source(connection, key)
    row = connection.execute(
        "UPDATE sources SET consecutive_failures = consecutive_failures + 1, last_error = ?, last_failed_at = ? "
        "WHERE key = ? RETURNING consecutive_failures",
        (error[:500], utc_now(), key),
    ).fetchone()
    return row["consecutive_failures"]
