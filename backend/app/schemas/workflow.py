from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class GeneratedFileArtifact(BaseModel):
    path: str
    language: str = "plaintext"
    content: str
    summary: str = ""


class AgentOutput(BaseModel):
    """Strict structured schema required for every specialized agent output."""

    agent_id: str
    task_id: str
    status: Literal[
        "completed",
        "waiting_for_approval",
        "failed",
        "needs_retry",
        "skipped",
    ]
    result_summary: str
    generated_artifacts: List[Dict[str, Any]] = Field(default_factory=list)
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    validation_results: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    recommended_next_action: str = "continue"


class RequirementSpec(BaseModel):
    functional_requirements: List[str] = Field(default_factory=list)
    non_functional_requirements: List[str] = Field(default_factory=list)
    ambiguities: List[str] = Field(default_factory=list)
    acceptance_criteria: List[str] = Field(default_factory=list)
    target_stack: Dict[str, str] = Field(default_factory=dict)


class PlanTaskItem(BaseModel):
    key: str
    title: str
    description: str
    assigned_agent: str
    depends_on: List[str] = Field(default_factory=list)
    milestone: str = "milestone-1"
    priority: int = 1


class PlanSpec(BaseModel):
    milestones: List[str] = Field(default_factory=list)
    tasks: List[PlanTaskItem] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    estimated_tokens: int = 15000
    estimated_cost_usd: float = 0.05


class ArchitectureSpec(BaseModel):
    overview: str = ""
    components: List[Dict[str, Any]] = Field(default_factory=list)
    database_schema: List[Dict[str, Any]] = Field(default_factory=list)
    api_endpoints: List[Dict[str, Any]] = Field(default_factory=list)
    adrs: List[Dict[str, str]] = Field(default_factory=list)


class WorkflowStartRequest(BaseModel):
    project_id: str
    user_request: str = Field(min_length=1, max_length=10000)
    workflow_type: Optional[str] = None
    execution_mode: Optional[str] = Field(
        default=None, pattern=r"^(fast|balanced|deep|local|custom)$"
    )
    provider_override: Optional[str] = None
    model_override: Optional[str] = None
    auto_approve_plan: bool = False
    context_files: List[str] = Field(default_factory=list)


class ChatTurnRequest(BaseModel):
    project_id: str
    message: str = Field(min_length=1, max_length=10000)
    context_files: List[str] = Field(default_factory=list)
    execution_mode: Optional[str] = Field(
        default=None, pattern=r"^(fast|balanced|deep|local|custom)$"
    )
    provider_override: Optional[str] = None
    model_override: Optional[str] = None
    apply_edits: bool = True


class PlanEditRequest(BaseModel):
    requirements_json: Optional[Dict[str, Any]] = None
    acceptance_criteria_json: Optional[List[str]] = None
    architecture_json: Optional[Dict[str, Any]] = None
    plan_json: Optional[Dict[str, Any]] = None


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=1000)


class WorkflowResponse(BaseModel):
    id: str
    project_id: str
    workflow_type: str
    execution_mode: str
    user_request: str
    status: str
    current_stage: str
    requirements_json: Dict[str, Any]
    acceptance_criteria_json: List[Any]
    architecture_json: Dict[str, Any]
    plan_json: Dict[str, Any]
    plan_approved: bool
    total_tokens: int
    estimated_cost_usd: float
    retry_count: int
    error_message: str
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
