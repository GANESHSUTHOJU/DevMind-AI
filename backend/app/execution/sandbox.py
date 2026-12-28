from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.events.bus import event_emitter
from app.models.project import Project
from app.models.quality import ExecutionSession

logger = logging.getLogger(__name__)

DOCKER_SETUP_INSTRUCTIONS = (
    "Untrusted code execution is disabled because the isolated Docker execution worker "
    "or Docker daemon is unavailable. Host fallback is strictly prohibited by security policy. "
    "To enable isolated execution: 1) Start Docker Desktop / Docker daemon, "
    "2) Start the execution worker (`python workers/execution_worker/server.py`) or `docker compose up execution-worker`."
)


class SandboxExecutionClient:
    """Communicates exclusively with the isolated execution_worker via authenticated HTTP."""

    async def execute(
        self,
        db: Session,
        project: Project,
        user_id: str,
        command: str,
        runtime: str = "python",
        timeout_seconds: int = 30,
    ) -> ExecutionSession:
        settings = get_settings()
        session = ExecutionSession(
            project_id=project.id,
            user_id=user_id,
            command=command,
            runtime=runtime,
            status="running",
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        await event_emitter.emit(
            db,
            project.id,
            "execution.started",
            {"execution_id": session.id, "command": command, "runtime": runtime},
        )

        t0 = time.perf_counter()
        worker_url = settings.EXECUTION_WORKER_URL.rstrip("/")
        headers = {"X-Worker-Token": settings.EXECUTION_WORKER_TOKEN}
        payload: Dict[str, Any] = {
            "project_id": project.id,
            "workspace_path": project.workspace_path,
            "command": command,
            "runtime": runtime,
            "timeout_seconds": min(timeout_seconds, settings.SANDBOX_TIMEOUT_SECONDS),
            "cpu_limit": settings.SANDBOX_CPU_LIMIT,
            "memory_limit": settings.SANDBOX_MEMORY_LIMIT,
            "pids_limit": settings.SANDBOX_PIDS_LIMIT,
            "network_mode": settings.SANDBOX_NETWORK_MODE,
        }

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds + 10) as client:
                resp = await client.post(f"{worker_url}/execute", json=payload, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                session.status = data.get("status", "completed")
                session.container_id = data.get("container_id", "")
                session.exit_code = data.get("exit_code")
                session.stdout_log = data.get("stdout", "")[:65536]
                session.stderr_log = data.get("stderr", "")[:65536]
                session.preview_url = data.get("preview_url", "")
            else:
                session.status = "unavailable"
                session.exit_code = 1
                session.stderr_log = f"Worker returned HTTP {resp.status_code}: {resp.text[:500]}"
        except httpx.HTTPError as exc:
            logger.info("Execution worker unreachable: %s", exc)
            session.status = "unavailable"
            session.exit_code = None
            session.stderr_log = DOCKER_SETUP_INSTRUCTIONS

        session.duration_ms = int((time.perf_counter() - t0) * 1000)
        session.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(session)

        await event_emitter.emit(
            db,
            project.id,
            "execution.output",
            {
                "execution_id": session.id,
                "status": session.status,
                "stdout": session.stdout_log[:2000],
                "stderr": session.stderr_log[:2000],
            },
        )
        await event_emitter.emit(
            db,
            project.id,
            "execution.stopped",
            {"execution_id": session.id, "status": session.status, "exit_code": session.exit_code},
        )
        return session

    async def stop_container(self, container_id: str) -> Dict[str, Any]:
        if not container_id:
            return {"stopped": False, "reason": "No container ID"}
        settings = get_settings()
        headers = {"X-Worker-Token": settings.EXECUTION_WORKER_TOKEN}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    f"{settings.EXECUTION_WORKER_URL.rstrip('/')}/stop",
                    json={"container_id": container_id},
                    headers=headers,
                )
            return resp.json()
        except httpx.HTTPError as exc:
            return {"stopped": False, "reason": str(exc)}


sandbox_client = SandboxExecutionClient()
