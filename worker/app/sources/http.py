import json
from typing import Any

import httpx

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, application/json, text/html, */*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}

_client = httpx.Client(headers=BROWSER_HEADERS, timeout=10.0, follow_redirects=True)


def get_bytes(url: str, headers: dict[str, str] | None = None, timeout: float = 10.0) -> bytes:
    response = _client.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.content


def get_text(url: str, headers: dict[str, str] | None = None, timeout: float = 10.0) -> str:
    response = _client.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.text


def get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 10.0) -> Any:
    return json.loads(get_bytes(url, headers=headers, timeout=timeout))


def get_limited(url: str, max_bytes: int, timeout: float = 10.0) -> tuple[str, bytes]:
    with _client.stream("GET", url, timeout=timeout) as response:
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise ValueError(f"response larger than {max_bytes} bytes")
            chunks.append(chunk)
        return response.headers.get("content-type", ""), b"".join(chunks)
