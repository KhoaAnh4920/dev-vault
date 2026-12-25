import ipaddress
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpcore
import httpx

from app.sources.http import BROWSER_HEADERS

TIMEOUT_SECONDS = 15.0
MAX_REDIRECTS = 6


class BlockedAddress(httpcore.ConnectError):
    pass


def public_addresses(host: str, port: int) -> list[str]:
    try:
        found = {str(info[4][0]) for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError) as exc:
        raise httpcore.ConnectError(f"cannot resolve {host}") from exc
    if not found or not all(ipaddress.ip_address(address).is_global for address in found):
        raise BlockedAddress(f"{host} is not a public address")
    return sorted(found, key=lambda address: ":" in address)


class PublicBackend(httpcore.SyncBackend):
    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.NetworkStream:
        failure: Exception | None = None
        for address in public_addresses(host, port):
            try:
                return super().connect_tcp(address, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                failure = exc
        raise failure or httpcore.ConnectError(host)


class PublicTransport(httpx.HTTPTransport):
    def __init__(self) -> None:
        super().__init__()
        self._pool = httpcore.ConnectionPool(
            ssl_context=httpx.create_ssl_context(), max_keepalive_connections=5, network_backend=PublicBackend()
        )


_client = httpx.Client(
    transport=PublicTransport(),
    headers=BROWSER_HEADERS,
    timeout=TIMEOUT_SECONDS,
    follow_redirects=True,
    max_redirects=MAX_REDIRECTS,
    trust_env=False,
)


@dataclass(frozen=True)
class Page:
    url: str
    content_type: str
    body: bytes
    encoding: str

    @property
    def text(self) -> str:
        return self.body.decode(self.encoding, errors="replace")


def fetch_page(url: str, max_bytes: int, timeout: float = TIMEOUT_SECONDS) -> Page:
    with _client.stream("GET", url, timeout=timeout) as response:
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise ValueError(f"response larger than {max_bytes} bytes")
            chunks.append(chunk)
        content_type = response.headers.get("content-type", "")
        return Page(str(response.url), content_type, b"".join(chunks), response.charset_encoding or "utf-8")


def fetch_public(url: str, max_bytes: int, timeout: float = TIMEOUT_SECONDS) -> tuple[str, bytes]:
    page = fetch_page(url, max_bytes, timeout)
    return page.content_type, page.body
