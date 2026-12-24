from app.sources.models import RawItem

GROUP_CATEGORIES = {
    "SECURITY": "security",
    "AI": "ai",
    "VIETNAM_TECH": "vietnam",
    "DEV": "dev",
    "TOOLS": "tools",
    "GUIDE": "guide",
    "VIDEO": "video",
    "RELEASE": "release",
    "DISCUSSION": "discussion",
}
KIND_CATEGORIES = {"video": "video", "repo": "tools", "release": "release"}


def category_of(item: RawItem) -> str:
    return KIND_CATEGORIES.get(item.kind) or GROUP_CATEGORIES.get(item.group, "dev")
