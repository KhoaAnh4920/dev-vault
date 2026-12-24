import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.config import Settings
from app.db.connect import connect
from app.db.migrate import migrate


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path, scheduler_enabled=False, devvault_telegram_bot_token="")


@pytest.fixture
def db(settings: Settings) -> Iterator[sqlite3.Connection]:
    migrate(settings.db_path)
    with connect(settings.db_path) as connection:
        yield connection
