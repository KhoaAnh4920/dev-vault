import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

from app.config import get_settings
from app.sources.http import BROWSER_HEADERS, get_json, get_text
from app.sources.models import RawItem
from app.sources.rss import entry_time, parse_feed
from app.sources.text import clean_markdown, clean_text, github_repo

CLAUDE_CODE_RELEASES = "https://github.com/anthropics/claude-code/releases.atom"


def api_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "devvault-worker/0.1"}
    token = get_settings().github_token
    return {**headers, "Authorization": f"Bearer {token}"} if token else headers


def fetch_readme(full_name: str, branch: str = "HEAD", limit: int = 1500) -> str:
    for filename in ("README.md", "readme.md", "README.rst", "README"):
        try:
            raw = get_text(
                f"https://raw.githubusercontent.com/{full_name}/{branch}/{filename}",
                headers=BROWSER_HEADERS,
                timeout=8,
            )
        except Exception:
            continue
        if len(raw) > 80:
            return clean_markdown(raw, limit=limit)
    return ""


INFRA_TOPICS = ("self-hosted", "devops", "backend")
AGENT_TOPICS = ("claude-code", "mcp", "ai-agent", "cli")


def hot_queries() -> list[tuple[str, str, int]]:
    now = datetime.now(UTC)
    d14 = (now - timedelta(days=14)).strftime("%Y-%m-%d")
    d30 = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    d7 = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    return [
        ("AI_TOOL", f"created:>{d14} stars:>60", 10),
        *[(f"INFRA:{topic}", f"created:>{d30} topic:{topic} stars:>80", 5) for topic in INFRA_TOPICS],
        *[(f"AGENT:{topic}", f"created:>{d7} topic:{topic} stars:>30", 6) for topic in AGENT_TOPICS],
    ]


def search_repos(query: str, per_page: int) -> list[dict[str, Any]]:
    url = f"https://api.github.com/search/repositories?q={quote(query)}&sort=stars&order=desc&per_page={per_page}"
    return get_json(url, headers=api_headers()).get("items", [])


def repo_item(repo: dict[str, Any], tag: str) -> RawItem:
    full_name = repo["full_name"]
    stars = repo.get("stargazers_count", 0)
    return RawItem(
        source="GitHub",
        group="TOOLS",
        kind="repo",
        title=full_name,
        url=repo["html_url"],
        desc=clean_text(repo.get("description") or "", 300),
        body=fetch_readme(full_name, repo.get("default_branch") or "HEAD", limit=get_settings().fulltext_limit),
        signals=f"{stars} stars, language {repo.get('language') or 'n/a'}, created {repo.get('created_at', '')[:10]}",
        meta={"repo": full_name, "query": tag},
    )


def fetch_github_hot() -> list[RawItem]:
    found: dict[str, tuple[dict[str, Any], str]] = {}
    failures: list[str] = []
    for tag, query, per_page in hot_queries():
        try:
            repos = search_repos(query, per_page)
        except Exception as exc:
            failures.append(f"{tag}: {type(exc).__name__}")
            continue
        for repo in repos:
            if repo.get("full_name"):
                found.setdefault(repo["full_name"], (repo, tag))
    if failures and not found:
        raise RuntimeError(f"all GitHub searches failed: {', '.join(failures)}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(lambda pair: repo_item(*pair), found.values()))


def repo_signals(full_name: str) -> str:
    repo = get_json(f"https://api.github.com/repos/{full_name}", headers=api_headers(), timeout=8)
    return (
        f"{repo.get('stargazers_count', 0)} stars, language {repo.get('language') or 'n/a'}, "
        f"created {repo.get('created_at', '')[:10]}, last push {repo.get('pushed_at', '')[:10]}"
    )


def with_signals(item: RawItem) -> RawItem:
    repo = item.meta.get("repo") or github_repo(item.url)
    if item.kind != "repo" or item.signals or not repo:
        return item
    try:
        return item.model_copy(update={"signals": repo_signals(repo), "meta": {**item.meta, "repo": repo}})
    except Exception:
        return item


def with_repo_signals(items: list[RawItem]) -> list[RawItem]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(with_signals, items))


def fetch_claude_code_release(max_age_hours: int = 72) -> list[RawItem]:
    cutoff = time.time() - max_age_hours * 3600
    for entry in parse_feed(CLAUDE_CODE_RELEASES).entries[:2]:
        published = entry_time(entry)
        if not published or published.timestamp() < cutoff or not entry.get("link"):
            continue
        content = entry.get("content") or [{}]
        notes = entry.get("summary") or content[0].get("value", "")
        return [
            RawItem(
                source="Claude Code Release",
                group="RELEASE",
                kind="release",
                title=f"Claude Code {clean_text(entry.get('title', ''), 120)}",
                url=entry["link"],
                body=clean_markdown(notes, get_settings().fulltext_limit),
                published_at=published,
                meta={"repo": "anthropics/claude-code"},
            )
        ]
    return []
