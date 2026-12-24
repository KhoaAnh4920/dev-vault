from typing import Any

from app.config import get_settings
from app.sources.http import get_json
from app.sources.models import RawItem
from app.sources.text import clean_markdown, clean_text

DEVTO_API = "https://dev.to/api/articles"
TAG_QUERIES = [
    ("AI_CODING", "ai", 3, 10),
    ("TOOL_APP", "opensource", 7, 6),
    ("BACKEND_DEVOPS", "devops", 7, 6),
]


def fetch_body(article_id: int) -> str:
    try:
        detail = get_json(f"{DEVTO_API}/{article_id}", timeout=8)
    except Exception:
        return ""
    return clean_markdown(detail.get("body_markdown") or "", get_settings().fulltext_limit)


def article_item(article: dict[str, Any], tag: str) -> RawItem:
    reactions = article.get("positive_reactions_count") or 0
    return RawItem(
        source="DEV.to",
        group="GUIDE",
        title=clean_text(article.get("title") or "", 160),
        url=article["url"],
        desc=clean_text(article.get("description") or "", 300),
        body=fetch_body(article["id"]),
        signals=f"{reactions} reactions, {article.get('comments_count', 0)} comments on DEV.to",
        image_url=article.get("cover_image") or article.get("social_image") or "",
        meta={"devto_id": str(article["id"]), "tag": tag},
    )


def fetch_devto_guides(per_tag: int = 3, min_reactions: int = 12) -> list[RawItem]:
    picked: dict[int, tuple[dict[str, Any], str]] = {}
    for tag, devto_tag, top_days, per_page in TAG_QUERIES:
        url = f"{DEVTO_API}?tag={devto_tag}&top={top_days}&per_page={per_page}"
        articles = [a for a in get_json(url) if (a.get("positive_reactions_count") or 0) >= min_reactions]
        for article in articles[:per_tag]:
            picked.setdefault(article["id"], (article, tag))
    return [article_item(article, tag) for article, tag in picked.values()]
