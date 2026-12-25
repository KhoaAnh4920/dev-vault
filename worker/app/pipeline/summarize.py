import json
from concurrent.futures import ThreadPoolExecutor

from openai import APIError

from app.config import Settings
from app.llm.client import JsonLlm, LlmOutputError
from app.llm.schemas import Summary
from app.pipeline.enrich import Enriched, enrich
from app.pipeline.models import ScoredItem, SummarizedItem
from app.sources.models import RawItem


def summary_input(item: RawItem, text: str, comments: list[str]) -> str:
    payload = {
        "source": item.source,
        "kind": item.kind,
        "title": item.title,
        "url": item.url,
        "signals": item.signals,
        "content": text,
        "hn_comments": comments,
    }
    return json.dumps({key: value for key, value in payload.items() if value}, ensure_ascii=False)


def safe_enrich(item: RawItem, settings: Settings) -> Enriched:
    try:
        return enrich(item, settings)
    except Exception as exc:
        return Enriched(text=item.body or item.desc, method=f"enrich_failed:{type(exc).__name__}", comments=[])


def summarize_one(llm: JsonLlm, system: str, scored: ScoredItem, settings: Settings) -> SummarizedItem:
    enriched = safe_enrich(scored.item, settings)
    base = {
        "id": scored.id,
        "item": scored.item,
        "score": scored.score,
        "text_method": enriched.method,
        "text_chars": len(enriched.text),
        "comment_count": len(enriched.comments),
        "text": enriched.text,
        "comments": enriched.comments,
    }
    try:
        user = summary_input(scored.item, enriched.text[: settings.fulltext_limit], enriched.comments)
        return SummarizedItem(**base, summary=llm.complete(system, user, Summary, temperature=0.6))
    except LlmOutputError as exc:
        return SummarizedItem(**base, error=f"deepseek_json: {exc}"[:300])
    except APIError as exc:
        return SummarizedItem(**base, error=f"deepseek_api: {type(exc).__name__}: {exc}"[:300])


def summarize_all(llm: JsonLlm, system: str, selected: list[ScoredItem], settings: Settings) -> list[SummarizedItem]:
    with ThreadPoolExecutor(max_workers=settings.summarize_concurrency) as pool:
        return list(pool.map(lambda scored: summarize_one(llm, system, scored, settings), selected))
