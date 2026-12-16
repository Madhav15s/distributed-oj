import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from database import SessionLocal
from models.enums import VerdictStatus
from models.submission import Submission
from services.redis_service import get_async_redis


router = APIRouter(tags=["websocket"])

IN_PROGRESS = {VerdictStatus.PENDING.value, VerdictStatus.QUEUED.value, VerdictStatus.RUNNING.value}
SOCKET_TIMEOUT_SECONDS = 300


def _current_state(submission_id: UUID) -> dict | None:
    with SessionLocal() as db:
        submission = db.get(Submission, submission_id)
        if not submission:
            return None
        status = submission.status.value
        return {
            "type": "verdict" if status not in IN_PROGRESS else "status",
            "submission_id": str(submission.id),
            "status": status,
            "verdict": submission.verdict.value if submission.verdict else None,
            "runtime_ms": submission.runtime_ms,
            "memory_used_mb": submission.memory_used_mb,
            "error_message": submission.error_message,
            "worker_id": submission.worker_id,
        }


@router.websocket("/ws/submissions/{submission_id}")
async def submission_socket(websocket: WebSocket, submission_id: str) -> None:
    await websocket.accept()
    try:
        parsed_id = UUID(submission_id)
    except ValueError:
        await websocket.close(code=1008, reason="invalid submission id")
        return

    redis = get_async_redis()
    pubsub = redis.pubsub()
    channel = f"submission:{submission_id}"
    try:
        # Subscribe *before* reading the stored state, so a verdict produced in
        # between is not lost (the client may connect after judging finished).
        await pubsub.subscribe(channel)
        await websocket.send_json({"type": "connected", "submission_id": submission_id})
        state = await run_in_threadpool(_current_state, parsed_id)
        if state is None:
            await websocket.close(code=1008, reason="submission not found")
            return
        await websocket.send_json(state)
        if state["status"] in IN_PROGRESS:
            async with asyncio.timeout(SOCKET_TIMEOUT_SECONDS):
                async for message in pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    payload = json.loads(message["data"])
                    await websocket.send_json(payload)
                    if payload.get("status") not in IN_PROGRESS:
                        break
        await websocket.close()
    except (WebSocketDisconnect, TimeoutError):
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
        await redis.aclose()
