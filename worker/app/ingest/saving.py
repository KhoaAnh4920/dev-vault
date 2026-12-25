import sqlite3
from typing import Any

from app.config import Settings
from app.db.connect import transaction
from app.ingest import images
from app.ingest.models import DraftPayload, VaultDetails
from app.repo import ingest_repo, items_repo, vault_repo
from app.repo.ingest_repo import Draft


class DraftExpired(RuntimeError):
    pass


class DraftNotReady(RuntimeError):
    pass


class AlreadySaved(RuntimeError):
    def __init__(self, vault_id: int) -> None:
        super().__init__(f"already saved as {vault_id}")
        self.vault_id = vault_id


def searchable_body(payload: DraftPayload) -> str:
    links = [f"{link.title} {link.url}" for link in payload.links]
    return "\n".join([*payload.bullets, payload.why_it_matters, *links, payload.source_text])


def entry_values(
    payload: DraftPayload, title: str, note: str, cover: str | None, details: VaultDetails
) -> dict[str, Any]:
    return {
        "url": payload.url,
        "canonical_url": payload.canonical_url,
        "title": title,
        "hook": payload.hook,
        "body": searchable_body(payload),
        "source": payload.source,
        "kind": payload.kind,
        "category": payload.category,
        "cover_file": cover,
        "note": note,
        "details": details.model_dump_json(),
    }


def insert_with_media(
    settings: Settings, connection: sqlite3.Connection, draft: Draft, title: str, tags: list[str], note: str
) -> int:
    payload = draft.payload
    media_dir = images.new_media_id()
    try:
        kept, cover = images.copy_to_vault(settings, media_dir, payload.images, payload.cover_file)
        details = VaultDetails(
            bullets=payload.bullets,
            why_it_matters=payload.why_it_matters,
            source_text=payload.source_text,
            links=payload.links,
            images=kept,
            media_dir=media_dir,
        )
        return vault_repo.insert_values(connection, entry_values(payload, title, note, cover, details), tags)
    except FileNotFoundError as exc:
        images.remove_media(settings, media_dir)
        raise DraftExpired from exc
    except BaseException:
        images.remove_media(settings, media_dir)
        raise


def insert_published(
    connection: sqlite3.Connection, item_id: int, title: str, tags: list[str], note: str
) -> int | None:
    item = items_repo.get_item(connection, item_id)
    if not item:
        return None
    values = {**vault_repo.item_values(item, note), "title": title}
    return vault_repo.insert_values(connection, values, tags)


def save_draft(
    settings: Settings, connection: sqlite3.Connection, draft_id: str, title: str, tags: list[str], note: str
) -> int:
    with transaction(connection):
        draft = ingest_repo.get_draft(connection, draft_id)
        if not draft:
            raise DraftExpired
        if draft.status != "ready" or draft.payload.outcome != "preview":
            raise DraftNotReady
        if draft.vault_id is not None:
            return draft.vault_id
        entry_id = store(settings, connection, draft, title, tags, note)
        ingest_repo.mark_saved(connection, draft_id, entry_id)
        return entry_id


def store(
    settings: Settings, connection: sqlite3.Connection, draft: Draft, title: str, tags: list[str], note: str
) -> int:
    existing = vault_repo.find_by_url(connection, draft.payload.canonical_url)
    if existing:
        raise AlreadySaved(existing["id"])
    if draft.item_id is not None:
        entry_id = insert_published(connection, draft.item_id, title, tags, note)
        if entry_id is not None:
            return entry_id
    return insert_with_media(settings, connection, draft, title, tags, note)
