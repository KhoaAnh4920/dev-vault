import re
import sqlite3
from pathlib import Path

from app.db.connect import connect, transaction

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
VERSION_RE = re.compile(r"^(\d{3})_.+\.sql$")


def migration_files() -> list[tuple[int, Path]]:
    found = [(int(match.group(1)), path) for path in MIGRATIONS_DIR.iterdir() if (match := VERSION_RE.match(path.name))]
    return sorted(found)


def current_version(connection: sqlite3.Connection) -> int:
    return connection.execute("PRAGMA user_version").fetchone()[0]


def apply_migration(connection: sqlite3.Connection, version: int, path: Path) -> None:
    statements = path.read_text(encoding="utf-8")
    with transaction(connection):
        for statement in split_statements(statements):
            connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {version}")


def split_statements(sql: str) -> list[str]:
    statements, buffer = [], ""
    for line in sql.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    return [statement for statement in statements if statement]


def migrate(db_path: Path) -> int:
    with connect(db_path) as connection:
        version = current_version(connection)
        for number, path in migration_files():
            if number > version:
                apply_migration(connection, number, path)
        return current_version(connection)
