import io
import os
import socket
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.db import migrate as migrations
from app.db.connect import connect
from app.ingest import images
from app.ingest.links import compare_key, find_urls, is_facebook, is_linkable, link_kind, without_urls
from app.ingest.models import StoredImage
from app.ingest.sweep import sweep_ingest
from app.repo import ingest_repo, items_repo, vault_repo
from app.sources import public_http, youtube_video
from app.sources.youtube_video import Segment, YoutubeVideo, fetch_youtube_video
from tests.test_published import publish

VIDEO = "https://youtu.be/abcdefghijk?si=xyz"


def picture(size=(300, 200), kind="PNG", **options) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, kind, **options)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Xem https://blog.dev/a?utm_source=fb&x=1#top.", ["https://blog.dev/a?x=1"]),
        ("repo: github.com/jesseduffield/lazygit, hay lắm", ["https://github.com/jesseduffield/lazygit"]),
        ("(https://en.wikipedia.org/wiki/Foo_(bar))", ["https://en.wikipedia.org/wiki/Foo_(bar)"]),
        ("https://github.com/a/b/tree/main/docs và https://github.com/a/b", ["https://github.com/a/b"]),
        ("https://github.com/features/actions", ["https://github.com/features/actions"]),
        ("https://l.facebook.com/l.php?u=https%3A%2F%2Fgithub.com%2Fa%2Fb&h=1", ["https://github.com/a/b"]),
        (VIDEO, ["https://www.youtube.com/watch?v=abcdefghijk"]),
        ("github.com/abc/very-lo... rồi https://a.dev/b…", []),
        ("sửa package.json, README.md, src/app.ts và node.js, mail a@b.com/x", []),
        ("https://http://x", []),
    ],
)
def test_find_urls(text, expected):
    assert find_urls(text) == expected


def test_link_helpers():
    assert is_facebook("https://m.facebook.com/story.php") and is_facebook("https://fb.watch/x")
    assert not is_facebook("https://notfacebook.com/x")
    assert [link_kind(u) for u in ("https://github.com/a/b", find_urls(VIDEO)[0], "https://a.dev/x")] == [
        "repo",
        "video",
        "article",
    ]
    assert link_kind("https://github.com/features/actions") == "article"
    assert compare_key("https://www.GitHub.com/A/B/") == compare_key("https://github.com/a/b")
    assert [is_linkable(u) for u in ("http://127.0.0.1:8471/x", "https://ghcr.io/a/b:1", "https://a.dev/x")] == [
        False,
        False,
        True,
    ]
    assert without_urls("đọc https://a.dev/x nhé") == "đọc nhé"


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "100.64.1.2", "169.254.169.254", "::1", "172.18.0.2"])
def test_private_addresses_are_blocked(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: [(0, 0, 0, "", (address, 80))])
    with pytest.raises(httpx.ConnectError, match="not a public address"):
        public_http.fetch_page("http://innocent.example/", 1000)


def test_redirect_to_private_address_is_blocked(monkeypatch):
    class Stream(public_http.httpcore.MockStream):
        pass

    def resolve(host, *_, **__):
        return [(0, 0, 0, "", ("93.184.216.34" if host == "ok.example" else "127.0.0.1", 80))]

    reply = [b"HTTP/1.1 302 Found\r\nLocation: http://inner.example/admin\r\nContent-Length: 0\r\n\r\n"]
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(public_http.httpcore.SyncBackend, "connect_tcp", lambda *_, **__: Stream(reply))
    with pytest.raises(httpx.ConnectError, match="inner.example is not a public address"):
        public_http.fetch_page("http://ok.example/", 1000)


def test_upload_is_resized_and_rotated(settings):
    exif = Image.Exif()
    exif[0x0112] = 6
    stored = images.store_upload(settings, picture((4000, 3000), "JPEG", exif=exif))
    assert (stored.width, stored.height) == (1500, 2000)
    with Image.open(settings.ingest_tmp_dir / f"{stored.id}.webp") as saved:
        assert saved.format == "WEBP" and not saved.getexif()


def test_long_screenshot_keeps_readable_width(settings):
    stored = images.store_upload(settings, picture((1080, 6000)))
    assert (stored.width, stored.height) == (1080, 6000)
    tops = images.slice_tops(6000)
    assert tops[0] == 0 and tops[-1] + images.MAX_SIDE == 6000
    overlaps = [before + images.MAX_SIDE - after for before, after in zip(tops, tops[1:], strict=False)]
    assert min(overlaps) >= 120
    slices, truncated = images.read_slices(settings, [stored])
    assert len(slices) == len(tops) and not truncated


def test_slice_budget_is_shared_between_images():
    long = [StoredImage(id=str(i), width=1000, height=16000) for i in range(3)]
    plan, truncated = images.plan_slices(long)
    assert truncated and len(plan) == images.MAX_SLICES and plan == sorted(plan)
    assert [sum(1 for index, _ in plan if index == i) for i in range(3)] == [4, 4, 4]


@pytest.mark.parametrize("data", [b"not an image", picture(kind="GIF"), picture()[:60]])
def test_bad_uploads_are_rejected(settings, data):
    with pytest.raises(images.InvalidImage):
        images.store_upload(settings, data)


def test_sweep_removes_only_stale_tmp_files_and_drafts(db, settings):
    old, new = (images.store_upload(settings, picture()) for _ in range(2))
    kept = settings.ingest_dir / ("a" * 32) / "1.webp"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"x")
    past = time.time() - 25 * 3600
    for path in (images.tmp_path(settings, old.id), kept):
        os.utime(path, (past, past))
    ingest_repo.create_draft(db, "old")
    ingest_repo.create_draft(db, "new")
    stamp = (datetime.now(UTC) - timedelta(hours=25)).isoformat(timespec="seconds")
    db.execute("UPDATE ingest_drafts SET created_at = ? WHERE id = 'old'", (stamp,))
    assert sweep_ingest(settings) == (1, 1)
    assert images.tmp_path(settings, new.id).exists() and kept.exists()
    assert ingest_repo.get_draft(db, "new") and not ingest_repo.get_draft(db, "old")


@pytest.fixture
def video(monkeypatch):
    base = YoutubeVideo(video_id="abcdefghijk", url="u", title="Tiêu đề", duration=600, description="mô tả")
    monkeypatch.setattr(youtube_video, "fetch_metadata", lambda _: base)
    monkeypatch.setattr(youtube_video, "fetch_captions", lambda _: ([], ""))
    monkeypatch.setattr(youtube_video, "download_audio", lambda _, folder: folder / "audio.m4a")
    return base


def test_youtube_prefers_captions(video, monkeypatch):
    monkeypatch.setattr(youtube_video, "fetch_captions", lambda _: ([Segment(1.5, "xin"), Segment(3, "chào")], "vi"))
    found = fetch_youtube_video(VIDEO, lambda _: pytest.fail("must not transcribe"))
    assert (found.transcript_source, found.transcript, found.segments[0].start) == ("captions", "xin chào", 1.5)


def test_youtube_falls_back_to_speech(video):
    steps = []
    found = fetch_youtube_video(VIDEO, lambda path: f"nghe {path.name}", steps.append)
    assert (found.transcript_source, found.transcript, len(steps)) == ("stt", "nghe audio.m4a", 1)


def test_youtube_without_any_transcript(video, monkeypatch):
    def broken(*_):
        raise RuntimeError("blocked")

    assert fetch_youtube_video(VIDEO, None).transcript_source == "none"
    assert fetch_youtube_video(VIDEO, broken).transcript_source == "none"
    long = youtube_video.replace(video, duration=youtube_video.MAX_STT_SECONDS + 1)
    monkeypatch.setattr(youtube_video, "fetch_metadata", lambda _: long)
    assert fetch_youtube_video(VIDEO, lambda _: pytest.fail("too long")).transcript_source == "none"


def test_migration_keeps_vault_and_fills_canonical_url(tmp_path: Path, monkeypatch):
    path, files = tmp_path / "old.db", migrations.migration_files()
    monkeypatch.setattr(migrations, "migration_files", lambda: files[:3])
    assert migrations.migrate(path) == 3
    with connect(path) as connection:
        (item_id,) = publish(connection, "2026-12-20", "morning", ["ai"])
        connection.execute(
            "INSERT INTO vault_entries (item_id, url, title, note, created_at) VALUES (?, 'u', 'Bảo mật', 'n', 'x')",
            (item_id,),
        )
        connection.execute("INSERT INTO vault_entries (url, title, created_at) VALUES ('https://a.dev/x', 'b', 'x')")
    monkeypatch.setattr(migrations, "migration_files", lambda: files)
    assert migrations.migrate(path) == files[-1][0]
    with connect(path) as connection:
        item = items_repo.get_stored_item(connection, item_id)
        assert vault_repo.find_by_url(connection, item["canonical_url"])["note"] == "n"
        assert vault_repo.find_by_url(connection, "https://a.dev/x")
        assert len(vault_repo.search(connection, "bao mat", "", None)[0]) == 1
