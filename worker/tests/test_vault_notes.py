from app.repo import vault_repo
from tests.test_api import client, seed_edition

__all__ = ["client"]


def note(client, item_id: int, text: str, heading: str = "Phân tích sâu"):
    return client.post("/api/vault/notes", json={"item_id": item_id, "heading": heading, "text": text})


def test_note_saves_article_that_is_not_in_vault(client, settings):
    item_id = seed_edition(settings)
    entry = note(client, item_id, "Câu trả lời").json()
    detail = client.get(f"/api/items/{item_id}").json()
    assert (detail["vault_id"], detail["has_note"], detail["vault_note"]) == (entry["id"], True, entry["note"])
    assert entry["note"].startswith("Hỏi AI · ") and entry["note"].endswith("· Phân tích sâu\n\nCâu trả lời")


def test_note_is_appended_and_never_duplicated(client, settings):
    item_id = seed_edition(settings)
    client.post("/api/vault", json={"item_id": item_id, "note": "ghi chú tay"})
    note(client, item_id, "Lần một")
    note(client, item_id, "Lần hai")
    text = note(client, item_id, "Lần một").json()["note"]
    assert text.startswith("ghi chú tay" + vault_repo.NOTE_SEPARATOR)
    assert text.count(vault_repo.NOTE_SEPARATOR) == 2 and text.count("Lần một") == 1


def test_saving_without_note_keeps_existing_note(client, settings):
    item_id = seed_edition(settings)
    client.post("/api/vault", json={"item_id": item_id, "note": "giữ lại"})
    assert client.post("/api/vault", json={"item_id": item_id}).json()["note"] == "giữ lại"
    assert client.post("/api/vault", json={"item_id": item_id, "note": "  "}).json()["note"] == "giữ lại"


def test_note_for_unknown_item_is_404(client):
    assert note(client, 999, "x").status_code == 404
