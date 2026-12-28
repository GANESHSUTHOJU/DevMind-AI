# API v1 Reference

Base URL: `/api/v1` (Interactive OpenAPI docs available at `/docs`).

## Routers
- **Authentication (`/auth`)**: `POST /register`, `POST /login`, `POST /refresh`, `POST /logout`, `POST /forgot-password`, `POST /reset-password`, `GET /me`
- **Projects (`/projects`)**: `GET /dashboard`, `GET /templates`, `GET /`, `POST /`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}`, `POST /{id}/import-zip`, `POST /{id}/upload`, `GET /{id}/export`
- **Files (`/files`)**: `GET /{project_id}`, `GET /{project_id}/content`, `PUT /{project_id}`, `DELETE /{project_id}`, `GET /{project_id}/versions`, `GET /{project_id}/search`
- **Agents (`/agents`)**: `GET /profiles`, `GET /tools`, `GET /mcp-manifest`, `GET /executions/{project_id}`, `GET /messages/{project_id}`
- **Workflows (`/workflows`)**: `POST /start`, `GET /{project_id}`, `GET /detail/{workflow_id}`, `PATCH /{workflow_id}/plan`, `POST /{workflow_id}/approve`, `POST /{workflow_id}/cancel`, `GET /{workflow_id}/checkpoints`, `GET /approvals/{project_id}`, `POST /approvals/{approval_id}/decide`
- **Execution (`/execution`)**: `POST /run`, `GET /{project_id}/history`, `POST /{execution_id}/stop`, `GET /preview/{project_id}`
- **Quality (`/testing`, `/security`, `/review`)**: `POST /testing/run`, `GET /testing/{project_id}`, `POST /security/{project_id}/scan`, `GET /security/{project_id}/findings`, `GET /review/{project_id}/findings`
- **Intelligence & Memory (`/intelligence`, `/memory`, `/docs`)**: `POST /intelligence/{project_id}/index`, `GET /intelligence/{project_id}/graph`, `POST /intelligence/retrieve`, `POST /memory`, `GET /memory/{project_id}`, `DELETE /memory/{id}`, `POST /docs/{project_id}/generate`
- **Operations (`/github`, `/deployments`, `/observability`, `/settings`, `/llm`)**: Git status/diff/branch/commit/push-approval, deployment preparation, metrics & traces, encrypted settings, LLM gateway.
- **WebSockets (`/ws`)**: `WS /ws/projects/{project_id}?after_sequence=0&token=...`
