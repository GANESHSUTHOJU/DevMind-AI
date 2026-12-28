"""Background incremental repository indexing worker."""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from sqlalchemy import select

from app.core.logging import configure_logging
from app.database.session import SessionLocal, init_db
from app.models.project import Project
from app.rag.retriever import index_project_incremental

logger = logging.getLogger("devmind.indexing_worker")


async def run_indexing_loop(interval_seconds: float = 30.0) -> None:
    configure_logging()
    init_db()
    logger.info("Indexing worker started")
    while True:
        db = SessionLocal()
        try:
            projects = db.execute(select(Project).where(Project.status == "active")).scalars().all()
            for p in projects:
                index_project_incremental(db, p.id)
        except Exception as exc:
            logger.exception("Indexing worker error: %s", exc)
        finally:
            db.close()
        await asyncio.sleep(interval_seconds)


if __name__ == "__main__":
    asyncio.run(run_indexing_loop())
