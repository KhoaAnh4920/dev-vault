import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.config import get_settings
from app.sources.github import fetch_readme
from app.sources.http import get_json
from app.sources.models import RawItem
from app.sources.text import classify_kind, clean_markdown, clean_text, github_repo

FIREBASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA = "https://hn.algolia.com/api/v1"


def hn_item_url(story_id: str | int) -> str:
    return f"https://news.ycombinator.com/item?id={story_id}"


def get_story(story_id: int) -> dict[str, Any] | None:
    try:
        return get_json(f"{FIREBASE}/item/{story_id}.json", timeout=6)
    except Exception:
        return None


def fetch_stories(list_name: str, count: int = 25) -> list[dict[str, Any]]:
    ids = get_json(f"{FIREBASE}/{list_name}.json")[:count]
    with ThreadPoolExecutor(max_workers=10) as pool:
        return [story for story in pool.map(get_story, ids) if story and story.get("title")]


def fetch_comments(story_id: str, limit: int = 3, max_chars: int = 320) -> list[str]:
    try:
        data = get_json(f"{ALGOLIA}/items/{story_id}", timeout=8)
    except Exception:
        return []
    texts = (clean_markdown(child.get("text") or "", max_chars) for child in data.get("children", []))
    return [text for text in texts if len(text) >= 50][:limit]


def story_signals(story: dict[str, Any]) -> str:
    return f"{story.get('score', 0)} points, {story.get('descendants', 0)} comments on HN"


def fetch_hn_top(limit: int = 8) -> list[RawItem]:
    stories = [story for story in fetch_stories("topstories") if story.get("url")][:limit]
    return [
        RawItem(
            source="Hacker News",
            group="DEV",
            kind=classify_kind(story["url"]),
            title=clean_text(story["title"], 160),
            url=story["url"],
            signals=story_signals(story),
            discussion_url=hn_item_url(story["id"]),
            meta={"hn_id": str(story["id"])},
        )
        for story in stories
    ]


def show_hn_item(story: dict[str, Any]) -> RawItem:
    url = story.get("url") or hn_item_url(story["id"])
    repo = github_repo(url)
    readme = fetch_readme(repo, limit=get_settings().fulltext_limit) if repo else ""
    return RawItem(
        source="Show HN",
        group="TOOLS",
        kind=classify_kind(url),
        title=clean_text(story["title"], 160),
        url=url,
        body=readme or clean_markdown(story.get("text") or "", 3000),
        signals=story_signals(story),
        discussion_url=hn_item_url(story["id"]),
        meta={"hn_id": str(story["id"]), **({"repo": repo} if repo else {})},
    )


def fetch_show_hn(limit: int = 6, min_score: int = 35) -> list[RawItem]:
    stories = [story for story in fetch_stories("showstories") if (story.get("score") or 0) >= min_score]
    stories.sort(key=lambda story: story.get("score", 0), reverse=True)
    return [show_hn_item(story) for story in stories[:limit]]


def discussion_queries() -> list[str]:
    since_72h = int(time.time() - 72 * 3600)
    since_7d = int(time.time() - 7 * 24 * 3600)
    base = f"{ALGOLIA}/search?tags=story&hitsPerPage=8&numericFilters="
    return [
        f"{base}created_at_i>{since_72h},points>30&query=claude",
        f"{base}created_at_i>{since_72h},points>40&query=agent",
        f"{ALGOLIA}/search?tags=ask_hn&hitsPerPage=8&numericFilters=created_at_i>{since_7d},points>35",
        f"{base}created_at_i>{since_7d},points>40&query=self-hosted",
    ]


def discussion_item(hit: dict[str, Any]) -> RawItem:
    story_id = str(hit["objectID"])
    external = hit.get("url") or ""
    return RawItem(
        source="HN Discussion",
        group="DISCUSSION",
        kind="discussion",
        title=clean_text(hit.get("title") or "", 160),
        url=external or hn_item_url(story_id),
        body=clean_markdown(hit.get("story_text") or "", 3000),
        signals=f"{hit.get('points', 0)} points, {hit.get('num_comments', 0)} comments on HN",
        discussion_url=hn_item_url(story_id),
        comments=fetch_comments(story_id),
        meta={"hn_id": story_id},
    )


def fetch_hn_discussions(limit: int = 6, min_comments: int = 12) -> list[RawItem]:
    hits: dict[str, dict[str, Any]] = {}
    for url in discussion_queries():
        for hit in get_json(url, timeout=8).get("hits", []):
            if hit.get("objectID") and (hit.get("num_comments") or 0) >= min_comments:
                hits.setdefault(str(hit["objectID"]), hit)
    ranked = sorted(hits.values(), key=lambda hit: hit.get("points") or 0, reverse=True)[:limit]
    return [discussion_item(hit) for hit in ranked]
