import re

TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def fts_query(text: str) -> str:
    normalized = text.replace("đ", "d").replace("Đ", "D")
    tokens = TOKEN_RE.findall(normalized)
    return " ".join(f'"{token}"*' for token in tokens)
