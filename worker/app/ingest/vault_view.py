import sqlite3
from typing import Any

from app.ingest.models import VaultDetails
from app.repo import items_repo


def own_details(row: dict[str, Any] | None) -> VaultDetails:
    raw = row.get("details") if row else None
    return VaultDetails.model_validate_json(raw) if raw else VaultDetails()


def stored_details(connection: sqlite3.Connection, row: dict[str, Any], item: dict[str, Any] | None) -> VaultDetails:
    if row.get("details"):
        return own_details(row)
    if not item:
        lines = [line for line in (row.get("body") or "").splitlines() if line.strip() and line != row["title"]]
        return VaultDetails(bullets=lines)
    return VaultDetails(
        bullets=item["bullets"],
        why_it_matters=item.get("why_it_matters") or "",
        source_text=items_repo.get_content(connection, item["id"]),
    )


def vault_document(connection: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    item = items_repo.get_stored_item(connection, row["item_id"]) if row.get("item_id") is not None else None
    details = stored_details(connection, row, item)
    note = f"Ghi chú riêng của người dùng:\n{row['note']}\n\n" if row.get("note") else ""
    links = "\n".join(f"{link.title}: {link.url}" for link in details.links)
    return {
        "id": row["id"],
        "ref": f"vault:{row['id']}",
        "title": row["title"],
        "url": row["url"],
        "source": row.get("source") or "",
        "hook": row.get("hook") or "",
        "bullets": details.bullets,
        "why_it_matters": details.why_it_matters,
        "text": "\n\n".join(filter(None, [f"{note}{details.source_text}", links])),
        "method": "vault",
        "comments": [],
    }
