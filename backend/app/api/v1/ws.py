from __future__ import annotations

import asyncio
import json

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.redis_client import event_broker
from app.core.security import decode_token
from app.database.session import SessionLocal
from app.events.bus import event_emitter
from app.models.auth import User
from app.security.deps import verify_project_access

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/projects/{project_id}")
async def project_events_ws(
    websocket: WebSocket,
    project_id: str,
    after_sequence: int = Query(default=0, ge=0),
    token: str = Query(default=""),
):
    raw_token = token or websocket.cookies.get("devmind_access_token", "")
    if not raw_token:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    try:
        try:
            payload = decode_token(raw_token, expected_type="access")
            user = db.execute(select(User).where(User.id == payload.get("sub"))).scalar_one_or_none()
            if user is None:
                await websocket.close(code=4401)
                return
            verify_project_access(db, project_id, user)
        except (jwt.PyJWTError, Exception):
            await websocket.close(code=4403)
            return

        await websocket.accept()

        # Replay missed events after reconnect
        missed = event_emitter.replay(db, project_id, after_sequence=after_sequence)
        for ev in missed:
            await websocket.send_text(json.dumps(ev))
    finally:
        db.close()

    async def _forward_pubsub():
        async for msg in event_broker.subscribe(f"project:{project_id}"):
            await websocket.send_text(msg)

    forward_task = asyncio.create_task(_forward_pubsub())
    try:
        while True:
            # Handle client pings / keepalive
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text(json.dumps({"event_type": "pong"}))
    except WebSocketDisconnect:
        pass
    finally:
        forward_task.cancel()
