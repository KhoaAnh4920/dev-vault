import sqlite3
from typing import Any

from app.db.connect import utc_now
from app.repo.rows import as_dict, dumps
from app.sources.models import Slot


def start_run(connection: sqlite3.Connection, slot: Slot, edition_date: str, trigger: str) -> int:
    row = connection.execute(
        "INSERT INTO runs (slot, edition_date, trigger, status, started_at) VALUES (?, ?, ?, 'running', ?) "
        "RETURNING id",
        (slot, edition_date, trigger, utc_now()),
    ).fetchone()
    return row["id"]


def finish_run(connection: sqlite3.Connection, run_id: int, status: str, summary: dict[str, Any]) -> None:
    connection.execute(
        "UPDATE runs SET status = ?, finished_at = ?, collected = ?, scored = ?, selected = ?, errors = ?, "
        "usage = ?, cost_usd = ? WHERE id = ?",
        (
            status,
            utc_now(),
            summary.get("collected", 0),
            summary.get("scored", 0),
            summary.get("selected", 0),
            dumps(summary.get("errors", [])),
            dumps(summary.get("usage")),
            summary.get("cost_usd"),
            run_id,
        ),
    )


def fail_stale_runs(connection: sqlite3.Connection) -> int:
    cursor = connection.execute(
        "UPDATE runs SET status = 'failed', finished_at = ?, errors = ? WHERE status = 'running'",
        (utc_now(), dumps(["worker restarted while running"])),
    )
    return cursor.rowcount


def get_run(connection: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
    return as_dict(connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone())


def latest_edition(connection: sqlite3.Connection, slot: Slot) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM runs WHERE slot = ? AND status = 'succeeded' AND selected > 0 ORDER BY id DESC LIMIT 1",
        (slot,),
    ).fetchone()
    return as_dict(row)
