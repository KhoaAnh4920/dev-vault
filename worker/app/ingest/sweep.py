import logging
from datetime import UTC, datetime, timedelta

from app.config import Settings, get_settings
from app.db.connect import connect
from app.ingest.images import sweep_tmp
from app.repo import ingest_repo

log = logging.getLogger(__name__)


def sweep_ingest(settings: Settings | None = None) -> tuple[int, int]:
    settings = settings or get_settings()
    age = timedelta(hours=settings.ingest_tmp_hours)
    before = (datetime.now(UTC) - age).isoformat(timespec="seconds")
    with connect(settings.db_path) as connection:
        drafts = ingest_repo.delete_drafts_before(connection, before)
    files = sweep_tmp(settings, age.total_seconds())
    log.info("ingest sweep: %s drafts, %s files", drafts, files)
    return drafts, files
