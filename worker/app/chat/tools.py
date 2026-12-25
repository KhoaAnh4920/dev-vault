import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, get_args
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.api.mappers import SLOT_LANES, cover_url
from app.chat.documents import describe_reading
from app.chat.history import clip
from app.chat.schemas import CitedCard
from app.config import Settings
from app.db.connect import connect
from app.ingest.vault_view import vault_document
from app.repo import chat_repo, vault_repo
from app.repo.chat_repo import ItemSearch
from app.repo.published_repo import Lane

SEARCH_LIMIT = 8
NOTE_CHARS = 400
Category = Literal["security", "ai", "vietnam", "dev", "tools", "guide", "video", "release", "discussion"]
CATEGORIES = get_args(Category)


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")


class SearchItems(ToolArgs):
    query: str | None = Field(default=None, max_length=200, description="1-4 từ khoá chính, không viết cả câu")
    days: int | None = Field(default=None, ge=1, le=3650, description="Chỉ lấy N ngày gần nhất")
    category: Category | None = Field(default=None, description="Chuyên mục")
    lane: Lane | None = Field(default=None, description="news = tin buổi sáng, toys = đồ chơi dev buổi tối")


class SearchVault(ToolArgs):
    query: str | None = Field(default=None, max_length=200, description="1-4 từ khoá, bỏ trống để xem bài lưu gần đây")
    days: int | None = Field(default=None, ge=1, le=3650, description="Chỉ lấy bài lưu trong N ngày gần nhất")


class GetItemContent(ToolArgs):
    item_id: int = Field(description="Số trong ref item:<id>")


class GetVaultContent(ToolArgs):
    vault_id: int = Field(description="Số trong ref vault:<id>")


def function_tool(name: str, description: str, schema: type[ToolArgs]) -> dict[str, Any]:
    parameters = schema.model_json_schema()
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


TOOLS = [
    function_tool(
        "search_items",
        "Tìm trong các bản tin đã đăng. Bỏ trống query khi chỉ cần lọc theo thời gian, chuyên mục hoặc lane.",
        SearchItems,
    ),
    function_tool("search_vault", "Tìm trong Kho: bài người dùng đã lưu, kèm ghi chú riêng của họ.", SearchVault),
    function_tool(
        "get_item_content",
        "Đọc nội dung gốc của một bài: README, bài viết hoặc transcript, kèm bình luận.",
        GetItemContent,
    ),
    function_tool(
        "get_vault_content",
        "Đọc toàn bộ một bài trong Kho: chữ gốc của bài Facebook, bài viết, README hoặc transcript, kèm ghi chú riêng.",
        GetVaultContent,
    ),
]
RUNNING = {
    "search_items": "Đang tìm trong bản tin…",
    "search_vault": "Đang tìm trong Kho…",
    "get_item_content": "Đang đọc bài…",
    "get_vault_content": "Đang đọc bài trong Kho…",
}


@dataclass(frozen=True)
class ToolOutcome:
    payload: str | dict[str, Any]
    summary: str


def local_date(iso: str, zone: ZoneInfo) -> str:
    return datetime.fromisoformat(iso).astimezone(zone).date().isoformat()


class Toolbox:
    def __init__(self, settings: Settings) -> None:
        self._db_path = settings.db_path
        self._zone = ZoneInfo(settings.timezone)
        self._cards: dict[str, CitedCard] = {}
        self._read: set[str] = set()
        self._handlers: dict[str, tuple[type[ToolArgs], Callable[..., ToolOutcome]]] = {
            "search_items": (SearchItems, self._search_items),
            "search_vault": (SearchVault, self._search_vault),
            "get_item_content": (GetItemContent, self._get_item_content),
            "get_vault_content": (GetVaultContent, self._get_vault_content),
        }

    def run(self, name: str, raw_args: str) -> ToolOutcome:
        if name not in self._handlers:
            return ToolOutcome(f"error: unknown tool {name}", "")
        schema, handler = self._handlers[name]
        try:
            args = schema.model_validate_json(raw_args or "{}")
        except ValidationError as exc:
            problems = [f"{'.'.join(map(str, error['loc']))}: {error['msg']}" for error in exc.errors()]
            return ToolOutcome(f"error: {'; '.join(problems)}", "")
        with connect(self._db_path) as connection:
            return handler(connection, args)

    def cards_for(self, refs: list[str], open_item_id: int | None) -> list[CitedCard]:
        found: dict[str, CitedCard] = {}
        for ref in refs:
            card = self._cards.get(ref)
            if not card or (card.item_id is not None and card.item_id == open_item_id):
                continue
            key = f"item:{card.item_id}" if card.item_id is not None else card.ref
            if key not in found or card.place == "vault":
                found[key] = card
        return list(found.values())

    def _search_items(self, connection: sqlite3.Connection, args: SearchItems) -> ToolOutcome:
        since = (datetime.now(self._zone) - timedelta(days=args.days)).date().isoformat() if args.days else None
        search = ItemSearch(args.query or "", since, args.category, args.lane)
        rows = chat_repo.search_items(connection, search, SEARCH_LIMIT)
        return ToolOutcome(self._results([self._item_result(row) for row in rows]), "Đã tìm trong bản tin")

    def _search_vault(self, connection: sqlite3.Connection, args: SearchVault) -> ToolOutcome:
        moment = datetime.now(UTC) - timedelta(days=args.days) if args.days else None
        since = moment.isoformat(timespec="seconds") if moment else None
        rows = chat_repo.search_vault(connection, args.query or "", since, SEARCH_LIMIT)
        return ToolOutcome(self._results([self._vault_result(row) for row in rows]), "Đã tìm trong Kho")

    def _get_item_content(self, connection: sqlite3.Connection, args: GetItemContent) -> ToolOutcome:
        ref = f"item:{args.item_id}"
        if ref in self._read:
            return ToolOutcome("already read: see the earlier result for this item", "")
        document = chat_repo.item_document(connection, args.item_id)
        if not document:
            return ToolOutcome("error: item not found", "")
        self._read.add(ref)
        self._item_card(document)
        return ToolOutcome(document, describe_reading(document))

    def _get_vault_content(self, connection: sqlite3.Connection, args: GetVaultContent) -> ToolOutcome:
        ref = f"vault:{args.vault_id}"
        if ref in self._read:
            return ToolOutcome("already read: see the earlier result for this entry", "")
        row = vault_repo.get_entry(connection, args.vault_id)
        if not row:
            return ToolOutcome("error: vault entry not found", "")
        self._read.add(ref)
        self._vault_result(row)
        document = vault_document(connection, row)
        return ToolOutcome(document, describe_reading(document))

    def _results(self, results: list[dict[str, Any]]) -> str:
        return json.dumps({"count": len(results), "results": results}, ensure_ascii=False)

    def _item_card(self, row: dict[str, Any]) -> CitedCard:
        saved_at = row.get("vault_created_at")
        card = CitedCard(
            ref=f"item:{row['id']}",
            item_id=row["id"],
            vault_id=row.get("vault_id"),
            url=row["url"],
            title=row.get("title_vi") or row["title"],
            source=row["source"],
            category=row.get("category") or "dev",
            cover_url=cover_url(row.get("cover_file"), row.get("cover_tier")),
            place="vault" if saved_at else "news",
            lane=SLOT_LANES[row["slot"]],
            date=local_date(saved_at, self._zone) if saved_at else row["edition_date"],
        )
        self._cards[card.ref] = card
        return card

    def _item_result(self, row: dict[str, Any]) -> dict[str, Any]:
        card = self._item_card(row)
        return {
            "ref": card.ref,
            "title": card.title,
            "hook": row.get("hook") or "",
            "source": card.source,
            "category": card.category,
            "lane": card.lane,
            "edition_date": row["edition_date"],
            "score": row.get("score"),
            "in_vault": card.place == "vault",
        }

    def _vault_result(self, row: dict[str, Any]) -> dict[str, Any]:
        card = CitedCard(
            ref=f"vault:{row['id']}",
            item_id=row.get("item_id"),
            vault_id=row["id"],
            url=row["url"],
            title=row["title"],
            source=row.get("source") or "",
            category=row.get("category") or "dev",
            cover_url=cover_url(row.get("cover_file"), 1),
            place="vault",
            lane=None,
            date=local_date(row["created_at"], self._zone),
        )
        self._cards[card.ref] = card
        return {
            "ref": card.ref,
            "item_id": card.item_id,
            "title": card.title,
            "hook": row.get("hook") or "",
            "source": card.source,
            "category": card.category,
            "saved_on": card.date,
            "tags": row.get("tags_text") or "",
            "note": clip(row.get("note") or "", NOTE_CHARS),
        }
