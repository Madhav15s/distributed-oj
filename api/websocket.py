import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from services.redis_service import get_async_redis


router = APIRouter(tags=["websocket"])


@router.websocket("/ws/submissions/{submission_id}")
async def submission_socket(websocket: WebSocket, submission_id: str) -> None:
    await websocket.accept()
    redis = get_async_redis()
    pubsub = redis.pubsub()
    channel = f"submission:{submission_id}"
    await pubsub.subscribe(channel)
    await websocket.send_json({"type": "connected", "submission_id": submission_id})
    try:
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            payload = json.loads(message["data"])
            await websocket.send_json(payload)
            if payload.get("status") not in {"PENDING", "QUEUED", "RUNNING"}:
                break
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.close()
        await redis.close()
