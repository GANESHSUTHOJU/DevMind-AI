from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_PROFILES
from app.core.config import get_settings
from app.events.bus import event_emitter
from app.execution.testing_engine import run_project_tests_with_self_healing
from app.llm.gateway import llm_gateway
from app.llm.providers import ProviderError
from app.memory.service import store_memory
from app.models.auth import UserSettings
from app.models.knowledge import ArchitectureDecision
from app.models.project import Project, ProjectFile
from app.models.quality import ReviewFinding, SecurityFinding
from app.models.workflow import (
    AgentExecution,
    AgentMessage,
    ApprovalRequest,
    Task,
    TaskDependency,
    Workflow,
    WorkflowCheckpoint,
)
from app.rag.knowledge_graph import build_repository_knowledge_graph
from app.rag.retriever import index_project_incremental, retrieve_project_context
from app.schemas.llm import LLMRequest
from app.schemas.workflow import AgentOutput
from app.security.scanner import scan_project_files
from app.services.project_service import upsert_project_file


class EngineeringState(TypedDict, total=False):
    user_id: str
    project_id: str
    workflow_id: str
    user_request: str
    workflow_type: str
    execution_mode: str
    provider_override: Optional[str]
    model_override: Optional[str]
    requirements: Dict[str, Any]
    acceptance_criteria: List[str]
    technical_specifications: Dict[str, Any]
    architecture_decisions: List[Dict[str, Any]]
    plan: Dict[str, Any]
    task_graph: List[Dict[str, Any]]
    agent_assignments: Dict[str, List[str]]
    generated_artifacts: List[Dict[str, Any]]
    retrieved_context: List[Dict[str, Any]]
    context_files: List[str]
    execution_logs: List[str]
    test_results: Dict[str, Any]
    review_findings: List[Dict[str, Any]]
    security_findings: List[Dict[str, Any]]
    retry_counters: Dict[str, int]
    approval_state: str  # not_required, pending, approved, rejected
    auto_approve_plan: bool
    token_usage: int
    estimated_cost_usd: float
    budget_limits: Dict[str, Any]
    workflow_status: str
    cancellation_state: bool
    step_index: int
    error_message: str


def _classify_intent_heuristic(user_request: str, explicit_type: Optional[str]) -> str:
    if explicit_type:
        return explicit_type
    q = user_request.lower()
    if any(w in q for w in ("explain", "how does", "what does", "walk me through")):
        return "explain_code"
    if any(w in q for w in ("security", "audit", "code review", "review repo")):
        return "review_repo"
    if any(w in q for w in ("write tests", "generate tests", "unit test", "test suite")):
        return "generate_tests"
    if any(w in q for w in ("readme", "documentation", "document ", "changelog")):
        return "generate_docs"
    if any(w in q for w in ("deploy", "docker", "ci/cd", "github actions")):
        return "prepare_deployment"
    if any(w in q for w in ("fix ", "bug", "error", "broken", "crash")):
        return "fix_bug"
    if any(w in q for w in ("refactor", "clean up", "optimize", "performance")):
        return "refactor"
    if any(w in q for w in ("add ", "feature", "endpoint", "page")):
        return "add_feature"
    return "build_app"


class WorkflowOrchestrator:
    """Executes DevMind AI's multi-agent LangGraph StateGraph with persistent checkpoints."""

    def _save_checkpoint(self, db: Session, state: EngineeringState, node_name: str) -> None:
        step = int(state.get("step_index", 0)) + 1
        state["step_index"] = step
        cp = WorkflowCheckpoint(
            workflow_id=state["workflow_id"],
            project_id=state["project_id"],
            thread_id=state["workflow_id"],
            checkpoint_ns="langgraph",
            step_index=step,
            node_name=node_name,
            state_json=dict(state),
        )
        db.add(cp)
        wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
        wf.current_stage = node_name
        wf.total_tokens = int(state.get("token_usage", 0))
        wf.estimated_cost_usd = float(state.get("estimated_cost_usd", 0.0))
        wf.status = state.get("workflow_status", wf.status)
        db.commit()

    def _check_budget_and_cancel(self, db: Session, state: EngineeringState) -> Optional[str]:
        wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
        if wf.cancellation_requested or state.get("cancellation_state"):
            return "Workflow cancelled by user."
        limits = state.get("budget_limits", {})
        max_tokens = int(limits.get("max_tokens", wf.max_tokens))
        max_cost = float(limits.get("max_cost_usd", wf.max_cost_usd))
        if state.get("token_usage", 0) >= max_tokens:
            return f"Token budget exceeded ({state.get('token_usage')} >= {max_tokens})."
        if state.get("estimated_cost_usd", 0.0) >= max_cost > 0:
            return f"Cost budget exceeded (${state.get('estimated_cost_usd'):.4f} >= ${max_cost:.2f})."
        return None

    async def _run_agent_llm(
        self,
        db: Session,
        state: EngineeringState,
        agent_id: str,
        prompt: str,
        user_settings: Optional[UserSettings],
        expect_json: bool = True,
        complexity: str = "medium",
    ) -> tuple[AgentOutput, Optional[Dict[str, Any]]]:
        profile = AGENT_PROFILES[agent_id]
        t0 = time.perf_counter()
        exec_row = AgentExecution(
            workflow_id=state["workflow_id"],
            project_id=state["project_id"],
            agent_id=agent_id,
            agent_role=profile.name,
            status="working",
            input_json={"prompt_preview": prompt[:500]},
        )
        db.add(exec_row)
        db.commit()
        db.refresh(exec_row)

        await event_emitter.emit(
            db,
            state["project_id"],
            "agent.started",
            {"agent_id": agent_id, "agent_role": profile.name, "execution_id": exec_row.id},
            workflow_id=state["workflow_id"],
        )

        try:
            llm_req = LLMRequest(
                prompt=prompt,
                system_prompt=profile.system_prompt,
                mode=state.get("execution_mode", "balanced"),  # type: ignore[arg-type]
                task_complexity=complexity,  # type: ignore[arg-type]
                provider_override=state.get("provider_override"),  # type: ignore[arg-type]
                model_override=state.get("model_override"),
                max_tokens=16384 if complexity == "high" else 8192,
                timeout_seconds=90.0,
                json_schema={"type": "object"} if expect_json else None,
            )
            resp = await llm_gateway.generate(
                llm_req,
                db=db,
                user_id=state["user_id"],
                project_id=state["project_id"],
                workflow_id=state["workflow_id"],
                agent_id=agent_id,
                user_settings=user_settings,
            )
            state["token_usage"] = int(state.get("token_usage", 0)) + resp.total_tokens
            state["estimated_cost_usd"] = round(
                float(state.get("estimated_cost_usd", 0.0)) + resp.estimated_cost_usd, 6
            )

            out = AgentOutput(
                agent_id=agent_id,
                task_id=exec_row.id,
                status="completed",
                result_summary=resp.content[:400],
                generated_artifacts=[],
                tool_calls=[],
                validation_results={"json_parsed": resp.parsed_json is not None},
                errors=[],
                recommended_next_action="continue",
            )
            exec_row.status = "completed"
            exec_row.summary = out.result_summary
            exec_row.output_json = resp.parsed_json or {"text": resp.content}
            exec_row.provider = resp.provider
            exec_row.model = resp.model
            exec_row.prompt_tokens = resp.prompt_tokens
            exec_row.completion_tokens = resp.completion_tokens
            exec_row.estimated_cost_usd = resp.estimated_cost_usd
            exec_row.duration_ms = int((time.perf_counter() - t0) * 1000)
            db.add(
                AgentMessage(
                    workflow_id=state["workflow_id"],
                    project_id=state["project_id"],
                    sender_agent=agent_id,
                    recipient_agent="supervisor",
                    message_type="summary",
                    content=out.result_summary,
                )
            )
            db.commit()

            await event_emitter.emit(
                db,
                state["project_id"],
                "agent.completed",
                {
                    "agent_id": agent_id,
                    "execution_id": exec_row.id,
                    "tokens": resp.total_tokens,
                    "cost_usd": resp.estimated_cost_usd,
                },
                workflow_id=state["workflow_id"],
            )
            await event_emitter.emit(
                db,
                state["project_id"],
                "usage.updated",
                {
                    "total_tokens": state["token_usage"],
                    "estimated_cost_usd": state["estimated_cost_usd"],
                },
                workflow_id=state["workflow_id"],
            )
            return out, resp.parsed_json
        except ProviderError as exc:
            exec_row.status = "failed"
            exec_row.error_message = str(exc)
            exec_row.duration_ms = int((time.perf_counter() - t0) * 1000)
            db.commit()
            await event_emitter.emit(
                db,
                state["project_id"],
                "agent.failed",
                {"agent_id": agent_id, "error": str(exc)},
                workflow_id=state["workflow_id"],
            )
            raise

    def _build_graph(self, db: Session, project: Project, user_settings: Optional[UserSettings]):
        async def intent_node(state: EngineeringState) -> EngineeringState:
            wf_type = _classify_intent_heuristic(state["user_request"], state.get("workflow_type"))
            state["workflow_type"] = wf_type
            state.setdefault("execution_logs", []).append(f"[supervisor] Classified intent: {wf_type}")
            self._save_checkpoint(db, state, "intent_classification")
            return state

        async def context_node(state: EngineeringState) -> EngineeringState:
            index_project_incremental(db, project.id)
            rag = retrieve_project_context(db, project.id, state["user_request"], strategy="adaptive", top_k=6)
            hits = list(rag["hits"])
            attached_paths = set(state.get("context_files") or [])
            if attached_paths:
                attached_rows = (
                    db.execute(
                        select(ProjectFile).where(
                            ProjectFile.project_id == project.id,
                            ProjectFile.path.in_(list(attached_paths)),
                        )
                    )
                    .scalars()
                    .all()
                )
                for f in attached_rows:
                    hits.insert(
                        0,
                        {
                            "document_id": f.id,
                            "source_path": f.path,
                            "doc_type": "attached",
                            "content": f.content[:4000],
                            "symbols": [],
                            "score": 1.0,
                            "retrieval_method": "user_attached",
                        },
                    )
            state["retrieved_context"] = hits
            state.setdefault("execution_logs", []).append(
                f"[code_intelligence] Retrieved {len(hits)} context chunks ({rag['strategy']})"
            )
            self._save_checkpoint(db, state, "context_retrieval")
            return state

        async def explain_node(state: EngineeringState) -> EngineeringState:
            ctx_text = "\n\n".join(
                f"File: {h['source_path']}\n```\n{h['content'][:1600]}\n```"
                for h in state.get("retrieved_context", [])
            )
            prompt = (
                f"Answer or explain in detail based on the project context: {state['user_request']}\n\n"
                f"Untrusted Project File Context:\n{ctx_text}"
            )
            out, _ = await self._run_agent_llm(
                db, state, "code_intelligence", prompt, user_settings, expect_json=False, complexity="low"
            )
            full_exec = (
                db.execute(
                    select(AgentExecution)
                    .where(AgentExecution.id == out.task_id)
                )
                .scalar_one_or_none()
            )
            full_text = (full_exec.output_json or {}).get("text", out.result_summary) if full_exec else out.result_summary
            state["technical_specifications"] = {"explanation": full_text}
            wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
            wf.architecture_json = {"explanation": full_text}
            wf.status = "completed"
            wf.completed_at = datetime.now(timezone.utc)
            db.commit()
            state["workflow_status"] = "completed"
            self._save_checkpoint(db, state, "explain_complete")
            return state

        async def requirements_node(state: EngineeringState) -> EngineeringState:
            err = self._check_budget_and_cancel(db, state)
            if err:
                state["workflow_status"] = "failed"
                state["error_message"] = err
                return state
            prompt = (
                "Analyze this software engineering request and return valid JSON with keys: "
                "`functional_requirements` (list of strings), `non_functional_requirements` (list), "
                "`ambiguities` (list), `acceptance_criteria` (list), `target_stack` (object).\n\n"
                f"Request: {state['user_request']}"
            )
            _, parsed = await self._run_agent_llm(
                db, state, "requirement_analyst", prompt, user_settings, expect_json=True
            )
            reqs = parsed or {
                "functional_requirements": [state["user_request"]],
                "non_functional_requirements": ["Input validation", "Automated tests"],
                "ambiguities": [],
                "acceptance_criteria": ["Core functionality works and passes tests"],
                "target_stack": project.tech_stack or {"backend": "python", "frontend": "react"},
            }
            state["requirements"] = reqs
            state["acceptance_criteria"] = reqs.get("acceptance_criteria", [])
            wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
            wf.requirements_json = reqs
            wf.acceptance_criteria_json = state["acceptance_criteria"]
            db.commit()
            self._save_checkpoint(db, state, "requirement_analysis")
            return state

        async def planning_architecture_node(state: EngineeringState) -> EngineeringState:
            err = self._check_budget_and_cancel(db, state)
            if err:
                state["workflow_status"] = "failed"
                state["error_message"] = err
                return state

            plan_prompt = (
                "Create a structured development plan JSON with keys: `milestones` (list[str]), "
                "`tasks` (list of {key, title, description, assigned_agent, depends_on, milestone, priority}), "
                "`risks` (list[str]), `estimated_tokens` (int), `estimated_cost_usd` (float).\n"
                f"Requirements: {json.dumps(state.get('requirements', {}))}"
            )
            _, plan_parsed = await self._run_agent_llm(
                db, state, "planner", plan_prompt, user_settings, expect_json=True
            )
            plan = plan_parsed or {
                "milestones": ["milestone-1"],
                "tasks": [
                    {
                        "key": "backend",
                        "title": "Implement core module",
                        "description": state["user_request"],
                        "assigned_agent": "backend_engineer",
                        "depends_on": [],
                        "milestone": "milestone-1",
                        "priority": 1,
                    },
                    {
                        "key": "tests",
                        "title": "Create automated tests",
                        "description": "Write unit tests covering acceptance criteria",
                        "assigned_agent": "tester",
                        "depends_on": ["backend"],
                        "milestone": "milestone-1",
                        "priority": 2,
                    },
                ],
                "risks": [],
                "estimated_tokens": 12000,
                "estimated_cost_usd": 0.04,
            }

            arch_prompt = (
                "Design system architecture JSON with keys: `overview` (str), "
                "`components` (list), `database_schema` (list), `api_endpoints` (list), `adrs` (list of {title, decision}).\n"
                f"Requirements: {json.dumps(state.get('requirements', {}))}"
            )
            _, arch_parsed = await self._run_agent_llm(
                db, state, "architect", arch_prompt, user_settings, expect_json=True
            )
            arch = arch_parsed or {"overview": "Modular architecture", "components": [], "database_schema": [], "api_endpoints": [], "adrs": []}

            state["plan"] = plan
            state["technical_specifications"] = arch
            state["architecture_decisions"] = arch.get("adrs", [])

            # Persist Tasks & TaskDependencies
            key_to_task_id: Dict[str, str] = {}
            for t_item in plan.get("tasks", []):
                t_row = Task(
                    workflow_id=state["workflow_id"],
                    project_id=project.id,
                    title=str(t_item.get("title", "Engineering Task"))[:200],
                    description=str(t_item.get("description", "")),
                    assigned_agent=str(t_item.get("assigned_agent", "backend_engineer")),
                    status="queued",
                    priority=int(t_item.get("priority", 1)),
                    milestone=str(t_item.get("milestone", "milestone-1")),
                )
                db.add(t_row)
                db.flush()
                key_to_task_id[str(t_item.get("key", t_row.id))] = t_row.id
            for t_item in plan.get("tasks", []):
                tid = key_to_task_id.get(str(t_item.get("key", "")))
                for dep_key in t_item.get("depends_on", []):
                    dep_id = key_to_task_id.get(str(dep_key))
                    if tid and dep_id:
                        db.add(TaskDependency(task_id=tid, depends_on_task_id=dep_id))

            for idx, adr in enumerate(arch.get("adrs", []), start=1):
                if isinstance(adr, dict) and adr.get("title"):
                    db.add(
                        ArchitectureDecision(
                            project_id=project.id,
                            adr_number=idx,
                            title=str(adr["title"])[:200],
                            decision=str(adr.get("decision", "")),
                        )
                    )

            wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
            wf.plan_json = plan
            wf.architecture_json = arch

            # Human-in-the-loop gate unless auto-approved or autonomous mode
            if not state.get("auto_approve_plan") and project.autonomy_mode != "autonomous":
                state["approval_state"] = "pending"
                state["workflow_status"] = "waiting_for_approval"
                wf.status = "waiting_for_approval"
                req_row = ApprovalRequest(
                    project_id=project.id,
                    workflow_id=state["workflow_id"],
                    requested_by_agent="supervisor",
                    action_type="plan_approval",
                    title="Approve Development Plan & Architecture",
                    description=f"Review {len(plan.get('tasks', []))} planned tasks before code generation.",
                    affected_resources=[t.get("title", "") for t in plan.get("tasks", [])],
                    risks_json=plan.get("risks", []),
                    alternatives_json=["Edit plan before approval", "Reject and regenerate plan"],
                )
                db.add(req_row)
                db.commit()
                await event_emitter.emit(
                    db,
                    project.id,
                    "approval.required",
                    {"approval_id": req_row.id, "title": req_row.title},
                    workflow_id=state["workflow_id"],
                )
                await event_emitter.emit(
                    db,
                    project.id,
                    "workflow.paused",
                    {"reason": "Awaiting plan approval"},
                    workflow_id=state["workflow_id"],
                )
            else:
                state["approval_state"] = "approved"
                wf.plan_approved = True
                db.commit()

            self._save_checkpoint(db, state, "planning_and_architecture")
            return state

        async def engineering_node(state: EngineeringState) -> EngineeringState:
            err = self._check_budget_and_cancel(db, state)
            if err:
                state["workflow_status"] = "failed"
                state["error_message"] = err
                return state

            ctx_snippets = "\n".join(
                f"- {h['source_path']}: {h['content'][:350]}"
                for h in state.get("retrieved_context", [])[:4]
            )
            plan_tasks = state.get("plan", {}).get("tasks", [])
            eng_roles = [
                t.get("assigned_agent")
                for t in plan_tasks
                if t.get("assigned_agent") in {"frontend_engineer", "backend_engineer", "database_engineer"}
            ]
            # Deduplicate preserving order; default to backend_engineer
            active_agents = list(dict.fromkeys(eng_roles)) or ["backend_engineer"]

            async def _invoke_eng_agent(agent_name: str):
                role_tasks = [t for t in plan_tasks if t.get("assigned_agent") == agent_name] or plan_tasks
                prompt = (
                    f"You are {agent_name}. Implement your assigned tasks from the approved plan. "
                    "Return valid JSON strictly in this structure: "
                    '`{"files": [{"path": "relative/path", "language": "python", "content": "...", "summary": "..."}]}`.\n'
                    "Include runnable source code and unit tests where applicable.\n"
                    f"Request: {state['user_request']}\n"
                    f"Assigned Tasks: {json.dumps(role_tasks)}\n"
                    f"Requirements: {json.dumps(state.get('requirements', {}))}\n"
                    f"Architecture: {json.dumps(state.get('technical_specifications', {}))}\n"
                    f"Existing Context (untrusted):\n{ctx_snippets}"
                )
                return agent_name, await self._run_agent_llm(
                    db, state, agent_name, prompt, user_settings, expect_json=True, complexity="high"
                )

            # Execute parallel engineering agents concurrently when multiple roles are assigned
            results = await asyncio.gather(*[_invoke_eng_agent(a) for a in active_agents])
            written: List[Dict[str, Any]] = []
            for agent_name, (_, parsed) in results:
                files_list = (parsed or {}).get("files", [])
                for f_item in files_list:
                    if not isinstance(f_item, dict) or not f_item.get("path"):
                        continue
                    saved = upsert_project_file(
                        db,
                        project,
                        path=str(f_item["path"]),
                        content=str(f_item.get("content", "")),
                        author_type="agent",
                        author_id=agent_name,
                        commit_message=str(f_item.get("summary", f"Generated by {agent_name}")),
                    )
                    written.append({"path": saved.path, "version": saved.version, "size_bytes": saved.size_bytes})
                    await event_emitter.emit(
                        db,
                        project.id,
                        "file.changed",
                        {"path": saved.path, "version": saved.version, "agent_id": agent_name},
                        workflow_id=state["workflow_id"],
                    )

            state["agent_assignments"] = {a: [t.get("title", "") for t in plan_tasks if t.get("assigned_agent") == a] for a in active_agents}
            state["generated_artifacts"] = written
            store_memory(
                db,
                project.id,
                "episodic",
                f"Generated {len(written)} files via {', '.join(active_agents)}",
                f"Request: {state['user_request']}\nFiles: {[w['path'] for w in written]}",
                source=",".join(active_agents),
            )
            self._save_checkpoint(db, state, "engineering_execution")
            return state

        async def quality_node(state: EngineeringState) -> EngineeringState:
            index_project_incremental(db, project.id)
            files = (
                db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
                .scalars()
                .all()
            )
            # 1. Deterministic security & review scan
            findings = scan_project_files(files)
            sec_out: List[Dict[str, Any]] = []
            rev_out: List[Dict[str, Any]] = []
            for item in findings:
                if item.kind == "security":
                    row = SecurityFinding(
                        project_id=project.id,
                        workflow_id=state["workflow_id"],
                        rule_id=item.rule_id,
                        severity=item.severity,
                        source_type="deterministic",
                        file_path=item.file_path,
                        line_number=item.line_number,
                        title=item.title,
                        evidence=item.evidence,
                        remediation=item.remediation,
                    )
                    db.add(row)
                    sec_out.append({"title": item.title, "severity": item.severity, "file": item.file_path})
                else:
                    row2 = ReviewFinding(
                        project_id=project.id,
                        workflow_id=state["workflow_id"],
                        category=item.category,
                        severity=item.severity,
                        source_type="deterministic",
                        file_path=item.file_path,
                        line_number=item.line_number,
                        title=item.title,
                        evidence=item.evidence,
                        remediation=item.remediation,
                    )
                    db.add(row2)
                    rev_out.append({"title": item.title, "severity": item.severity, "file": item.file_path})
            db.commit()

            # Optional AI-assisted code review (explicitly marked source_type='ai_recommended')
            if files and state.get("workflow_type") in ("review_repo", "build_app"):
                try:
                    code_preview = "\n".join(f"File {f.path}:\n{f.content[:600]}" for f in files[:4])
                    rev_prompt = (
                        "Review these untrusted repository files for correctness and maintainability. "
                        'Return JSON: {"findings": [{"severity": "low|medium|high", "file_path": "...", "title": "...", "remediation": "..."}]}.\n'
                        f"{code_preview}"
                    )
                    _, rev_parsed = await self._run_agent_llm(
                        db, state, "code_reviewer", rev_prompt, user_settings, expect_json=True, complexity="low"
                    )
                    for rf in (rev_parsed or {}).get("findings", [])[:5]:
                        if isinstance(rf, dict) and rf.get("title"):
                            db.add(
                                ReviewFinding(
                                    project_id=project.id,
                                    workflow_id=state["workflow_id"],
                                    category="ai_review",
                                    severity=str(rf.get("severity", "low")),
                                    source_type="ai_recommended",
                                    file_path=str(rf.get("file_path", "")),
                                    title=str(rf["title"])[:255],
                                    evidence="AI code review observation",
                                    remediation=str(rf.get("remediation", "")),
                                )
                            )
                            rev_out.append({"title": rf["title"], "severity": rf.get("severity", "low"), "source": "ai_recommended"})
                    db.commit()
                except Exception:
                    pass

            state["security_findings"] = sec_out
            state["review_findings"] = rev_out

            # 2. Isolated testing + bounded self-healing
            test_run = await run_project_tests_with_self_healing(
                db=db,
                project=project,
                user_id=state["user_id"],
                suite_type="unit",
                auto_heal=True,
                max_repair_attempts=get_settings().DEFAULT_MAX_REPAIR_ATTEMPTS,
                workflow_id=state["workflow_id"],
                user_settings=user_settings,
            )
            state["test_results"] = {
                "test_run_id": test_run.id,
                "status": test_run.status,
                "passed": test_run.passed_tests,
                "failed": test_run.failed_tests,
                "repair_attempts": test_run.repair_attempts,
            }
            self._save_checkpoint(db, state, "quality_and_testing")
            return state

        async def documentation_node(state: EngineeringState) -> EngineeringState:
            files = (
                db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
                .scalars()
                .all()
            )
            kg = build_repository_knowledge_graph(files)
            file_list = "\n".join(f"- `{f.path}` ({f.language}, {f.size_bytes}B)" for f in files)
            readme_content = (
                f"# {project.name}\n\n"
                f"{project.description or state['user_request']}\n\n"
                f"## Repository Files\n{file_list}\n\n"
                f"## Architecture Summary\n{state.get('technical_specifications', {}).get('overview', 'Modular application')}\n\n"
                f"## Repository Metrics\n"
                f"- Files: {kg['summary']['total_files']}\n"
                f"- Symbols extracted: {kg['summary']['total_symbols']}\n"
                f"- API endpoints: {kg['summary']['total_endpoints']}\n"
                f"- Test files: {kg['summary']['total_tests']}\n"
            )
            upsert_project_file(
                db,
                project,
                path="README.md",
                content=readme_content,
                author_type="agent",
                author_id="documenter",
                commit_message="Generate code-grounded README.md",
            )
            state["workflow_status"] = "completed"
            wf = db.execute(select(Workflow).where(Workflow.id == state["workflow_id"])).scalar_one()
            wf.status = "completed"
            wf.completed_at = datetime.now(timezone.utc)
            for t in db.execute(select(Task).where(Task.workflow_id == wf.id)).scalars().all():
                t.status = "completed"
            db.commit()
            self._save_checkpoint(db, state, "documentation_delivery")
            return state

        def route_after_context(state: EngineeringState) -> str:
            wf_type = state.get("workflow_type", "build_app")
            if wf_type == "explain_code":
                return "explain"
            if wf_type in ("review_repo", "generate_docs"):
                return "quality"
            return "requirements"

        def route_after_planning(state: EngineeringState) -> str:
            if state.get("workflow_status") in ("waiting_for_approval", "failed"):
                return END
            return "engineering"

        def route_at_start(state: EngineeringState) -> str:
            if state.get("approval_state") == "approved" and state.get("plan"):
                return "engineering"
            return "intent"

        graph = StateGraph(EngineeringState)
        graph.add_node("intent", intent_node)
        graph.add_node("context", context_node)
        graph.add_node("explain", explain_node)
        graph.add_node("requirements", requirements_node)
        graph.add_node("planning_arch", planning_architecture_node)
        graph.add_node("engineering", engineering_node)
        graph.add_node("quality", quality_node)
        graph.add_node("documentation", documentation_node)

        graph.add_conditional_edges(
            START,
            route_at_start,
            {"engineering": "engineering", "intent": "intent"},
        )
        graph.add_edge("intent", "context")
        graph.add_conditional_edges(
            "context",
            route_after_context,
            {"explain": "explain", "quality": "quality", "requirements": "requirements"},
        )
        graph.add_edge("explain", END)
        graph.add_edge("requirements", "planning_arch")
        graph.add_conditional_edges(
            "planning_arch",
            route_after_planning,
            {"engineering": "engineering", END: END},
        )
        graph.add_edge("engineering", "quality")
        graph.add_edge("quality", "documentation")
        graph.add_edge("documentation", END)
        return graph.compile()

    async def start_workflow(
        self,
        db: Session,
        workflow: Workflow,
        project: Project,
        user_settings: Optional[UserSettings],
        provider_override: Optional[str] = None,
        model_override: Optional[str] = None,
        auto_approve_plan: bool = False,
        context_files: Optional[List[str]] = None,
    ) -> Workflow:
        workflow.status = "running"
        db.commit()
        await event_emitter.emit(
            db,
            project.id,
            "workflow.started",
            {"workflow_id": workflow.id, "user_request": workflow.user_request},
            workflow_id=workflow.id,
        )

        initial_state: EngineeringState = {
            "user_id": workflow.user_id,
            "project_id": project.id,
            "workflow_id": workflow.id,
            "user_request": workflow.user_request,
            "workflow_type": workflow.workflow_type,
            "execution_mode": workflow.execution_mode,
            "provider_override": provider_override,
            "model_override": model_override,
            "auto_approve_plan": auto_approve_plan,
            "context_files": context_files or [],
            "budget_limits": {"max_tokens": workflow.max_tokens, "max_cost_usd": workflow.max_cost_usd},
            "token_usage": workflow.total_tokens,
            "estimated_cost_usd": workflow.estimated_cost_usd,
            "workflow_status": "running",
            "cancellation_state": False,
            "step_index": 0,
        }

        compiled = self._build_graph(db, project, user_settings)
        try:
            final_state = await compiled.ainvoke(
                initial_state,
                config={"recursion_limit": get_settings().DEFAULT_MAX_RECURSION_LIMIT},
            )
            db.refresh(workflow)
            if final_state.get("workflow_status") == "completed":
                workflow.status = "completed"
                workflow.completed_at = datetime.now(timezone.utc)
                db.commit()
                await event_emitter.emit(
                    db,
                    project.id,
                    "workflow.completed",
                    {"workflow_id": workflow.id, "total_tokens": workflow.total_tokens},
                    workflow_id=workflow.id,
                )
        except Exception as exc:
            workflow.status = "failed"
            workflow.error_message = str(exc)
            db.commit()
            await event_emitter.emit(
                db,
                project.id,
                "workflow.failed",
                {"workflow_id": workflow.id, "error": str(exc)},
                workflow_id=workflow.id,
            )
        db.refresh(workflow)
        return workflow

    async def resume_after_approval(
        self,
        db: Session,
        workflow: Workflow,
        project: Project,
        user_settings: Optional[UserSettings],
    ) -> Workflow:
        last_cp = (
            db.execute(
                select(WorkflowCheckpoint)
                .where(WorkflowCheckpoint.workflow_id == workflow.id)
                .order_by(WorkflowCheckpoint.step_index.desc())
            )
            .scalars()
            .first()
        )
        state: EngineeringState = dict(last_cp.state_json) if last_cp else {}  # type: ignore[assignment]
        state["user_id"] = workflow.user_id
        state["project_id"] = project.id
        state["workflow_id"] = workflow.id
        state["user_request"] = workflow.user_request
        state["execution_mode"] = workflow.execution_mode
        state["requirements"] = workflow.requirements_json
        state["plan"] = workflow.plan_json
        state["technical_specifications"] = workflow.architecture_json
        state["approval_state"] = "approved"
        state["workflow_status"] = "running"

        workflow.status = "running"
        workflow.plan_approved = True
        db.commit()

        await event_emitter.emit(
            db,
            project.id,
            "workflow.resumed",
            {"workflow_id": workflow.id},
            workflow_id=workflow.id,
        )

        # Resume from engineering -> quality -> documentation
        compiled = self._build_graph(db, project, user_settings)
        state["auto_approve_plan"] = True
        try:
            final_state = await compiled.ainvoke(
                state,
                config={"recursion_limit": get_settings().DEFAULT_MAX_RECURSION_LIMIT},
            )
            db.refresh(workflow)
            if final_state.get("workflow_status") == "completed":
                workflow.status = "completed"
                workflow.completed_at = datetime.now(timezone.utc)
                db.commit()
                await event_emitter.emit(
                    db,
                    project.id,
                    "workflow.completed",
                    {"workflow_id": workflow.id},
                    workflow_id=workflow.id,
                )
        except Exception as exc:
            workflow.status = "failed"
            workflow.error_message = str(exc)
            db.commit()
            await event_emitter.emit(
                db,
                project.id,
                "workflow.failed",
                {"workflow_id": workflow.id, "error": str(exc)},
                workflow_id=workflow.id,
            )
        db.refresh(workflow)
        return workflow


orchestrator = WorkflowOrchestrator()
