import calendar
from datetime import UTC, datetime
from typing import Any

import feedparser

from app.sources.http import get_bytes
from app.sources.models import Kind, RawItem
from app.sources.text import classify_kind, clean_markdown, clean_text

GOOGLE_NEWS_HOST = "news.google.com"


def parse_feed(url: str) -> Any:
    feed = feedparser.parse(get_bytes(url))
    if feed.bozo and not feed.entries:
        raise ValueError(f"unparseable feed: {feed.bozo_exception}")
    return feed


def entry_time(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC) if parsed else None


def entry_link(entry: Any) -> str:
    link = entry.get("link") or ""
    if link or not entry.get("links"):
        return link
    return entry.links[0].get("href", "")


def entry_image(entry: Any) -> str:
    for key in ("media_content", "media_thumbnail"):
        for media in entry.get(key) or []:
            if media.get("url"):
                return media["url"]
    for enclosure in entry.get("enclosures") or []:
        if str(enclosure.get("type", "")).startswith("image/"):
            return enclosure.get("href", "")
    return ""


def entry_body(entry: Any) -> str:
    content = entry.get("content") or []
    return clean_markdown(content[0].get("value", ""), 6000) if content else ""


def strip_publisher_suffix(title: str, url: str) -> str:
    if GOOGLE_NEWS_HOST not in url or " - " not in title:
        return title
    return title.rsplit(" - ", 1)[0]


def entry_to_item(entry: Any, source: str, group: str, kind: Kind) -> RawItem | None:
    link = entry_link(entry)
    title = strip_publisher_suffix(clean_text(entry.get("title", ""), 160), link)
    if not title or not link or title.lower().startswith("sponsor:"):
        return None
    return RawItem(
        source=source,
        group=group,
        kind=classify_kind(link, kind),
        title=title,
        url=link,
        desc=clean_text(entry.get("summary") or entry.get("description") or "", 400),
        body=entry_body(entry),
        published_at=entry_time(entry),
        image_url=entry_image(entry),
    )


def fetch_rss(source: str, group: str, url: str, limit: int, kind: Kind = "article") -> list[RawItem]:
    feed = parse_feed(url)
    items = (entry_to_item(entry, source, group, kind) for entry in feed.entries)
    return [item for item in items if item][:limit]
