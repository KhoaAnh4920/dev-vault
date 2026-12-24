import sqlite3

from pydantic import BaseModel, Field

from app.db.connect import utc_now
from app.llm.prompts import load_prompt
from app.repo.rows import dumps, loads

TASTE_KEY = "taste"


class Taste(BaseModel):
    profile_text: str = Field(min_length=20, max_length=8000)
    boost_topics: list[str] = Field(default_factory=list, max_length=30)
    mute_topics: list[str] = Field(default_factory=list, max_length=30)


def default_taste() -> Taste:
    return Taste(profile_text=load_prompt("taste_default").strip())


def get_taste(connection: sqlite3.Connection) -> Taste:
    row = connection.execute("SELECT value FROM settings WHERE key = ?", (TASTE_KEY,)).fetchone()
    return Taste.model_validate(loads(row["value"], {})) if row else default_taste()


def put_taste(connection: sqlite3.Connection, taste: Taste) -> Taste:
    connection.execute(
        "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (TASTE_KEY, dumps(taste.model_dump()), utc_now()),
    )
    return taste


def taste_prompt(taste: Taste) -> str:
    parts = [taste.profile_text.strip()]
    if taste.boost_topics:
        parts.append("Chủ đề người đọc muốn thấy nhiều hơn: " + ", ".join(taste.boost_topics) + ".")
    if taste.mute_topics:
        parts.append("Chủ đề người đọc muốn tắt hẳn (tối đa 3 điểm): " + ", ".join(taste.mute_topics) + ".")
    return "\n\n".join(parts)
