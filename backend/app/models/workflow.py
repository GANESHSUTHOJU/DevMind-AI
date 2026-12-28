from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class Workflow(UUIDTimestampMixin, Base):
    __tablename__ = "workflows"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_type: Mapped[str] = mapped_column(String(64), default="build_app", nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), default="balanced", nullable=False)
    user_request: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(64), default="intent_classification", nullable=False)

    # Structured state fields
    requirements_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    acceptance_criteria_json: Mapped[List[Any]] = mapped_column(JSON, default=list, nullable=False)
    architecture_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    plan_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    plan_approved: Mapped[bool] = mapped_column(default=False, nullable=False)

    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=250000, nullable=False)
    max_cost_usd: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    cancellation_requested: Mapped[bool] = mapped_column(default=False, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    project = relationship("Project", back_populates="workflows")
    tasks = relationship("Task", back_populates="workflow", cascade="all, delete-orphan")


class WorkflowCheckpoint(UUIDTimestampMixin, Base):
    __tablename__ = "workflow_checkpoints"

    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thread_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    checkpoint_ns: Mapped[str] = mapped_column(String(128), default="default", nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    node_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    state_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class WorkflowEvent(UUIDTimestampMixin, Base):
    __tablename__ = "workflow_events"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class Task(UUIDTimestampMixin, Base):
    __tablename__ = "tasks"

    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assigned_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    milestone: Mapped[str] = mapped_column(String(64), default="milestone-1", nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    workflow = relationship("Workflow", back_populates="tasks")


class TaskDependency(UUIDTimestampMixin, Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    depends_on_task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )


class AgentExecution(UUIDTimestampMixin, Base):
    __tablename__ = "agent_executions"

    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    agent_role: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="working", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AgentMessage(UUIDTimestampMixin, Base):
    __tablename__ = "agent_messages"

    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sender_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient_agent: Mapped[str] = mapped_column(String(64), default="supervisor", nullable=False)
    message_type: Mapped[str] = mapped_column(String(32), default="decision", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class ToolExecution(UUIDTimestampMixin, Base):
    __tablename__ = "tool_executions"

    workflow_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=True
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    agent_id: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ApprovalRequest(UUIDTimestampMixin, Base):
    __tablename__ = "approval_requests"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True, nullable=True
    )
    requested_by_agent: Mapped[str] = mapped_column(String(64), default="supervisor", nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    affected_resources: Mapped[List[Any]] = mapped_column(JSON, default=list, nullable=False)
    risks_json: Mapped[List[Any]] = mapped_column(JSON, default=list, nullable=False)
    alternatives_json: Mapped[List[Any]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)
    decision_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    decision_comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_approval_requests_project_status", "project_id", "status"),)
