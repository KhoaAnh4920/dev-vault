import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Settings
from app.ingest.sweep import sweep_ingest
from app.pipeline.edition import AlreadyRunning, run_edition
from app.services.backup import backup_database
from app.sources.models import Slot

log = logging.getLogger(__name__)
JOB_DEFAULTS = {"max_instances": 1, "coalesce": True, "misfire_grace_time": 3600}


def scheduled_edition(slot: Slot) -> None:
    try:
        run_edition(slot, "cron")
    except AlreadyRunning:
        log.warning("scheduled %s run skipped: another run is active", slot)


def build_scheduler(settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone=settings.timezone, job_defaults=JOB_DEFAULTS)
    jobs = (
        ("edition-morning", settings.morning_cron, scheduled_edition, ["morning"]),
        ("edition-evening", settings.evening_cron, scheduled_edition, ["evening"]),
        ("backup", settings.backup_cron, backup_database, []),
        ("ingest-sweep", settings.ingest_sweep_cron, sweep_ingest, []),
    )
    for job_id, expression, func, args in jobs:
        trigger = CronTrigger.from_crontab(expression, timezone=settings.timezone)
        scheduler.add_job(func, trigger, args=args, id=job_id, replace_existing=True)
    return scheduler
