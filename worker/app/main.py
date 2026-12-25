import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.auth_routes import router as auth_router
from app.api.guard import install_guard
from app.api.routes import router
from app.chat.routes import router as chat_router
from app.config import get_settings
from app.db.connect import connect
from app.db.migrate import migrate
from app.ingest.routes import router as ingest_router
from app.ingest.service import INTERRUPTED
from app.repo import ingest_repo, runs_repo, sources_repo
from app.scheduler import build_scheduler
from app.sources.registry import all_specs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "httpx2", "httpcore", "httpcore2", "apscheduler.executors.default", "trafilatura"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("devvault")


def prepare_storage() -> None:
    settings = get_settings()
    settings.covers_dir.mkdir(parents=True, exist_ok=True)
    settings.ingest_tmp_dir.mkdir(parents=True, exist_ok=True)
    version = migrate(settings.db_path)
    with connect(settings.db_path) as connection:
        sources_repo.sync_sources(connection, [(spec.key, spec.name, spec.slot) for spec in all_specs()])
        stale = runs_repo.fail_stale_runs(connection)
        ingest_repo.fail_running(connection, INTERRUPTED)
    log.info("database ready at schema v%s, %s stale runs closed", version, stale)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    scheduler = build_scheduler(settings) if settings.scheduler_enabled else None
    if scheduler:
        scheduler.start()
        log.info("scheduler started: %s", [job.id for job in scheduler.get_jobs()])
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


prepare_storage()
app = FastAPI(title="Dev Vault API", version="1.0.0", lifespan=lifespan)
install_guard(app)
app.include_router(router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(ingest_router)
app.mount("/media", StaticFiles(directory=get_settings().media_dir), name="media")
