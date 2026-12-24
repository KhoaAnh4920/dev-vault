from statistics import mean

from app.pipeline.models import RunArtifact, ScoredItem, SummarizedItem
from app.pipeline.select import score_of
from app.spike_report import SLOT_NAMES, card, variant_of

BIG_SCORE_GAP = 2


def score_stats(run: RunArtifact, floor: int) -> str:
    scores = [score_of(s) for s in run.scored if s.score]
    passing = sum(1 for score in scores if score >= floor)
    high = sum(1 for score in scores if score >= 8)
    return f"điểm trung bình {mean(scores):.2f}, {passing} bài ≥ {floor}, {high} bài ≥ 8 (trên {len(scores)} bài)"


def score_gaps(a: RunArtifact, b: RunArtifact) -> list[tuple[ScoredItem, ScoredItem]]:
    by_url = {s.item.url: s for s in b.scored if s.score}
    pairs = [(s, by_url[s.item.url]) for s in a.scored if s.score and s.item.url in by_url]
    gaps = [(x, y) for x, y in pairs if abs(score_of(x) - score_of(y)) >= BIG_SCORE_GAP]
    return sorted(gaps, key=lambda pair: abs(score_of(pair[0]) - score_of(pair[1])), reverse=True)


def gap_lines(a: RunArtifact, b: RunArtifact) -> list[str]:
    lines = [f"### Bài lệch điểm ≥ {BIG_SCORE_GAP}", ""]
    for x, y in score_gaps(a, b)[:10]:
        lines += [
            f"- [{x.item.source}] {x.item.title}",
            f"  - A `{score_of(x)}`: {x.score.reason if x.score else ''}",
            f"  - B `{score_of(y)}`: {y.score.reason if y.score else ''}",
        ]
    return [*lines, *(["- Không có bài nào lệch nhiều."] if len(lines) == 2 else []), ""]


def common_summaries(a: RunArtifact, b: RunArtifact, count: int) -> list[tuple[SummarizedItem, SummarizedItem]]:
    by_url = {s.item.url: s for s in b.selected if s.summary}
    return [(x, by_url[x.item.url]) for x in a.selected if x.summary and x.item.url in by_url][:count]


def side_by_side(a: RunArtifact, b: RunArtifact, count: int) -> list[str]:
    lines = [f"### {count} bài chung, tóm tắt A rồi B", ""]
    for index, (x, y) in enumerate(common_summaries(a, b, count), start=1):
        lines += [f"#### Bài {index}: {x.item.title}", "", "**A**", "", *card(index, x)[1:], "**B**", ""]
        lines += card(index, y)[1:]
    return lines


def run_line(name: str, run: RunArtifact, floor: int) -> str:
    cost = f"${run.cost_usd:.4f}; {run.usage.completion_tokens} out tokens"
    return f"- {name} `{run.label}`: {variant_of(run)} — {score_stats(run, floor)}; {cost}"


def compare_runs(a: RunArtifact, b: RunArtifact, floor: int, title: str, count: int = 4) -> list[str]:
    same = "cùng snapshot" if a.raw_file == b.raw_file else f"KHÁC snapshot ({a.raw_file} vs {b.raw_file})"
    top_a, top_b = {s.item.url for s in a.selected}, {s.item.url for s in b.selected}
    return [
        f"## {title}",
        "",
        f"- {SLOT_NAMES[a.slot]}, {same}.",
        run_line("A", a, floor),
        run_line("B", b, floor),
        f"- Bài vào top trùng nhau: {len(top_a & top_b)}/{max(len(top_a | top_b), 1)}",
        "",
        *gap_lines(a, b),
        *side_by_side(a, b, count),
    ]
