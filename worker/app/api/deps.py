import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends

from app.config import get_settings
from app.db.connect import connect


def db() -> Iterator[sqlite3.Connection]:
    with connect(get_settings().db_path) as connection:
        yield connection


Db = Annotated[sqlite3.Connection, Depends(db)]
