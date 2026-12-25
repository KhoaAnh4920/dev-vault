from typing import Any

from app.api.schemas import Card, Edition, ItemDetail, VaultDetail, VaultEntry, VaultImageOut, VaultLinkOut
from app.ingest.models import VaultDetails
from app.repo.items_repo import decode_lists

RAIL_SIZE = 3
SLOT_LANES = {"morning": "news", "evening": "toys"}


def cover_url(cover_file: str | None, tier: int | None) -> str | None:
    if not cover_file:
        return None
    folder = "" if cover_file.startswith("ingest/") else "covers/"
    return f"/media/{folder}{cover_file}?v={tier or 0}"


def personal_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "vote": row.get("vote"),
        "vote_reason": row.get("vote_reason"),
        "saved": row.get("vault_id") is not None,
        "vault_id": row.get("vault_id"),
        "has_note": bool(row.get("vault_note")),
    }


def card_fields(row: dict[str, Any], personal: bool) -> dict[str, Any]:
    decoded = decode_lists(row)
    return {
        "id": row["id"],
        "title": row.get("title_vi") or row["title"],
        "hook": row.get("hook") or "",
        "source": row["source"],
        "kind": row["kind"],
        "category": row.get("category") or "dev",
        "lane": SLOT_LANES[row["slot"]],
        "edition_date": row["edition_date"],
        "cover_url": cover_url(row.get("cover_file"), row.get("cover_tier")),
        "published_at": row.get("published_at"),
        "score": row.get("score"),
        "tags": decoded["tags"],
        **(personal_fields(row) if personal else {}),
    }


def to_card(row: dict[str, Any], personal: bool) -> Card:
    return Card(**card_fields(row, personal))


def to_detail(row: dict[str, Any], personal: bool) -> ItemDetail:
    decoded = decode_lists(row)
    return ItemDetail(
        **card_fields(row, personal),
        url=row["url"],
        original_title=row["title"],
        discussion_url=row.get("discussion_url") or "",
        bullets=decoded["bullets"],
        why_it_matters=row.get("why_it_matters") or "",
        **({"vault_note": row.get("vault_note") or ""} if personal else {}),
    )


def to_edition(run: dict[str, Any], rows: list[dict[str, Any]], personal: bool) -> Edition | None:
    cards = [to_card(row, personal) for row in rows]
    if not cards:
        return None
    hero, rest = cards[0], cards[1:]
    return Edition(
        id=run["id"],
        slot=run["slot"],
        date=run["edition_date"],
        hero=hero,
        rail=rest[:RAIL_SIZE],
        grid=rest[RAIL_SIZE:],
    )


def vault_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "item_id": row.get("item_id"),
        "url": row["url"],
        "title": row["title"],
        "hook": row.get("hook") or "",
        "source": row.get("source") or "",
        "kind": row.get("kind") or "article",
        "category": row.get("category"),
        "cover_url": cover_url(row.get("cover_file"), 1),
        "note": row.get("note") or "",
        "tags": row.get("tags") or [],
        "created_at": row["created_at"],
    }


def to_vault_entry(row: dict[str, Any]) -> VaultEntry:
    return VaultEntry(**vault_fields(row))


def to_vault_detail(row: dict[str, Any], details: VaultDetails, item: dict[str, Any] | None) -> VaultDetail:
    item = item or {}
    original = item.get("title") or ""
    return VaultDetail(
        **vault_fields(row),
        bullets=details.bullets,
        why_it_matters=details.why_it_matters,
        source_text=details.source_text,
        original_title=original if original != row["title"] else "",
        discussion_url=item.get("discussion_url") or "",
        links=[VaultLinkOut(**link.model_dump()) for link in details.links],
        images=[
            VaultImageOut(url=f"/media/{image.file}", width=image.width, height=image.height)
            for image in details.images
        ],
    )
