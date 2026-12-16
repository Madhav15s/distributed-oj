import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from core.process import harden_process

harden_process()

import models  # noqa: E402,F401
from core.config import settings
from database import engine
from routes import admin, auth, contests, leaderboard, problems, submissions
from services.redis_service import get_redis
from websocket import router as websocket_router


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("oj.api")

app = FastAPI(title="Distributed Online Judge", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(problems.router, prefix="/api")
app.include_router(submissions.router, prefix="/api")
app.include_router(leaderboard.router, prefix="/api")
app.include_router(contests.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(websocket_router)

if settings.secret_key in {"change-me", "change-this-in-production"}:
    logger.warning("SECRET_KEY is a known default; set a random value before exposing this API.")


@app.get("/health")
def health() -> dict:
    checks = {}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - report, don't crash
        checks["database"] = f"error: {exc.__class__.__name__}"
    try:
        get_redis().ping()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {exc.__class__.__name__}"
    status = "ok" if all(value == "ok" for value in checks.values()) else "degraded"
    return {"status": status, **checks}


# Single-origin deployments: serve the built React app from the API process.
if settings.static_dir:
    static_root = Path(settings.static_dir).resolve()
    if (static_root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=static_root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404)
        candidate = (static_root / path).resolve()
        if path and candidate.is_file() and static_root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(static_root / "index.html")
