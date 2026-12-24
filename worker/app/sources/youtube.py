import json
import re
import time
from collections.abc import Iterator
from typing import Any, Literal

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
)

from app.sources.http import get_text
from app.sources.models import RawItem
from app.sources.rss import entry_time, parse_feed
from app.sources.text import clean_text, youtube_id

CHANNELS: list[tuple[str, str]] = [
    ("Andrej Karpathy", "UCXUPKJO5MZQN11PqgIvyuvQ"),
    ("Tina Huang", "UC2UXDak6o7rBm23k3Vv5dww"),
    ("Jeff Su", "UCwAnu01qlnVg1Ai2AbtTMaA"),
    ("Grace Leung", "UCrB7UFnkosBjAhOg3a9NdWw"),
]
TRANSCRIPT_LANGUAGES = ["vi", "en", "en-US", "en-GB"]
INITIAL_DATA_RE = re.compile(r"var ytInitialData = (\{.*?\});</script>", re.S)
AGE_RE = re.compile(r"(\d+)\s*(mo|second|minute|hour|day|week|month|year|[smhdwy])[a-z]*\s+ago", re.I)
AGE_HOURS = {"s": 0, "m": 0, "h": 1, "d": 24, "w": 168, "y": 8760}


PERMANENT_TRANSCRIPT_ERRORS = (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
)
TranscriptStatus = Literal["ok", "unavailable", "retry_later"]


def fetch_snippets(video_id: str) -> Any:
    api = YouTubeTranscriptApi()
    try:
        return api.fetch(video_id, languages=TRANSCRIPT_LANGUAGES)
    except NoTranscriptFound:
        first = next(iter(api.list(video_id)), None)
        if not first:
            raise
        return first.fetch()


def fetch_transcript_status(video_id: str, max_chars: int = 6000) -> tuple[str, TranscriptStatus]:
    if not video_id:
        return "", "unavailable"
    try:
        snippets = fetch_snippets(video_id)
    except PERMANENT_TRANSCRIPT_ERRORS:
        return "", "unavailable"
    except Exception:
        return "", "retry_later"
    text = re.sub(r"\s+", " ", " ".join(snippet.text for snippet in snippets)).strip()
    return (text[:max_chars], "ok") if text else ("", "unavailable")


def fetch_transcript(video_id: str, max_chars: int = 6000) -> str:
    return fetch_transcript_status(video_id, max_chars)[0]


def video_item(entry: Any, channel: str) -> RawItem | None:
    link = entry.get("link") or ""
    video_id = entry.get("yt_videoid") or youtube_id(link)
    if not video_id:
        return None
    transcript, status = fetch_transcript_status(video_id)
    return RawItem(
        source=channel,
        group="VIDEO",
        kind="video",
        title=clean_text(entry.get("title", ""), 160),
        url=link,
        desc=clean_text(entry.get("summary", ""), 400),
        body=transcript,
        published_at=entry_time(entry),
        meta={"video_id": video_id, "transcript_status": status},
    )


def fetch_channel_rss(channel: str, channel_id: str, max_age_hours: int) -> list[RawItem]:
    cutoff = time.time() - max_age_hours * 3600
    feed = parse_feed(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
    fresh = [e for e in feed.entries if (t := entry_time(e)) and t.timestamp() >= cutoff]
    items = (video_item(entry, channel) for entry in fresh)
    return [item for item in items if item]


def age_hours(text: str) -> float | None:
    match = AGE_RE.search(text)
    if not match:
        return None
    unit = match.group(2).lower()
    hours_per_unit = 720 if unit.startswith("mo") else AGE_HOURS[unit[0]]
    return int(match.group(1)) * hours_per_unit


def iter_lockups(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if "lockupViewModel" in node:
            yield node["lockupViewModel"]
        for value in node.values():
            yield from iter_lockups(value)
    elif isinstance(node, list):
        for value in node:
            yield from iter_lockups(value)


def lockup_fields(lockup: dict[str, Any]) -> tuple[str, str, str]:
    meta = lockup.get("metadata", {}).get("lockupMetadataViewModel", {})
    rows = meta.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", [])
    parts = [part.get("text", {}).get("content", "") for row in rows for part in row.get("metadataParts", [])]
    return lockup.get("contentId", ""), meta.get("title", {}).get("content", ""), " ".join(parts)


def fetch_channel_page(channel: str, channel_id: str, max_age_hours: int) -> list[RawItem]:
    page = get_text(f"https://www.youtube.com/channel/{channel_id}/videos", headers={"Accept-Language": "en-US"})
    match = INITIAL_DATA_RE.search(page)
    if not match:
        raise ValueError("ytInitialData not found on channel page")
    items = []
    for video_id, title, meta in map(lockup_fields, iter_lockups(json.loads(match.group(1)))):
        hours = age_hours(meta)
        if video_id and title and hours is not None and hours <= max_age_hours:
            entry = {"link": f"https://www.youtube.com/watch?v={video_id}", "yt_videoid": video_id, "title": title}
            items.append(video_item(entry, channel))
    return [item for item in items if item]


def fetch_channel(channel: str, channel_id: str, max_age_hours: int = 48) -> list[RawItem]:
    try:
        return fetch_channel_rss(channel, channel_id, max_age_hours)
    except Exception:
        return fetch_channel_page(channel, channel_id, max_age_hours)
