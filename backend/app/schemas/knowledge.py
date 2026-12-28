from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class MemoryCreateRequest(BaseModel):
    project_id: str
    memory_type: str = Field(pattern=r"^(working|episodic|semantic|procedural)$")
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    source: str = Field(default="user", max_length=255)


class MemoryResponse(BaseModel):
    id: str
    project_id: str
    memory_type: str
    title: str
    content: str
    source: str
    relevance_score: float
    created_at: datetime


class RetrievalRequest(BaseModel):
    project_id: str
    query: str = Field(min_length=1, max_length=2000)
    strategy: str = Field(
        default="adaptive",
        pattern=r"^(adaptive|hybrid|semantic|keyword|graph)$",
    )
    file_path_filter: Optional[str] = None
    top_k: int = Field(default=8, ge=1, le=30)


class RetrievalHit(BaseModel):
    document_id: str
    source_path: str
    doc_type: str
    content: str
    symbols: List[str]
    score: float
    retrieval_method: str
