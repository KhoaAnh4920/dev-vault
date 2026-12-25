import asyncio
import logging
from collections.abc import AsyncIterator

from ag_ui.core import BaseEvent, RunErrorEvent
from ag_ui.encoder import EventEncoder
from fastapi.responses import StreamingResponse

log = logging.getLogger(__name__)
HEARTBEAT_SECONDS = 10.0
RUN_TIMEOUT_SECONDS = 90.0
PING = ": ping\n\n"
HEADERS = {"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"}


async def pump(events: AsyncIterator[BaseEvent], queue: asyncio.Queue[BaseEvent | None], timeout: float) -> None:
    try:
        async with asyncio.timeout(timeout):
            async for event in events:
                queue.put_nowait(event)
    except TimeoutError:
        queue.put_nowait(RunErrorEvent(message="Trả lời quá lâu nên đã dừng. Thử hỏi lại.", code="timeout"))
    except Exception:
        log.exception("chat run failed")
        queue.put_nowait(RunErrorEvent(message="Có lỗi khi trả lời. Thử hỏi lại.", code="internal"))
    finally:
        queue.put_nowait(None)


async def encode_stream(
    events: AsyncIterator[BaseEvent], heartbeat: float = HEARTBEAT_SECONDS, timeout: float = RUN_TIMEOUT_SECONDS
) -> AsyncIterator[str]:
    encoder = EventEncoder()
    queue: asyncio.Queue[BaseEvent | None] = asyncio.Queue()
    producer = asyncio.create_task(pump(events, queue, timeout))
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), heartbeat)
            except TimeoutError:
                yield PING
                continue
            if event is None:
                return
            yield encoder.encode(event)
    finally:
        producer.cancel()


def sse_response(events: AsyncIterator[BaseEvent], timeout: float = RUN_TIMEOUT_SECONDS) -> StreamingResponse:
    stream = encode_stream(events, timeout=timeout)
    return StreamingResponse(stream, media_type="text/event-stream", headers=HEADERS)
