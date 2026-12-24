from pathlib import Path

from app.llm.schemas import FeedbackSignal
from app.sources.models import Slot

PROMPT_DIR = Path(__file__).parent
REASON_LABELS = {
    "pr_ad": "PR/quảng cáo",
    "off_topic": "lệch chủ đề",
    "already_known": "đã biết",
    "too_thin": "quá sơ sài",
}


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def format_feedback(signals: list[FeedbackSignal]) -> str:
    if not signals:
        return "(chưa có phản hồi)"
    lines = []
    for signal in signals:
        reason = f" — lý do: {REASON_LABELS[signal.reason]}" if signal.reason else ""
        lines.append(f"- {signal.vote}: [{signal.source}] {signal.title}{reason}")
    return "\n".join(lines)


def score_system(slot: Slot, taste: str, feedback: list[FeedbackSignal]) -> str:
    return (
        load_prompt("score")
        .replace("{taste}", taste.strip())
        .replace("{feedback}", format_feedback(feedback))
        .replace("{slot_guide}", load_prompt(f"slot_{slot}").strip())
    )


def summarize_system(taste: str) -> str:
    return load_prompt("summarize").replace("{taste}", taste.strip())
