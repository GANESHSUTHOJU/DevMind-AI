from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.integrations.github_service import import_github_repo_into_project
from app.models.auth import User, UserSettings
from app.models.operations import AuditLog, UsageRecord
from app.models.project import Project, ProjectFile, ProjectMember
from app.models.quality import TestRun
from app.models.workflow import AgentExecution, Task, Workflow
from app.schemas.project import (
    DashboardStatsResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.security.deps import get_current_user, record_audit, verify_project_access
from app.security.upload_guard import safe_extract_zip_to_memory, strip_common_zip_root
from app.services.multimodal_service import process_multimodal_upload
from app.services.project_service import (
    PROJECT_TEMPLATES,
    create_project,
    export_project_zip,
    upsert_project_file,
)

router = APIRouter(prefix="/projects", tags=["Projects"])


def _to_project_response(db: Session, p: Project) -> ProjectResponse:
    cnt = db.execute(
        select(func.count(ProjectFile.id)).where(ProjectFile.project_id == p.id)
    ).scalar_one()
    return ProjectResponse(
        id=p.id,
        owner_id=p.owner_id,
        name=p.name,
        slug=p.slug,
        description=p.description,
        status=p.status,
        tech_stack=p.tech_stack,
        source_type=p.source_type,
        github_repo=p.github_repo,
        default_branch=p.default_branch,
        autonomy_mode=p.autonomy_mode,
        file_count=int(cnt),
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


@router.get("/templates")
def get_templates():
    return {
        "templates": [
            {"id": k, "name": k.replace("-", " ").title(), "files": list(v.keys())}
            for k, v in PROJECT_TEMPLATES.items()
        ]
    }


@router.get("/dashboard", response_model=DashboardStatsResponse)
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    projects = (
        db.execute(
            select(Project)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == current_user.id)
        )
        .scalars()
        .all()
    )
    project_ids = [p.id for p in projects]
    active_projects = sum(1 for p in projects if p.status == "active")
    completed_projects = sum(1 for p in projects if p.status == "completed")

    running_workflows = 0
    active_agents = 0
    failed_tasks = 0
    test_success_rate = 0.0
    if project_ids:
        running_workflows = int(
            db.execute(
                select(func.count(Workflow.id)).where(
                    Workflow.project_id.in_(project_ids),
                    Workflow.status.in_(["running", "queued", "waiting_for_approval"]),
                )
            ).scalar_one()
        )
        active_agents = int(
            db.execute(
                select(func.count(AgentExecution.id)).where(
                    AgentExecution.project_id.in_(project_ids),
                    AgentExecution.status == "working",
                )
            ).scalar_one()
        )
        failed_tasks = int(
            db.execute(
                select(func.count(Task.id)).where(
                    Task.project_id.in_(project_ids),
                    Task.status == "failed",
                )
            ).scalar_one()
        )
        runs = (
            db.execute(select(TestRun).where(TestRun.project_id.in_(project_ids)))
            .scalars()
            .all()
        )
        total_t = sum(r.total_tests for r in runs)
        passed_t = sum(r.passed_tests for r in runs)
        test_success_rate = round((passed_t / total_t) * 100.0, 2) if total_t > 0 else 0.0

    usage_agg = db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.total_tokens), 0),
            func.coalesce(func.sum(UsageRecord.estimated_cost_usd), 0.0),
        ).where(UsageRecord.user_id == current_user.id)
    ).one()

    recent_logs = (
        db.execute(
            select(AuditLog)
            .where(AuditLog.user_id == current_user.id)
            .order_by(AuditLog.created_at.desc())
            .limit(12)
        )
        .scalars()
        .all()
    )

    return DashboardStatsResponse(
        total_projects=len(projects),
        active_projects=active_projects,
        completed_projects=completed_projects,
        running_workflows=running_workflows,
        active_agents=active_agents,
        failed_tasks=failed_tasks,
        test_success_rate=test_success_rate,
        total_tokens=int(usage_agg[0]),
        estimated_cost_usd=round(float(usage_agg[1]), 6),
        recent_activity=[
            {
                "id": log.id,
                "action": log.action,
                "project_id": log.project_id,
                "resource_type": log.resource_type,
                "created_at": log.created_at.isoformat(),
            }
            for log in recent_logs
        ],
    )


@router.get("", response_model=List[ProjectResponse])
def list_projects(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == current_user.id)
    )
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    if q:
        stmt = stmt.where(Project.name.ilike(f"%{q}%") | Project.description.ilike(f"%{q}%"))
    rows = db.execute(stmt.order_by(Project.updated_at.desc())).scalars().all()
    return [_to_project_response(db, p) for p in rows]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_new_project(
    body: ProjectCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = create_project(
        db=db,
        owner_id=current_user.id,
        name=body.name,
        description=body.description,
        source_type=body.source_type,
        template_id=body.template_id,
        github_repo=body.github_repo,
        autonomy_mode=body.autonomy_mode,
        tech_stack=body.tech_stack,
    )
    if body.source_type == "github_import" and body.github_repo:
        try:
            await import_github_repo_into_project(
                db=db,
                project=project,
                user_id=current_user.id,
                repo_full_name=body.github_repo,
            )
        except Exception as exc:
            record_audit(
                db,
                "github.import.deferred",
                user_id=current_user.id,
                project_id=project.id,
                resource_type="project",
                resource_id=project.id,
                details={"repo": body.github_repo, "reason": str(exc)[:300]},
                request=request,
            )
    record_audit(
        db,
        "project.create",
        user_id=current_user.id,
        project_id=project.id,
        resource_type="project",
        resource_id=project.id,
        request=request,
    )
    return _to_project_response(db, project)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    return _to_project_response(db, project)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    body: ProjectUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    if body.name is not None:
        project.name = body.name
    if body.description is not None:
        project.description = body.description
    if body.status is not None:
        project.status = body.status
    if body.autonomy_mode is not None:
        project.autonomy_mode = body.autonomy_mode
    if body.github_repo is not None:
        clean = body.github_repo.strip().strip("/")
        for prefix in ("https://github.com/", "http://github.com/"):
            if clean.lower().startswith(prefix):
                clean = clean[len(prefix) :]
        if clean.endswith(".git"):
            clean = clean[:-4]
        project.github_repo = clean.strip("/") or None
    if body.default_branch is not None and body.default_branch.strip():
        project.default_branch = body.default_branch.strip()
    if body.tech_stack is not None:
        project.tech_stack = body.tech_stack
    db.commit()
    db.refresh(project)
    return _to_project_response(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    db.delete(project)
    db.commit()
    record_audit(db, "project.delete", user_id=current_user.id, resource_type="project", resource_id=project_id, request=request)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/import-zip")
async def import_zip_into_project(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    raw = await file.read()
    max_bytes = get_settings().MAX_UPLOAD_SIZE_MB * 1024 * 1024
    entries = strip_common_zip_root(safe_extract_zip_to_memory(raw, max_bytes))
    imported = []
    for path, content in entries:
        saved = upsert_project_file(
            db,
            project,
            path=path,
            content=content,
            author_type="user",
            author_id=current_user.id,
            commit_message=f"Import {path} from ZIP",
        )
        imported.append(saved.path)
    record_audit(
        db,
        "project.import_zip",
        user_id=current_user.id,
        project_id=project.id,
        request=request,
        details={"file_count": len(imported)},
    )
    return {"imported_count": len(imported), "paths": imported}


@router.post("/{project_id}/upload")
async def upload_multimodal_artifact(
    project_id: str,
    file: UploadFile = File(...),
    instruction: str = Form(default="Analyze this artifact and extract engineering requirements."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    raw = await file.read()
    user_settings = db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    ).scalar_one_or_none()
    return await process_multimodal_upload(
        db=db,
        project=project,
        user_id=current_user.id,
        filename=file.filename or "artifact.txt",
        raw_bytes=raw,
        instruction=instruction,
        user_settings=user_settings,
    )


@router.post("/{project_id}/apply-template")
def apply_starter_template(
    project_id: str,
    template_id: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    template_files = PROJECT_TEMPLATES.get(template_id)
    if not template_files:
        return {"applied": False, "detail": "Unknown template"}
    written = []
    for path, content in template_files.items():
        saved = upsert_project_file(
            db,
            project,
            path=path,
            content=content,
            author_type="system",
            author_id=current_user.id,
            commit_message=f"Apply template {template_id}",
        )
        written.append(saved.path)
    return {"applied": True, "files": written}


@router.get("/{project_id}/export")
def export_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    zip_bytes = export_project_zip(db, project)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{project.slug}.zip"'},
    )
