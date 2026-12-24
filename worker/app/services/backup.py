import logging
import sqlite3
from datetime import datetime

from app.config import Settings, get_settings

log = logging.getLogger(__name__)


def backup_database(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    target = settings.backups_dir / f"devvault-{datetime.now():%Y%m%d-%H%M}.db"
    source = sqlite3.connect(settings.db_path)
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    prune_backups(settings)
    log.info("backup written: %s", target.name)
    return target.name


def prune_backups(settings: Settings) -> None:
    backups = sorted(settings.backups_dir.glob("devvault-*.db"), reverse=True)
    for old in backups[settings.backup_keep :]:
        old.unlink(missing_ok=True)
