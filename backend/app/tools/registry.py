from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Type

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import Project, ProjectFile
from app.models.workflow import ToolExecution
from app.rag.retriever import retrieve_project_context
from app.services.project_service import search_project_files, upsert_project_file


class ToolDefinition(BaseModel):
    name: str
    description: str
    permission_level: str  # read, write, execute, external
    timeout_seconds: int = 30
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]


class ReadFileInput(BaseModel):
    path: str = Field(min_length=1, max_length=512)


class WriteFileInput(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    content: str
    commit_message: str = "Agent update"


class SearchCodeInput(BaseModel):
    query: str = Field(min_length=1, max_length=256)


class QueryKnowledgeInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    strategy: str = "adaptive"


class EmptyInput(BaseModel):
    pass


class RegisteredTool:
    def __init__(
        self,
        definition: ToolDefinition,
        input_model: Type[BaseModel],
        handler: Callable[..., Dict[str, Any]],
    ) -> None:
        self.definition = definition
        self.input_model = input_model
        self.handler = handler


class ToolRegistry:
    """Secure, permission-enforced, audited tool registry compatible with MCP descriptors."""

    def __init__(self) -> None:
        self._tools: Dict[str, RegisteredTool] = {}
        self._register_builtin_tools()

    def _register_builtin_tools(self) -> None:
        self.register(
            ToolDefinition(
                name="read_project_file",
                description="Read a file from the authorized project workspace.",
                permission_level="read",
                input_schema=ReadFileInput.model_json_schema(),
                output_schema={"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}},
            ),
            ReadFileInput,
            self._read_file,
        )
        self.register(
            ToolDefinition(
                name="write_project_file",
                description="Write or update a file inside the authorized project workspace.",
                permission_level="write",
                input_schema=WriteFileInput.model_json_schema(),
                output_schema={"type": "object", "properties": {"path": {"type": "string"}, "version": {"type": "integer"}}},
            ),
            WriteFileInput,
            self._write_file,
        )
        self.register(
            ToolDefinition(
                name="list_project_files",
                description="List all files inside the authorized project workspace.",
                permission_level="read",
                input_schema=EmptyInput.model_json_schema(),
                output_schema={"type": "object", "properties": {"files": {"type": "array"}}},
            ),
            EmptyInput,
            self._list_files,
        )
        self.register(
            ToolDefinition(
                name="search_project_code",
                description="Search code lines across the authorized project workspace.",
                permission_level="read",
                input_schema=SearchCodeInput.model_json_schema(),
                output_schema={"type": "object", "properties": {"hits": {"type": "array"}}},
            ),
            SearchCodeInput,
            self._search_code,
        )
        self.register(
            ToolDefinition(
                name="query_project_knowledge",
                description="Run Hybrid/Adaptive/Corrective RAG retrieval over indexed project knowledge.",
                permission_level="read",
                input_schema=QueryKnowledgeInput.model_json_schema(),
                output_schema={"type": "object", "properties": {"hits": {"type": "array"}}},
            ),
            QueryKnowledgeInput,
            self._query_knowledge,
        )

    def register(
        self,
        definition: ToolDefinition,
        input_model: Type[BaseModel],
        handler: Callable[..., Dict[str, Any]],
    ) -> None:
        self._tools[definition.name] = RegisteredTool(definition, input_model, handler)

    def list_definitions(self) -> List[Dict[str, Any]]:
        return [t.definition.model_dump() for t in self._tools.values()]

    def execute(
        self,
        db: Session,
        project: Project,
        tool_name: str,
        raw_input: Dict[str, Any],
        agent_id: str = "system",
        workflow_id: Optional[str] = None,
        allowed_permissions: Optional[set[str]] = None,
    ) -> Dict[str, Any]:
        if tool_name not in self._tools:
            raise ValueError(f"Unknown tool: {tool_name}")
        tool = self._tools[tool_name]
        perms = allowed_permissions or {"read", "write"}
        if tool.definition.permission_level not in perms:
            raise PermissionError(
                f"Agent '{agent_id}' lacks '{tool.definition.permission_level}' permission for tool '{tool_name}'"
            )

        validated = tool.input_model(**raw_input)
        t0 = time.perf_counter()
        status = "completed"
        err = ""
        output: Dict[str, Any] = {}
        try:
            output = tool.handler(db=db, project=project, params=validated, agent_id=agent_id)
        except Exception as exc:
            status = "failed"
            err = str(exc)
            output = {"error": err}
        duration_ms = int((time.perf_counter() - t0) * 1000)

        db.add(
            ToolExecution(
                workflow_id=workflow_id,
                project_id=project.id,
                agent_id=agent_id,
                tool_name=tool_name,
                input_json=raw_input,
                output_json={"summary": str(output)[:400]},
                status=status,
                duration_ms=duration_ms,
                error_message=err,
            )
        )
        db.commit()
        return output

    def _read_file(self, db: Session, project: Project, params: ReadFileInput, **_) -> Dict[str, Any]:
        f = db.execute(
            select(ProjectFile).where(
                ProjectFile.project_id == project.id,
                ProjectFile.path == params.path,
            )
        ).scalar_one_or_none()
        if f is None:
            return {"found": False, "path": params.path, "content": ""}
        return {"found": True, "path": f.path, "content": f.content, "version": f.version}

    def _write_file(
        self, db: Session, project: Project, params: WriteFileInput, agent_id: str, **_
    ) -> Dict[str, Any]:
        f = upsert_project_file(
            db,
            project,
            path=params.path,
            content=params.content,
            author_type="agent",
            author_id=agent_id,
            commit_message=params.commit_message,
        )
        return {"path": f.path, "version": f.version, "size_bytes": f.size_bytes}

    def _list_files(self, db: Session, project: Project, **_) -> Dict[str, Any]:
        files = (
            db.execute(
                select(ProjectFile)
                .where(ProjectFile.project_id == project.id)
                .order_by(ProjectFile.path.asc())
            )
            .scalars()
            .all()
        )
        return {"files": [{"path": f.path, "language": f.language, "size_bytes": f.size_bytes} for f in files]}

    def _search_code(self, db: Session, project: Project, params: SearchCodeInput, **_) -> Dict[str, Any]:
        hits = search_project_files(db, project.id, params.query)
        return {
            "hits": [{"path": p, "line_number": ln, "line_text": txt} for p, ln, txt in hits]
        }

    def _query_knowledge(
        self, db: Session, project: Project, params: QueryKnowledgeInput, **_
    ) -> Dict[str, Any]:
        return retrieve_project_context(
            db, project_id=project.id, query=params.query, strategy=params.strategy
        )


tool_registry = ToolRegistry()
