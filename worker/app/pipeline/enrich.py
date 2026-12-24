from dataclasses import dataclass

import trafilatura

from app.config import Settings
from app.sources.github import fetch_readme
from app.sources.hn import fetch_comments
from app.sources.http import get_text
from app.sources.models import RawItem
from app.sources.text import github_repo
from app.sources.youtube import fetch_transcript_status

HN_ITEM_PREFIX = "https://news.ycombinator.com/item"
FULL_BODY_RATIO = 0.8


@dataclass(frozen=True)
class Enriched:
    text: str
    method: str
    comments: list[str]


def extract_article(url: str) -> str:
    try:
        html = get_text(url, timeout=12)
    except Exception:
        return ""
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False, favor_precision=True)
    return text or ""


def repo_text(item: RawItem, limit: int) -> tuple[str, str]:
    if len(item.body) >= limit * FULL_BODY_RATIO:
        return item.body, "github_readme"
    repo = item.meta.get("repo") or github_repo(item.url)
    readme = fetch_readme(repo, limit=limit) if repo else ""
    return (readme, "github_readme") if len(readme) > len(item.body) else (item.body or item.desc, "source_body")


def video_text(item: RawItem) -> tuple[str, str]:
    if item.body:
        return item.body, "youtube_transcript"
    text, status = fetch_transcript_status(item.meta.get("video_id", ""))
    return (text, "youtube_transcript") if text else (item.desc, f"transcript_{status}")


def article_text(item: RawItem, limit: int) -> tuple[str, str]:
    skip_fetch = item.url.startswith(HN_ITEM_PREFIX) or len(item.body) >= limit * FULL_BODY_RATIO
    article = "" if skip_fetch else extract_article(item.url)
    if item.kind == "discussion" and item.body and article:
        return f"{item.body}\n\n{article}", "hn_post+article"
    if len(article) > len(item.body):
        return article, "trafilatura"
    return (item.body, "source_body") if item.body else (item.desc, "feed_desc")


def primary_text(item: RawItem, limit: int) -> tuple[str, str]:
    if item.kind == "repo":
        return repo_text(item, limit)
    if item.kind == "video":
        return video_text(item)
    return article_text(item, limit)


def enrich(item: RawItem, settings: Settings) -> Enriched:
    text, method = primary_text(item, settings.fulltext_limit)
    hn_id = item.meta.get("hn_id")
    comments = fetch_comments(hn_id, settings.comments_limit, settings.comment_chars) if hn_id else []
    return Enriched(text=text[: settings.fulltext_limit], method=method, comments=comments)
