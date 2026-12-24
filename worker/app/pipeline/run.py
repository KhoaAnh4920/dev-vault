import time
from dataclasses import dataclass
from datetime import UTC, datetime

from app.config import Settings, Thinking
from app.llm.client import JsonLlm, LlmUsage
from app.llm.prompts import score_system, summarize_system
from app.llm.schemas import FeedbackSignal
from app.pipeline.models import RunArtifact, ScoredItem
from app.pipeline.score import score_items
from app.pipeline.select import select_top
from app.pipeline.summarize import summarize_all
from app.sources.models import CollectResult

USAGE_COUNTERS = ("calls", "retries", "failures", "prompt_tokens", "cached_tokens", "completion_tokens", "seconds")


@dataclass(frozen=True)
class StageLlms:
    score: JsonLlm
    summarize: JsonLlm

    @classmethod
    def build(cls, settings: Settings, score: tuple[str, Thinking], summarize: tuple[str, Thinking]) -> "StageLlms":
        return cls(score=JsonLlm(settings, *score), summarize=JsonLlm(settings, *summarize))

    def variant(self) -> str:
        return f"score: {self.score.usage.label()} · summarize: {self.summarize.usage.label()}"

    def combined_usage(self) -> LlmUsage:
        totals = {
            name: getattr(self.score.usage, name) + getattr(self.summarize.usage, name) for name in USAGE_COUNTERS
        }
        return LlmUsage(model=self.variant(), thinking="per-stage", **totals)

    def cost_usd(self) -> float:
        score_cost = self.score.usage.cost_usd(self.score.prices)
        return round(score_cost + self.summarize.usage.cost_usd(self.summarize.prices), 5)


def default_variant(settings: Settings) -> str:
    return StageLlms.build(
        settings,
        (settings.score_model, settings.score_thinking),
        (settings.summarize_model, settings.summarize_thinking),
    ).variant()


def with_ids(collected: CollectResult) -> list[ScoredItem]:
    prefix = collected.slot[0]
    return [ScoredItem(id=f"{prefix}{index:03d}", item=item) for index, item in enumerate(collected.items)]


def run_pipeline(
    collected: CollectResult,
    llms: StageLlms,
    settings: Settings,
    taste: str,
    feedback: list[FeedbackSignal],
    label: str,
    raw_file: str,
) -> RunArtifact:
    started_at, started = datetime.now(UTC), time.monotonic()
    system = score_system(collected.slot, taste, feedback)
    scored, errors = score_items(llms.score, system, with_ids(collected), settings.score_batch_size)
    chosen = select_top(scored, settings.top_n(collected.slot), settings.min_score, settings.max_per_source)
    summarized = summarize_all(llms.summarize, summarize_system(taste), chosen, settings)
    return RunArtifact(
        label=label,
        slot=collected.slot,
        model=llms.variant(),
        raw_file=raw_file,
        started_at=started_at,
        seconds=round(time.monotonic() - started, 1),
        collect_errors=collected.errors,
        stats=collected.stats,
        scored=scored,
        selected=summarized,
        stage_errors=errors + [f"summarize {s.id}: {s.error}" for s in summarized if s.error],
        usage=llms.combined_usage(),
        stage_usage={"score": llms.score.usage, "summarize": llms.summarize.usage},
        cost_usd=llms.cost_usd(),
    )
