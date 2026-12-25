import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

from app.ingest.models import IngestKind
from app.sources.text import canonical_url, github_repo, youtube_id
from app.sources.youtube_video import watch_url

GITHUB_PREFIX = "https://github.com/"
BARE_TLDS = "com|org|net|io|dev|ai|app|co|sh|me|vn|so|gg|be|tech|blog|info|xyz|cloud|run|watch|tv"
URL_RE = re.compile(
    rf"(?<![\w@./-])(?:https?://[^\s<>\"'`|\\]+|(?:[a-z0-9-]+\.)+(?:{BARE_TLDS})/[^\s<>\"'`|\\]+)", re.I
)
FACEBOOK_HOST = re.compile(r"(?:^|\.)(?:facebook\.com|fb\.com|fb\.watch|fb\.me|messenger\.com)$", re.I)
YOUTUBE_HOST = re.compile(r"(?:^|\.)(?:youtube\.com|youtube-nocookie\.com|youtu\.be)$", re.I)
GITHUB_TREE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/\s]+/[^/#?\s]+)(?:/(?:tree|blob)/.*)?/?(?:[?#].*)?$", re.I
)
GITHUB_PAGES = {"features", "topics", "sponsors", "orgs", "settings", "marketplace", "collections", "about", "search"}
TRACKING = re.compile(r"^(?:utm_\w+|fbclid|gclid|mibextid|igsh|si|ref_src|mc_cid|mc_eid)=", re.I)
IP_HOST = re.compile(r"[\d.]+|.*:.*")
IMAGE_REGISTRIES = {"ghcr.io", "docker.io", "quay.io", "registry.k8s.io"}
TRAILING = ".,;:!?*_~)]}>\"'”’»"


def trim_url(raw: str) -> str:
    url = raw
    while url and url[-1] in TRAILING:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        url = url[:-1]
    return url


def is_truncated(raw: str) -> bool:
    return "…" in raw or raw.rstrip(TRAILING.replace(".", "")).endswith("...")


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def is_facebook(url: str) -> bool:
    return FACEBOOK_HOST.search(host_of(url)) is not None


def unwrap_redirect(url: str) -> str:
    parts = urlsplit(url)
    if not is_facebook(url) or not parts.path.startswith(("/l.php", "/flx/warn")):
        return url
    return parse_qs(parts.query).get("u", [url])[0]


def is_github_page(name: str) -> bool:
    return name.split("/")[0].lower() in GITHUB_PAGES


def normalize_url(raw: str) -> str:
    url = unwrap_redirect(raw if re.match(r"https?://", raw, re.I) else f"https://{raw}")
    if YOUTUBE_HOST.search(host_of(url)) and (video_id := youtube_id(url)):
        return watch_url(video_id)
    repo = GITHUB_TREE.match(url)
    if repo and not is_github_page(repo.group(1)):
        return f"https://github.com/{repo.group(1).removesuffix('.git')}"
    parts = urlsplit(url)
    query = "&".join(pair for pair in parts.query.split("&") if pair and not TRACKING.match(pair))
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, query, ""))


def is_valid(url: str) -> bool:
    try:
        return "." in host_of(url) and urlsplit(url).port != 0
    except ValueError:
        return False


def find_urls(text: str) -> list[str]:
    found: dict[str, str] = {}
    for raw in URL_RE.findall(text):
        trimmed = trim_url(raw)
        if is_truncated(raw) or not is_valid(trimmed if "://" in trimmed else f"https://{trimmed}"):
            continue
        url = normalize_url(trimmed)
        found.setdefault(compare_key(url), url)
    return list(found.values())


def is_linkable(url: str) -> bool:
    host = host_of(url)
    return host not in IMAGE_REGISTRIES and not IP_HOST.fullmatch(host)


def without_urls(text: str) -> str:
    return re.sub(r"[ \t]+", " ", URL_RE.sub(" ", text)).strip()


def compare_key(url: str) -> str:
    key = canonical_url(url)
    return key.lower() if key.startswith(GITHUB_PREFIX) else key


def link_kind(url: str) -> IngestKind:
    if (name := github_repo(url)) and not is_github_page(name):
        return "repo"
    return "video" if YOUTUBE_HOST.search(host_of(url)) and youtube_id(url) else "article"
