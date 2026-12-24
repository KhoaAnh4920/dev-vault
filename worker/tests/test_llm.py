from app.llm.client import LlmUsage
from app.llm.prompts import format_feedback, score_system
from app.llm.schemas import FeedbackSignal


def test_cost_uses_cached_price():
    usage = LlmUsage(model="m", prompt_tokens=1_000_000, cached_tokens=500_000, completion_tokens=1_000_000)
    assert usage.cost_usd((0.30, 0.03, 1.20)) == 1.365


def test_feedback_reason_is_rendered_in_vietnamese():
    signal = FeedbackSignal(title="Galaxy S30 sale", source="GenK", vote="skip", reason="pr_ad")
    assert format_feedback([signal]) == "- skip: [GenK] Galaxy S30 sale — lý do: PR/quảng cáo"
    assert format_feedback([]) == "(chưa có phản hồi)"


def test_score_system_fills_every_placeholder():
    system = score_system("evening", "taste", [])
    assert "{" + "taste}" not in system and "{" + "slot_guide}" not in system and "Sổ tay" in system


def test_summary_trims_extra_bullets():
    from app.llm.schemas import Summary

    summary = Summary(
        title_vi="Tiêu đề", hook="x" * 25, bullets=["a", "b", "c", "d", "e"], why_it_matters="y" * 12, tags=["t"]
    )
    assert len(summary.bullets) == 4
