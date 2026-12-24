import threading
import time

from openai import OpenAI
from openai.types import CompletionUsage
from pydantic import BaseModel, ValidationError

from app.config import Settings, Thinking

THINKING_TOKEN_BUDGET = 8000


class LlmOutputError(RuntimeError):
    pass


class LlmUsage(BaseModel):
    model: str
    thinking: str = "enabled"
    calls: int = 0
    retries: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0

    def cost_usd(self, prices: tuple[float, float, float]) -> float:
        input_price, cached_price, output_price = prices
        uncached = self.prompt_tokens - self.cached_tokens
        total = uncached * input_price + self.cached_tokens * cached_price + self.completion_tokens * output_price
        return round(total / 1_000_000, 5)

    def label(self) -> str:
        return f"{self.model} (thinking {'on' if self.thinking == 'enabled' else 'off'})"


def cached_tokens(usage: CompletionUsage) -> int:
    hit = (usage.model_extra or {}).get("prompt_cache_hit_tokens")
    if hit is not None:
        return int(hit)
    details = usage.prompt_tokens_details
    return int(details.cached_tokens or 0) if details else 0


class JsonLlm:
    def __init__(self, settings: Settings, model: str, thinking: Thinking) -> None:
        self.model = model
        self.thinking = thinking
        self.prices = settings.model_prices_per_m.get(self.model, (0.0, 0.0, 0.0))
        self.usage = LlmUsage(model=self.model, thinking=self.thinking)
        self._client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
        self._lock = threading.Lock()

    def _record(self, usage: CompletionUsage | None, seconds: float) -> None:
        with self._lock:
            self.usage.calls += 1
            self.usage.seconds += seconds
            if usage:
                self.usage.prompt_tokens += usage.prompt_tokens
                self.usage.completion_tokens += usage.completion_tokens
                self.usage.cached_tokens += cached_tokens(usage)

    def _call(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        started = time.monotonic()
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object"},
            temperature=temperature,
            max_tokens=max_tokens + (THINKING_TOKEN_BUDGET if self.thinking == "enabled" else 0),
            extra_body={"thinking": {"type": self.thinking}},
        )
        self._record(response.usage, time.monotonic() - started)
        return response.choices[0].message.content or ""

    def complete[T: BaseModel](
        self, system: str, user: str, schema: type[T], temperature: float = 0.3, max_tokens: int = 4000
    ) -> T:
        last_error: Exception | None = None
        for attempt in range(2):
            if attempt:
                with self._lock:
                    self.usage.retries += 1
            try:
                return schema.model_validate_json(self._call(system, user, temperature, max_tokens))
            except ValidationError as exc:
                last_error = exc
        with self._lock:
            self.usage.failures += 1
        raise LlmOutputError(f"invalid JSON for {schema.__name__}: {last_error}")
