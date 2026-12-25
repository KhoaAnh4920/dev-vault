import sqlite3
from pathlib import Path

import pytest

from app.db import migrate as migrations
from app.db.connect import connect
from app.llm.schemas import Summary
from app.repo import items_repo, runs_repo
from app.repo.published_repo import PublishedFilter, list_published
from app.sources.models import RawItem
from tests.test_api import client  # noqa: F401
from tests.test_auth import PERSONAL, guest  # noqa: F401

INVALID_PARAMS = [
    {"cursor": "1"},
    {"cursor": "a.b.c"},
    {"exclude_ids": "1,x"},
    {"exclude_ids": ",".join(["1"] * 101)},
    {"limit": 51},
    {"lane": "x"},
]


def publish(db: sqlite3.Connection, day: str, slot: str, categories: list[str], status: str = "succeeded") -> list[int]:
    run_id = runs_repo.start_run(db, slot, day, "test")
    ids = []
    for rank, category in enumerate(categories, start=1):
        url = f"https://example.com/{run_id}/{rank}"
        raw = RawItem(source="Viblo", group="DEV", title=f"Post {run_id}-{rank}", url=url)
        item_id = items_repo.upsert_item(db, url, raw, "scored", run_id)
        summary = Summary(
            title_vi=f"Đường dẫn bảo mật {run_id}-{rank}",
            hook="Khoá quyền truy cập.",
            bullets=["Tạo role riêng", "Tắt trust auth"],
            why_it_matters="Tránh lộ dữ liệu.",
            tags=["điện toán"],
        )
        items_repo.mark_selected(db, item_id, run_id, rank, category, summary)
        ids.append(item_id)
    if status != "running":
        runs_repo.finish_run(db, run_id, status, {"selected": len(ids)})
    return ids


def ids_of(rows: list[dict]) -> list[int]:
    return [row["id"] for row in rows]


def test_pages_cover_every_edition_without_overlap(db):
    old = publish(db, "2026-12-20", "morning", ["ai", "dev", "ai"])
    middle = publish(db, "2026-12-20", "evening", ["tools", "release"])
    new = publish(db, "2026-12-21", "morning", ["dev", "video"])
    seen, cursor = [], None
    while True:
        rows, token = list_published(db, PublishedFilter(cursor=cursor), 2)
        seen += ids_of(rows)
        if not token:
            break
        cursor = tuple(int(part) for part in token.split("."))
    assert seen == new + middle + old


def test_filters_by_category_lane_and_excluded_ids(db):
    news = publish(db, "2026-12-20", "morning", ["ai", "dev"])
    toys = publish(db, "2026-12-20", "evening", ["tools", "release", "discussion"])
    assert ids_of(list_published(db, PublishedFilter(category="ai"), 20)[0]) == [news[0]]
    assert ids_of(list_published(db, PublishedFilter(lane="toys"), 20)[0]) == toys
    assert ids_of(list_published(db, PublishedFilter(exclude_ids=tuple(toys)), 20)[0]) == news


def test_unfinished_and_failed_runs_stay_hidden(db):
    publish(db, "2026-12-20", "morning", ["ai"], status="failed")
    publish(db, "2026-12-20", "evening", ["tools"], status="running")
    assert list_published(db, PublishedFilter(), 20) == ([], None)


@pytest.mark.parametrize("query", ["bao mat", "duong dan", "role rieng", "dien toan", "viblo", "Post", "tranh lo"])
def test_search_ignores_diacritics(db, query):
    ids = publish(db, "2026-12-20", "morning", ["ai"])
    assert ids_of(list_published(db, PublishedFilter(query=query), 20)[0]) == ids


def test_search_without_words_or_match_is_empty(db):
    publish(db, "2026-12-20", "morning", ["ai"])
    assert list_published(db, PublishedFilter(query='"*'), 20) == ([], None)
    assert list_published(db, PublishedFilter(query="kubernetes"), 20) == ([], None)


def test_index_follows_status_and_deletion(db):
    first, second = publish(db, "2026-12-20", "morning", ["ai", "dev"])
    db.execute("UPDATE items SET status = 'dropped' WHERE id = ?", (first,))
    db.execute("DELETE FROM items WHERE id = ?", (second,))
    assert db.execute("SELECT count(*) FROM items_fts").fetchone()[0] == 0


def test_migration_backfills_existing_items(tmp_path: Path, monkeypatch):
    path, files = tmp_path / "old.db", migrations.migration_files()
    monkeypatch.setattr(migrations, "migration_files", lambda: files[:2])
    assert migrations.migrate(path) == 2
    with connect(path) as connection:
        ids = publish(connection, "2026-12-20", "morning", ["ai", "dev"])
    monkeypatch.setattr(migrations, "migration_files", lambda: files)
    assert migrations.migrate(path) == files[-1][0]
    with connect(path) as connection:
        assert ids_of(list_published(connection, PublishedFilter(query="dien toan"), 20)[0]) == ids


def test_guest_items_omit_personal_fields(guest, db):  # noqa: F811
    publish(db, "2026-12-20", "evening", ["release"])
    page = guest.get("/api/items").json()
    assert page["next_cursor"] is None
    assert not PERSONAL & page["items"][0].keys()
    assert (page["items"][0]["lane"], page["items"][0]["edition_date"]) == ("toys", "2026-12-20")
    assert guest.post("/api/items").status_code == 401


def test_owner_items_include_personal_fields(client, db):  # noqa: F811
    publish(db, "2026-12-20", "evening", ["release"])
    assert client.get("/api/items").json()["items"][0].keys() >= PERSONAL - {"vault_note"}


def test_api_pages_through_cursor(client, db):  # noqa: F811
    ids = publish(db, "2026-12-20", "morning", ["ai", "dev", "ai"])
    first = client.get("/api/items", params={"limit": 2}).json()
    second = client.get("/api/items", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert ids_of(first["items"] + second["items"]) == ids


@pytest.mark.parametrize("params", INVALID_PARAMS)
def test_invalid_params_are_rejected(client, params):  # noqa: F811
    assert client.get("/api/items", params=params).status_code == 422
