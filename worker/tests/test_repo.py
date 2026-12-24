from datetime import UTC, datetime, timedelta

from app.llm.schemas import ItemScore, Summary
from app.pipeline.triage import triage
from app.repo import items_repo, runs_repo, settings_repo, sources_repo, vault_repo
from app.sources.models import RawItem


def video(transcript_status: str) -> RawItem:
    return RawItem(
        source="Jeff Su",
        group="VIDEO",
        kind="video",
        title="5 AI tips",
        url="https://www.youtube.com/watch?v=abcdefghijk",
        meta={"video_id": "abcdefghijk", "transcript_status": transcript_status},
    )


def article(url: str = "https://example.com/post?utm_source=x") -> RawItem:
    return RawItem(source="Viblo", group="DEV", title="Bảo mật Postgres", url=url)


def selected_item(db, run_id: int) -> int:
    item_id = items_repo.upsert_item(db, "https://example.com/post", article(), "scored", run_id)
    items_repo.save_score(db, item_id, ItemScore(id="m000", score=8, reason="ok"))
    summary = Summary(
        title_vi="Đường dẫn bảo mật cho Postgres",
        hook="Hướng dẫn khoá quyền truy cập Postgres trong Docker.",
        bullets=["Tạo role riêng", "Tắt trust auth"],
        why_it_matters="Tránh lộ DB khi mở port.",
        tags=["postgres", "bảo mật"],
    )
    items_repo.mark_selected(db, item_id, run_id, 1, "dev", summary)
    return item_id


def test_seen_items_are_skipped_across_editions(db, settings):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    selected_item(db, run_id)
    candidates, held = triage(db, "evening", [article("https://www.example.com/post")], settings, run_id)
    assert candidates == [] and held == 0


def test_transcript_retry_holds_then_releases(db, settings):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    for _ in range(settings.transcript_max_retries):
        candidates, held = triage(db, "morning", [video("retry_later")], settings, run_id)
        assert candidates == [] and held == 1
    candidates, held = triage(db, "morning", [video("retry_later")], settings, run_id)
    assert len(candidates) == 1 and held == 0


def test_transcript_success_on_retry_releases_video(db, settings):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    triage(db, "morning", [video("retry_later")], settings, run_id)
    candidates, _ = triage(db, "morning", [video("ok")], settings, run_id)
    assert candidates[0][1].meta["transcript_status"] == "ok"


def test_expired_held_video_is_released_without_recollection(db, settings):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    triage(db, "morning", [video("retry_later")], settings, run_id)
    old = (datetime.now(UTC) - timedelta(hours=settings.transcript_retry_hours + 1)).isoformat()
    db.execute("UPDATE items SET first_seen_at = ?", (old,))
    candidates, _ = triage(db, "morning", [], settings, run_id)
    assert len(candidates) == 1


def test_feedback_feeds_recent_signals(db):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    item_id = selected_item(db, run_id)
    items_repo.set_feedback(db, item_id, "skip", "pr_ad")
    signal = items_repo.recent_feedback(db)[0]
    assert (signal.vote, signal.reason) == ("skip", "pr_ad")
    items_repo.set_feedback(db, item_id, None, None)
    assert items_repo.recent_feedback(db) == []


def test_vault_search_ignores_vietnamese_diacritics(db):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    item_id = selected_item(db, run_id)
    vault_repo.save_item(db, items_repo.get_item(db, item_id), "ghi chú")
    for query in ("bao mat", "duong dan", "postg", "ghi chu"):
        rows, _ = vault_repo.search(db, query, "", None)
        assert [row["item_id"] for row in rows] == [item_id], query
    rows, _ = vault_repo.search(db, "", "postgres", None)
    assert set(rows[0]["tags"]) == {"postgres", "bảo mật"}


def test_vault_delete_removes_from_search(db):
    run_id = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    entry_id = vault_repo.save_item(db, items_repo.get_item(db, selected_item(db, run_id)), "")
    assert vault_repo.delete_entry(db, entry_id)
    assert vault_repo.search(db, "bao mat", "", None)[0] == []


def test_source_failure_streak_resets_on_success(db):
    sources_repo.sync_sources(db, [("morning:Viblo", "Viblo", "morning")])
    assert [sources_repo.record_failure(db, "morning:Viblo", "boom") for _ in range(3)] == [1, 2, 3]
    sources_repo.record_success(db, "morning:Viblo", 5)
    assert sources_repo.record_failure(db, "morning:Viblo", "boom") == 1


def test_taste_defaults_and_prompt(db):
    taste = settings_repo.get_taste(db)
    assert "Immich" in taste.profile_text
    updated = taste.model_copy(update={"boost_topics": ["Rust"], "mute_topics": ["crypto"]})
    settings_repo.put_taste(db, updated)
    prompt = settings_repo.taste_prompt(settings_repo.get_taste(db))
    assert "Rust" in prompt and "crypto" in prompt


def test_latest_edition_requires_selected_items(db):
    first = runs_repo.start_run(db, "morning", "2026-12-20", "test")
    runs_repo.finish_run(db, first, "succeeded", {"selected": 12})
    second = runs_repo.start_run(db, "morning", "2026-12-21", "test")
    runs_repo.finish_run(db, second, "failed", {"selected": 0})
    assert runs_repo.latest_edition(db, "morning")["id"] == first
