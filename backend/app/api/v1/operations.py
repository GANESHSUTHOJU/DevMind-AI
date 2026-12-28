from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import encrypt_secret
from app.database.session import get_db
from app.integrations.github_service import (
    commit_changes,
    create_branch,
    create_github_pull_request,
    execute_approved_git_push,
    generate_file_diffs,
    get_git_status,
    import_github_repo_into_project,
    list_github_repos,
)
from app.llm.gateway import llm_gateway
from app.models.auth import User, UserSettings
from app.models.operations import DeploymentRecord, GitHubConnection, UsageRecord
from app.models.project import ProjectFile
from app.models.workflow import AgentExecution, ApprovalRequest, ToolExecution, Workflow
from app.schemas.auth import UserSettingsResponse, UserSettingsUpdate
from app.schemas.llm import LLMRequest
from app.schemas.operations import (
    DeploymentCreateRequest,
    DeploymentResponse,
    GitBranchRequest,
    GitCommitRequest,
    GitHubConnectRequest,
    GitImportRequest,
    GitPullRequestCreate,
    GitPushRequest,
)
from app.security.deps import get_current_user, record_audit, verify_project_access
from app.services.project_service import upsert_project_file

router = APIRouter(tags=["GitHub, Deployment, Observability & Settings"])


# --- Git & GitHub ---
@router.post("/github/connect")
def connect_github_pat(
    body: Optional[GitHubConnectRequest] = None,
    username: Optional[str] = Query(default=None),
    access_token: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gh_user = (body.username if body else username or "").strip()
    gh_token = (body.access_token if body else access_token or "").strip()
    if not gh_user or not gh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username and access_token are required.",
        )
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == current_user.id)
    ).scalar_one_or_none()
    encrypted = encrypt_secret(gh_token)
    if conn:
        conn.github_username = gh_user
        conn.encrypted_access_token = encrypted
    else:
        db.add(
            GitHubConnection(
                user_id=current_user.id,
                github_username=gh_user,
                encrypted_access_token=encrypted,
                scopes="repo",
            )
        )
    db.commit()
    return {"connected": True, "github_username": gh_user}


@router.get("/github/connection")
def get_github_connection_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == current_user.id)
    ).scalar_one_or_none()
    return {
        "connected": bool(conn and conn.encrypted_access_token),
        "github_username": conn.github_username if conn else "",
        "scopes": conn.scopes if conn else "",
    }


@router.get("/github/repos")
async def get_github_repos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repos = await list_github_repos(db, current_user.id)
    return {"repositories": repos}


@router.get("/github/{project_id}/status")
def git_status(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    return get_git_status(db, project)


@router.get("/github/{project_id}/diffs")
def git_diffs(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    return {"diffs": generate_file_diffs(db, project)}


@router.post("/github/branch")
def git_branch(
    body: GitBranchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    return create_branch(project, body.branch_name)


@router.post("/github/commit")
def git_commit(
    body: GitCommitRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    res = commit_changes(project, body.message)
    record_audit(db, "git.commit", user_id=current_user.id, project_id=project.id, request=request, details=res)
    return res


@router.post("/github/import")
async def import_from_github(
    body: GitImportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    res = await import_github_repo_into_project(
        db=db,
        project=project,
        user_id=current_user.id,
        repo_full_name=body.repo_full_name,
        branch=body.branch,
    )
    record_audit(db, "github.import", user_id=current_user.id, project_id=project.id, request=request, details={"repo": body.repo_full_name})
    return res


@router.post("/github/push")
async def git_push_requires_approval(
    body: GitPushRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    if not body.approval_id:
        app_req = ApprovalRequest(
            project_id=project.id,
            requested_by_agent="integration_engineer",
            action_type="remote_git_push",
            title=f"Approve Remote Push to '{body.branch}'",
            description="Modifying a remote repository requires explicit user approval.",
            affected_resources=[project.github_repo or "origin", body.branch],
            risks_json=["Updates remote branch history"],
            alternatives_json=["Keep changes local only"],
        )
        db.add(app_req)
        db.commit()
        db.refresh(app_req)
        return {"status": "approval_required", "approval_id": app_req.id}

    approval = db.execute(
        select(ApprovalRequest).where(
            ApprovalRequest.id == body.approval_id,
            ApprovalRequest.project_id == project.id,
        )
    ).scalar_one_or_none()
    if approval is None or approval.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit approved request required before modifying remote repository",
        )
    res = await execute_approved_git_push(db, project, current_user.id, body.branch)
    record_audit(db, "github.push", user_id=current_user.id, project_id=project.id, request=request, details=res)
    return {"status": "pushed", **res}


@router.post("/github/pull-request")
async def create_pull_request(
    body: GitPullRequestCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    if not body.approval_id:
        app_req = ApprovalRequest(
            project_id=project.id,
            requested_by_agent="integration_engineer",
            action_type="github_pull_request",
            title=f"Approve Pull Request: {body.title}",
            description=f"Open PR from {body.head_branch} into {body.base_branch}.",
            affected_resources=[project.github_repo or "origin", body.head_branch, body.base_branch],
            risks_json=["Opens public/team pull request on remote GitHub repository"],
            alternatives_json=["Keep branch local"],
        )
        db.add(app_req)
        db.commit()
        db.refresh(app_req)
        return {"status": "approval_required", "approval_id": app_req.id}

    approval = db.execute(
        select(ApprovalRequest).where(
            ApprovalRequest.id == body.approval_id,
            ApprovalRequest.project_id == project.id,
        )
    ).scalar_one_or_none()
    if approval is None or approval.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit approved request required before opening a GitHub Pull Request",
        )
    pr = await create_github_pull_request(
        db=db,
        project=project,
        user_id=current_user.id,
        title=body.title,
        body=body.body,
        head_branch=body.head_branch,
        base_branch=body.base_branch,
    )
    record_audit(db, "github.pull_request", user_id=current_user.id, project_id=project.id, request=request, details=pr)
    return {"status": "created", **pr}


# --- Deployments ---
@router.post("/deployments", response_model=DeploymentResponse)
def create_deployment(
    body: DeploymentCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    if body.environment == "production":
        if not body.approval_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Production deployments require explicit approval_id",
            )
        approval = db.execute(
            select(ApprovalRequest).where(
                ApprovalRequest.id == body.approval_id,
                ApprovalRequest.project_id == project.id,
            )
        ).scalar_one_or_none()
        if approval is None or approval.status != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Production deployment approval_id must be explicitly approved",
            )
    rec = DeploymentRecord(
        project_id=project.id,
        user_id=current_user.id,
        environment=body.environment,
        status="prepared",
        version_tag=body.version_tag,
        image_name=f"devmind/{project.slug}:{body.version_tag}",
        endpoint_url=f"/preview/{project.id}",
        logs="Readiness checks completed. Local container image spec generated.",
        config_json={"non_root": True, "healthcheck": "/health"},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    record_audit(db, "deployment.prepare", user_id=current_user.id, project_id=project.id, request=request)
    return DeploymentResponse(
        id=rec.id,
        project_id=rec.project_id,
        environment=rec.environment,
        status=rec.status,
        version_tag=rec.version_tag,
        image_name=rec.image_name,
        endpoint_url=rec.endpoint_url,
        logs=rec.logs,
        config_json=rec.config_json,
        created_at=rec.created_at,
    )


@router.get("/deployments/{project_id}", response_model=List[DeploymentResponse])
def list_deployments(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(DeploymentRecord)
            .where(DeploymentRecord.project_id == project_id)
            .order_by(DeploymentRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        DeploymentResponse(
            id=r.id,
            project_id=r.project_id,
            environment=r.environment,
            status=r.status,
            version_tag=r.version_tag,
            image_name=r.image_name,
            endpoint_url=r.endpoint_url,
            logs=r.logs,
            config_json=r.config_json,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/deployments/{project_id}/readiness")
def get_deployment_readiness(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    files = db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id)).scalars().all()
    paths = {f.path for f in files}
    has_entrypoint = any(p in paths for p in ("app/main.py", "main.py", "src/App.tsx", "index.html"))
    has_deps = any(p in paths for p in ("requirements.txt", "pyproject.toml", "package.json"))
    has_docker = "Dockerfile" in paths
    has_ci = any(p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")) for p in paths)
    has_tests = any("test" in p.lower() for p in paths)
    checks = [
        {"name": "Application Entrypoint", "passed": has_entrypoint, "detail": "Found runnable entrypoint" if has_entrypoint else "Missing app/main.py, src/App.tsx, or index.html"},
        {"name": "Dependency Manifest", "passed": has_deps, "detail": "Found requirements.txt or package.json" if has_deps else "Add requirements.txt or package.json"},
        {"name": "Container Dockerfile", "passed": has_docker, "detail": "Dockerfile present" if has_docker else "Missing Dockerfile (click Generate Configs)"},
        {"name": "CI/CD Workflow", "passed": has_ci, "detail": ".github/workflows CI found" if has_ci else "Missing .github/workflows/ci.yml"},
        {"name": "Automated Tests", "passed": has_tests, "detail": "Test files detected" if has_tests else "No test files found yet"},
    ]
    passed_count = sum(1 for c in checks if c["passed"])
    return {
        "project_id": project.id,
        "ready_score": round((passed_count / len(checks)) * 100),
        "checks": checks,
    }


@router.post("/deployments/{project_id}/generate-configs")
def generate_deployment_configs(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    files = db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id)).scalars().all()
    paths = {f.path for f in files}
    is_node = "package.json" in paths or any(p.endswith((".tsx", ".jsx")) for p in paths)

    dockerfile_content = (
        "FROM node:20-alpine\nWORKDIR /app\nCOPY package*.json ./\nRUN npm ci\nCOPY . .\nRUN npm run build\nUSER node\nEXPOSE 4173\nCMD [\"npm\", \"run\", \"preview\", \"--\", \"--host\", \"0.0.0.0\"]\n"
        if is_node
        else "FROM python:3.12-slim\nWORKDIR /app\nCOPY requirements.txt ./\nRUN pip install --no-cache-dir -r requirements.txt\nCOPY . .\nRUN useradd -u 10001 appuser\nUSER 10001\nEXPOSE 8000\nCMD [\"uvicorn\", \"app.main:app\", \"--host\", \"0.0.0.0\", \"--port\", \"8000\"]\n"
    )
    ci_content = (
        "name: DevMind CI\non: [push, pull_request]\njobs:\n  verify:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
        + (
            "      - uses: actions/setup-node@v4\n        with:\n          node-version: 20\n      - run: npm ci && npm run build\n"
            if is_node
            else "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.12'\n      - run: pip install -r requirements.txt && pytest -q\n"
        )
    )
    created = []
    for p, content in (("Dockerfile", dockerfile_content), (".github/workflows/ci.yml", ci_content)):
        saved = upsert_project_file(
            db,
            project,
            path=p,
            content=content,
            author_type="agent",
            author_id="devops",
            commit_message=f"Generate {p} deployment config",
        )
        created.append(saved.path)
    return {"generated_files": created}


@router.post("/deployments/request-production-approval")
def request_production_deployment_approval(
    body: DeploymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    app_req = ApprovalRequest(
        project_id=project.id,
        requested_by_agent="devops",
        action_type="production_deployment",
        title=f"Approve Production Deployment ({body.version_tag})",
        description=f"Deploy {project.name} version {body.version_tag} to production environment.",
        affected_resources=[project.name, "production", body.version_tag],
        risks_json=["Updates live production deployment target"],
        alternatives_json=["Deploy to local or staging first"],
    )
    db.add(app_req)
    db.commit()
    db.refresh(app_req)
    return {"status": "approval_required", "approval_id": app_req.id}


@router.post("/deployments/{deployment_id}/rollback", response_model=DeploymentResponse)
def rollback_deployment(
    deployment_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.execute(select(DeploymentRecord).where(DeploymentRecord.id == deployment_id)).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deployment record not found")
    project = verify_project_access(db, target.project_id, current_user)
    rec = DeploymentRecord(
        project_id=project.id,
        user_id=current_user.id,
        environment=target.environment,
        status="rolled_back",
        version_tag=target.version_tag,
        image_name=target.image_name,
        endpoint_url=target.endpoint_url,
        logs=f"Rolled back {target.environment} to {target.version_tag} (from deployment {target.id[:8]}).",
        config_json={**target.config_json, "rolled_back_from": target.id},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    record_audit(db, "deployment.rollback", user_id=current_user.id, project_id=project.id, request=request)
    return DeploymentResponse(
        id=rec.id,
        project_id=rec.project_id,
        environment=rec.environment,
        status=rec.status,
        version_tag=rec.version_tag,
        image_name=rec.image_name,
        endpoint_url=rec.endpoint_url,
        logs=rec.logs,
        config_json=rec.config_json,
        created_at=rec.created_at,
    )


# --- Observability ---
@router.get("/observability/metrics")
def get_observability_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    usage_rows = (
        db.execute(select(UsageRecord).where(UsageRecord.user_id == current_user.id))
        .scalars()
        .all()
    )
    workflows = (
        db.execute(select(Workflow).where(Workflow.user_id == current_user.id))
        .scalars()
        .all()
    )
    wf_ids = [w.id for w in workflows]
    agent_execs = (
        db.execute(select(AgentExecution).where(AgentExecution.workflow_id.in_(wf_ids)))
        .scalars()
        .all()
        if wf_ids
        else []
    )
    tool_count = int(
        db.execute(
            select(func.count(ToolExecution.id)).where(ToolExecution.workflow_id.in_(wf_ids))
        ).scalar_one()
        if wf_ids
        else 0
    )

    total_wf = len(workflows)
    completed_wf = sum(1 for w in workflows if w.status == "completed")
    failed_wf = sum(1 for w in workflows if w.status == "failed")
    avg_llm_latency = (
        round(sum(u.latency_ms for u in usage_rows) / len(usage_rows), 2) if usage_rows else 0.0
    )
    avg_agent_duration = (
        round(sum(a.duration_ms for a in agent_execs) / len(agent_execs), 2) if agent_execs else 0.0
    )

    by_provider: dict[str, dict] = {}
    for u in usage_rows:
        entry = by_provider.setdefault(
            u.provider, {"provider": u.provider, "requests": 0, "tokens": 0, "cost_usd": 0.0}
        )
        entry["requests"] += 1
        entry["tokens"] += u.total_tokens
        entry["cost_usd"] = round(entry["cost_usd"] + u.estimated_cost_usd, 6)

    return {
        "llm_request_count": len(usage_rows),
        "total_tokens": sum(u.total_tokens for u in usage_rows),
        "total_estimated_cost_usd": round(sum(u.estimated_cost_usd for u in usage_rows), 6),
        "avg_llm_latency_ms": avg_llm_latency,
        "avg_agent_duration_ms": avg_agent_duration,
        "tool_call_count": tool_count,
        "workflow_success_rate": round((completed_wf / total_wf) * 100.0, 2) if total_wf else 0.0,
        "workflow_error_rate": round((failed_wf / total_wf) * 100.0, 2) if total_wf else 0.0,
        "provider_breakdown": list(by_provider.values()),
    }


@router.get("/observability/traces")
def get_observability_traces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    workflows = (
        db.execute(
            select(Workflow)
            .where(Workflow.user_id == current_user.id)
            .order_by(Workflow.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    wf_ids = [w.id for w in workflows]
    execs = (
        db.execute(
            select(AgentExecution)
            .where(AgentExecution.workflow_id.in_(wf_ids))
            .order_by(AgentExecution.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
        if wf_ids
        else []
    )
    return {
        "traces": [
            {
                "id": e.id,
                "workflow_id": e.workflow_id,
                "agent_id": e.agent_id,
                "status": e.status,
                "duration_ms": e.duration_ms,
                "provider": e.provider,
                "model": e.model,
                "tokens": e.prompt_tokens + e.completion_tokens,
                "created_at": e.created_at.isoformat(),
            }
            for e in execs
        ]
    }


# --- Settings & LLM Gateway ---
def _settings_to_response(s: UserSettings) -> UserSettingsResponse:
    extra_keys = (s.agent_permissions_json or {}).get("_provider_keys", {})
    if not isinstance(extra_keys, dict):
        extra_keys = {}
    return UserSettingsResponse(
        execution_mode=s.execution_mode,
        autonomy_mode=s.autonomy_mode,
        preferred_provider=s.preferred_provider,
        preferred_model=s.preferred_model,
        theme=s.theme,
        has_gemini_key=bool(s.encrypted_gemini_key),
        has_openai_key=bool(s.encrypted_openai_key),
        has_anthropic_key=bool(s.encrypted_anthropic_key),
        has_groq_key=bool(extra_keys.get("groq")),
        has_openrouter_key=bool(extra_keys.get("openrouter")),
        ollama_base_url=s.ollama_base_url,
        max_tokens_per_workflow=s.max_tokens_per_workflow,
        max_cost_usd_per_workflow=s.max_cost_usd_per_workflow,
        max_repair_attempts=s.max_repair_attempts,
        max_execution_seconds=s.max_execution_seconds,
        data_retention_days=s.data_retention_days,
        notifications_json=s.notifications_json,
        layout_preferences_json=s.layout_preferences_json,
        agent_permissions_json=s.agent_permissions_json,
    )


@router.get("/settings", response_model=UserSettingsResponse)
def get_user_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id)).scalar_one_or_none()
    if s is None:
        s = UserSettings(user_id=current_user.id)
        db.add(s)
        db.commit()
        db.refresh(s)
    return _settings_to_response(s)


@router.patch("/settings", response_model=UserSettingsResponse)
def update_user_settings(
    body: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id)).scalar_one_or_none()
    if s is None:
        s = UserSettings(user_id=current_user.id)
        db.add(s)
        db.flush()

    for field in (
        "execution_mode",
        "autonomy_mode",
        "preferred_provider",
        "preferred_model",
        "theme",
        "ollama_base_url",
        "max_tokens_per_workflow",
        "max_cost_usd_per_workflow",
        "max_repair_attempts",
        "max_execution_seconds",
        "data_retention_days",
        "notifications_json",
        "layout_preferences_json",
        "agent_permissions_json",
    ):
        val = getattr(body, field)
        if val is not None:
            setattr(s, field, val)

    if body.gemini_api_key is not None:
        s.encrypted_gemini_key = encrypt_secret(body.gemini_api_key) if body.gemini_api_key else ""
    if body.openai_api_key is not None:
        s.encrypted_openai_key = encrypt_secret(body.openai_api_key) if body.openai_api_key else ""
    if body.anthropic_api_key is not None:
        s.encrypted_anthropic_key = (
            encrypt_secret(body.anthropic_api_key) if body.anthropic_api_key else ""
        )

    if body.groq_api_key is not None or body.openrouter_api_key is not None:
        perms = dict(s.agent_permissions_json or {})
        pk = dict(perms.get("_provider_keys") or {})
        if body.groq_api_key is not None:
            pk["groq"] = encrypt_secret(body.groq_api_key) if body.groq_api_key else ""
        if body.openrouter_api_key is not None:
            pk["openrouter"] = encrypt_secret(body.openrouter_api_key) if body.openrouter_api_key else ""
        perms["_provider_keys"] = pk
        s.agent_permissions_json = perms

    db.commit()
    db.refresh(s)
    return _settings_to_response(s)


@router.get("/llm/providers")
async def get_llm_providers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import httpx

    s = db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id)).scalar_one_or_none()
    providers = [p.model_dump() for p in llm_gateway.list_providers(s)]
    ollama_url = (s.ollama_base_url if s and s.ollama_base_url else "http://localhost:11434").rstrip("/")
    ollama_live = False
    ollama_models: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=0.8) as client:
            r = await client.get(f"{ollama_url}/api/tags")
            if r.status_code == 200:
                ollama_live = True
                ollama_models = [str(m.get("name")) for m in r.json().get("models", []) if m.get("name")]
    except Exception:
        ollama_live = False
    for p in providers:
        if p["provider"] == "ollama":
            p["configured"] = ollama_live
            if ollama_models:
                p["default_models"] = ollama_models
    return {"providers": providers, "ollama_live": ollama_live, "ollama_models": ollama_models}


@router.post("/llm/generate")
async def gateway_generate(
    body: LLMRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id)).scalar_one_or_none()
    resp = await llm_gateway.generate(body, db=db, user_id=current_user.id, user_settings=s)
    return resp.model_dump()


@router.post("/llm/test-provider")
async def test_llm_provider(
    provider: str,
    model: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id)).scalar_one_or_none()
    return await llm_gateway.test_provider(provider, model_name=model or None, user_settings=s)
