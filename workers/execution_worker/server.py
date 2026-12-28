from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

WORKER_TOKEN = os.getenv("EXECUTION_WORKER_TOKEN", "devmind-internal-worker-token")
RUNTIME_IMAGES = {
    "python": "python:3.12-slim",
    "node": "node:20-alpine",
    "shell": "alpine:3.20",
}

app = FastAPI(title="DevMind Isolated Execution Worker", version="2.0.0")


def require_worker_token(x_worker_token: Optional[str] = Header(default=None)) -> None:
    if not x_worker_token or x_worker_token != WORKER_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid worker token")


class ExecutePayload(BaseModel):
    project_id: str
    workspace_path: str
    command: str = Field(min_length=1, max_length=512)
    runtime: str = "python"
    timeout_seconds: int = Field(default=30, ge=5, le=120)
    cpu_limit: float = 1.0
    memory_limit: str = "512m"
    pids_limit: int = 64
    network_mode: str = "none"


class StopPayload(BaseModel):
    container_id: str


def _docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        proc = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=5)
        return proc.returncode == 0
    except Exception:
        return False


@app.get("/health")
def health():
    return {"status": "ok", "docker_available": _docker_available()}


@app.post("/execute", dependencies=[Depends(require_worker_token)])
def execute_container(body: ExecutePayload):
    if not _docker_available():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker daemon is unavailable. Host fallback is forbidden.",
        )
    ws = Path(body.workspace_path).resolve()
    if not ws.exists() or not ws.is_dir():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid workspace path")

    image = RUNTIME_IMAGES.get(body.runtime, RUNTIME_IMAGES["python"])
    container_name = f"devmind-exec-{uuid.uuid4().hex[:12]}"
    cmd_parts = shlex.split(body.command)
    docker_cmd = [
        "docker", "run", "--rm",
        "--name", container_name,
        "--user", "10001:10001",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--network={body.network_mode}",
        f"--cpus={body.cpu_limit}",
        f"--memory={body.memory_limit}",
        f"--pids-limit={body.pids_limit}",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-v", f"{ws}:/workspace:rw",
        "-w", "/workspace",
        image,
        *cmd_parts,
    ]
    try:
        proc = subprocess.run(
            docker_cmd,
            capture_output=True,
            text=True,
            timeout=body.timeout_seconds,
            shell=False,
        )
        return {
            "status": "completed" if proc.returncode == 0 else "failed",
            "container_id": container_name,
            "exit_code": proc.returncode,
            "stdout": proc.stdout[:65536],
            "stderr": proc.stderr[:65536],
        }
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=5)
        return {
            "status": "timeout",
            "container_id": container_name,
            "exit_code": 124,
            "stdout": "",
            "stderr": f"Execution exceeded {body.timeout_seconds}s timeout",
        }


@app.post("/stop", dependencies=[Depends(require_worker_token)])
def stop_container(body: StopPayload):
    if not _docker_available():
        return {"stopped": False, "reason": "Docker unavailable"}
    proc = subprocess.run(["docker", "rm", "-f", body.container_id], capture_output=True, text=True, timeout=10)
    return {"stopped": proc.returncode == 0, "output": proc.stdout or proc.stderr}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("EXECUTION_WORKER_PORT", "8090")))
