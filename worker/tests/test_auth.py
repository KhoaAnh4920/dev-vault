from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.api import deps
from app.api.auth_routes import router as auth_router
from app.api.client_ip import client_address, client_key
from app.api.guard import SESSION_COOKIE, install_guard
from app.api.routes import router
from app.chat.routes import router as chat_router
from app.repo import auth_repo
from app.services import passwords
from app.services.login_limiter import MAX_FAILURES_GLOBAL, WINDOW_SECONDS, LoginLimiter, login_limiter
from tests.test_api import seed_edition

USERNAME = "reader"
PASSWORD = "a-long-test-password"
PERSONAL = {"vote", "vote_reason", "saved", "vault_id", "has_note", "vault_note"}
PRIVATE_CALLS = [
    ("GET", "/api/vault"),
    ("POST", "/api/vault"),
    ("POST", "/api/vault/notes"),
    ("DELETE", "/api/vault/1"),
    ("POST", "/api/chat"),
    ("GET", "/api/settings/taste"),
    ("PUT", "/api/settings/taste"),
    ("POST", "/api/items/1/feedback"),
    ("POST", "/api/runs/trigger"),
    ("POST", "/api/auth/logout-all"),
    ("GET", "/media/ingest/shot.png"),
    ("GET", "/media/covers/../ingest/shot.png"),
    ("GET", "/media/covers/..%2Fingest%2Fshot.png"),
    ("GET", "/openapi.json"),
    ("GET", "/api/some-future-route"),
]


@pytest.fixture
def guest(db, settings, monkeypatch) -> TestClient:
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    monkeypatch.setattr(login_limiter, "_failures", [])
    for folder in ("covers", "ingest"):
        (settings.media_dir / folder).mkdir(parents=True)
        (settings.media_dir / folder / "shot.png").write_bytes(b"png")
    auth_repo.replace_credentials(db, USERNAME, passwords.hash_password(PASSWORD))
    app = FastAPI()
    install_guard(app)
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(chat_router)
    app.mount("/media", StaticFiles(directory=settings.media_dir))
    return TestClient(app, base_url="https://testserver", client=("172.18.0.3", 50000))


def login(client: TestClient, password: str = PASSWORD, ip: str = "203.0.113.7"):
    return client.post(
        "/api/auth/login",
        json={"username": USERNAME, "password": password},
        headers={"x-forwarded-for": f"{ip}, 172.18.0.1"},
    )


def age_session(db, days: float) -> None:
    now = datetime.now(UTC)
    db.execute(
        "UPDATE auth_sessions SET last_used_at = ?, expires_at = ?",
        (auth_repo.stamp(now - timedelta(days=days)), auth_repo.stamp(now + timedelta(days=180 - days))),
    )


def session_row(db) -> tuple[str, str]:
    return tuple(db.execute("SELECT last_used_at, expires_at FROM auth_sessions").fetchone())


@pytest.mark.parametrize(("method", "path"), PRIVATE_CALLS)
def test_guest_is_denied_by_default(guest, method, path):
    assert guest.request(method, path).status_code == 401


def test_guest_reads_news_without_personal_fields(guest, settings):
    item_id = seed_edition(settings)
    hero = guest.get("/api/feed").json()["morning"]["hero"]
    detail = guest.get(f"/api/items/{item_id}").json()
    assert hero["id"] == item_id and detail["url"]
    assert not PERSONAL & hero.keys() and not PERSONAL & detail.keys()
    assert guest.get("/media/covers/shot.png").status_code == 200


def test_login_unlocks_private_data_and_logout_revokes(guest, settings):
    item_id = seed_edition(settings)
    response = login(guest)
    cookie = response.headers["set-cookie"]
    token = guest.cookies[SESSION_COOKIE]
    assert response.status_code == 200
    assert all(part in cookie for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert guest.get(f"/api/items/{item_id}").json().keys() >= PERSONAL
    assert guest.get("/api/vault").status_code == guest.get("/media/ingest/shot.png").status_code == 200
    assert guest.post("/api/auth/logout").status_code == 204
    guest.cookies.set(SESSION_COOKIE, token)
    assert guest.get("/api/vault").status_code == 401


def test_logout_all_revokes_every_device(guest, db):
    other = auth_repo.create_session(db, "phone")
    login(guest)
    assert guest.post("/api/auth/logout-all").status_code == 204
    assert auth_repo.find_session(db, other) is None


def test_session_renews_at_most_once_a_day(guest, db):
    login(guest)
    age_session(db, 0.9)
    before = session_row(db)
    assert SESSION_COOKIE in guest.get("/api/auth/me").headers["set-cookie"]
    assert session_row(db) == before
    age_session(db, 100)
    before = session_row(db)
    guest.get("/api/auth/me")
    renewed = session_row(db)
    assert datetime.fromisoformat(renewed[1]) - datetime.fromisoformat(before[1]) >= timedelta(days=99)
    guest.get("/api/auth/me")
    assert session_row(db) == renewed


def test_expired_session_is_guest(guest, db):
    login(guest)
    age_session(db, 181)
    assert guest.get("/api/auth/me").json() == {"authenticated": False}
    assert guest.get("/api/vault").status_code == 401


def test_failures_lock_only_the_offending_client(guest):
    assert [login(guest, "wrong").status_code for _ in range(6)] == [401] * 5 + [429]
    locked = login(guest)
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 0
    assert login(guest, ip="198.51.100.4").status_code == 200


def test_global_limit_spares_the_tailnet(guest):
    for index in range(MAX_FAILURES_GLOBAL):
        login_limiter.record_failure(f"client-{index}")
    assert login(guest).status_code == 429
    assert login(guest, ip="100.119.78.30").status_code == 200


def test_limit_expires_after_the_window():
    now = [0.0]
    limiter = LoginLimiter(clock=lambda: now[0])
    for _ in range(5):
        limiter.record_failure("a")
    assert limiter.retry_after("a", skip_global=False) == WINDOW_SECONDS
    now[0] = WINDOW_SECONDS + 1
    assert limiter.retry_after("a", skip_global=False) == 0


def test_cross_origin_writes_are_rejected(guest):
    login(guest)
    for site in ("same-site", "cross-site"):
        assert guest.post("/api/auth/logout-all", headers={"sec-fetch-site": site}).status_code == 403
    assert guest.post("/api/auth/logout-all", headers={"sec-fetch-site": "same-origin"}).status_code == 204


@pytest.mark.parametrize(
    ("forwarded", "peer", "expected"),
    [
        ("203.0.113.7, ::ffff:172.18.0.1", "172.18.0.3", "203.0.113.7"),
        ("1.1.1.1, 203.0.113.7, 172.18.0.1", "172.18.0.3", "203.0.113.7"),
        ("1.1.1.1", "203.0.113.9", "203.0.113.9"),
        ("100.119.78.30", "172.18.0.3", "100.119.78.30"),
        ("2001:db8:1:2:3::4", "172.18.0.3", "2001:db8:1:2::/64"),
        ("garbage", "172.18.0.3", "unknown"),
        ("", "172.18.0.3", "172.18.0.3"),
    ],
)
def test_client_ip_ignores_proxies_and_spoofed_hops(forwarded, peer, expected):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    request = Request({"type": "http", "headers": headers, "client": (peer, 1)})
    assert client_key(client_address(request)) == expected
