import json
import threading

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from app.api import deps
from app.api.guard import SESSION_COOKIE, install_guard
from app.api.routes import router as api_router
from app.chat.tools import Toolbox
from app.ingest import images, service
from app.ingest.editor import IngestSummary
from app.ingest.models import IngestError
from app.ingest.reader import LinkDocument
from app.ingest.routes import MAX_UPLOAD_BYTES
from app.ingest.routes import router as ingest_router
from app.llm.openai_media import ScreenText
from app.repo import auth_repo, ingest_repo, items_repo
from tests.test_api import seed_edition
from tests.test_ingest_units import picture

REPO = "https://github.com/jesseduffield/lazygit"
FACEBOOK = "https://www.facebook.com/groups/1/posts/2"
POST = "Anh em dùng git trong terminal thử lazygit đi, rebase với xử lý conflict nhanh hơn hẳn. " * 4
SUMMARY = IngestSummary(
    title="lazygit: rebase trong terminal",
    hook="Giao diện terminal cho git.",
    bullets=["Cài: `brew install lazygit`", "Chạy tốt qua SSH"],
    why_it_matters="Mở lại khi cần rebase.",
    category="tools",
    tags=["git", "cli"],
    other_tags=["terminal"],
)


class FakeWorld:
    def __init__(self) -> None:
        self.edits: list[tuple[str, list[LinkDocument]]] = []
        self.read: list[str] = []
        self.screens = ScreenText(platform="Facebook", text="Chữ đọc từ ảnh", urls=["github.com/jesseduffield/lazygit"])
        self.gate: threading.Event | None = None

    def edit(self, _settings, _taste, _tags, post, documents):
        if self.gate:
            self.gate.wait(5)
        self.edits.append((post, documents))
        return SUMMARY

    def read_link(self, url, *_):
        self.read.append(url)
        if "broken" in url:
            raise IngestError("Không mở được trang này.")
        kind = "repo" if "github.com" in url else "article"
        return LinkDocument(url=url, kind=kind, title="Tên bài", source="Nguồn", text="Nội dung gốc", reading="README")


@pytest.fixture
def world(monkeypatch) -> FakeWorld:
    fake = FakeWorld()
    monkeypatch.setattr(service, "edit", fake.edit)
    monkeypatch.setattr(service, "read_link", fake.read_link)
    monkeypatch.setattr(service, "read_side_links", lambda urls, _: [fake.read_link(url) for url in urls])
    monkeypatch.setattr(service, "read_screens", lambda *_: fake.screens)
    monkeypatch.setattr(service, "first_image", lambda *_: None)
    return fake


@pytest.fixture
def app(db, settings, monkeypatch) -> FastAPI:
    ready = settings.model_copy(update={"openai_api_key": "test"})
    monkeypatch.setattr(deps, "get_settings", lambda: ready)
    ready.ingest_tmp_dir.mkdir(parents=True)
    app = FastAPI()
    install_guard(app)
    app.include_router(api_router)
    app.include_router(ingest_router)
    app.mount("/media", StaticFiles(directory=ready.media_dir))
    return app


@pytest.fixture
def client(app, db, world) -> TestClient:
    return TestClient(app, cookies={SESSION_COOKIE: auth_repo.create_session(db, "test")})


def upload(client, data: bytes | None = None, kind: str = "image/png"):
    return client.post("/api/ingest/images", content=data or picture(), headers={"content-type": kind})


def ingest(client, text: str = "", image_ids: list[str] | None = None) -> list[dict]:
    body = {"threadId": "t", "runId": "r", "text": text, "imageIds": image_ids or []}
    response = client.post("/api/ingest", json=body)
    assert response.status_code == 200, response.text
    return [
        json.loads(part.removeprefix("data: ")) for part in response.text.split("\n\n") if part.startswith("data: ")
    ]


def custom(events, name: str) -> dict | None:
    return next((event["value"] for event in events if event.get("name") == name), None)


def preview(client, text: str = "", image_ids: list[str] | None = None) -> dict:
    found = custom(ingest(client, text, image_ids), "ingest_preview")
    assert found
    return found


def save(client, draft: dict, **changes):
    body = {"title": draft["title"], "tags": draft["tags"], "note": "", **changes}
    return client.post(f"/api/ingest/drafts/{draft['draftId']}/save", json=body)


def test_guest_cannot_touch_ingest(app, client, settings):
    guest = TestClient(app)
    url = upload(client).json()["url"]
    calls = [("GET", url), ("HEAD", url), ("GET", url.replace("/ingest/", "/covers/..%2Fingest/"))]
    calls += [("POST", "/api/ingest/images"), ("POST", "/api/ingest"), ("GET", f"/api/ingest/drafts/{'a' * 32}")]
    calls += [("POST", f"/api/ingest/drafts/{'a' * 32}/save"), ("GET", "/api/vault/1")]
    assert {guest.request(method, path).status_code for method, path in calls} == {401}
    assert client.get(url).status_code == 200 and "no-store" in client.get(url).headers["cache-control"]


def test_upload_errors(client):
    assert upload(client, kind="image/heic").status_code == 415
    assert upload(client, b"broken").status_code == 422
    assert upload(client, b"x" * (MAX_UPLOAD_BYTES + 1)).status_code == 413


def test_facebook_post_with_images(client, world, settings):
    ids = [upload(client).json()["id"] for _ in range(2)]
    events = ingest(client, f"Lưu giúp mình {FACEBOOK}", ids)
    draft = custom(events, "ingest_preview")
    assert [events[0]["type"], events[1]["name"], events[-1]["type"]] == ["RUN_STARTED", "ingest_draft", "RUN_FINISHED"]
    assert (draft["kind"], draft["source"], draft["url"]) == ("social_post", "Facebook", FACEBOOK)
    assert draft["links"][0]["url"] == REPO and world.read == [REPO]
    assert draft["suggestedTags"] == ["terminal"] and "Chữ đọc từ ảnh" in world.edits[0][0]
    assert draft["coverUrl"].startswith("/media/ingest/tmp/") and client.get(draft["coverUrl"]).status_code == 200


def test_save_undo_save_keeps_tmp_and_cleans_media(client, settings, db):
    draft = preview(client, image_ids=[upload(client).json()["id"]])
    entry = save(client, draft, title="Tiêu đề đã sửa", tags=["git", "của tôi"], note="thử ngay").json()
    assert save(client, draft).json()["id"] == entry["id"]
    detail = client.get(f"/api/vault/{entry['id']}").json()
    assert (detail["title"], detail["note"], set(detail["tags"])) == ("Tiêu đề đã sửa", "thử ngay", {"git", "của tôi"})
    assert "Chữ đọc từ ảnh" in detail["source_text"] and "/covers/" not in detail["cover_url"]
    image = detail["images"][0]["url"]
    assert client.get(image).status_code == client.get(detail["cover_url"]).status_code == 200
    assert client.delete(f"/api/vault/{entry['id']}").status_code == 204
    assert client.get(image).status_code == 404 and client.get(draft["images"][0]["url"]).status_code == 200
    assert [path.name for path in settings.ingest_dir.iterdir()] == ["tmp"]
    again = save(client, draft).json()
    assert client.get(client.get(f"/api/vault/{again['id']}").json()["images"][0]["url"]).status_code == 200


def test_saved_post_is_found_without_diacritics(client):
    entry = save(client, preview(client, POST), note="ghi chú riêng").json()
    for query in ("xu ly conflict", "ghi chu rieng", "brew install", "rebase"):
        found = client.get("/api/vault", params={"q": query}).json()["entries"]
        assert [row["id"] for row in found] == [entry["id"]], query


def test_bare_facebook_link_asks_for_content(client, world):
    events = ingest(client, FACEBOOK)
    text = "".join(event.get("delta", "") for event in events)
    assert "Facebook" in text and events[-1]["type"] == "RUN_FINISHED"
    assert not world.edits and not world.read


def test_duplicate_url_skips_the_editor(client, world):
    entry = save(client, preview(client, REPO)).json()
    world.edits.clear()
    events = ingest(client, "https://www.github.com/JesseDuffield/LazyGit/tree/main?utm_source=x")
    duplicate = custom(events, "ingest_duplicate")
    assert duplicate["duplicateId"] == entry["id"] and not world.edits


def test_second_draft_of_the_same_url_conflicts(client):
    first, second = preview(client, REPO), preview(client, REPO)
    entry = save(client, first).json()
    conflict = save(client, second)
    assert (conflict.status_code, conflict.json()["detail"]) == (409, {"reason": "duplicate", "vault_id": entry["id"]})


def test_published_item_is_reused(client, world, settings):
    item_id = seed_edition(settings)
    draft = preview(client, "https://example.com/post?utm_source=fb")
    assert not world.edits and draft["title"] == "Đường dẫn bảo mật cho Postgres"
    entry = save(client, draft, note="đọc lại").json()
    assert entry["item_id"] == item_id
    assert client.get(f"/api/items/{item_id}").json()["vault_id"] == entry["id"]
    detail = client.get(f"/api/vault/{entry['id']}").json()
    assert detail["bullets"] == ["Tạo role riêng", "Tắt trust auth"] and detail["images"] == []


def test_news_save_adopts_an_ingested_entry(client, settings):
    entry = save(client, preview(client, "https://example.com/post")).json()
    item_id = seed_edition(settings)
    assert client.post("/api/vault", json={"item_id": item_id}).json()["id"] == entry["id"]


def test_old_vault_entry_renders_with_original_content(client, settings, db):
    item_id = seed_edition(settings)
    items_repo.save_content(db, item_id, items_repo.ItemContent("Toàn văn", "trafilatura", []))
    entry = client.post("/api/vault", json={"item_id": item_id}).json()
    detail = client.get(f"/api/vault/{entry['id']}").json()
    assert (detail["source_text"], detail["original_title"]) == ("Toàn văn", "Bảo mật Postgres")
    assert detail["why_it_matters"] and client.get("/api/vault/999").status_code == 404


def test_failed_page_reports_a_clear_error(client):
    events = ingest(client, "https://broken.dev/x")
    assert events[-1] == {"type": "RUN_ERROR", "message": "Không mở được trang này.", "code": "ingest"}
    draft_id = custom(events, "ingest_draft")["draftId"]
    recovered = client.get(f"/api/ingest/drafts/{draft_id}").json()
    assert (recovered["status"], recovered["error"]) == ("failed", "Không mở được trang này.")
    assert client.post(f"/api/ingest/drafts/{draft_id}/save", json={"title": "x"}).status_code == 409


def test_expired_uploads_and_drafts(client, settings):
    assert ingest(client, image_ids=["b" * 32])[-1]["type"] == "RUN_ERROR"
    assert client.get(f"/api/ingest/drafts/{'b' * 32}").status_code == 410
    draft = preview(client, image_ids=[upload(client).json()["id"]])
    for path in settings.ingest_tmp_dir.iterdir():
        path.unlink()
    assert save(client, draft).status_code == 410
    assert [path.name for path in settings.ingest_dir.iterdir()] == ["tmp"]


def test_request_limits(client):
    body = {"threadId": "t", "runId": "r"}
    assert client.post("/api/ingest", json=body).status_code == 422
    assert client.post("/api/ingest", json={**body, "imageIds": ["a" * 32] * 7}).status_code == 422
    assert client.post("/api/ingest", json={**body, "imageIds": ["../../etc"]}).status_code == 422
    assert client.post("/api/ingest", json={**body, "text": "x" * 20001}).status_code == 422


def test_run_finishes_after_the_client_disconnects(client, world, db, settings):
    world.gate = threading.Event()
    draft_id = images.new_media_id()
    ingest_repo.create_draft(db, draft_id)
    request = service.IngestRequest(text=REPO)
    thread = threading.Thread(target=service.process_draft, args=(settings, draft_id, request, lambda _: None))
    thread.start()
    assert client.get(f"/api/ingest/drafts/{draft_id}").json()["status"] == "running"
    world.gate.set()
    thread.join(5)
    assert client.get(f"/api/ingest/drafts/{draft_id}").json()["status"] == "ready"


def test_chat_reads_saved_entry(client, settings):
    entry = save(client, preview(client, POST), note="ghi chú").json()
    outcome = Toolbox(settings).run("get_vault_content", json.dumps({"vault_id": entry["id"]}))
    assert "rebase với xử lý conflict" in outcome.payload["text"] and "ghi chú" in outcome.payload["text"]
    assert outcome.payload["ref"] == f"vault:{entry['id']}"
