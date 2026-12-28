# Architecture Overview

DevMind AI 2.0 is organized into five cohesive layers:

1. **React IDE & Control Plane (`frontend/`)**: Vite + TypeScript + Tailwind dark-first developer environment featuring Monaco Editor, React Flow agent topology, Recharts telemetry, Markdown studio, and real-time WebSocket subscriptions.
2. **FastAPI REST & WebSocket Gateway (`backend/app/api/v1/`)**: Versioned endpoints enforcing Argon2id authentication, rotating refresh cookies, sliding-window rate limits, project ownership isolation, and OpenAPI docs.
3. **LangGraph Multi-Agent Orchestrator (`backend/app/orchestration/`)**: A `StateGraph` coordinating up to 18 specialized agents with dynamic intent routing, strict Pydantic `AgentOutput` validation, budget limits, persistent checkpoints, and human-in-the-loop approval gates.
4. **Unified LLM Gateway & RAG Memory (`backend/app/llm/`, `backend/app/rag/`, `backend/app/memory/`)**: Provider-independent model routing across Google Gemini, OpenAI, Anthropic Claude, and Ollama local models, paired with Hybrid BM25 + semantic vector + AST knowledge graph retrieval and 4-tier secret-redacted memory.
5. **Isolated Execution Sandbox (`workers/execution_worker/`)**: Separate internal worker service enforcing non-root Docker containers, dropped capabilities, CPU/RAM/PID limits, and strict prohibition of host fallback.
