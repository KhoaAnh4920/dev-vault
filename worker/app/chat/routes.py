from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI

from app.api import deps
from app.chat.agent import ChatAgent
from app.chat.history import recent_history
from app.chat.schemas import MAX_QUESTION_CHARS, ChatIn
from app.chat.sse import sse_response

router = APIRouter(prefix="/api")
MODEL_TIMEOUT_SECONDS = 60.0


@lru_cache
def chat_client() -> AsyncOpenAI:
    settings = deps.get_settings()
    return AsyncOpenAI(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        timeout=MODEL_TIMEOUT_SECONDS,
        max_retries=1,
    )


@router.post("/chat", response_class=StreamingResponse)
async def post_chat(body: ChatIn, client: Annotated[AsyncOpenAI, Depends(chat_client)]) -> StreamingResponse:
    if not recent_history(body.messages) or len(body.messages[-1].content) > MAX_QUESTION_CHARS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "question is empty or too long")
    return sse_response(ChatAgent(deps.get_settings(), client, body).run())
