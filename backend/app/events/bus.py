from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.redis_client import event_broker
from app.models.workflow import WorkflowEvent


class EventEmitter:
    """Persists workflow/project events to PostgreSQL/SQLite and broadcasts over WebSockets."""

    def __init__(self) -> None:
        self._seq_lock = asyncio.Lock()

    def emit_sync(
        self,
        db: Session,
        project_id: str,
        event_type: str,
        payload: Dict[str, Any],
        workflow_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        max_seq = db.execute(
            select(func.coalesce(func.max(WorkflowEvent.sequence_number), 0)).where(
                WorkflowEvent.project_id == project_id
            )
        ).scalar_one()
        seq = int(max_seq) + 1
        record = WorkflowEvent(
            project_id=project_id,
            workflow_id=workflow_id,
            event_type=event_type,
            sequence_number=seq,
            payload_json=payload,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        envelope = {
            "event_id": record.id,
            "project_id": project_id,
            "workflow_id": workflow_id,
            "event_type": event_type,
            "timestamp": record.created_at.isoformat()
            if record.created_at
            else datetime.now(timezone.utc).isoformat(),
            "sequence_number": seq,
            "payload": payload,
        }
        return envelope

    async def emit(
        self,
        db: Session,
        project_id: str,
        event_type: str,
        payload: Dict[str, Any],
        workflow_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self._seq_lock:
            envelope = self.emit_sync(db, project_id, event_type, payload, workflow_id)
        await event_broker.publish(f"project:{project_id}", envelope)
        return envelope

    def replay(
        self,
        db: Session,
        project_id: str,
        after_sequence: int = 0,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        rows = (
            db.execute(
                select(WorkflowEvent)
                .where(
                    WorkflowEvent.project_id == project_id,
                    WorkflowEvent.sequence_number > after_sequence,
                )
                .order_by(WorkflowEvent.sequence_number.asc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [
            {
                "event_id": r.id,
                "project_id": r.project_id,
                "workflow_id": r.workflow_id,
                "event_type": r.event_type,
                "timestamp": r.created_at.isoformat(),
                "sequence_number": r.sequence_number,
                "payload": r.payload_json,
            }
            for r in rows
        ]


event_emitter = EventEmitter()
