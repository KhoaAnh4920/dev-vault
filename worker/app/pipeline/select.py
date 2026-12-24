from collections import Counter

from app.pipeline.models import ScoredItem


def score_of(scored: ScoredItem) -> int:
    return scored.score.score if scored.score else 0


def ranked(items: list[ScoredItem], min_score: int) -> list[ScoredItem]:
    eligible = [scored for scored in items if score_of(scored) >= min_score]
    return sorted(eligible, key=score_of, reverse=True)


def select_top(items: list[ScoredItem], top_n: int, min_score: int, max_per_source: int) -> list[ScoredItem]:
    per_source: Counter[str] = Counter()
    picked: list[ScoredItem] = []
    for scored in ranked(items, min_score):
        if len(picked) >= top_n:
            break
        if per_source[scored.item.source] >= max_per_source:
            continue
        picked.append(scored)
        per_source[scored.item.source] += 1
    return picked
