from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ExecuteCodeRequest(BaseModel):
    project_id: str
    command: str = Field(min_length=1, max_length=512)
    runtime: str = Field(default="python", pattern=r"^(python|node|shell)$")
    timeout_seconds: int = Field(default=30, ge=5, le=120)


class ExecutionSessionResponse(BaseModel):
    id: str
    project_id: str
    command: str
    runtime: str
    status: str
    container_id: str
    preview_url: str
    exit_code: Optional[int]
    stdout_log: str
    stderr_log: str
    duration_ms: int
    created_at: datetime


class RunTestsRequest(BaseModel):
    project_id: str
    suite_type: str = Field(default="unit", pattern=r"^(unit|integration|e2e|all)$")
    auto_heal: bool = True
    max_repair_attempts: int = Field(default=3, ge=0, le=3)


class TestRunResponse(BaseModel):
    id: str
    project_id: str
    suite_type: str
    status: str
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    coverage_percent: float
    duration_ms: int
    raw_output: str
    repair_attempts: int
    repair_history_json: List[Dict[str, Any]]
    results: List[Dict[str, Any]]
    created_at: datetime


class FindingResponse(BaseModel):
    id: str
    project_id: str
    severity: str
    source_type: str
    file_path: str
    line_number: Optional[int]
    title: str
    evidence: str
    remediation: str
    verification_status: str
    rule_id: Optional[str] = None
    category: Optional[str] = None
    created_at: datetime
