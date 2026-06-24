from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import models  # noqa: F401
from core.config import settings
from routes import admin, auth, contests, leaderboard, problems, submissions
from websocket import router as websocket_router


app = FastAPI(title="Distributed Online Judge", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost:5173", "http://localhost:3000"],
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


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
