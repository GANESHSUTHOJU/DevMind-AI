from __future__ import annotations

import hashlib
import math
import re
from typing import List, Optional, Tuple

import httpx

from app.core.config import get_settings

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")


def compute_local_embedding(text: str, dim: int = EMBEDDING_DIM) -> List[float]:
    """Deterministic unit-normalized feature-hashing vector for offline/hybrid retrieval."""
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec

    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest[:4], "little")
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        idx = h % dim
        vec[idx] += sign

    # Character trigram boost for fuzzy symbol matching
    for i in range(max(0, len(tokens) - 1)):
        bigram = f"{tokens[i]}_{tokens[i + 1]}"
        h = int.from_bytes(hashlib.blake2b(bigram.encode("utf-8"), digest_size=4).digest(), "little")
        vec[h % dim] += 0.5

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def _normalize_vector(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0:
        return vec
    return [round(float(v) / norm, 6) for v in vec]


def compute_embedding(
    text: str,
    model_spec: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
    openai_api_key: Optional[str] = None,
) -> Tuple[List[float], str]:
    """
    Compute embeddings using the configured provider (`gemini:...`, `openai:...`, `ollama:...`)
    or fall back cleanly to deterministic local hashing (`local:tfidf-hash-384`).
    """
    settings = get_settings()
    spec = (model_spec or settings.DEFAULT_EMBEDDING_MODEL or "local:tfidf-hash-384").strip()
    snippet = text[:8000] if text else ""

    if not snippet or spec.startswith("local:"):
        return compute_local_embedding(snippet), "local:tfidf-hash-384"

    provider, _, model_name = spec.partition(":")
    provider = provider.lower()
    model_name = model_name or ""

    try:
        if provider == "gemini":
            key = gemini_api_key or settings.GEMINI_API_KEY
            if key:
                emb_model = model_name or "text-embedding-004"
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{emb_model}:embedContent?key={key}"
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(
                        url,
                        json={"model": f"models/{emb_model}", "content": {"parts": [{"text": snippet}]}},
                    )
                if resp.status_code < 400:
                    values = (resp.json().get("embedding") or {}).get("values") or []
                    if values:
                        return _normalize_vector([float(x) for x in values]), spec

        elif provider == "openai":
            key = openai_api_key or settings.OPENAI_API_KEY
            if key:
                emb_model = model_name or "text-embedding-3-small"
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(
                        "https://api.openai.com/v1/embeddings",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": emb_model, "input": snippet},
                    )
                if resp.status_code < 400:
                    data = resp.json().get("data") or []
                    if data and data[0].get("embedding"):
                        return _normalize_vector([float(x) for x in data[0]["embedding"]]), spec

        elif provider == "ollama":
            emb_model = model_name or "nomic-embed-text"
            base = settings.OLLAMA_BASE_URL.rstrip("/")
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(f"{base}/api/embeddings", json={"model": emb_model, "prompt": snippet})
            if resp.status_code < 400:
                values = resp.json().get("embedding") or []
                if values:
                    return _normalize_vector([float(x) for x in values]), spec
    except Exception:
        # Fall back cleanly to local deterministic embeddings when offline or unauthenticated
        pass

    return compute_local_embedding(snippet), "local:tfidf-hash-384"


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b)))
