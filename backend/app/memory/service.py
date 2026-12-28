from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import redact_secrets
from app.models.knowledge import ProjectMemory
from app.rag.embeddings import compute_local_embedding, cosine_similarity
from app.security.upload_guard import sha256_text


def store_memory(
    db: Session,
    project_id: str,
    memory_type: str,
    title: str,
    content: str,
    source: str = "system",
    metadata: Optional[Dict] = None,
) -> ProjectMemory:
    """Persist secret-redacted project memory with deduplication."""
    clean_content = redact_secrets(content)[:16000]
    clean_title = redact_secrets(title)[:200]
    digest = sha256_text(f"{memory_type}:{clean_title}:{clean_content}")

    existing = db.execute(
        select(ProjectMemory).where(
            ProjectMemory.project_id == project_id,
            ProjectMemory.content_hash == digest,
        )
    ).scalar_one_or_none()
    if existing:
        existing.relevance_score = min(1.0, existing.relevance_score + 0.05)
        db.commit()
        db.refresh(existing)
        return existing

    mem = ProjectMemory(
        project_id=project_id,
        memory_type=memory_type,
        title=clean_title,
        content=clean_content,
        source=source,
        content_hash=digest,
        relevance_score=1.0,
        metadata_json={
            **(metadata or {}),
            "embedding": compute_local_embedding(f"{clean_title}\n{clean_content}"),
        },
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return mem


def search_memories(
    db: Session,
    project_id: str,
    query: str = "",
    memory_type: Optional[str] = None,
    limit: int = 20,
) -> List[ProjectMemory]:
    stmt = select(ProjectMemory).where(ProjectMemory.project_id == project_id)
    if memory_type:
        stmt = stmt.where(ProjectMemory.memory_type == memory_type)
    items = db.execute(stmt.order_by(ProjectMemory.created_at.desc())).scalars().all()
    if not query.strip():
        return items[:limit]

    q_emb = compute_local_embedding(query)
    q_lower = query.lower()
    scored = []
    for item in items:
        emb = (item.metadata_json or {}).get("embedding") or compute_local_embedding(
            f"{item.title}\n{item.content}"
        )
        sim = cosine_similarity(q_emb, emb)
        kw = 0.35 if (q_lower in item.title.lower() or q_lower in item.content.lower()) else 0.0
        scored.append((sim + kw, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in scored[:limit]]


def purge_expired_memories(db: Session, project_id: str, retention_days: int) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    result = db.execute(
        delete(ProjectMemory).where(
            ProjectMemory.project_id == project_id,
            ProjectMemory.created_at < cutoff,
        )
    )
    db.commit()
    return int(result.rowcount or 0)
