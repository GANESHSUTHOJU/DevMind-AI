from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class GitCommitRequest(BaseModel):
    project_id: str
    message: str = Field(min_length=3, max_length=255)
    branch: Optional[str] = None


class GitBranchRequest(BaseModel):
    project_id: str
    branch_name: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._\-/]+$")


class GitPushRequest(BaseModel):
    project_id: str
    branch: str = Field(min_length=1, max_length=120)
    approval_id: Optional[str] = None


class GitImportRequest(BaseModel):
    project_id: str
    repo_full_name: str = Field(min_length=3, max_length=255)
    branch: str = Field(default="main", max_length=120)


class GitPullRequestCreate(BaseModel):
    project_id: str
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(default="", max_length=4000)
    head_branch: str = Field(min_length=1, max_length=120)
    base_branch: str = Field(default="main", max_length=120)
    approval_id: Optional[str] = None


class GitHubConnectRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    access_token: str = Field(min_length=4, max_length=512)


class DeploymentCreateRequest(BaseModel):
    project_id: str
    environment: str = Field(default="local", pattern=r"^(local|staging|production)$")
    version_tag: str = Field(default="v0.1.0", max_length=64)
    approval_id: Optional[str] = None


class DeploymentResponse(BaseModel):
    id: str
    project_id: str
    environment: str
    status: str
    version_tag: str
    image_name: str
    endpoint_url: str
    logs: str
    config_json: Dict[str, Any]
    created_at: datetime
