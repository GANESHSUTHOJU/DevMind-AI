from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Project title cannot be blank")
        return cleaned
    source_type: str = Field(
        default="natural_language",
        pattern=r"^(natural_language|template|zip_import|github_import)$",
    )
    template_id: Optional[str] = None
    github_repo: Optional[str] = None
    autonomy_mode: str = Field(
        default="collaborative",
        pattern=r"^(assist|collaborative|autonomous)$",
    )
    tech_stack: Dict[str, Any] = Field(default_factory=dict)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    status: Optional[str] = Field(default=None, pattern=r"^(active|completed|archived)$")
    autonomy_mode: Optional[str] = Field(
        default=None, pattern=r"^(assist|collaborative|autonomous)$"
    )
    github_repo: Optional[str] = Field(default=None, max_length=255)
    default_branch: Optional[str] = Field(default=None, max_length=120)
    tech_stack: Optional[Dict[str, Any]] = None


class ProjectResponse(BaseModel):
    id: str
    owner_id: str
    name: str
    slug: str
    description: str
    status: str
    tech_stack: Dict[str, Any]
    source_type: str
    github_repo: Optional[str]
    default_branch: str
    autonomy_mode: str
    file_count: int = 0
    created_at: datetime
    updated_at: datetime


class FileUpsertRequest(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(default="")
    commit_message: str = Field(default="Update file", max_length=255)


class FileResponse(BaseModel):
    id: str
    project_id: str
    path: str
    language: str
    content: str
    size_bytes: int
    sha256: str
    version: int
    updated_at: datetime


class FileTreeItem(BaseModel):
    id: str
    path: str
    language: str
    size_bytes: int
    version: int
    updated_at: datetime


class FileVersionResponse(BaseModel):
    id: str
    version_number: int
    sha256: str
    author_type: str
    commit_message: str
    content: str
    created_at: datetime


class ProjectSearchHit(BaseModel):
    path: str
    line_number: int
    line_text: str


class DashboardStatsResponse(BaseModel):
    total_projects: int
    active_projects: int
    completed_projects: int
    running_workflows: int
    active_agents: int
    failed_tasks: int
    test_success_rate: float
    total_tokens: int
    estimated_cost_usd: float
    recent_activity: List[Dict[str, Any]]
