from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial

from app.sources.devto import fetch_devto_guides
from app.sources.github import fetch_claude_code_release, fetch_github_hot, with_repo_signals
from app.sources.hn import fetch_hn_discussions, fetch_hn_top, fetch_show_hn
from app.sources.lobsters import fetch_lobsters_hottest
from app.sources.models import CollectResult, RawItem, Slot, SourceError
from app.sources.rss import fetch_rss
from app.sources.text import canonical_url
from app.sources.youtube import CHANNELS, fetch_channel


@dataclass(frozen=True)
class SourceSpec:
    name: str
    slot: Slot
    fetch: Callable[[], list[RawItem]]

    @property
    def key(self) -> str:
        return f"{self.slot}:{self.name}"


TRENDING = "https://mshibanami.github.io/GitHubTrendingRSS/daily/{language}.xml"

RSS_MORNING: list[tuple[str, str, str, int]] = [
    ("DEV", "Lobste.rs", "https://lobste.rs/rss", 5),
    ("DEV", "DEV.to", "https://dev.to/feed", 5),
    ("DEV", "Changelog", "https://changelog.com/news/feed", 4),
    ("SECURITY", "The Hacker News", "https://feeds.feedburner.com/TheHackersNews", 5),
    ("SECURITY", "Krebs on Security", "https://krebsonsecurity.com/feed/", 4),
    ("SECURITY", "Dark Reading", "https://www.darkreading.com/rss.xml", 4),
    ("AI", "Simon Willison", "https://simonwillison.net/atom/everything/", 4),
    ("AI", "Ethan Mollick", "https://www.oneusefulthing.org/feed", 3),
    ("AI", "TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", 4),
    ("AI", "The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", 4),
    ("VIETNAM_TECH", "GenK AI", "https://genk.vn/rss/ai.rss", 6),
    ("VIETNAM_TECH", "Tinh Tế", "https://tinhte.vn/rss", 8),
    ("DEV", "Viblo", "https://viblo.asia/rss/posts/newest.rss", 5),
]

RSS_EVENING: list[tuple[str, str, str, int]] = [
    ("TOOLS", "Console.dev", "https://console.dev/rss.xml", 8),
    *[
        ("TOOLS", f"GitHub Trending {name}", TRENDING.format(language=language), 6)
        for name, language in (
            ("All", "all"),
            ("TS", "typescript"),
            ("Python", "python"),
            ("Rust", "rust"),
            ("Go", "go"),
        )
    ],
]


def morning_specs() -> list[SourceSpec]:
    rss = [
        SourceSpec(name, "morning", partial(fetch_rss, name, group, url, limit))
        for group, name, url, limit in RSS_MORNING
    ]
    videos = [SourceSpec(name, "morning", partial(fetch_channel, name, cid)) for name, cid in CHANNELS]
    return [*videos, SourceSpec("Hacker News", "morning", fetch_hn_top), *rss]


def evening_specs() -> list[SourceSpec]:
    rss = [
        SourceSpec(name, "evening", partial(fetch_rss, name, group, url, limit))
        for group, name, url, limit in RSS_EVENING
    ]
    return [
        SourceSpec("Claude Code Release", "evening", fetch_claude_code_release),
        SourceSpec("GitHub", "evening", fetch_github_hot),
        SourceSpec("Show HN", "evening", fetch_show_hn),
        SourceSpec("HN Discussion", "evening", fetch_hn_discussions),
        SourceSpec("DEV.to", "evening", fetch_devto_guides),
        SourceSpec("Lobste.rs", "evening", fetch_lobsters_hottest),
        *rss,
    ]


def run_spec(spec: SourceSpec) -> tuple[str, list[RawItem], SourceError | None]:
    try:
        return spec.name, spec.fetch(), None
    except Exception as exc:
        return spec.name, [], SourceError(source=spec.name, error=f"{type(exc).__name__}: {exc}"[:300])


def dedupe(items: list[RawItem]) -> list[RawItem]:
    seen: dict[str, RawItem] = {}
    for item in items:
        seen.setdefault(canonical_url(item.url), item)
    return list(seen.values())


def specs_for(slot: Slot) -> list[SourceSpec]:
    return morning_specs() if slot == "morning" else evening_specs()


def all_specs() -> list[SourceSpec]:
    return [*morning_specs(), *evening_specs()]


def collect(slot: Slot, enabled: set[str] | None = None) -> CollectResult:
    specs = [spec for spec in specs_for(slot) if enabled is None or spec.key in enabled]
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(run_spec, specs))
    items = dedupe([item for _, batch, _ in results for item in batch])
    items = with_repo_signals(items) if slot == "evening" else [item for item in items if item.kind != "repo"]
    return CollectResult(
        slot=slot,
        collected_at=datetime.now(UTC),
        items=items,
        errors=[error for _, _, error in results if error],
        stats={name: len(batch) for name, batch, _ in results},
    )
