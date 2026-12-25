import base64
from functools import lru_cache
from pathlib import Path
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings
from app.llm.client import LlmOutputError
from app.llm.prompts import load_prompt

VISION_TIMEOUT = 240.0
SPEECH_TIMEOUT = 300.0
MAX_OUTPUT_TOKENS = 24000
SPEECH_LANGUAGES = ["vi", "en"]


class ScreenText(BaseModel):
    platform: str = ""
    text: str = ""
    urls: list[str] = Field(default_factory=list)
    visuals: str = ""


@lru_cache
def openai_client(api_key: str) -> OpenAI:
    return OpenAI(api_key=api_key, max_retries=1)


def slice_parts(slices: list[tuple[int, bytes]]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    for position, (index, data) in enumerate(slices):
        number = sum(1 for other, _ in slices[: position + 1] if other == index)
        total = sum(1 for other, _ in slices if other == index)
        url = f"data:image/webp;base64,{base64.b64encode(data).decode()}"
        parts.append({"type": "text", "text": f"Ảnh {index + 1}, khúc {number}/{total}:"})
        parts.append({"type": "image_url", "image_url": {"url": url, "detail": "original"}})
    return parts


def read_screens(settings: Settings, slices: list[tuple[int, bytes]]) -> ScreenText:
    response = openai_client(settings.openai_api_key).chat.completions.create(
        model=settings.openai_vision_model,
        messages=[
            {"role": "system", "content": load_prompt("vision")},
            {"role": "user", "content": slice_parts(slices)},
        ],
        response_format={"type": "json_object"},
        reasoning_effort="low",
        max_completion_tokens=MAX_OUTPUT_TOKENS,
        timeout=VISION_TIMEOUT,
    )
    try:
        return ScreenText.model_validate_json(response.choices[0].message.content or "")
    except ValidationError as exc:
        raise LlmOutputError("invalid JSON from the vision model") from exc


def transcribe_file(settings: Settings, path: Path) -> str:
    with path.open("rb") as audio:
        result = openai_client(settings.openai_api_key).audio.transcriptions.create(
            file=audio,
            model=settings.openai_stt_model,
            extra_body={"languages": SPEECH_LANGUAGES},
            timeout=SPEECH_TIMEOUT,
        )
    return result.text
