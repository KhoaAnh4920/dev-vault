import json
import sys
from pathlib import Path

from fastapi import FastAPI

from app.api.auth_routes import router as auth_router
from app.api.routes import router
from app.chat.routes import router as chat_router
from app.ingest.routes import router as ingest_router


def openapi_document() -> dict:
    app = FastAPI(title="Dev Vault API", version="1.0.0")
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(chat_router)
    app.include_router(ingest_router)
    return app.openapi()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
    target.write_text(json.dumps(openapi_document(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target}")
