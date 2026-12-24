import logging

import httpx

from app.config import Settings

log = logging.getLogger(__name__)
API = "https://api.telegram.org"
MAX_LENGTH = 3900


def telegram_enabled(settings: Settings) -> bool:
    return bool(settings.devvault_telegram_bot_token and settings.devvault_telegram_chat_id)


def send_message(settings: Settings, text: str) -> bool:
    if not telegram_enabled(settings):
        log.info("telegram disabled, message not sent: %s", text[:200])
        return False
    payload = {
        "chat_id": settings.devvault_telegram_chat_id,
        "text": text[:MAX_LENGTH],
        "link_preview_options": {"is_disabled": True},
    }
    try:
        url = f"{API}/bot{settings.devvault_telegram_bot_token}/sendMessage"
        httpx.post(url, json=payload, timeout=15).raise_for_status()
        return True
    except httpx.HTTPError as exc:
        log.warning("telegram send failed: %s", type(exc).__name__)
        return False
