import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from openai import APIError

from app.config import Settings
from app.covers.render import render_cover
from app.covers.resolve import first_image
from app.db.connect import connect
from app.ingest import images
from app.ingest.editor import IngestSummary, edit
from app.ingest.links import compare_key, find_urls, is_facebook, is_linkable, link_kind, without_urls
from app.ingest.models import DraftPayload, IngestError, IngestLink, IngestRequest, StoredImage
from app.ingest.reader import LinkDocument, read_link, read_side_links
from app.llm.client import LlmOutputError
from app.llm.openai_media import ScreenText, read_screens
from app.repo import ingest_repo, items_repo, settings_repo, vault_repo
from app.repo.items_repo import decode_lists
from app.sources.public_http import fetch_public
from app.sources.text import canonical_url

log = logging.getLogger(__name__)
MAX_LINKS = 3
MIN_POST_CHARS = 200
MIN_CAPTION_CHARS = 40
KNOWN_TAGS = 40
MAX_SOURCE_CHARS = 100_000
FACEBOOK_ONLY = "Facebook chặn đọc link từ bên ngoài. Dán phần chữ hoặc gửi ảnh chụp của bài vào đây để đọc và lưu."
NOTHING_TO_READ = "Chưa thấy link, ảnh hay đoạn chữ nào đủ dài để đọc."
INTERRUPTED = "Đang đọc thì máy chủ khởi động lại. Gửi lại giúp mình."
Progress = Callable[[str], None]


@dataclass(frozen=True)
class Material:
    post: str
    page_urls: list[str]
    facebook_url: str
    images: list[StoredImage]
    platform: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def origin(self) -> str:
        if self.facebook_url:
            return "Facebook"
        return self.platform or ("Ảnh chụp" if self.images else "Bài đã dán")

    @property
    def is_post(self) -> bool:
        enough = MIN_CAPTION_CHARS if self.facebook_url else MIN_POST_CHARS
        return bool(self.images) or len(self.post) >= enough


def describe_screens(settings: Settings, stored: list[StoredImage], progress: Progress) -> tuple[ScreenText, list[str]]:
    if not settings.openai_api_key:
        raise IngestError("Chưa cấu hình khoá để đọc ảnh.")
    progress(f"Đang đọc chữ trong {len(stored)} ảnh…")
    slices, truncated = images.read_slices(settings, stored)
    try:
        screens = read_screens(settings, slices)
    except (APIError, LlmOutputError) as exc:
        log.warning("vision failed: %s: %s", type(exc).__name__, exc)
        raise IngestError("Chưa đọc được ảnh. Thử gửi lại sau ít phút.") from exc
    warnings = [f"Ảnh quá dài, chỉ đọc {images.MAX_SLICES} khúc đầu."] if truncated else []
    return screens, warnings


def seen_text(screens: ScreenText) -> str:
    return "\n\n".join(filter(None, [screens.text.strip(), screens.visuals.strip()]))


def read_uploads(
    settings: Settings, image_ids: list[str], progress: Progress
) -> tuple[list[StoredImage], ScreenText, list[str]]:
    stored = images.load_uploads(settings, image_ids)
    if stored is None:
        raise IngestError("Ảnh đã hết hạn hoặc chưa tải lên xong. Gửi lại ảnh giúp mình.")
    screens, warnings = describe_screens(settings, stored, progress) if stored else (ScreenText(), [])
    return stored, screens, warnings


def gather(settings: Settings, request: IngestRequest, progress: Progress) -> Material:
    stored, screens, warnings = read_uploads(settings, request.image_ids, progress)
    urls = find_urls("\n".join([request.text, screens.text, *screens.urls]))
    return Material(
        post="\n\n".join(filter(None, [without_urls(request.text), seen_text(screens)])),
        page_urls=[url for url in urls if not is_facebook(url)],
        facebook_url=next((url for url in urls if is_facebook(url)), ""),
        images=stored,
        platform=screens.platform.strip()[:40],
        warnings=warnings,
    )


def find_duplicate(settings: Settings, url: str) -> DraftPayload | None:
    with connect(settings.db_path) as connection:
        entry = vault_repo.find_by_url(connection, canonical_url(url))
        row = vault_repo.get_entry(connection, entry["id"]) if entry else None
    if not row:
        return None
    return DraftPayload(
        outcome="duplicate", duplicate_id=row["id"], title=row["title"], kind="article", cover_file=row["cover_file"]
    )


def find_published(settings: Settings, url: str) -> tuple[DraftPayload, int] | None:
    key = canonical_url(url)
    with connect(settings.db_path) as connection:
        item_id = items_repo.find_selected_id(connection, key)
        item = items_repo.get_item(connection, item_id) if item_id is not None else None
    if not item or not item.get("hook"):
        return None
    row = decode_lists(item)
    payload = DraftPayload(
        kind=link_kind(row["url"]),
        source=row["source"],
        url=row["url"],
        canonical_url=key,
        title=row.get("title_vi") or row["title"],
        hook=row["hook"],
        bullets=row["bullets"],
        why_it_matters=row.get("why_it_matters") or "",
        category=row.get("category") or "dev",
        tags=row["tags"],
        cover_file=row.get("cover_file"),
        summary_of_reading="Bài này đã có trong bản tin",
    )
    return payload, row["id"]


def make_cover(settings: Settings, draft_id: str, documents: list[LinkDocument], title: str, look: str, category: str):
    candidates = [url for document in documents for url in document.image_urls]
    try:
        image = first_image(candidates, settings.cover_min_width, fetch_public) or render_cover(title, look, category)
        return images.save_tmp_cover(settings, image, draft_id)
    except Exception:
        log.exception("ingest cover failed")
        return None


def write_summary(settings: Settings, post: str, documents: list[LinkDocument]) -> IngestSummary:
    with connect(settings.db_path) as connection:
        taste = settings_repo.taste_prompt(settings_repo.get_taste(connection))
        tags = vault_repo.all_tags(connection)[:KNOWN_TAGS]
    try:
        return edit(settings, taste, tags, post, documents)
    except (APIError, LlmOutputError) as exc:
        log.warning("ingest editor failed: %s: %s", type(exc).__name__, exc)
        raise IngestError("AI đang bận nên chưa tóm tắt được. Gửi lại sau ít phút.") from exc


def reading_text(material: Material, documents: list[LinkDocument]) -> str:
    parts = [f"{len(material.images)} ảnh"] if material.images else []
    if material.is_post and not material.images:
        parts.append("đoạn chữ đã dán")
    parts += [document.reading for document in documents]
    return f"Đã đọc {' và '.join(dict.fromkeys(parts))}"


def source_text(material: Material, main: LinkDocument | None) -> str:
    return (main.text if main else material.post)[:MAX_SOURCE_CHARS]


def link_list(documents: list[LinkDocument], urls: list[str]) -> list[IngestLink]:
    read = {compare_key(document.url): document for document in documents}
    links = [IngestLink(url=document.url, title=document.title[:300], kind=document.kind) for document in documents]
    unread = [url for url in urls if compare_key(url) not in read]
    return [*links, *(IngestLink(url=url, title=url, kind=link_kind(url)) for url in unread)][:20]


def build_preview(
    settings: Settings, draft_id: str, material: Material, main: LinkDocument | None, side: list[LinkDocument]
) -> DraftPayload:
    documents = [main, *side] if main else side
    summary = write_summary(settings, "" if main else material.post, documents)
    source = main.source if main else material.origin
    url = main.url if main else material.facebook_url
    return DraftPayload(
        kind=main.kind if main else "social_post",
        source=source[:80],
        url=url,
        canonical_url=canonical_url(url) if url else "",
        title=summary.title,
        hook=summary.hook,
        bullets=summary.bullets,
        why_it_matters=summary.why_it_matters,
        category=summary.category,
        tags=summary.tags,
        suggested_tags=summary.other_tags,
        links=link_list(side, material.page_urls[1:] if main else material.page_urls),
        images=material.images,
        cover_file=make_cover(settings, draft_id, documents, summary.title, source, summary.category),
        source_text=source_text(material, main),
        warnings=[*material.warnings, *(main.warnings if main else [])],
        summary_of_reading=reading_text(material, documents),
    )


def ingest_post(settings: Settings, draft_id: str, material: Material, progress: Progress) -> DraftPayload:
    if material.facebook_url and (duplicate := find_duplicate(settings, material.facebook_url)):
        return duplicate
    material = replace(material, page_urls=[url for url in material.page_urls if is_linkable(url)])
    if material.page_urls:
        progress("Đang đọc link trong bài…")
    side = read_side_links(material.page_urls[:MAX_LINKS], settings)
    progress("Đang tóm tắt…")
    return build_preview(settings, draft_id, material, None, side)


def ingest_page(
    settings: Settings, draft_id: str, material: Material, progress: Progress
) -> tuple[DraftPayload, int | None]:
    first, *others = material.page_urls
    if known := known_page(settings, first):
        return known
    main = read_link(first, settings, progress, True, settings.ingest_text_limit)
    if compare_key(main.url) != compare_key(first) and (known := known_page(settings, main.url)):
        return known
    side = read_side_links(others[: MAX_LINKS - 1], settings)
    progress("Đang tóm tắt…")
    return build_preview(settings, draft_id, material, main, side), None


def known_page(settings: Settings, url: str) -> tuple[DraftPayload, int | None] | None:
    if duplicate := find_duplicate(settings, url):
        return duplicate, None
    return find_published(settings, url)


def run_ingest(
    settings: Settings, draft_id: str, request: IngestRequest, progress: Progress
) -> tuple[DraftPayload, int | None]:
    material = gather(settings, request, progress)
    if material.is_post:
        return ingest_post(settings, draft_id, material, progress), None
    if material.page_urls:
        return ingest_page(settings, draft_id, material, progress)
    message = FACEBOOK_ONLY if material.facebook_url else NOTHING_TO_READ
    return DraftPayload(outcome="notice", message=message), None


def process_draft(settings: Settings, draft_id: str, request: IngestRequest, progress: Progress) -> ingest_repo.Draft:
    try:
        payload, item_id = run_ingest(settings, draft_id, request, progress)
        with connect(settings.db_path) as connection:
            ingest_repo.finish_draft(connection, draft_id, payload, item_id)
    except Exception as exc:
        known = isinstance(exc, IngestError)
        if not known:
            log.exception("ingest failed")
        with connect(settings.db_path) as connection:
            ingest_repo.fail_draft(connection, draft_id, str(exc) if known else "Có lỗi khi đọc. Thử gửi lại.")
    with connect(settings.db_path) as connection:
        draft = ingest_repo.get_draft(connection, draft_id)
    assert draft
    return draft
