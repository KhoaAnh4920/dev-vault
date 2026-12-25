import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from PIL import Image

from app.covers.render import render_cover
from app.sources.http import get_limited
from app.sources.models import RawItem
from app.sources.text import github_repo

MAX_IMAGE_BYTES = 8_000_000
MAX_HTML_BYTES = 1_500_000
HN_ITEM_PREFIX = "https://news.ycombinator.com/item"
META_RE = re.compile(r"<meta\s[^>]*>", re.I)
ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
IMAGE_KEYS = ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src")


Fetch = Callable[..., tuple[str, bytes]]


@dataclass(frozen=True)
class CoverResult:
    file: str | None
    tier: int


def kind_candidates(item: RawItem) -> list[str]:
    repo = item.meta.get("repo") or github_repo(item.url)
    if item.kind == "repo" and repo:
        return [f"https://opengraph.githubassets.com/1/{repo}"]
    video_id = item.meta.get("video_id")
    if item.kind == "video" and video_id:
        return [f"https://i.ytimg.com/vi/{video_id}/{name}.jpg" for name in ("maxresdefault", "hqdefault")]
    return []


def meta_image(html: str, base_url: str) -> str:
    found: dict[str, str] = {}
    for tag in META_RE.findall(html):
        attrs = {m.group(1).lower(): m.group(3) or m.group(4) or "" for m in ATTR_RE.finditer(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key in IMAGE_KEYS and attrs.get("content"):
            found.setdefault(key, attrs["content"].strip())
    first = next((found[key] for key in IMAGE_KEYS if key in found), "")
    return urljoin(base_url, first) if first else ""


def page_image(url: str) -> str:
    if not url or url.startswith(HN_ITEM_PREFIX):
        return ""
    try:
        content_type, body = get_limited(url, MAX_HTML_BYTES, timeout=12)
    except Exception:
        return ""
    if "html" not in content_type:
        return ""
    return meta_image(body.decode("utf-8", errors="ignore"), url)


def page_candidates(item: RawItem) -> list[str]:
    return [url for url in (item.image_url, page_image(item.url)) if url]


def download_image(url: str, min_width: int, fetch: Fetch = get_limited) -> Image.Image | None:
    try:
        content_type, body = fetch(url, MAX_IMAGE_BYTES, timeout=12)
        if not content_type.startswith("image/"):
            return None
        image = Image.open(io.BytesIO(body))
        image.draft("RGB", (min_width * 4, min_width * 4))
        image.load()
    except Exception:
        return None
    return image if image.width >= min_width else None


def save_webp(image: Image.Image, path: Path, width: int) -> None:
    image = image.convert("RGB")
    if image.width > width:
        image = image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "WEBP", quality=80, method=4)


def first_image(urls: list[str], min_width: int, fetch: Fetch = get_limited) -> Image.Image | None:
    for url in urls:
        if image := download_image(url, min_width, fetch):
            return image
    return None


def build_cover(item: RawItem, title: str, category: str, path: Path, width: int, min_width: int) -> CoverResult:
    tiers = ((1, lambda: kind_candidates(item)), (2, lambda: page_candidates(item)))
    for tier, candidates in tiers:
        if image := first_image(candidates(), min_width):
            save_webp(image, path, width)
            return CoverResult(path.name, tier)
    try:
        save_webp(render_cover(title, item.source, category), path, width)
        return CoverResult(path.name, 3)
    except Exception:
        return CoverResult(None, 4)
