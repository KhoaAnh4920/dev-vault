import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import Settings, get_settings
from app.covers.resolve import build_cover
from app.db.connect import connect
from app.llm.prompts import score_system, summarize_system
from app.notify.messages import alert_text, edition_ping
from app.notify.telegram import send_message
from app.pipeline.categories import category_of
from app.pipeline.models import ScoredItem, SummarizedItem
from app.pipeline.run import StageLlms
from app.pipeline.score import score_items
from app.pipeline.select import select_top
from app.pipeline.summarize import summarize_all
from app.pipeline.triage import Candidate, triage
from app.repo import items_repo, runs_repo, settings_repo, sources_repo
from app.repo.items_repo import ItemContent
from app.sources.models import CollectResult, Slot
from app.sources.registry import collect

log = logging.getLogger(__name__)
_run_lock = threading.Lock()


class AlreadyRunning(RuntimeError):
    pass


class EditionFailed(RuntimeError):
    pass


@dataclass
class RunState:
    run_id: int
    slot: Slot
    day: date
    collected: int = 0
    scored: int = 0
    selected: int = 0
    hero_title: str = ""
    deepseek: list[str] = field(default_factory=list)
    source_alerts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    llms: StageLlms | None = None

    def summary(self) -> dict[str, object]:
        usage = None
        if self.llms:
            usage = {"score": self.llms.score.usage.model_dump(), "summarize": self.llms.summarize.usage.model_dump()}
        return {
            "collected": self.collected,
            "scored": self.scored,
            "selected": self.selected,
            "errors": self.errors,
            "usage": usage,
            "cost_usd": self.llms.cost_usd() if self.llms else None,
        }


def local_today(settings: Settings) -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def run_edition(slot: Slot, trigger: str = "cron", settings: Settings | None = None) -> RunState:
    settings = settings or get_settings()
    if not _run_lock.acquire(blocking=False):
        raise AlreadyRunning("another edition is running")
    try:
        return execute_edition(slot, trigger, settings)
    finally:
        _run_lock.release()


def is_running() -> bool:
    return _run_lock.locked()


def execute_edition(slot: Slot, trigger: str, settings: Settings) -> RunState:
    day = local_today(settings)
    with connect(settings.db_path) as connection:
        state = RunState(runs_repo.start_run(connection, slot, day.isoformat(), trigger), slot, day)
    status = "failed"
    try:
        produce(state, settings)
        status = "succeeded"
    except Exception as exc:
        log.exception("edition %s failed", slot)
        state.errors.append(f"{type(exc).__name__}: {exc}"[:400])
    with connect(settings.db_path) as connection:
        runs_repo.finish_run(connection, state.run_id, status, state.summary())
    notify(state, status == "failed", settings)
    return state


def record_sources(state: RunState, collected: CollectResult, settings: Settings) -> None:
    failures = {error.source: error.error for error in collected.errors}
    with connect(settings.db_path) as connection:
        for name, count in collected.stats.items():
            key = f"{state.slot}:{name}"
            if name not in failures:
                sources_repo.record_success(connection, key, count)
                continue
            streak = sources_repo.record_failure(connection, key, failures[name])
            state.errors.append(f"source {name}: {failures[name]}"[:300])
            if streak == settings.source_alert_threshold:
                state.source_alerts.append(f"{name} lỗi {streak} lần liên tiếp: {failures[name]}"[:300])


def classify_llm_errors(state: RunState, errors: list[str], stage: str) -> None:
    for error in errors:
        state.errors.append(f"{stage}: {error}"[:400])
        if error.startswith("deepseek_api") or (stage == "score" and error.startswith("deepseek_json")):
            state.deepseek.append(f"{stage}: {error}")


def produce(state: RunState, settings: Settings) -> None:
    with connect(settings.db_path) as connection:
        enabled = sources_repo.enabled_keys(connection, state.slot)
    collected = collect(state.slot, enabled)
    state.collected = len(collected.items)
    record_sources(state, collected, settings)
    if not collected.items:
        raise EditionFailed("không thu được bài nào từ các nguồn")
    with connect(settings.db_path) as connection:
        candidates, _ = triage(connection, state.slot, collected.items, settings, state.run_id)
        taste = settings_repo.taste_prompt(settings_repo.get_taste(connection))
        feedback = items_repo.recent_feedback(connection)
    if not candidates:
        return
    state.llms = default_llms(settings)
    scored = score_candidates(state, candidates, taste, feedback, settings)
    ids = persist_scored(state, candidates, scored, settings)
    chosen = select_top(scored, settings.top_n(state.slot), settings.min_score, settings.max_per_source)
    summarized = summarize_all(state.llms.summarize, summarize_system(taste), chosen, settings)
    classify_llm_errors(state, [s.error for s in summarized if s.error], "summarize")
    publish(state, [s for s in summarized if s.summary], ids, settings)
    if chosen and not state.selected:
        raise EditionFailed("không tóm tắt được bài nào")


def default_llms(settings: Settings) -> StageLlms:
    score = (settings.score_model, settings.score_thinking)
    return StageLlms.build(settings, score, (settings.summarize_model, settings.summarize_thinking))


def score_candidates(
    state: RunState, candidates: list[Candidate], taste: str, feedback: list, settings: Settings
) -> list[ScoredItem]:
    assert state.llms
    pending = [ScoredItem(id=f"{state.slot[0]}{index:03d}", item=item) for index, (_, item) in enumerate(candidates)]
    system = score_system(state.slot, taste, feedback)
    scored, errors = score_items(state.llms.score, system, pending, settings.score_batch_size)
    classify_llm_errors(state, errors, "score")
    state.scored = sum(1 for item in scored if item.score)
    if not state.scored:
        raise EditionFailed("DeepSeek không chấm được bài nào")
    return scored


def persist_scored(
    state: RunState, candidates: list[Candidate], scored: list[ScoredItem], settings: Settings
) -> dict[str, int]:
    ids: dict[str, int] = {}
    with connect(settings.db_path) as connection:
        for (canonical, _), item in zip(candidates, scored, strict=True):
            if not item.score:
                continue
            ids[item.id] = items_repo.upsert_item(connection, canonical, item.item, "scored", state.run_id)
            items_repo.save_score(connection, ids[item.id], item.score)
    return ids


def publish(state: RunState, ready: list[SummarizedItem], ids: dict[str, int], settings: Settings) -> None:
    with connect(settings.db_path) as connection:
        for rank, item in enumerate(ready, start=1):
            assert item.summary
            item_id = ids[item.id]
            items_repo.mark_selected(connection, item_id, state.run_id, rank, category_of(item.item), item.summary)
            content = ItemContent(item.text, item.text_method, item.comments, item.item.meta.get("transcript_status"))
            items_repo.save_content(connection, item_id, content)
    state.selected = len(ready)
    state.hero_title = ready[0].summary.title_vi if ready and ready[0].summary else ""
    attach_covers(ready, ids, settings)


def cover_for(item: SummarizedItem, item_id: int, settings: Settings) -> tuple[int, str | None, int]:
    title = item.summary.title_vi if item.summary else item.item.title
    path = settings.covers_dir / f"{item_id}.webp"
    result = build_cover(item.item, title, category_of(item.item), path, settings.cover_width, settings.cover_min_width)
    return item_id, result.file, result.tier


def attach_covers(ready: list[SummarizedItem], ids: dict[str, int], settings: Settings) -> None:
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda item: cover_for(item, ids[item.id], settings), ready))
    with connect(settings.db_path) as connection:
        for item_id, cover_file, tier in results:
            items_repo.set_cover(connection, item_id, cover_file, tier)


def notify(state: RunState, failed: bool, settings: Settings) -> None:
    if not failed and state.scored:
        ping = edition_ping(state.slot, state.day, state.selected, state.hero_title, settings.public_url)
        send_message(settings, ping)
    if failed or state.deepseek or state.source_alerts:
        other = [] if state.deepseek else state.errors[-3:] if failed else []
        text = alert_text(state.slot, state.day, failed, state.deepseek, state.source_alerts, other)
        send_message(settings, text)
