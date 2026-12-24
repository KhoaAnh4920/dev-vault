import html
import re
from urllib.parse import urlsplit, urlunsplit

from app.sources.models import Kind

GITHUB_REPO_RE = re.compile(r"^https?://github\.com/([^/\s]+/[^/#?\s]+?)(?:\.git)?/?$")
YOUTUBE_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
TRACKING_PARAMS = ("utm_", "ref", "fbclid", "gclid")


def clean_text(raw: str, limit: int = 400) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def clean_markdown(raw: str, limit: int = 1500) -> str:
    if not raw:
        return ""
    text = re.sub(r"<!--.*?-->", " ", raw, flags=re.S)
    text = re.sub(r"\[!\[[^\]]*\]\([^\)]*\)\]\([^\)]*\)", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^\)]*\)", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    kept = [line for line in lines if line and not re.match(r"^[-=*_|]{3,}$", line)]
    return "\n".join(kept)[:limit].strip()


def github_repo(url: str) -> str:
    match = GITHUB_REPO_RE.match(url.strip())
    return match.group(1) if match else ""


def youtube_id(url: str) -> str:
    match = YOUTUBE_ID_RE.search(url)
    return match.group(1) if match else ""


def classify_kind(url: str, default: Kind = "article") -> Kind:
    if github_repo(url):
        return "repo"
    if youtube_id(url):
        return "video"
    return default


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = "&".join(pair for pair in parts.query.split("&") if pair and not pair.lower().startswith(TRACKING_PARAMS))
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit((parts.scheme.lower(), host, parts.path.rstrip("/"), query, ""))
