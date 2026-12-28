"""Background agent workflow worker listening on Redis queue or database polling."""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from sqlalchemy import select

from app.core.logging import configure_logging
from app.database.session import SessionLocal, init_db
from app.models.auth import UserSettings
from app.models.project import Project
from app.models.workflow import Workflow
from app.orchestration.graph import orchestrator

logger = logging.getLogger("devmind.agent_worker")


async def run_agent_worker_loop(poll_interval: float = 3.0) -> None:
    configure_logging()
    init_db()
    logger.info("Agent worker started")
    while True:
        db = SessionLocal()
        try:
            queued = (
                db.execute(select(Workflow).where(Workflow.status == "queued").limit(5))
                .scalars()
                .all()
            )
            for wf in queued:
                project = db.execute(select(Project).where(Project.id == wf.project_id)).scalar_one_or_none()
                if project is None:
                    continue
                us = db.execute(select(UserSettings).where(UserSettings.user_id == wf.user_id)).scalar_one_or_none()
                await orchestrator.start_workflow(db, wf, project, us)
        except Exception as exc:
            logger.exception("Agent worker iteration failed: %s", exc)
        finally:
            db.close()
        await asyncio.sleep(poll_interval)


if __name__ == "__main__":
    asyncio.run(run_agent_worker_loop())
