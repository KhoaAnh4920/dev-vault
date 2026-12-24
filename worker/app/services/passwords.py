import hmac
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.repo.auth_repo import Credentials

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
DUMMY_HASH = hasher.hash("devvault-dummy-password")
verify_lock = threading.Lock()


def hash_password(password: str) -> str:
    return hasher.hash(password)


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def credentials_match(credentials: Credentials | None, username: str, password: str) -> bool:
    password_ok = password_matches(credentials.password_hash if credentials else DUMMY_HASH, password)
    username_ok = hmac.compare_digest((credentials.username if credentials else "").encode(), username.encode())
    return credentials is not None and password_ok and username_ok
