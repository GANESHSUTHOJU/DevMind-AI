from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import list_agent_profiles
from app.database.session import get_db
from app.mcp.server import get_mcp_manifest
from app.models.auth import User
from app.models.workflow import AgentExecution, AgentMessage
from app.security.deps import get_current_user, verify_project_access
from app.tools.registry import tool_registry

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.get("/profiles")
def get_agent_profiles(current_user: User = Depends(get_current_user)):  # noqa: ARG001
    return {"agents": list_agent_profiles()}


@router.get("/tools")
def get_tools(current_user: User = Depends(get_current_user)):  # noqa: ARG001
    return {"tools": tool_registry.list_definitions()}


@router.get("/mcp-manifest")
def mcp_manifest(current_user: User = Depends(get_current_user)):  # noqa: ARG001
    return get_mcp_manifest()


@router.get("/executions/{project_id}")
def list_agent_executions(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(AgentExecution)
            .where(AgentExecution.project_id == project_id)
            .order_by(AgentExecution.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return {
        "executions": [
            {
                "id": r.id,
                "workflow_id": r.workflow_id,
                "agent_id": r.agent_id,
                "agent_role": r.agent_role,
                "status": r.status,
                "summary": r.summary,
                "provider": r.provider,
                "model": r.model,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "estimated_cost_usd": r.estimated_cost_usd,
                "duration_ms": r.duration_ms,
                "retry_count": r.retry_count,
                "error_message": r.error_message,
                "input_json": r.input_json,
                "output_json": r.output_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/messages/{project_id}")
def list_agent_messages(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(AgentMessage)
            .where(AgentMessage.project_id == project_id)
            .order_by(AgentMessage.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return {
        "messages": [
            {
                "id": m.id,
                "workflow_id": m.workflow_id,
                "sender_agent": m.sender_agent,
                "recipient_agent": m.recipient_agent,
                "message_type": m.message_type,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]
    }
