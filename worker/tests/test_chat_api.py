import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import APIConnectionError

from app.api import deps
from app.api.guard import SESSION_COOKIE, install_guard
from app.chat.agent import MAX_MODEL_CALLS
from app.chat.routes import chat_client, router
from app.ingest import images, service
from app.llm.openai_media import ScreenText
from app.repo import auth_repo, items_repo, runs_repo, vault_repo
from app.repo.items_repo import ItemContent
from tests.test_ingest_units import picture
from tests.test_repo import article


class FakeStream:
    def __init__(self, chunks: list[Any]) -> None:
        self._chunks = iter(chunks)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def __aiter__(self):
        return self

    async def __anext__(self):
        chunk = next(self._chunks, None)
        if chunk is None:
            raise StopAsyncIteration
        if isinstance(chunk, Exception):
            raise chunk
        return chunk


def chunk(content: str | None = None, calls: list[Any] | None = None, finish: str | None = None):
    delta = SimpleNamespace(content=content, tool_calls=calls)
    return SimpleNamespace(usage=None, choices=[SimpleNamespace(delta=delta, finish_reason=finish)])


def text(value: str) -> list[Any]:
    return [chunk(content=letter) for letter in value]


def call(name: str, index: int = 0, **arguments) -> list[Any]:
    raw = json.dumps(arguments)
    parts = [(f"call{index}", name, raw[:3]), (None, None, raw[3:])]
    return [
        chunk(calls=[SimpleNamespace(index=index, id=i, function=SimpleNamespace(name=n, arguments=a))])
        for i, n, a in parts
    ]


class FakeModel:
    def __init__(self) -> None:
        self.replies: list[list[Any]] = []
        self.requests: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **request):
        self.requests.append({**request, "messages": [dict(message) for message in request["messages"]]})
        return FakeStream(self.replies[min(len(self.requests), len(self.replies)) - 1])


@pytest.fixture
def model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def client(db, settings, monkeypatch, model) -> TestClient:
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    app = FastAPI()
    install_guard(app)
    app.include_router(router)
    app.dependency_overrides[chat_client] = lambda: model
    return TestClient(app, cookies={SESSION_COOKIE: auth_repo.create_session(db, "test")})


def seed(db, title: str, day: str, slot: str = "morning", category: str = "dev", score: int = 8, text: str = "") -> int:
    run_id = runs_repo.start_run(db, slot, day, "test")
    url = f"https://example.com/{title.replace(' ', '-')}"
    raw = article(url).model_copy(update={"title": title})
    item_id = items_repo.upsert_item(db, url, raw, "scored", run_id)
    db.execute(
        "UPDATE items SET status = 'selected', rank = 1, run_id = first_run_id, title_vi = ?, hook = 'hook', "
        "category = ?, score = ? WHERE id = ?",
        (title, category, score, item_id),
    )
    items_repo.save_content(db, item_id, ItemContent(text, "github_readme", ["hay"]))
    runs_repo.finish_run(db, run_id, "succeeded", {"selected": 1})
    return item_id


def ask(client, question: str = "hỏi", item_id: int | None = None):
    body = {
        "threadId": "t",
        "runId": "r",
        "messages": [{"role": "user", "content": question}],
        "forwardedProps": {"itemId": item_id},
    }
    response = client.post("/api/chat", json=body)
    lines = [line for line in response.text.split("\n\n") if line.startswith("data: ")]
    return response, [json.loads(line.removeprefix("data: ")) for line in lines]


def answer(events) -> str:
    return "".join(event["delta"] for event in events if event["type"] == "TEXT_MESSAGE_CONTENT")


def cards(events) -> list[dict]:
    return next((event["value"] for event in events if event.get("name") == "cards"), [])


def tool_results(model: FakeModel) -> list[str]:
    return [message["content"] for message in model.requests[-1]["messages"] if message["role"] == "tool"]


def test_answer_streams_with_unbuffered_headers(client, model):
    model.replies = [text("Chào bạn")]
    response, events = ask(client)
    assert response.headers["cache-control"] == "private, no-store, no-transform"
    assert response.headers["x-accel-buffering"] == "no"
    assert [events[0]["type"], events[-1]["type"], answer(events)] == ["RUN_STARTED", "RUN_FINISHED", "Chào bạn"]
    assert model.requests[0]["extra_body"] == {"thinking": {"type": "disabled"}}


def test_search_cites_only_known_refs(client, model, db):
    item_id = seed(db, "lazydocker quản lý Docker", "2026-12-20")
    model.replies = [
        call("search_items", query="docker"),
        text(f"Có lazydocker [[item:{item_id}]], cả [[item:999]] nữa"),
    ]
    _, events = ask(client)
    assert answer(events) == "Có lazydocker, cả nữa"
    assert [card["itemId"] for card in cards(events)] == [item_id]
    assert cards(events)[0]["place"] == "news"
    assert not any("results" in str(event) for event in events)


def test_open_item_never_becomes_a_card(client, model, db):
    item_id = seed(db, "knip dọn code", "2026-12-20")
    entry_id = vault_repo.save_item(db, items_repo.get_item(db, item_id))
    other = seed(db, "knip bản mới", "2026-12-21")
    reply = text(f"knip [[item:{item_id}]] [[vault:{entry_id}]] khác [[item:{other}]]")
    model.replies = [call("search_items", query="knip") + call("search_vault", index=1, query="knip"), reply]
    _, events = ask(client, item_id=item_id)
    assert [card["itemId"] for card in cards(events)] == [other]
    assert "knip dọn code" in model.requests[0]["messages"][0]["content"]


def test_loop_stops_after_the_last_model_call(client, model):
    model.replies = [call("search_items", query="x")]
    _, events = ask(client)
    assert len(model.requests) == MAX_MODEL_CALLS
    assert [request["tool_choice"] for request in model.requests] == ["auto", "auto", "auto", "none"]
    assert events[-2]["type"] == "RUN_ERROR" or events[-1]["type"] == "RUN_ERROR"


def test_every_tool_call_gets_an_answer(client, model):
    calls = [part for index in range(5) for part in call("search_vault", index=index)]
    model.replies = [calls, text("xong")]
    ask(client)
    assert len(tool_results(model)) == 5 and "too many" in tool_results(model)[-1]


def test_bad_arguments_go_back_to_the_model(client, model):
    model.replies = [call("search_items", category="cooking"), text("ok")]
    _, events = ask(client)
    assert tool_results(model)[0].startswith("error: category") and events[-1]["type"] == "RUN_FINISHED"


def test_model_failure_becomes_run_error(client, model):
    failure = APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    model.replies = [[*text("một nửa"), failure]]
    _, events = ask(client)
    assert answer(events) == "một nửa" and events[-1]["type"] == "RUN_ERROR"


def test_reading_budget_depends_on_document_count(client, model, db):
    ids = [seed(db, f"bài {index}", "2026-12-20", text="x" * 30000) for index in range(3)]
    model.replies = [call("get_item_content", item_id=ids[0]), text("ok")]
    ask(client)
    assert len(tool_results(model)[0]) > 19000
    model.requests.clear()
    model.replies = [*(call("get_item_content", item_id=item_id) for item_id in ids), text("ok")]
    ask(client)
    assert [7000 < len(result) <= 8100 for result in tool_results(model)] == [True] * 3


def found(model: FakeModel) -> list[str]:
    return [result["title"] for result in json.loads(tool_results(model)[0])["results"]]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({}, ["Bảo mật npm", "Đồ chơi CLI", "Docker cũ"]),
        ({"query": None, "category": "security"}, ["Bảo mật npm"]),
        ({"lane": "toys"}, ["Đồ chơi CLI"]),
        ({"query": "bao mat"}, ["Bảo mật npm"]),
        ({"query": "do choi khongco"}, ["Đồ chơi CLI"]),
        ({"query": "!!!", "lane": "toys"}, ["Đồ chơi CLI"]),
        ({"query": "docker", "days": 1}, []),
    ],
)
def test_item_search_filters(client, model, db, arguments, expected):
    seed(db, "Docker cũ", "2020-01-01", score=10)
    seed(db, "Đồ chơi CLI", "2026-12-20", slot="evening", category="tools", score=7)
    seed(db, "Bảo mật npm", "2026-12-20", category="security", score=9)
    model.replies = [call("search_items", **arguments), text("ok")]
    ask(client)
    assert found(model) == expected


def test_vault_search_orders_by_saved_date_and_reads_notes(client, model, db):
    first, second = seed(db, "Cũ", "2026-12-20"), seed(db, "Mới", "2026-12-20")
    vault_repo.save_item(db, items_repo.get_item(db, first), "nhớ thử trên mini PC")
    vault_repo.save_item(db, items_repo.get_item(db, second))
    db.execute("UPDATE vault_entries SET created_at = '2020-01-01T00:00:00+00:00' WHERE item_id = ?", (first,))
    model.replies = [call("search_vault"), text("ok")]
    ask(client)
    assert found(model) == ["Mới", "Cũ"]
    model.requests.clear()
    model.replies = [call("search_vault", query="mini pc"), text("ok")]
    ask(client)
    assert found(model) == ["Cũ"]


def test_question_limits(client):
    assert ask(client, "x" * 20001)[0].status_code == 422
    assert ask(client, "   ")[0].status_code == 422


def test_images_are_read_into_the_question(client, model, settings, monkeypatch):
    ready = settings.model_copy(update={"openai_api_key": "test"})
    monkeypatch.setattr(deps, "get_settings", lambda: ready)
    monkeypatch.setattr(service, "read_screens", lambda *_: ScreenText(text="TypeError ở dòng 12"))
    image_id = images.store_upload(ready, picture()).id
    model.replies = [text("Lỗi do biến undefined")]
    body = {
        "threadId": "t",
        "runId": "r",
        "messages": [{"role": "user", "content": "lỗi gì đây"}],
        "forwardedProps": {"imageIds": [image_id]},
    }
    response = client.post("/api/chat", json=body)
    assert "image_text" in response.text and "RUN_FINISHED" in response.text
    assert "TypeError ở dòng 12" in model.requests[0]["messages"][-1]["content"]
    body["forwardedProps"] = {"imageIds": ["0" * 32]}
    assert "RUN_ERROR" in client.post("/api/chat", json=body).text
