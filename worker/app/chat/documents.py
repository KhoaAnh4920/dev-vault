import json
from dataclasses import dataclass, field
from typing import Any

SINGLE_CHARS = 20000
SHARED_CHARS = 8000
TOTAL_CHARS = 32000
COMMENT_SHARE = 4
CUT_NOTE = "\n[đã cắt bớt]"
METHOD_LABELS = {
    "github_readme": "README",
    "youtube_transcript": "transcript video",
    "hn_post+article": "bài viết",
    "trafilatura": "bài viết",
    "source_body": "bài viết",
    "vault": "bài đã lưu",
}


def cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - len(CUT_NOTE)] + CUT_NOTE if limit > len(CUT_NOTE) else ""


def render_document(document: dict[str, Any], limit: int) -> str:
    comments = cut("\n---\n".join(document["comments"]), limit // COMMENT_SHARE)
    head = {
        "ref": document.get("ref") or f"item:{document['id']}",
        "title": document.get("title_vi") or document["title"],
        "original_title": document["title"],
        "url": document["url"],
        "source": document["source"],
        "signals": document.get("signals") or "",
        "summary": [document.get("hook") or "", *document["bullets"], document.get("why_it_matters") or ""],
    }
    meta = json.dumps(head, ensure_ascii=False)
    text = cut(document["text"], max(0, limit - len(comments) - len(meta)))
    discussion = f"\n<comments>\n{comments}\n</comments>" if comments else ""
    return f"{meta}\n<content>\n{text}\n</content>{discussion}"


def describe_reading(document: dict[str, Any]) -> str:
    label = METHOD_LABELS.get(document["method"], "tóm tắt của bài") if document["text"] else "tóm tắt của bài"
    count = len(document["comments"])
    return f"Đã đọc {label} và {count} bình luận Hacker News" if count else f"Đã đọc {label}"


@dataclass
class ToolPayloads:
    entries: list[tuple[dict[str, Any], str | dict[str, Any]]] = field(default_factory=list)

    def add(self, message: dict[str, Any], payload: str | dict[str, Any]) -> None:
        self.entries.append((message, payload))
        self._fit()

    def _fit(self) -> None:
        documents = sum(isinstance(payload, dict) for _, payload in self.entries)
        limit = SINGLE_CHARS if documents <= 1 else SHARED_CHARS
        remaining = TOTAL_CHARS
        for message, payload in reversed(self.entries):
            text = payload if isinstance(payload, str) else render_document(payload, limit)
            message["content"] = cut(text, remaining)
            remaining = max(0, remaining - len(message["content"]))
