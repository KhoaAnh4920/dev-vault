import json
import sqlite3
from typing import Any


def loads(value: str | None, default: Any) -> Any:
    return json.loads(value) if value else default


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def placeholders(count: int) -> str:
    return ",".join("?" * count)


def as_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def url_match(column: str, url: str) -> str:
    collation = " COLLATE NOCASE" if url.startswith("https://github.com/") else ""
    return f"{column} = ?{collation}"
