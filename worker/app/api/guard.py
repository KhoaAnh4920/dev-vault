import re
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api import deps
from app.db.connect import connect
from app.repo import auth_repo
from app.repo.auth_repo import Session

SESSION_COOKIE = "__Host-devvault_session"
SAFE_METHODS = {"GET", "HEAD"}
FOREIGN_SITES = {"cross-site", "same-site"}
PUBLIC_READS = re.compile(r"/api/(feed|weather|health|auth/me|items(?:/\d+)?)|/media/covers/[^/\\]+")
PUBLIC_WRITES = {"/api/auth/login"}


def is_public(method: str, path: str) -> bool:
    if method in SAFE_METHODS:
        return PUBLIC_READS.fullmatch(path) is not None
    return method == "POST" and path in PUBLIC_WRITES


def load_session(token: str | None) -> Session | None:
    if not token:
        return None
    with connect(deps.get_settings().db_path) as connection:
        return auth_repo.find_session(connection, token)


def is_foreign_write(request: Request) -> bool:
    return request.method not in SAFE_METHODS and request.headers.get("sec-fetch-site") in FOREIGN_SITES


async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if is_foreign_write(request):
        return JSONResponse({"detail": "cross-origin request rejected"}, status.HTTP_403_FORBIDDEN)
    path = request.scope["path"]
    session = await run_in_threadpool(load_session, request.cookies.get(SESSION_COOKIE))
    if not session and not is_public(request.method, path):
        return JSONResponse({"detail": "login required"}, status.HTTP_401_UNAUTHORIZED)
    request.state.session = session
    response = await call_next(request)
    if not path.startswith("/media/covers/"):
        response.headers.setdefault("Cache-Control", "private, no-store")
    return response


def install_guard(app: FastAPI) -> None:
    app.middleware("http")(guard)


def current_session(request: Request) -> Session | None:
    return getattr(request.state, "session", None)


CurrentSession = Annotated[Session | None, Depends(current_session)]
