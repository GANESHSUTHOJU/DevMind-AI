from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.core.config import get_settings


def _get_collection(project_id: str):
    """Return an optional ChromaDB persistent collection if chromadb is installed."""
    try:
        import chromadb  # type: ignore
    except ImportError:
        return None

    try:
        settings = get_settings()
        persist_dir = Path(settings.CHROMA_PERSIST_DIR)
        persist_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(persist_dir))
        safe_name = f"devmind_{project_id.replace('-', '_')}"[:63]
        return client.get_or_create_collection(name=safe_name, metadata={"hnsw:space": "cosine"})
    except Exception:
        return None


def sync_project_vectors(project_id: str, documents: List[Dict[str, Any]]) -> bool:
    """Sync pre-computed chunk vectors to ChromaDB when available; return True if synced."""
    collection = _get_collection(project_id)
    if collection is None or not documents:
        return False
    try:
        ids = [str(d["id"]) for d in documents]
        embeddings = [d["embedding"] for d in documents]
        contents = [d["content"] for d in documents]
        metadatas = [
            {
                "source_path": str(d.get("source_path", "")),
                "doc_type": str(d.get("doc_type", "code")),
                "embedding_model": str(d.get("embedding_model", "local:tfidf-hash-384")),
            }
            for d in documents
        ]
        collection.upsert(ids=ids, embeddings=embeddings, documents=contents, metadatas=metadatas)
        return True
    except Exception:
        return False


def query_chroma_vectors(project_id: str, query_embedding: List[float], top_k: int = 8) -> Dict[str, float]:
    """Query ChromaDB vector distances -> similarity scores keyed by document id."""
    collection = _get_collection(project_id)
    if collection is None or not query_embedding:
        return {}
    try:
        res = collection.query(query_embeddings=[query_embedding], n_results=max(1, top_k))
        ids = (res.get("ids") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        scores: Dict[str, float] = {}
        for doc_id, dist in zip(ids, dists):
            scores[str(doc_id)] = max(0.0, 1.0 - float(dist))
        return scores
    except Exception:
        return {}
