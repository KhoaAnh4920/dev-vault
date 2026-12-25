import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import trafilatura

from app.config import Settings
from app.covers.resolve import meta_image
from app.ingest.links import host_of, is_facebook, link_kind, normalize_url
from app.ingest.models import IngestError, IngestKind
from app.llm.openai_media import transcribe_file
from app.sources.github import api_headers, fetch_readme
from app.sources.http import get_json
from app.sources.public_http import Page, fetch_page
from app.sources.text import github_repo
from app.sources.youtube_video import Segment, YoutubeVideo, clock, fetch_youtube_video

log = logging.getLogger(__name__)
MAX_PAGE_BYTES = 6_000_000
MIN_ARTICLE_CHARS = 200
SEGMENT_SECONDS = 30
Progress = Callable[[str], None]


@dataclass(frozen=True)
class LinkDocument:
    url: str
    kind: IngestKind
    title: str
    source: str
    text: str
    reading: str
    signals: str = ""
    image_urls: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def read_repo(url: str, limit: int) -> LinkDocument:
    name = github_repo(url)
    try:
        info: dict[str, Any] = get_json(f"https://api.github.com/repos/{name}", headers=api_headers())
    except Exception:
        info = {}
    readme = fetch_readme(name, info.get("default_branch") or "HEAD", limit=limit)
    text = "\n\n".join(filter(None, [info.get("description") or "", readme]))
    if not text:
        raise IngestError(f"Không đọc được repo {name}. Repo có thể đã xoá hoặc để riêng tư.")
    signals = f"{info.get('stargazers_count', 0)} stars, language {info.get('language') or 'n/a'}" if info else ""
    return LinkDocument(
        url=info.get("html_url") or url,
        kind="repo",
        title=info.get("full_name") or name,
        source="GitHub",
        text=text,
        reading="README",
        signals=signals,
        image_urls=[f"https://opengraph.githubassets.com/1/{name}"],
    )


def timed_transcript(segments: list[Segment]) -> str:
    lines: list[tuple[float, list[str]]] = []
    for segment in segments:
        if not lines or segment.start - lines[-1][0] >= SEGMENT_SECONDS:
            lines.append((segment.start, []))
        lines[-1][1].append(segment.text)
    return "\n".join(f"[{clock(start)}] {' '.join(parts)}" for start, parts in lines)


def video_text(video: YoutubeVideo) -> str:
    chapters = "\n".join(f"[{clock(chapter.start)}] {chapter.title}" for chapter in video.chapters)
    transcript = timed_transcript(video.segments) if video.segments else video.transcript
    blocks = (("Mô tả", video.description), ("Chapters", chapters), ("Transcript", transcript))
    return "\n\n".join(f"{label}:\n{text}" for label, text in blocks if text)


def read_video(url: str, settings: Settings, progress: Progress, allow_stt: bool) -> LinkDocument:
    can_listen = allow_stt and bool(settings.openai_api_key)
    transcribe = (lambda path: transcribe_file(settings, path)) if can_listen else None
    video = fetch_youtube_video(url, transcribe, progress)
    if not video.title and not video.transcript:
        raise IngestError("Không đọc được video này. Video có thể đã xoá, để riêng tư hoặc YouTube đang chặn.")
    missing = video.transcript_source == "none"
    parts = [video.channel, clock(video.duration) if video.duration else "", published_text(video.upload_date)]
    return LinkDocument(
        url=video.url,
        kind="video",
        title=video.title or video.url,
        source=video.channel or "YouTube",
        text=video_text(video),
        reading="mô tả video" if missing else "transcript video",
        signals=", ".join(filter(None, parts)),
        image_urls=[f"https://i.ytimg.com/vi/{video.video_id}/{n}.jpg" for n in ("maxresdefault", "hqdefault")],
        links=video.links,
        warnings=["Chưa có transcript, chỉ tóm tắt từ mô tả và chapters."] if missing else [],
    )


def published_text(upload_date: str) -> str:
    try:
        return f"{datetime.strptime(upload_date, '%Y%m%d'):%d/%m/%Y}"
    except ValueError:
        return ""


def extract_text(html: str, url: str) -> str:
    options = {"url": url, "include_comments": False, "include_formatting": True}
    precise = trafilatura.extract(html, favor_precision=True, **options) or ""
    if len(precise) >= MIN_ARTICLE_CHARS:
        return precise
    return trafilatura.extract(html, favor_recall=True, **options) or precise


def load_page(url: str) -> Page:
    try:
        return fetch_page(url, MAX_PAGE_BYTES)
    except Exception as exc:
        log.info("cannot fetch %s: %s: %s", host_of(url), type(exc).__name__, exc)
        message = f"Không mở được {host_of(url)}. Dán phần chữ hoặc ảnh chụp của bài để đọc tiếp."
        raise IngestError(message) from exc


def read_article(url: str, page: Page) -> LinkDocument:
    if "html" not in page.content_type and "text/plain" not in page.content_type:
        raise IngestError("Link này không phải trang web. Hiện chỉ đọc được bài viết, repo GitHub và video YouTube.")
    text = extract_text(page.text, url) if "html" in page.content_type else page.text
    if len(text) < MIN_ARTICLE_CHARS:
        raise IngestError(f"{host_of(url)} không cho đọc nội dung bài. Dán phần chữ hoặc ảnh chụp để đọc tiếp.")
    meta = trafilatura.extract_metadata(page.text, default_url=url) if "html" in page.content_type else None
    image = meta_image(page.text, url)
    host = host_of(url).removeprefix("www.")
    return LinkDocument(
        url=url,
        kind="article",
        title=(meta.title if meta else "") or host,
        source=(meta.sitename if meta else "") or host,
        text=text,
        reading="toàn bộ bài viết",
        image_urls=[image] if image else [],
    )


def read_link(url: str, settings: Settings, progress: Progress, allow_stt: bool, limit: int) -> LinkDocument:
    kind = link_kind(url)
    if kind == "repo":
        progress("Đang đọc README…")
        return read_repo(url, limit)
    if kind == "video":
        progress("Đang đọc video…")
        return read_video(url, settings, progress, allow_stt)
    progress("Đang đọc bài…")
    page = load_page(url)
    final = normalize_url(page.url)
    if is_facebook(final):
        raise IngestError("Link này dẫn về Facebook. Dán phần chữ hoặc ảnh chụp của bài để đọc tiếp.")
    if link_kind(final) != "article":
        return read_link(final, settings, progress, allow_stt, limit)
    return read_article(final, page)


def try_link(url: str, settings: Settings) -> LinkDocument | None:
    try:
        return read_link(url, settings, lambda _: None, False, settings.ingest_link_limit)
    except Exception as exc:
        log.info("linked page skipped: %s: %s", type(exc).__name__, exc)
        return None


def read_side_links(urls: list[str], settings: Settings) -> list[LinkDocument]:
    if not urls:
        return []
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        return [document for document in pool.map(lambda url: try_link(url, settings), urls) if document]
