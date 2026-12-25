from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.sources.models import Slot

REPO_ROOT = Path(__file__).resolve().parents[2]
Thinking = Literal["disabled", "enabled"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_ignore_empty=True, extra="ignore")

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    score_model: str = "deepseek-flash"
    score_thinking: Thinking = "enabled"
    summarize_model: str = "deepseek-flash"
    summarize_thinking: Thinking = "enabled"
    chat_model: str = "deepseek-flash"
    chat_thinking: Thinking = "disabled"
    ingest_model: str = "deepseek-flash"
    ingest_thinking: Thinking = "enabled"
    openai_api_key: str = ""
    openai_vision_model: str = "gpt-6.2-sol"
    openai_stt_model: str = "gpt-transcribe"
    model_prices_per_m: dict[str, tuple[float, float, float]] = {
        "deepseek-flash": (0.30, 0.03, 1.20),
        "deepseek-chat": (0.30, 0.03, 1.20),
        "deepseek-v4-pro": (1.32, 0.044, 3.96),
    }
    github_token: str = ""

    top_n_morning: int = 12
    top_n_evening: int = 10
    min_score: int = 7
    max_per_source: int = 3
    score_batch_size: int = 20
    summarize_concurrency: int = 4
    fulltext_limit: int = 6000
    content_limit: int = 20000
    comments_limit: int = 8
    comment_chars: int = 700

    spike_dir: Path = REPO_ROOT / "spike"

    data_dir: Path = REPO_ROOT / "data"
    timezone: str = "Asia/Ho_Chi_Minh"
    morning_cron: str = "30 7 * * *"
    evening_cron: str = "30 20 * * *"
    backup_cron: str = "15 3 * * *"
    backup_keep: int = 7
    ingest_sweep_cron: str = "30 3 * * *"
    ingest_tmp_hours: int = 24
    ingest_text_limit: int = 60000
    ingest_link_limit: int = 8000
    scheduler_enabled: bool = True

    devvault_telegram_bot_token: str = ""
    devvault_telegram_chat_id: str = ""
    public_url: str = ""
    source_alert_threshold: int = 3

    weather_lat: float = 10.7769
    weather_lon: float = 106.7009
    weather_ttl_seconds: int = 1800
    transcript_max_retries: int = 2
    transcript_retry_hours: int = 48
    cover_width: int = 1200
    cover_min_width: int = 400

    @property
    def db_path(self) -> Path:
        return self.data_dir / "devvault.db"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def covers_dir(self) -> Path:
        return self.media_dir / "covers"

    @property
    def ingest_dir(self) -> Path:
        return self.media_dir / "ingest"

    @property
    def ingest_tmp_dir(self) -> Path:
        return self.ingest_dir / "tmp"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    def top_n(self, slot: Slot) -> int:
        return self.top_n_morning if slot == "morning" else self.top_n_evening


@lru_cache
def get_settings() -> Settings:
    return Settings()
