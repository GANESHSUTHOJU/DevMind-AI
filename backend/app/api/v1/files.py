from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.events.bus import event_emitter
from app.models.auth import User
from app.models.project import FileVersion, ProjectFile
from app.schemas.project import (
    FileResponse,
    FileTreeItem,
    FileUpsertRequest,
    FileVersionResponse,
    ProjectSearchHit,
)
from app.security.deps import get_current_user, verify_project_access
from app.security.upload_guard import sanitize_relative_path
from app.services.project_service import (
    delete_project_file,
    search_project_files,
    upsert_project_file,
)

router = APIRouter(prefix="/files", tags=["Files"])


@router.get("/{project_id}", response_model=List[FileTreeItem])
def list_project_files(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    files = (
        db.execute(
            select(ProjectFile)
            .where(ProjectFile.project_id == project_id)
            .order_by(ProjectFile.path.asc())
        )
        .scalars()
        .all()
    )
    return [
        FileTreeItem(
            id=f.id,
            path=f.path,
            language=f.language,
            size_bytes=f.size_bytes,
            version=f.version,
            updated_at=f.updated_at,
        )
        for f in files
    ]


@router.get("/{project_id}/content", response_model=FileResponse)
def get_file_content(
    project_id: str,
    path: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    safe_path = sanitize_relative_path(path)
    f = db.execute(
        select(ProjectFile).where(
            ProjectFile.project_id == project_id, ProjectFile.path == safe_path
        )
    ).scalar_one_or_none()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return FileResponse(
        id=f.id,
        project_id=f.project_id,
        path=f.path,
        language=f.language,
        content=f.content,
        size_bytes=f.size_bytes,
        sha256=f.sha256,
        version=f.version,
        updated_at=f.updated_at,
    )


@router.put("/{project_id}", response_model=FileResponse)
async def upsert_file(
    project_id: str,
    body: FileUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    f = upsert_project_file(
        db=db,
        project=project,
        path=body.path,
        content=body.content,
        author_type="user",
        author_id=current_user.id,
        commit_message=body.commit_message,
    )
    await event_emitter.emit(
        db,
        project.id,
        "file.changed",
        {"path": f.path, "version": f.version},
    )
    return FileResponse(
        id=f.id,
        project_id=f.project_id,
        path=f.path,
        language=f.language,
        content=f.content,
        size_bytes=f.size_bytes,
        sha256=f.sha256,
        version=f.version,
        updated_at=f.updated_at,
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_file(
    project_id: str,
    path: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    delete_project_file(db, project, path)
    await event_emitter.emit(db, project.id, "file.changed", {"path": path, "deleted": True})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/versions", response_model=List[FileVersionResponse])
def get_file_versions(
    project_id: str,
    path: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    safe_path = sanitize_relative_path(path)
    f = db.execute(
        select(ProjectFile).where(
            ProjectFile.project_id == project_id, ProjectFile.path == safe_path
        )
    ).scalar_one_or_none()
    if f is None:
        return []
    versions = (
        db.execute(
            select(FileVersion)
            .where(FileVersion.file_id == f.id)
            .order_by(FileVersion.version_number.desc())
        )
        .scalars()
        .all()
    )
    return [
        FileVersionResponse(
            id=v.id,
            version_number=v.version_number,
            sha256=v.sha256,
            author_type=v.author_type,
            commit_message=v.commit_message,
            content=v.content,
            created_at=v.created_at,
        )
        for v in versions
    ]


@router.get("/{project_id}/search", response_model=List[ProjectSearchHit])
def search_files(
    project_id: str,
    q: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    hits = search_project_files(db, project_id, q)
    return [ProjectSearchHit(path=p, line_number=ln, line_text=txt) for p, ln, txt in hits]
