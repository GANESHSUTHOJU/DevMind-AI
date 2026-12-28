from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.memory.service import search_memories, store_memory
from app.models.auth import User
from app.models.knowledge import ArchitectureDecision, KnowledgeDocument, ProjectMemory
from app.models.project import ProjectFile
from app.rag.knowledge_graph import build_repository_knowledge_graph
from app.rag.retriever import index_project_incremental, retrieve_project_context
from app.schemas.knowledge import MemoryCreateRequest, MemoryResponse, RetrievalRequest
from app.security.deps import get_current_user, verify_project_access
from app.services.project_service import upsert_project_file

router = APIRouter(tags=["Intelligence, Memory & Documentation"])


@router.post("/intelligence/{project_id}/index")
def reindex_repository(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    stats = index_project_incremental(db, project_id)
    return {"project_id": project_id, **stats}


@router.get("/intelligence/{project_id}/graph")
def get_repository_graph(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        .scalars()
        .all()
    )
    return build_repository_knowledge_graph(files)


@router.get("/intelligence/{project_id}/documents")
def list_indexed_documents(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    docs = (
        db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.project_id == project_id)
            .order_by(KnowledgeDocument.source_path.asc())
        )
        .scalars()
        .all()
    )
    return {
        "documents": [
            {
                "id": d.id,
                "source_path": d.source_path,
                "doc_type": d.doc_type,
                "chunk_index": d.chunk_index,
                "symbols": d.symbols_json,
                "embedding_model": d.embedding_model,
                "updated_at": d.updated_at.isoformat(),
            }
            for d in docs
        ]
    }


@router.post("/intelligence/retrieve")
def run_rag_retrieval(
    body: RetrievalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, body.project_id, current_user)
    return retrieve_project_context(
        db=db,
        project_id=body.project_id,
        query=body.query,
        strategy=body.strategy,
        file_path_filter=body.file_path_filter,
        top_k=body.top_k,
    )


@router.post("/memory", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory_entry(
    body: MemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, body.project_id, current_user)
    m = store_memory(
        db=db,
        project_id=body.project_id,
        memory_type=body.memory_type,
        title=body.title,
        content=body.content,
        source=body.source,
    )
    return MemoryResponse(
        id=m.id,
        project_id=m.project_id,
        memory_type=m.memory_type,
        title=m.title,
        content=m.content,
        source=m.source,
        relevance_score=m.relevance_score,
        created_at=m.created_at,
    )


@router.get("/memory/{project_id}", response_model=List[MemoryResponse])
def list_or_search_memory(
    project_id: str,
    q: str = Query(default=""),
    memory_type: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = search_memories(db, project_id=project_id, query=q, memory_type=memory_type)
    return [
        MemoryResponse(
            id=m.id,
            project_id=m.project_id,
            memory_type=m.memory_type,
            title=m.title,
            content=m.content,
            source=m.source,
            relevance_score=m.relevance_score,
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.delete("/memory/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory_entry(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = db.execute(select(ProjectMemory).where(ProjectMemory.id == memory_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found")
    verify_project_access(db, m.project_id, current_user)
    db.delete(m)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/docs/{project_id}/generate")
def generate_project_documentation(
    project_id: str,
    doc_kind: str = Query(default="readme", pattern=r"^(readme|api|architecture|changelog|deployment)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        .scalars()
        .all()
    )
    kg = build_repository_knowledge_graph(files)

    endpoints = [ep for n in kg["nodes"] for ep in n.get("endpoints", [])]
    models = [m for n in kg["nodes"] for m in n.get("db_models", [])]

    if doc_kind == "api":
        path = "docs/API.md"
        ep_lines = "\n".join(f"- `{ep}`" for ep in endpoints) or "- No endpoints detected yet"
        content = f"# {project.name} — API Documentation\n\n## Detected Endpoints\n{ep_lines}\n"
    elif doc_kind == "architecture":
        path = "docs/ARCHITECTURE.md"
        node_lines = "\n".join(
            f"- `{n['id']}` ({n['language']}, {n['lines']} lines, symbols: {', '.join(n['symbols'][:6])})"
            for n in kg["nodes"]
        )
        model_lines = "\n".join(f"- `{m}`" for m in models) or "- None detected"
        content = (
            f"# {project.name} — Architecture\n\n"
            f"## Modules\n{node_lines or '- No files'}\n\n"
            f"## Database Models\n{model_lines}\n"
        )
    elif doc_kind == "changelog":
        path = "CHANGELOG.md"
        content = f"# Changelog — {project.name}\n\n## Unreleased\n- Active files: {kg['summary']['total_files']}\n"
    elif doc_kind == "deployment":
        path = "docs/DEPLOYMENT.md"
        content = (
            f"# Deployment Guide — {project.name}\n\n"
            "## Prerequisites\n- Docker & Docker Compose\n- Configured `.env` variables\n"
        )
    else:
        path = "README.md"
        file_lines = "\n".join(f"- `{f.path}` ({f.language})" for f in files)
        content = (
            f"# {project.name}\n\n{project.description}\n\n"
            f"## Files ({len(files)})\n{file_lines or '- Empty workspace'}\n"
        )

    saved = upsert_project_file(
        db,
        project,
        path=path,
        content=content,
        author_type="agent",
        author_id="documenter",
        commit_message=f"Generate {path}",
    )
    return {"path": saved.path, "content": saved.content, "version": saved.version}


@router.get("/docs/{project_id}/adrs")
def list_adrs(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(ArchitectureDecision)
            .where(ArchitectureDecision.project_id == project_id)
            .order_by(ArchitectureDecision.adr_number.asc())
        )
        .scalars()
        .all()
    )
    return {
        "adrs": [
            {
                "id": a.id,
                "adr_number": a.adr_number,
                "title": a.title,
                "status": a.status,
                "context": a.context,
                "decision": a.decision,
                "consequences": a.consequences,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }
