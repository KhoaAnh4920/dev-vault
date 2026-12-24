import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.client_ip import client_address, client_key, is_tailnet
from app.api.deps import Db
from app.api.guard import SESSION_COOKIE, CurrentSession
from app.api.schemas import LoginIn, SessionOut
from app.repo import auth_repo
from app.services.login_limiter import login_limiter
from app.services.passwords import credentials_match, verify_lock

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth")


def set_cookie(response: Response, token: str, expires_at: datetime) -> None:
    max_age = int((expires_at - datetime.now(UTC)).total_seconds())
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, path="/", secure=True, httponly=True, samesite="lax")


def clear_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")


def reject_if_limited(client: str, tailnet: bool) -> None:
    wait = login_limiter.retry_after(client, skip_global=tailnet)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts", {"Retry-After": str(wait)})


def authenticate(connection: Db, body: LoginIn, client: str, tailnet: bool) -> None:
    reject_if_limited(client, tailnet)
    with verify_lock:
        reject_if_limited(client, tailnet)
        if credentials_match(auth_repo.get_credentials(connection), body.username, body.password):
            login_limiter.clear(client)
            return
        login_limiter.record_failure(client)
    log.warning("failed login from %s", client)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")


@router.post("/login")
def login(connection: Db, request: Request, response: Response, body: LoginIn) -> SessionOut:
    address = client_address(request)
    authenticate(connection, body, client_key(address), is_tailnet(address))
    token = auth_repo.create_session(connection, request.headers.get("user-agent", ""))
    set_cookie(response, token, datetime.now(UTC) + auth_repo.SESSION_TTL)
    return SessionOut(authenticated=True)


@router.get("/me")
def me(connection: Db, request: Request, response: Response, session: CurrentSession) -> SessionOut:
    if not session:
        return SessionOut(authenticated=False)
    renewed = auth_repo.renew_session(connection, session)
    set_cookie(response, request.cookies[SESSION_COOKIE], renewed.expires_at)
    return SessionOut(authenticated=True)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(connection: Db, session: CurrentSession) -> Response:
    if session:
        auth_repo.delete_session(connection, session.token_hash)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_cookie(response)
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(connection: Db) -> Response:
    auth_repo.delete_all_sessions(connection)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_cookie(response)
    return response
