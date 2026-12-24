import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from app.db.connect import transaction

SESSION_TTL = timedelta(days=180)
RENEW_INTERVAL = timedelta(hours=24)
USER_AGENT_LIMIT = 200


class Session(BaseModel):
    token_hash: str
    last_used_at: datetime
    expires_at: datetime


class Credentials(BaseModel):
    username: str
    password_hash: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def get_credentials(connection: sqlite3.Connection) -> Credentials | None:
    row = connection.execute("SELECT username, password_hash FROM auth_credentials WHERE id = 1").fetchone()
    return Credentials(**dict(row)) if row else None


def replace_credentials(connection: sqlite3.Connection, username: str, password_hash: str) -> None:
    with transaction(connection):
        connection.execute(
            "INSERT INTO auth_credentials (id, username, password_hash, updated_at) VALUES (1, ?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET username = excluded.username, "
            "password_hash = excluded.password_hash, updated_at = excluded.updated_at",
            (username, password_hash, stamp(datetime.now(UTC))),
        )
        delete_all_sessions(connection)


def create_session(connection: sqlite3.Connection, user_agent: str) -> str:
    now = datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    connection.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (stamp(now),))
    connection.execute(
        "INSERT INTO auth_sessions (token_hash, user_agent, created_at, last_used_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (hash_token(token), user_agent[:USER_AGENT_LIMIT], stamp(now), stamp(now), stamp(now + SESSION_TTL)),
    )
    return token


def find_session(connection: sqlite3.Connection, token: str) -> Session | None:
    row = connection.execute(
        "SELECT token_hash, last_used_at, expires_at FROM auth_sessions WHERE token_hash = ? AND expires_at > ?",
        (hash_token(token), stamp(datetime.now(UTC))),
    ).fetchone()
    return Session(**dict(row)) if row else None


def renew_session(connection: sqlite3.Connection, session: Session) -> Session:
    now = datetime.now(UTC)
    if now - session.last_used_at < RENEW_INTERVAL:
        return session
    renewed = session.model_copy(update={"last_used_at": now, "expires_at": now + SESSION_TTL})
    connection.execute(
        "UPDATE auth_sessions SET last_used_at = ?, expires_at = ? WHERE token_hash = ?",
        (stamp(renewed.last_used_at), stamp(renewed.expires_at), session.token_hash),
    )
    return renewed


def delete_session(connection: sqlite3.Connection, token_hash: str) -> None:
    connection.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,))


def delete_all_sessions(connection: sqlite3.Connection) -> None:
    connection.execute("DELETE FROM auth_sessions")
