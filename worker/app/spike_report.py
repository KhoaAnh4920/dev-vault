from collections import Counter
from datetime import datetime
from statistics import mean
from zoneinfo import ZoneInfo

from app.config import Settings
from app.pipeline.models import RunArtifact, ScoredItem, SummarizedItem
from app.pipeline.run import default_variant
from app.pipeline.select import score_of

LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
SLOT_NAMES = {"morning": "Bản sáng", "evening": "Bản tối"}


def local_time(value: datetime) -> str:
    return value.astimezone(LOCAL_TZ).strftime("%d/%m %H:%M")


def variant_of(run: RunArtifact) -> str:
    if run.stage_usage:
        return run.model
    return f"score: {run.usage.label()} · summarize: {run.usage.label()}"


def run_title(run: RunArtifact) -> str:
    return f"{SLOT_NAMES[run.slot]} · `{run.label}` · {variant_of(run)} · {local_time(run.started_at)}"


def scored_line(scored: ScoredItem) -> str:
    reason = scored.score.reason if scored.score else ""
    return f"- `{score_of(scored)}` [{scored.item.source}] {scored.item.title} — {reason}"


def json_health(runs: list[RunArtifact]) -> str:
    calls = sum(run.usage.calls for run in runs)
    retries = sum(run.usage.retries for run in runs)
    failures = sum(run.usage.failures for run in runs)
    unscored = sum(1 for run in runs for scored in run.scored if not scored.score)
    return f"- JSON: {calls} lần gọi, {retries} retry, {failures} output hỏng sau retry, {unscored} bài không có điểm."


def cost_lines(runs: list[RunArtifact]) -> list[str]:
    groups: dict[tuple[str, str], list[RunArtifact]] = {}
    for run in runs:
        groups.setdefault((run.slot, variant_of(run)), []).append(run)
    return [
        f"- {SLOT_NAMES[slot]} · {variant}: ${mean(r.cost_usd for r in group):.4f}/bản, "
        f"{mean(r.seconds for r in group):.0f}s/bản, {mean(len(r.selected) for r in group):.0f} bài hiện"
        for (slot, variant), group in groups.items()
    ]


def repeat_pairs(runs: list[RunArtifact]) -> list[tuple[RunArtifact, RunArtifact]]:
    first_seen: dict[tuple[str, str], RunArtifact] = {}
    pairs = []
    for run in runs:
        key = (run.raw_file, variant_of(run))
        if key in first_seen:
            pairs.append((first_seen[key], run))
        else:
            first_seen[key] = run
    return pairs


def consistency_line(first: RunArtifact, second: RunArtifact) -> str:
    top_a, top_b = {s.id for s in first.selected}, {s.id for s in second.selected}
    scores_a = {s.id: score_of(s) for s in first.scored if s.score}
    scores_b = {s.id: score_of(s) for s in second.scored if s.score}
    common = scores_a.keys() & scores_b.keys()
    drift = mean(abs(scores_a[i] - scores_b[i]) for i in common) if common else 0.0
    return (
        f"- {SLOT_NAMES[first.slot]} `{first.label}` vs `{second.label}` (cùng snapshot, cùng cấu hình): "
        f"trùng {len(top_a & top_b)}/{max(len(top_a | top_b), 1)} bài hiện, điểm lệch trung bình {drift:.2f}."
    )


def overview(runs: list[RunArtifact], settings: Settings) -> list[str]:
    lines = ["## Tổng quan", "", json_health(runs), *cost_lines(runs)]
    lines += [consistency_line(a, b) for a, b in repeat_pairs(runs)]
    lines += [
        f"- Cấu hình: sàn cứng {settings.min_score} điểm (không độn), sáng tối đa {settings.top_n_morning}, "
        f"tối tối đa {settings.top_n_evening}, tối đa {settings.max_per_source} bài/nguồn, không giữ chỗ theo nhóm.",
        f"- Cấu hình mặc định: {default_variant(settings)}",
        "",
    ]
    return lines


def distribution(run: RunArtifact) -> str:
    counts = Counter(score_of(s) for s in run.scored if s.score)
    return " · ".join(f"{score}đ: {counts[score]}" for score in range(10, 0, -1) if counts[score])


def run_header(run: RunArtifact) -> list[str]:
    errors = "; ".join(f"{e.source} ({e.error[:80]})" for e in run.collect_errors) or "không"
    usage = run.usage
    return [
        f"## {run_title(run)}",
        "",
        f"- Thu thập: {len(run.scored)} bài; nguồn lỗi: {errors}",
        f"- Phân bố điểm: {distribution(run)}",
        f"- Hiện {len(run.selected)} bài; ${run.cost_usd:.4f}; {run.seconds:.0f}s; "
        f"{usage.prompt_tokens} in ({usage.cached_tokens} cache) / {usage.completion_tokens} out tokens",
        *[f"- Lỗi stage: {error}" for error in run.stage_errors],
        "",
    ]


def card_meta(entry: SummarizedItem) -> str:
    item, score = entry.item, entry.score
    comments = f" + {entry.comment_count} comment HN" if entry.comment_count else ""
    flags = f" · flags: {', '.join(score.flags)}" if score.flags else ""
    return (
        f"`{score.score}/10` · {item.source} · {item.group} · {item.kind} · "
        f"nội dung: {entry.text_method} ({entry.text_chars} ký tự{comments}){flags}"
    )


def card(rank: int, entry: SummarizedItem) -> list[str]:
    item = entry.item
    if not entry.summary:
        return [f"### {rank}. {item.title}", card_meta(entry), "", f"Lỗi tóm tắt: {entry.error}", ""]
    summary = entry.summary
    return [
        f"### {rank}. {summary.title_vi}",
        card_meta(entry),
        "",
        f"> {summary.hook}",
        "",
        *[f"- {bullet}" for bullet in summary.bullets],
        "",
        f"**Vì sao đáng đọc:** {summary.why_it_matters}",
        "",
        f"Chấm điểm: {entry.score.reason} · tags: {', '.join(summary.tags)} · gốc: [{item.title}]({item.url})",
        "",
    ]


def leftovers(run: RunArtifact, min_score: int) -> list[str]:
    chosen = {s.id for s in run.selected}
    rest = sorted((s for s in run.scored if s.id not in chosen and s.score), key=score_of, reverse=True)
    above = [s for s in rest if score_of(s) >= min_score]
    near = [s for s in rest if min_score - 2 <= score_of(s) < min_score]
    low = [s for s in rest if score_of(s) < min_score - 2]
    flag_counts = Counter(flag for s in low if s.score for flag in s.score.flags)
    lines = []
    if above:
        lines += ["### Đủ sàn nhưng hết chỗ (cap nguồn/số bài)", "", *map(scored_line, above), ""]
    lines += [f"### Dưới sàn {min_score - 2}–{min_score - 1} điểm (không hiện)", "", *map(scored_line, near[:12]), ""]
    lines += [f"### Bị loại (< {min_score - 2} điểm): {len(low)} bài · flags: {dict(flag_counts)}", ""]
    return [*lines, *map(scored_line, low[:6]), ""]


def group_scores(run: RunArtifact, group: str) -> list[str]:
    members = sorted((s for s in run.scored if s.item.group == group and s.score), key=score_of, reverse=True)
    if not members:
        return []
    return [f"### Toàn bộ điểm nhóm {group}", "", *map(scored_line, members), ""]


def repeat_diff(first: RunArtifact, second: RunArtifact) -> list[str]:
    first_ids, second_ids = {s.id for s in first.selected}, {s.id for s in second.selected}
    added = [s for s in second.selected if s.id not in first_ids]
    dropped = [s for s in first.selected if s.id not in second_ids]
    lines = [f"## {run_title(second)} (so với `{first.label}`, chỉ hiện khác biệt)", ""]
    lines += [f"- Thêm: [{s.item.source}] {s.item.title} ({s.score.score}đ)" for s in added]
    lines += [f"- Bớt: [{s.item.source}] {s.item.title} ({s.score.score}đ ở `{first.label}`)" for s in dropped]
    return [*lines, *(["- Danh sách bài hiện giống hệt."] if not added and not dropped else []), ""]


def full_run(run: RunArtifact, min_score: int) -> list[str]:
    lines = run_header(run)
    for rank, entry in enumerate(run.selected, start=1):
        lines += card(rank, entry)
    return [*lines, *leftovers(run, min_score), *group_scores(run, "VIETNAM_TECH")]


def write_report(runs: list[RunArtifact], settings: Settings) -> str:
    lines = ["# Dev Vault — Phase 0: spike prompt DeepSeek (vòng 2)", "", *overview(runs, settings)]
    baseline = default_variant(settings)
    ordered = sorted(runs, key=lambda r: (r.slot != "morning", variant_of(r) != baseline, r.started_at))
    shown: dict[tuple[str, str], RunArtifact] = {}
    for run in ordered:
        reference = shown.get((run.raw_file, variant_of(run))) or shown.get((run.raw_file, baseline))
        if reference:
            lines += [*run_header(run)[:-1], *repeat_diff(reference, run)[2:]]
        else:
            lines += full_run(run, settings.min_score)
        shown.setdefault((run.raw_file, variant_of(run)), run)
    return "\n".join(lines)
