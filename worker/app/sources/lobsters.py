from typing import Any

from app.sources.http import get_json
from app.sources.models import RawItem
from app.sources.text import classify_kind, clean_text

HOTTEST = "https://lobste.rs/hottest.json"
SKIPPED_TAGS = {"law", "finance", "culture", "person", "merkle-trees"}


def story_item(story: dict[str, Any]) -> RawItem:
    url = story.get("url") or story["short_id_url"]
    kind = classify_kind(url)
    return RawItem(
        source="Lobste.rs",
        group="TOOLS" if kind == "repo" else "GUIDE",
        kind=kind,
        title=clean_text(story.get("title") or "", 160),
        url=url,
        desc=clean_text(story.get("description_plain") or story.get("description") or "", 300),
        signals=f"{story.get('score', 0)} points, {story.get('comment_count', 0)} comments on Lobsters, "
        f"tags {', '.join(story.get('tags', []))}",
        discussion_url=story["short_id_url"],
    )


def fetch_lobsters_hottest(limit: int = 15, min_score: int = 10) -> list[RawItem]:
    stories = [
        story
        for story in get_json(HOTTEST)
        if (story.get("score") or 0) >= min_score and not SKIPPED_TAGS & set(story.get("tags", []))
    ]
    return [story_item(story) for story in stories[:limit]]
