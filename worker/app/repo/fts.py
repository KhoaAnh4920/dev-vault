import re

TOKEN_RE = re.compile(r"\w+", re.UNICODE)
MIN_LOOSE_PREFIX = 4


def tokens_of(text: str) -> list[str]:
    return TOKEN_RE.findall(text.replace("đ", "d").replace("Đ", "D"))


def fts_query(text: str) -> str:
    return " ".join(f'"{token}"*' for token in tokens_of(text))


def fts_any_query(text: str) -> str:
    return " OR ".join(f'"{token}"{"*" if len(token) >= MIN_LOOSE_PREFIX else ""}' for token in tokens_of(text))
