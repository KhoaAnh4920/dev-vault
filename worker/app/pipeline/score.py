import json
from concurrent.futures import ThreadPoolExecutor

from openai import APIError

from app.llm.client import JsonLlm, LlmOutputError
from app.llm.schemas import ItemScore, ScoreBatch
from app.pipeline.models import ScoredItem
from app.sources.models import RawItem

Batch = list[tuple[str, RawItem]]


def item_payload(item_id: str, item: RawItem) -> dict[str, str]:
    payload = {
        "id": item_id,
        "source": item.source,
        "group": item.group,
        "kind": item.kind,
        "title": item.title,
        "desc": (item.desc or item.body)[:300],
        "signals": item.signals,
        "top_comment": item.comments[0][:250] if item.comments else "",
    }
    return {key: value for key, value in payload.items() if value}


def request_scores(llm: JsonLlm, system: str, batch: Batch) -> dict[str, ItemScore]:
    user = json.dumps({"items": [item_payload(i, item) for i, item in batch]}, ensure_ascii=False)
    result = llm.complete(system, user, ScoreBatch, temperature=0.2, max_tokens=3000)
    wanted = {item_id for item_id, _ in batch}
    return {score.id: score for score in result.scores if score.id in wanted}


def score_batch(llm: JsonLlm, system: str, batch: Batch) -> tuple[dict[str, ItemScore], str | None]:
    try:
        scores = request_scores(llm, system, batch)
        missing = [(i, item) for i, item in batch if i not in scores]
        if missing:
            scores |= request_scores(llm, system, missing)
        return scores, None
    except LlmOutputError as exc:
        return {}, f"deepseek_json: score batch {batch[0][0]}..{batch[-1][0]}: {exc}"[:300]
    except APIError as exc:
        return {}, f"deepseek_api: score batch {batch[0][0]}..{batch[-1][0]}: {type(exc).__name__}: {exc}"[:300]


def score_items(
    llm: JsonLlm, system: str, items: list[ScoredItem], batch_size: int
) -> tuple[list[ScoredItem], list[str]]:
    pairs = [(scored.id, scored.item) for scored in items]
    batches = [pairs[start : start + batch_size] for start in range(0, len(pairs), batch_size)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda batch: score_batch(llm, system, batch), batches))
    merged = {item_id: score for scores, _ in results for item_id, score in scores.items()}
    errors = [error for _, error in results if error]
    return [scored.model_copy(update={"score": merged.get(scored.id)}) for scored in items], errors
