# DevMind AI 2.0

**Think. Build. Debug. Deploy. Autonomously.**

*One developer. Multiple intelligent agents. One unified engineering workspace.*

DevMind AI is an Autonomous Agentic Software Engineering Operating System that coordinates 18 specialized AI agents across a LangGraph `StateGraph` to plan, architect, build, index, test, debug, review, document, and prepare software systems for deployment.

## Architecture Overview
- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite + Tailwind CSS + Monaco Editor + React Flow + xterm.js + Recharts + Framer Motion + Zustand + TanStack Query.
- **Backend (`backend/`)**: FastAPI + Pydantic v2 + SQLAlchemy + Alembic + LangGraph + ChromaDB/Hybrid RAG + Argon2id Auth + WebSockets + OpenTelemetry telemetry.
- **Workers (`workers/`)**: Isolated `execution_worker` (Docker sandbox controller), `agent_worker`, and `indexing_worker`.
- **Shared Contracts (`packages/contracts/`)**: Shared workflow/event/agent schema definitions.
- **Infrastructure (`infrastructure/`)**: Dockerfiles, Nginx preview proxy templates, Prometheus/OTel config, and setup scripts.

## Quick Start (Local Development)

### 1. Backend
```powershell
cd devmind-ai\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd devmind-ai\frontend
npm install
npm run dev
```

### 3. Docker Compose (Full Stack with PostgreSQL, Redis & Execution Worker)
```powershell
cd devmind-ai
copy .env.example .env
docker compose up --build
```

## Documentation
- [Architecture Overview](docs/architecture/overview.md)
- [API Reference](docs/api/reference.md)
- [User & Developer Guide](docs/guides/quickstart.md)
- [Agent System](AGENTS.md)
- [Security Policy](SECURITY.md)
- [Development Progress](PROGRESS.md)
