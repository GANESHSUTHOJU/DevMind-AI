from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from rank_bm25 import BM25Okapi
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, redact_secrets
from app.models.auth import UserSettings
from app.models.knowledge import KnowledgeDocument
from app.models.project import Project, ProjectFile
from app.rag.embeddings import compute_embedding, compute_local_embedding, cosine_similarity
from app.rag.knowledge_graph import build_repository_knowledge_graph, extract_file_intelligence
from app.rag.vector_store import query_chroma_vectors, sync_project_vectors
from app.security.upload_guard import sha256_text

_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


def chunk_text(text: str, max_chars: int = 1600, overlap: int = 200) -> List[str]:
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _resolve_project_embedding_creds(db: Session, project_id: str) -> Dict[str, Optional[str]]:
    project = db.execute(select(Project).where(Project.id == project_id)).scalar_one_or_none()
    if project is None:
        return {}
    user_settings = db.execute(
        select(UserSettings).where(UserSettings.user_id == project.owner_id)
    ).scalar_one_or_none()
    if user_settings is None:
        return {}
    return {
        "gemini_api_key": decrypt_secret(user_settings.encrypted_gemini_key or ""),
        "openai_api_key": decrypt_secret(user_settings.encrypted_openai_key or ""),
    }


def index_project_incremental(db: Session, project_id: str) -> Dict[str, int]:
    """Incrementally index changed project files into KnowledgeDocument chunks (secret-redacted)."""
    creds = _resolve_project_embedding_creds(db, project_id)
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        .scalars()
        .all()
    )
    existing_docs = (
        db.execute(select(KnowledgeDocument).where(KnowledgeDocument.project_id == project_id))
        .scalars()
        .all()
    )
    existing_by_path: Dict[str, List[KnowledgeDocument]] = {}
    for d in existing_docs:
        existing_by_path.setdefault(d.source_path, []).append(d)

    active_paths = {f.path for f in files}
    removed = 0
    for old_path in list(existing_by_path.keys()):
        if old_path not in active_paths:
            db.execute(
                delete(KnowledgeDocument).where(
                    KnowledgeDocument.project_id == project_id,
                    KnowledgeDocument.source_path == old_path,
                )
            )
            removed += 1

    indexed_files = 0
    total_chunks = 0
    docs_for_vector_sync: List[Dict[str, Any]] = []
    for f in files:
        redacted = redact_secrets(f.content)
        file_hash = sha256_text(redacted)
        current_docs = existing_by_path.get(f.path, [])
        if current_docs and current_docs[0].metadata_json.get("file_hash") == file_hash:
            total_chunks += len(current_docs)
            continue

        # Replace stale chunks for changed file
        db.execute(
            delete(KnowledgeDocument).where(
                KnowledgeDocument.project_id == project_id,
                KnowledgeDocument.source_path == f.path,
            )
        )
        intel = extract_file_intelligence(f)
        doc_type = "doc" if f.path.endswith((".md", ".txt")) else "code"
        chunks = chunk_text(redacted)
        for idx, chunk in enumerate(chunks):
            emb, emb_model = compute_embedding(
                f"{f.path}\n{' '.join(intel['symbols'])}\n{chunk}",
                gemini_api_key=creds.get("gemini_api_key"),
                openai_api_key=creds.get("openai_api_key"),
            )
            doc = KnowledgeDocument(
                project_id=project_id,
                source_path=f.path,
                doc_type=doc_type,
                chunk_index=idx,
                content=chunk,
                symbols_json=intel["symbols"],
                embedding_json=emb,
                embedding_model=emb_model,
                content_hash=sha256_text(chunk),
                metadata_json={
                    "file_hash": file_hash,
                    "language": f.language,
                    "endpoints": intel["endpoints"],
                    "db_models": intel["db_models"],
                },
            )
            db.add(doc)
            db.flush()
            docs_for_vector_sync.append(
                {
                    "id": doc.id,
                    "embedding": emb,
                    "content": chunk,
                    "source_path": f.path,
                    "doc_type": doc_type,
                    "embedding_model": emb_model,
                }
            )
            total_chunks += 1
        indexed_files += 1

    db.commit()
    chroma_synced = sync_project_vectors(project_id, docs_for_vector_sync)
    return {
        "total_files": len(files),
        "updated_files": indexed_files,
        "removed_files": removed,
        "total_chunks": total_chunks,
        "chroma_synced": int(chroma_synced),
    }


def _choose_adaptive_strategy(query: str, requested_strategy: str) -> str:
    if requested_strategy != "adaptive":
        return requested_strategy
    q = query.lower()
    if any(w in q for w in ("depend", "impact", "import", "graph", "endpoint", "schema")):
        return "graph"
    if len(q.split()) <= 2:
        return "keyword"
    return "hybrid"


def retrieve_project_context(
    db: Session,
    project_id: str,
    query: str,
    strategy: str = "adaptive",
    file_path_filter: Optional[str] = None,
    top_k: int = 8,
) -> Dict[str, Any]:
    """Unified Hybrid + Adaptive + Corrective RAG retrieval pipeline."""
    effective_strategy = _choose_adaptive_strategy(query, strategy)

    stmt = select(KnowledgeDocument).where(KnowledgeDocument.project_id == project_id)
    if file_path_filter:
        stmt = stmt.where(KnowledgeDocument.source_path.contains(file_path_filter))
    docs = db.execute(stmt).scalars().all()

    if not docs:
        index_project_incremental(db, project_id)
        docs = db.execute(stmt).scalars().all()

    if not docs:
        return {"strategy": effective_strategy, "hits": [], "corrective_retried": False}

    creds = _resolve_project_embedding_creds(db, project_id)
    doc_emb_model = next((d.embedding_model for d in docs if d.embedding_model), "local:tfidf-hash-384")

    def _score_docs(search_query: str) -> List[Dict[str, Any]]:
        q_emb, q_emb_model = compute_embedding(
            search_query,
            model_spec=doc_emb_model,
            gemini_api_key=creds.get("gemini_api_key"),
            openai_api_key=creds.get("openai_api_key"),
        )
        local_q_emb = (
            q_emb if q_emb_model == "local:tfidf-hash-384" else compute_local_embedding(search_query)
        )
        chroma_scores = query_chroma_vectors(project_id, q_emb, top_k=max(top_k, 8))
        corpus_tokens = [_WORD_RE.findall((d.source_path + " " + d.content).lower()) or ["empty"] for d in docs]
        bm25 = BM25Okapi(corpus_tokens)
        q_tokens = _WORD_RE.findall(search_query.lower()) or ["query"]
        bm25_scores = bm25.get_scores(q_tokens)
        max_bm25 = max(bm25_scores) if len(bm25_scores) > 0 else 1.0
        if max_bm25 <= 0:
            max_bm25 = 1.0

        scored: List[Dict[str, Any]] = []
        q_lower = search_query.lower()
        for idx, d in enumerate(docs):
            doc_vec = d.embedding_json or []
            if len(doc_vec) == len(q_emb):
                sem_score = cosine_similarity(q_emb, doc_vec)
            elif len(doc_vec) == len(local_q_emb):
                sem_score = cosine_similarity(local_q_emb, doc_vec)
            else:
                sem_score = cosine_similarity(local_q_emb, compute_local_embedding(d.content))
            if d.id in chroma_scores:
                sem_score = max(sem_score, chroma_scores[d.id])
            kw_score = float(bm25_scores[idx]) / max_bm25
            symbol_boost = 0.25 if any(s.lower() in q_lower for s in (d.symbols_json or [])) else 0.0
            if effective_strategy == "semantic":
                combined = sem_score + symbol_boost
            elif effective_strategy == "keyword":
                combined = kw_score + symbol_boost
            else:
                combined = 0.55 * sem_score + 0.45 * kw_score + symbol_boost

            scored.append(
                {
                    "document_id": d.id,
                    "source_path": d.source_path,
                    "doc_type": d.doc_type,
                    "content": d.content,
                    "symbols": d.symbols_json or [],
                    "score": round(combined, 4),
                    "retrieval_method": effective_strategy,
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    hits = _score_docs(query)

    # Corrective RAG: if top score is weak, reformulate using expanded keywords & retry
    corrective_retried = False
    if hits and hits[0]["score"] < 0.12:
        corrective_retried = True
        expanded = f"{query} main service api model test"
        retry_hits = _score_docs(expanded)
        if retry_hits and retry_hits[0]["score"] > hits[0]["score"]:
            hits = retry_hits

    # Graph-assisted enrichment
    if effective_strategy == "graph":
        files = (
            db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
            .scalars()
            .all()
        )
        kg = build_repository_knowledge_graph(files)
        top_paths = {h["source_path"] for h in hits[:3]}
        neighbor_paths = {
            e["target"] for e in kg["edges"] if e["source"] in top_paths
        } | {e["source"] for e in kg["edges"] if e["target"] in top_paths}
        for h in hits:
            if h["source_path"] in neighbor_paths:
                h["score"] = round(h["score"] + 0.1, 4)
        hits.sort(key=lambda x: x["score"], reverse=True)

    return {
        "strategy": effective_strategy,
        "corrective_retried": corrective_retried,
        "hits": hits,
    }
