from app.chat.schemas import MAX_QUESTION_CHARS, ChatMessage

MAX_TURNS = 10
MAX_ANSWER_CHARS = 2000
MAX_OLD_QUESTION_CHARS = 4000
LIMITS = {"user": MAX_OLD_QUESTION_CHARS, "assistant": MAX_ANSWER_CHARS}


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def recent_history(messages: list[ChatMessage]) -> list[dict[str, str]]:
    kept = [message for message in messages if message.role in LIMITS and message.content.strip()]
    questions = [index for index, message in enumerate(kept) if message.role == "user"]
    if not questions:
        return []
    start = questions[-MAX_TURNS:][0]
    window = kept[start : questions[-1] + 1]
    limits = [*(LIMITS[item.role] for item in window[:-1]), MAX_QUESTION_CHARS]
    pairs = zip(window, limits, strict=True)
    return [{"role": item.role, "content": clip(item.content.strip(), limit)} for item, limit in pairs]
