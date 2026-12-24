from datetime import UTC, datetime

import pytest

from app.db.connect import connect
from app.pipeline import edition
from app.repo import runs_repo
from app.sources.models import CollectResult, RawItem, SourceError


@pytest.fixture
def sent(monkeypatch) -> list[str]:
    messages: list[str] = []
    monkeypatch.setattr(edition, "send_message", lambda _settings, text: messages.append(text) or True)
    return messages


def fake_collect(errors: list[SourceError]):
    item = RawItem(source="Viblo", group="DEV", title="Bài mới", url="https://viblo.asia/p/x")

    def collect(slot, enabled):
        stats = {"Viblo": 1, "Dark Reading": 0}
        return CollectResult(slot=slot, collected_at=datetime.now(UTC), items=[item], errors=errors, stats=stats)

    return collect


def failing_scores(_llm, _system, items, _batch):
    return items, ["deepseek_api: score batch m000..m000: AuthenticationError: invalid key"]


def test_wrong_deepseek_key_fails_run_with_one_alert(db, settings, monkeypatch, sent):
    monkeypatch.setattr(edition, "collect", fake_collect([]))
    monkeypatch.setattr(edition, "score_items", failing_scores)
    state = edition.run_edition("morning", "test", settings)
    with connect(settings.db_path) as connection:
        run = runs_repo.get_run(connection, state.run_id)
    assert run["status"] == "failed"
    assert len(sent) == 1 and "DeepSeek" in sent[0] and "thất bại" in sent[0]


def test_source_alert_only_on_third_consecutive_failure(db, settings, monkeypatch, sent):
    error = SourceError(source="Dark Reading", error="HTTPStatusError: 503")
    monkeypatch.setattr(edition, "collect", fake_collect([error]))
    monkeypatch.setattr(edition, "score_items", failing_scores)
    alerts = []
    for _ in range(4):
        state = edition.RunState(run_id=0, slot="morning", day=edition.local_today(settings))
        edition.record_sources(state, edition.collect("morning", None), settings)
        alerts.append(len(state.source_alerts))
    assert alerts == [0, 0, 1, 0]
