import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import Settings, get_settings
from app.llm.prompts import load_prompt
from app.pipeline.models import RunArtifact
from app.pipeline.run import StageLlms, run_pipeline
from app.sources.models import CollectResult, Slot
from app.sources.registry import collect
from app.spike_compare import compare_runs
from app.spike_report import write_report

LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def out_dir() -> Path:
    path = get_settings().spike_dir / "out"
    path.mkdir(parents=True, exist_ok=True)
    return path


def stamp() -> str:
    return datetime.now(LOCAL_TZ).strftime("%Y%m%d-%H%M%S")


def do_collect(slot: Slot) -> Path:
    result = collect(slot)
    path = out_dir() / f"{stamp()}-{slot}.raw.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    print(f"collected {len(result.items)} items, {len(result.errors)} source errors -> {path}")
    return path


def load_taste() -> str:
    custom = get_settings().spike_dir / "taste.md"
    return custom.read_text(encoding="utf-8") if custom.exists() else load_prompt("taste_default")


def stage_llms(settings: Settings, args: argparse.Namespace) -> StageLlms:
    return StageLlms.build(
        settings,
        (args.score_model or settings.score_model, args.score_thinking or settings.score_thinking),
        (args.summarize_model or settings.summarize_model, args.summarize_thinking or settings.summarize_thinking),
    )


def do_run(args: argparse.Namespace) -> Path:
    settings, slot, label = get_settings(), args.slot, args.label
    raw_path = args.raw or do_collect(slot)
    collected = CollectResult.model_validate_json(raw_path.read_text(encoding="utf-8"))
    artifact = run_pipeline(collected, stage_llms(settings, args), settings, load_taste(), [], label, raw_path.name)
    path = out_dir() / f"{stamp()}-{slot}-{label}.run.json"
    path.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    print(f"{label}: {len(artifact.selected)} selected, ${artifact.cost_usd}, {artifact.seconds}s -> {path}")
    return path


def load_run(path: Path) -> RunArtifact:
    return RunArtifact.model_validate_json(path.read_text(encoding="utf-8"))


def do_compare(pairs: list[list[Path]], output: str) -> Path:
    lines = ["# Dev Vault — so sánh run (A vs B)", ""]
    for index, (a, b) in enumerate(pairs, start=1):
        lines += compare_runs(load_run(a), load_run(b), get_settings().min_score, f"Cặp {index}")
    path = out_dir() / output
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"compare of {len(pairs)} pairs -> {path}")
    return path


def do_report() -> Path:
    runs = [
        RunArtifact.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(out_dir().glob("*.run.json"))
    ]
    path = out_dir() / "report.md"
    path.write_text(write_report(runs, get_settings()), encoding="utf-8")
    print(f"report for {len(runs)} runs -> {path}")
    return path


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="spike")
    commands = root.add_subparsers(dest="command", required=True)
    collect_cmd = commands.add_parser("collect")
    collect_cmd.add_argument("--slot", choices=["morning", "evening"], required=True)
    run_cmd = commands.add_parser("run")
    run_cmd.add_argument("--slot", choices=["morning", "evening"], required=True)
    run_cmd.add_argument("--raw", type=Path)
    run_cmd.add_argument("--score-model")
    run_cmd.add_argument("--summarize-model")
    run_cmd.add_argument("--score-thinking", choices=["enabled", "disabled"])
    run_cmd.add_argument("--summarize-thinking", choices=["enabled", "disabled"])
    run_cmd.add_argument("--label", default="run")
    commands.add_parser("report")
    compare_cmd = commands.add_parser("compare")
    compare_cmd.add_argument("--pair", nargs=2, type=Path, action="append", required=True)
    compare_cmd.add_argument("--out", default="compare.md")
    return root


def main() -> None:
    args = parser().parse_args()
    if args.command == "collect":
        do_collect(args.slot)
    elif args.command == "run":
        do_run(args)
    elif args.command == "compare":
        do_compare(args.pair, args.out)
    else:
        do_report()


if __name__ == "__main__":
    main()
