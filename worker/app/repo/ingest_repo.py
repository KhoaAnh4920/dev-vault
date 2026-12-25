import sqlite3
from dataclasses import dataclass

from app.db.connect import utc_now
from app.ingest.models import DraftPayload


@dataclass(frozen=True)
class Draft:
    id: str
    status: str
    item_id: int | None
    vault_id: int | None
    payload: DraftPayload
    error: str


def create_draft(connection: sqlite3.Connection, draft_id: str) -> None:
    now = utc_now()
    connection.execute(
        "INSERT INTO ingest_drafts (id, status, created_at, updated_at) VALUES (?, 'running', ?, ?)",
        (draft_id, now, now),
    )


def finish_draft(connection: sqlite3.Connection, draft_id: str, payload: DraftPayload, item_id: int | None) -> None:
    connection.execute(
        "UPDATE ingest_drafts SET status = 'ready', payload = ?, item_id = ?, updated_at = ? WHERE id = ?",
        (payload.model_dump_json(), item_id, utc_now(), draft_id),
    )


def fail_draft(connection: sqlite3.Connection, draft_id: str, error: str) -> None:
    connection.execute(
        "UPDATE ingest_drafts SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
        (error, utc_now(), draft_id),
    )


def fail_running(connection: sqlite3.Connection, error: str) -> int:
    return connection.execute(
        "UPDATE ingest_drafts SET status = 'failed', error = ?, updated_at = ? WHERE status = 'running'",
        (error, utc_now()),
    ).rowcount


def get_draft(connection: sqlite3.Connection, draft_id: str) -> Draft | None:
    row = connection.execute(
        "SELECT id, status, item_id, vault_id, payload, error FROM ingest_drafts WHERE id = ?", (draft_id,)
    ).fetchone()
    if not row:
        return None
    payload = DraftPayload.model_validate_json(row["payload"])
    return Draft(row["id"], row["status"], row["item_id"], row["vault_id"], payload, row["error"])


def mark_saved(connection: sqlite3.Connection, draft_id: str, vault_id: int) -> None:
    connection.execute(
        "UPDATE ingest_drafts SET vault_id = ?, updated_at = ? WHERE id = ?", (vault_id, utc_now(), draft_id)
    )


def delete_drafts_before(connection: sqlite3.Connection, before: str) -> int:
    return connection.execute("DELETE FROM ingest_drafts WHERE created_at < ?", (before,)).rowcount
