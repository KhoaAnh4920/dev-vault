import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.api.auth_routes import router as auth_router
from app.api.guard import SESSION_COOKIE, install_guard
from app.api.routes import router
from app.config import Settings
from app.db.connect import connect
from app.repo import auth_repo, runs_repo
from tests.test_repo import selected_item


@pytest.fixture
def client(db, settings: Settings, monkeypatch) -> TestClient:
    from fastapi import FastAPI

    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    app = FastAPI()
    install_guard(app)
    app.include_router(router)
    app.include_router(auth_router)
    return TestClient(app, cookies={SESSION_COOKIE: auth_repo.create_session(db, "test")})


def seed_edition(settings: Settings, slot: str = "morning") -> int:
    with connect(settings.db_path) as connection:
        run_id = runs_repo.start_run(connection, slot, "2026-12-20", "test")
        item_id = selected_item(connection, run_id)
        runs_repo.finish_run(connection, run_id, "succeeded", {"selected": 1})
    return item_id


def test_feed_returns_both_slots(client, settings):
    item_id = seed_edition(settings)
    feed = client.get("/api/feed").json()
    assert feed["evening"] is None
    assert feed["morning"]["hero"]["id"] == item_id and feed["morning"]["rail"] == []


def test_feedback_and_vault_roundtrip(client, settings):
    item_id = seed_edition(settings)
    assert client.post(f"/api/items/{item_id}/feedback", json={"vote": "skip", "reason": "too_thin"}).status_code == 204
    entry = client.post("/api/vault", json={"item_id": item_id, "note": "đọc lại"}).json()
    detail = client.get(f"/api/items/{item_id}").json()
    assert (detail["vote"], detail["vote_reason"], detail["vault_id"]) == ("skip", "too_thin", entry["id"])
    assert client.get("/api/vault", params={"q": "doc lai"}).json()["entries"][0]["id"] == entry["id"]
    assert client.delete(f"/api/vault/{entry['id']}").status_code == 204
    assert client.get(f"/api/items/{item_id}").json()["saved"] is False


def test_invalid_feedback_reason_is_rejected(client, settings):
    item_id = seed_edition(settings)
    assert client.post(f"/api/items/{item_id}/feedback", json={"vote": "skip", "reason": "boring"}).status_code == 422


def test_unknown_item_is_404(client):
    assert client.get("/api/items/999").status_code == 404
