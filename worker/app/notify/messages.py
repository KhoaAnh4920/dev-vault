from datetime import date

from app.sources.models import Slot

SLOT_LABELS = {"morning": "Bản sáng", "evening": "Bản tối"}


def short_date(day: date) -> str:
    return day.strftime("%d/%m")


def edition_ping(slot: Slot, day: date, count: int, hero: str, public_url: str) -> str:
    if not count:
        return f"{SLOT_LABELS[slot]} {short_date(day)}: không có bài nào đạt sàn điểm."
    lines = [f"{SLOT_LABELS[slot]} {short_date(day)} · {count} bài", f"Nổi bật: {hero}"]
    return "\n".join([*lines, public_url] if public_url else lines)


def alert_text(slot: Slot, day: date, failed: bool, deepseek: list[str], sources: list[str], other: list[str]) -> str:
    head = f"⚠️ Dev Vault · {SLOT_LABELS[slot]} {short_date(day)}"
    status = "Run thất bại, giao diện vẫn giữ bản trước." if failed else "Run xong nhưng có lỗi."
    sections = [head, status]
    if deepseek:
        sections.append("DeepSeek:\n" + "\n".join(f"- {line[:240]}" for line in deepseek[:5]))
    if sources:
        sections.append("Nguồn lỗi liên tiếp:\n" + "\n".join(f"- {line[:240]}" for line in sources))
    if other:
        sections.append("Lỗi khác:\n" + "\n".join(f"- {line[:240]}" for line in other[:5]))
    return "\n\n".join(sections)
