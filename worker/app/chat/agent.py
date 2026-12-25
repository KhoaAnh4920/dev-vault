import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from ag_ui.core import (
    BaseEvent,
    CustomEvent,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from openai import APIError, AsyncOpenAI
from starlette.concurrency import run_in_threadpool

from app.chat.citations import CitationFilter
from app.chat.documents import ToolPayloads
from app.chat.history import recent_history
from app.chat.schemas import ChatIn, ForwardedProps
from app.chat.tools import RUNNING, TOOLS, Toolbox
from app.config import Settings
from app.db.connect import connect
from app.ingest.models import IngestError
from app.ingest.service import read_uploads, seen_text
from app.llm.client import cached_tokens
from app.llm.prompts import load_prompt
from app.repo import chat_repo

log = logging.getLogger(__name__)
MAX_MODEL_CALLS = 4
MAX_TOOLS_PER_CALL = 3
MAX_TOKENS = 2000
TEMPERATURE = 0.4
MAX_IMAGE_TEXT = 20000
MAX_KEPT_IMAGE_TEXT = 3000
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


@dataclass
class ToolCall:
    id: str = ""
    name: str = ""
    arguments: str = ""


@dataclass
class ModelReply:
    message_id: str = field(default_factory=lambda: uuid4().hex)
    text: str = ""
    calls: dict[int, ToolCall] = field(default_factory=dict)
    finish_reason: str = ""


def status(text: str) -> CustomEvent:
    return CustomEvent(name="status", value=text)


def read_images(settings: Settings, image_ids: list[str]) -> str:
    return seen_text(read_uploads(settings, image_ids, lambda _: None)[1])[:MAX_IMAGE_TEXT]


def open_item_context(settings: Settings, item_id: int | None) -> str:
    if item_id is None:
        return ""
    with connect(settings.db_path) as connection:
        item = chat_repo.item_document(connection, item_id)
    if not item:
        return ""
    title = item.get("title_vi") or item["title"]
    data = {"item_id": item_id, "title": title, "source": item["source"], "kind": item["kind"], "hook": item["hook"]}
    return f'\nBài đang mở ("bài này" là bài này): {json.dumps(data, ensure_ascii=False)}'


def system_prompt(settings: Settings, props: ForwardedProps) -> str:
    now = datetime.now(ZoneInfo(settings.timezone))
    context = open_item_context(settings, props.item_id)
    if props.cited:
        cited = [{"item_id": ref.item_id, "title": ref.title} for ref in props.cited]
        context += f"\nBài đã dẫn ở các câu trả lời trước: {json.dumps(cited, ensure_ascii=False)}"
    today = f"{WEEKDAYS[now.weekday()]}, {now:%d/%m/%Y}"
    return load_prompt("chat").replace("{today}", today).replace("{context}", context)


class ChatAgent:
    def __init__(self, settings: Settings, client: AsyncOpenAI, chat: ChatIn) -> None:
        self._settings = settings
        self._client = client
        self._chat = chat
        self._toolbox = Toolbox(settings)
        self._payloads = ToolPayloads()
        self._citations = CitationFilter()
        self._messages: list[dict[str, Any]] = []
        self._done: list[str] = []
        self._tokens = [0, 0, 0]
        self._calls = 0

    async def run(self) -> AsyncIterator[BaseEvent]:
        started = time.monotonic()
        ids = {"thread_id": self._chat.thread_id, "run_id": self._chat.run_id}
        yield RunStartedEvent(**ids)
        try:
            async for event in self._converse():
                yield event
        except IngestError as exc:
            yield RunErrorEvent(message=str(exc), code="images")
            return
        except APIError as exc:
            log.warning("chat model failed: %s: %s", type(exc).__name__, exc)
            yield RunErrorEvent(message="AI đang bận hoặc mất kết nối. Thử hỏi lại.", code="model")
            return
        finally:
            seconds = time.monotonic() - started
            log.info("chat run: %s calls, prompt/cached/completion %s, %.1fs", self._calls, self._tokens, seconds)
        yield RunFinishedEvent(**ids)

    async def _converse(self) -> AsyncIterator[BaseEvent]:
        props = self._chat.forwarded_props
        prompt = await run_in_threadpool(system_prompt, self._settings, props)
        self._messages = [{"role": "system", "content": prompt}, *recent_history(self._chat.messages)]
        if props.image_ids:
            yield status(f"Đang đọc chữ trong {len(props.image_ids)} ảnh…")
            seen = await run_in_threadpool(read_images, self._settings, props.image_ids)
            self._messages[-1]["content"] += f"\n\nChữ trong ảnh người dùng gửi kèm:\n{seen}"
            self._done.append(f"Đã đọc {len(props.image_ids)} ảnh")
            yield CustomEvent(name="image_text", value=seen[:MAX_KEPT_IMAGE_TEXT])
            yield status(self._done[0])
        reply = ModelReply()
        for turn in range(MAX_MODEL_CALLS):
            reply = ModelReply()
            async for event in self._ask_model(reply, final=turn == MAX_MODEL_CALLS - 1):
                yield event
            if not reply.calls:
                break
            async for event in self._use_tools(reply):
                yield event
        if not reply.text.strip():
            yield RunErrorEvent(message="AI chưa trả lời được câu này. Thử hỏi lại.", code="empty")
            return
        if reply.finish_reason == "length":
            yield status("Câu trả lời dài quá nên bị cắt bớt")
        cards = self._toolbox.cards_for(self._citations.refs, props.item_id)
        if cards:
            yield CustomEvent(name="cards", value=[card.model_dump(by_alias=True) for card in cards])

    async def _ask_model(self, reply: ModelReply, final: bool) -> AsyncIterator[BaseEvent]:
        self._calls += 1
        self._citations = CitationFilter()
        stream = await self._client.chat.completions.create(
            model=self._settings.chat_model,
            messages=self._messages,
            tools=TOOLS,
            tool_choice="none" if final else "auto",
            stream=True,
            stream_options={"include_usage": True},
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
            extra_body={"thinking": {"type": self._settings.chat_thinking}},
        )
        async with stream:
            async for chunk in stream:
                self._count(chunk.usage)
                for choice in chunk.choices:
                    reply.finish_reason = choice.finish_reason or reply.finish_reason
                    self._collect_calls(reply, choice.delta.tool_calls or [])
                    for event in self._text_events(reply, self._citations.feed(choice.delta.content or "")):
                        yield event
        for event in self._text_events(reply, self._citations.flush()):
            yield event
        if reply.text:
            yield TextMessageEndEvent(message_id=reply.message_id)

    def _text_events(self, reply: ModelReply, delta: str) -> list[BaseEvent]:
        if not delta or (not reply.text and not delta.strip()):
            return []
        opening = [] if reply.text else [TextMessageStartEvent(message_id=reply.message_id, role="assistant")]
        reply.text += delta
        return [*opening, TextMessageContentEvent(message_id=reply.message_id, delta=delta)]

    def _collect_calls(self, reply: ModelReply, deltas: list[Any]) -> None:
        for delta in deltas:
            call = reply.calls.setdefault(delta.index, ToolCall())
            call.id = delta.id or call.id
            if delta.function:
                call.name += delta.function.name or ""
                call.arguments += delta.function.arguments or ""

    def _count(self, usage: Any) -> None:
        if usage:
            spent = (usage.prompt_tokens, cached_tokens(usage), usage.completion_tokens)
            self._tokens = [total + part for total, part in zip(self._tokens, spent, strict=True)]

    async def _use_tools(self, reply: ModelReply) -> AsyncIterator[BaseEvent]:
        calls = list(reply.calls.values())
        self._messages.append(
            {
                "role": "assistant",
                "content": reply.text,
                "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                    for c in calls
                ],
            }
        )
        for index, call in enumerate(calls):
            if index >= MAX_TOOLS_PER_CALL:
                self._answer_tool(call, "error: too many tool calls in one turn")
                continue
            async for event in self._use_tool(reply.message_id, call):
                yield event

    async def _use_tool(self, message_id: str, call: ToolCall) -> AsyncIterator[BaseEvent]:
        yield ToolCallStartEvent(tool_call_id=call.id, tool_call_name=call.name, parent_message_id=message_id)
        yield ToolCallArgsEvent(tool_call_id=call.id, delta=call.arguments)
        yield ToolCallEndEvent(tool_call_id=call.id)
        yield status(RUNNING.get(call.name, "Đang tra cứu…"))
        outcome = await run_in_threadpool(self._toolbox.run, call.name, call.arguments)
        self._answer_tool(call, outcome.payload)
        yield ToolCallResultEvent(message_id=uuid4().hex, tool_call_id=call.id, content=outcome.summary)
        if outcome.summary and outcome.summary not in self._done:
            self._done.append(outcome.summary)
        if self._done:
            yield status(" · ".join(self._done))

    def _answer_tool(self, call: ToolCall, payload: str | dict[str, Any]) -> None:
        message = {"role": "tool", "tool_call_id": call.id, "content": ""}
        self._messages.append(message)
        self._payloads.add(message, payload)
