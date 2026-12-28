# DevMind AI 2.0 — Engineering Roadmap (`ROADMAP.md`)

## Phase 0: Environment Inspection
- Verify OS, Python, Node.js, npm, Git, Docker CLI, and local services.
- Document available tools and blockers before implementation.

## Phase 1: Monorepo & Foundation
- Initialize `devmind-ai/` monorepo structure (`frontend/`, `backend/`, `workers/`, `infrastructure/`, `packages/`, `docs/`).
- Set up FastAPI app, SQLAlchemy models, Alembic migrations, health endpoints, and Vite + React + TypeScript + Tailwind frontend.

## Phase 2: Design System & Workspace UI
- Implement DevMind AI dark-first design system (`#090B10`, `#0E1118`, `#151A24`, `#191F2B`, `#8B5CF6`, `#06B6D4`).
- Build all 15 application pages, resizable IDE workspace with Monaco Editor + xterm.js, React Flow agent graph, command palette, and responsive layouts.

## Phase 3: Authentication, Security & Project Management
- Argon2id password hashing, JWT access/refresh tokens + HTTPOnly cookies, rate limiting, and RBAC ownership checks.
- Project CRUD, safe file explorer, ZIP/GitHub import with path-traversal protection, and export.

## Phase 4: Unified LLM Gateway & Intelligent Routing
- Provider-agnostic gateway supporting Google Gemini, OpenAI, Anthropic Claude, and Ollama.
- Streaming, structured output validation, retries, fallback policies, token accounting, cost estimation, and 5 execution modes (Fast, Balanced, Deep Engineering, Local, Custom).

## Phase 5: Multi-Agent LangGraph Orchestration
- 18 specialized agents with strict Pydantic I/O contracts.
- LangGraph `StateGraph` with persistent checkpointing, interrupt/resume, human-in-the-loop approvals, and dynamic workflow routing.

## Phase 6: Execution Sandbox, Testing & Self-Healing
- Isolated Docker execution worker (non-root, CPU/RAM/PID limits, dropped capabilities, no host fallback).
- Live application preview (Desktop/Tablet/Mobile), test runner, and bounded 3-attempt self-healing repair loop.

## Phase 7: Advanced RAG, Knowledge Graph & 4-Tier Memory
- Hybrid semantic + BM25 keyword search + reranking, Adaptive & Corrective RAG, AST repository knowledge graph.
- Working, Episodic, Semantic, and Procedural memory with secret-redaction guards.

## Phase 8: Integrations, Observability & Hardening
- GitHub OAuth/App branch, commit, diff, PR preparation, and explicit approval gates.
- Security scanner (bandit/AST/secret detection + AI review), OpenTelemetry-compatible telemetry, and budget enforcement.

## Phase 9: Verification & Delivery
- Automated backend (`pytest`), frontend (`vitest`), and E2E verification, plus complete documentation and known-limitations disclosures.
