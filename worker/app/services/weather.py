import logging
import threading
import time
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel

from app.config import Settings

log = logging.getLogger(__name__)
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WMO_LABELS = {
    0: "Trời quang",
    1: "Ít mây",
    2: "Có mây",
    3: "Nhiều mây",
    45: "Sương mù",
    48: "Sương mù",
    51: "Mưa phùn",
    53: "Mưa phùn",
    55: "Mưa phùn dày",
    61: "Mưa nhỏ",
    63: "Mưa vừa",
    65: "Mưa to",
    80: "Mưa rào nhẹ",
    81: "Mưa rào",
    82: "Mưa rào to",
    95: "Dông",
    96: "Dông, mưa đá",
    99: "Dông, mưa đá",
}


class Weather(BaseModel):
    temp_c: float
    weather_code: int
    label_vi: str
    is_day: bool
    updated_at: datetime


class WeatherCache:
    def __init__(self) -> None:
        self._value: Weather | None = None
        self._fetched = 0.0
        self._lock = threading.Lock()

    def get(self, settings: Settings) -> Weather | None:
        with self._lock:
            if self._value and time.monotonic() - self._fetched < settings.weather_ttl_seconds:
                return self._value
            try:
                self._value, self._fetched = fetch_weather(settings), time.monotonic()
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                log.warning("weather fetch failed: %s", exc)
            return self._value


def fetch_weather(settings: Settings) -> Weather:
    params = {
        "latitude": settings.weather_lat,
        "longitude": settings.weather_lon,
        "current": "temperature_2m,weather_code,is_day",
        "timezone": settings.timezone,
    }
    response = httpx.get(FORECAST_URL, params=params, timeout=8)
    response.raise_for_status()
    current = response.json()["current"]
    code = int(current["weather_code"])
    return Weather(
        temp_c=round(float(current["temperature_2m"]), 1),
        weather_code=code,
        label_vi=WMO_LABELS.get(code, "Có mây"),
        is_day=bool(current["is_day"]),
        updated_at=datetime.now(UTC),
    )


weather_cache = WeatherCache()
