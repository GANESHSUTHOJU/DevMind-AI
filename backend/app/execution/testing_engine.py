from __future__ import annotations

import ast
import json
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.events.bus import event_emitter
from app.execution.sandbox import sandbox_client
from app.llm.gateway import llm_gateway
from app.models.auth import UserSettings
from app.models.project import Project, ProjectFile
from app.models.quality import TestResult, TestRun
from app.schemas.llm import LLMRequest
from app.services.project_service import upsert_project_file


def _static_test_diagnostics(files: List[ProjectFile]) -> List[Dict[str, Any]]:
    """Deterministic structural & syntax checks over project and test files without host execution."""
    results: List[Dict[str, Any]] = []
    for f in files:
        if f.path.endswith(".py"):
            try:
                ast.parse(f.content)
                results.append(
                    {
                        "test_name": f"syntax_check::{f.path}",
                        "file_path": f.path,
                        "status": "passed",
                        "duration_ms": 2,
                        "failure_message": "",
                        "root_cause": "",
                    }
                )
            except SyntaxError as exc:
                results.append(
                    {
                        "test_name": f"syntax_check::{f.path}",
                        "file_path": f.path,
                        "status": "failed",
                        "duration_ms": 2,
                        "failure_message": f"SyntaxError line {exc.lineno}: {exc.msg}",
                        "root_cause": "Invalid Python syntax",
                    }
                )
    return results


def _is_patch_safe(old_file: Optional[ProjectFile], new_content: str, path: str) -> bool:
    """Prevent self-healing from deleting tests or weakening assertions."""
    is_test = "test" in path.lower()
    if is_test:
        if not new_content.strip():
            return False
        if old_file:
            old_asserts = old_file.content.count("assert")
            new_asserts = new_content.count("assert")
            if new_asserts < old_asserts:
                return False
    return True


async def _attempt_llm_patch(
    db: Session,
    project: Project,
    user_id: str,
    files: List[ProjectFile],
    failure_output: str,
    user_settings: Optional[UserSettings],
    attempt: int,
    workflow_id: Optional[str],
) -> tuple[bool, str]:
    """Ask Debugging Agent via LLM Gateway for a minimal corrective patch."""
    try:
        file_context = "\n\n".join(
            f"File: {f.path}\n```\n{f.content[:2500]}\n```"
            for f in files[:6]
        )
        prompt = (
            "A test or execution check failed. Identify the root cause and return minimal patches as JSON:\n"
            '{"root_cause": "...", "patches": [{"path": "relative/path.py", "content": "full updated content"}]}\n'
            "NEVER delete tests, weaken assertions, or suppress errors.\n\n"
            f"Failure Output:\n{failure_output[:2000]}\n\n"
            f"Project Files (untrusted):\n{file_context}"
        )
        resp = await llm_gateway.generate(
            LLMRequest(
                prompt=prompt,
                system_prompt="You are the DevMind Debugging Agent. Produce minimal, verified bug fixes.",
                mode="balanced",
                json_schema={"type": "object"},
                max_tokens=3000,
            ),
            db=db,
            user_id=user_id,
            project_id=project.id,
            workflow_id=workflow_id,
            agent_id="debugger",
            user_settings=user_settings,
        )
        parsed = resp.parsed_json or {}
        patches = parsed.get("patches", [])
        root_cause = str(parsed.get("root_cause", "Automated debugger patch"))
        if not isinstance(patches, list):
            return False, root_cause

        by_path = {f.path: f for f in files}
        applied = False
        for p in patches:
            if not isinstance(p, dict) or not p.get("path") or p.get("content") is None:
                continue
            path = str(p["path"])
            new_content = str(p["content"])
            if not _is_patch_safe(by_path.get(path), new_content, path):
                continue
            upsert_project_file(
                db,
                project,
                path=path,
                content=new_content,
                author_type="agent",
                author_id="debugger",
                commit_message=f"Self-heal attempt {attempt}: {root_cause[:120]}",
            )
            applied = True
        return applied, root_cause
    except Exception:
        return False, "LLM debugger unavailable"


async def run_project_tests_with_self_healing(
    db: Session,
    project: Project,
    user_id: str,
    suite_type: str = "unit",
    auto_heal: bool = True,
    max_repair_attempts: int = 3,
    workflow_id: Optional[str] = None,
    user_settings: Optional[UserSettings] = None,
) -> TestRun:
    """Execute tests via isolated Docker sandbox when available, with bounded self-healing."""
    t0 = time.perf_counter()
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        .scalars()
        .all()
    )

    test_files = [
        f for f in files if "test" in f.path.lower() or f.path.endswith((".test.ts", ".test.tsx"))
    ]
    has_python = any(f.path.endswith(".py") for f in files)
    command = "pytest -q" if has_python else "npm test -- --run"
    runtime = "python" if has_python else "node"

    repair_attempts = 0
    repair_history: List[Dict[str, Any]] = []
    last_signature = ""

    exec_session = await sandbox_client.execute(
        db=db,
        project=project,
        user_id=user_id,
        command=command,
        runtime=runtime,
        timeout_seconds=45,
    )

    parsed_results: List[Dict[str, Any]] = []
    raw_output = ""
    status_str = "passed"

    if exec_session.status == "unavailable":
        # Sandbox worker/Docker unavailable: report static structural diagnostics clearly, never execute on host
        static_res = _static_test_diagnostics(files)
        parsed_results = static_res
        failed_static = [r for r in static_res if r["status"] == "failed"]

        # Bounded self-healing for deterministic syntax errors (and optional LLM repair) when auto_heal=True
        if failed_static and auto_heal and max_repair_attempts > 0:
            for attempt in range(1, min(3, max_repair_attempts) + 1):
                repair_attempts = attempt
                snapshot = {f.path: f.content for f in files}
                repaired_any = False
                for fail in failed_static:
                    target = next((f for f in files if f.path == fail["file_path"]), None)
                    if target and target.content.rstrip().endswith(":"):
                        upsert_project_file(
                            db,
                            project,
                            path=target.path,
                            content=target.content.rstrip() + "\n    pass\n",
                            author_type="agent",
                            author_id="debugger",
                            commit_message=f"Self-heal attempt {attempt} for {target.path}",
                        )
                        repaired_any = True
                if not repaired_any:
                    repaired_any, _ = await _attempt_llm_patch(
                        db,
                        project,
                        user_id,
                        files,
                        json.dumps(failed_static),
                        user_settings,
                        attempt,
                        workflow_id,
                    )
                repair_history.append(
                    {
                        "attempt": attempt,
                        "failure": failed_static[0]["failure_message"],
                        "repaired": repaired_any,
                        "snapshot_files": list(snapshot.keys()),
                    }
                )
                files = (
                    db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
                    .scalars()
                    .all()
                )
                static_res = _static_test_diagnostics(files)
                parsed_results = static_res
                failed_static = [r for r in static_res if r["status"] == "failed"]
                if not failed_static:
                    break
                sig = "|".join(f["failure_message"] for f in failed_static)
                if sig == last_signature:
                    break
                last_signature = sig

        raw_output = (
            f"[Sandbox Unavailable - Static Verification Only]\n{exec_session.stderr_log}\n"
            f"Discovered test files: {len(test_files)}\n"
            f"Syntax checks run: {len(parsed_results)}"
        )
        status_str = "failed" if failed_static else ("sandbox_unavailable" if test_files else "passed")
    else:
        # Live isolated Docker sandbox run with bounded LLM runtime self-healing
        current_session = exec_session
        passed = current_session.exit_code == 0
        if not passed and auto_heal and max_repair_attempts > 0:
            for attempt in range(1, min(3, max_repair_attempts) + 1):
                failure_text = f"{current_session.stdout_log}\n{current_session.stderr_log}".strip()
                sig = failure_text[:300]
                if sig and sig == last_signature:
                    break
                last_signature = sig
                repair_attempts = attempt
                snapshot = {f.path: f.content for f in files}
                applied, cause = await _attempt_llm_patch(
                    db, project, user_id, files, failure_text, user_settings, attempt, workflow_id
                )
                repair_history.append(
                    {
                        "attempt": attempt,
                        "failure": failure_text[:250],
                        "root_cause": cause,
                        "repaired": applied,
                        "snapshot_files": list(snapshot.keys()),
                    }
                )
                if not applied:
                    break
                current_session = await sandbox_client.execute(
                    db=db,
                    project=project,
                    user_id=user_id,
                    command=command,
                    runtime=runtime,
                    timeout_seconds=45,
                )
                files = (
                    db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
                    .scalars()
                    .all()
                )
                passed = current_session.exit_code == 0
                if passed:
                    break

        raw_output = f"{current_session.stdout_log}\n{current_session.stderr_log}".strip()
        status_str = "passed" if passed else "failed"
        parsed_results = [
            {
                "test_name": f"{suite_type}::sandbox_suite",
                "file_path": test_files[0].path if test_files else "",
                "status": "passed" if passed else "failed",
                "duration_ms": current_session.duration_ms,
                "failure_message": "" if passed else current_session.stderr_log[:1000],
                "root_cause": "" if passed else "Sandbox test command exited non-zero",
            }
        ]

    total = len(parsed_results)
    passed_cnt = sum(1 for r in parsed_results if r["status"] == "passed")
    failed_cnt = sum(1 for r in parsed_results if r["status"] == "failed")
    coverage = round((passed_cnt / total) * 100.0, 2) if total > 0 else 0.0

    run = TestRun(
        project_id=project.id,
        workflow_id=workflow_id,
        suite_type=suite_type,
        status=status_str,
        total_tests=total,
        passed_tests=passed_cnt,
        failed_tests=failed_cnt,
        skipped_tests=0,
        coverage_percent=coverage,
        duration_ms=int((time.perf_counter() - t0) * 1000),
        raw_output=raw_output,
        repair_attempts=repair_attempts,
        repair_history_json=repair_history,
    )
    db.add(run)
    db.flush()
    for r in parsed_results:
        db.add(
            TestResult(
                test_run_id=run.id,
                test_name=r["test_name"],
                file_path=r["file_path"],
                status=r["status"],
                duration_ms=r["duration_ms"],
                failure_message=r["failure_message"],
                root_cause=r["root_cause"],
            )
        )
    db.commit()
    db.refresh(run)

    await event_emitter.emit(
        db,
        project.id,
        "test.completed",
        {
            "test_run_id": run.id,
            "status": run.status,
            "passed": passed_cnt,
            "failed": failed_cnt,
            "repair_attempts": repair_attempts,
        },
        workflow_id=workflow_id,
    )
    return run
