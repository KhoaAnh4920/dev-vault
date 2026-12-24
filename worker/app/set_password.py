import sys
from getpass import getpass

from app.config import get_settings
from app.db.connect import connect
from app.db.migrate import migrate
from app.repo.auth_repo import replace_credentials
from app.services.passwords import hash_password

MIN_LENGTH = 16
MAX_LENGTH = 256


def read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass("Password: ")
    if getpass("Repeat password: ") != password:
        sys.exit("passwords do not match")
    return password


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        sys.exit("usage: python -m app.set_password <username>")
    password = read_password()
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        sys.exit(f"password must be {MIN_LENGTH}-{MAX_LENGTH} characters")
    settings = get_settings()
    migrate(settings.db_path)
    with connect(settings.db_path) as connection:
        replace_credentials(connection, sys.argv[1].strip(), hash_password(password))
    print("credentials saved, all sessions revoked")


if __name__ == "__main__":
    main()
