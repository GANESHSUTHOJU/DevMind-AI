# Security Policy & Architecture (`SECURITY.md`)

## 1. Threat Model & Trust Boundaries
DevMind AI treats **all user prompts, uploaded files/ZIPs, external Git repositories, retrieved RAG chunks, and tool outputs as untrusted inputs**. Untrusted content cannot elevate permissions, alter system instructions, or bypass human approval gates.

## 2. Authentication & Session Security
- **Password Hashing**: Argon2id via `argon2-cffi` (with strong time/memory/parallelism parameters).
- **Session Management**: Short-lived JWT access tokens + rotating refresh tokens stored in `HttpOnly`, `SameSite=Lax` cookies (or `Authorization: Bearer` headers for API clients), backed by persistent `sessions` records for revocation.
- **Rate Limiting**: Per-IP and per-account sliding-window rate limiting on login, registration, password reset, and API routes.

## 3. Secrets & Data Isolation
- User provider API keys and GitHub tokens are encrypted at rest using Fernet (`ENCRYPTION_KEY`) before persistence in PostgreSQL.
- Secret values are **never** returned in API responses, WebSocket events, logs, or vector memory (`KnowledgeDocument` / `ProjectMemory`).
- Secret redaction middleware strips common key patterns (`sk-...`, `AIza...`, `ghp_...`, `AKIA...`, `Bearer ...`) before indexing or logging.
- Every project resource enforces strict `owner_id` / `ProjectMember` authorization checks.

## 4. Upload & Archive Safety
- Strict extension allowlists and `MAX_UPLOAD_SIZE_MB` enforcement.
- ZIP extraction validates every entry against path traversal (`..`, absolute paths, symlinks) and zip-bomb uncompressed size / compression ratio limits before writing to workspace storage.

## 5. Isolated Code Execution Sandbox
- Generated or uploaded user code is **never** executed directly on the API host.
- Execution requests go over an authenticated internal HTTP interface (`X-Worker-Token`) to `execution_worker`, which launches ephemeral Docker containers with:
  - Non-root user (`--user 10001:10001`)
  - `--cap-drop=ALL`, `--security-opt=no-new-privileges`
  - CPU (`--cpus`), memory (`--memory`), PID (`--pids-limit`) caps, and strict execution timeouts
  - Disabled networking (`--network=none`) by default
  - Read-only root filesystem where practical and scoped temporary workspace mounts
- **Important Limitation for Public Multi-Tenant Deployment**: Standard Docker container namespaces share the host kernel and are **not** a sufficient security boundary against hostile multi-tenant workloads. Before exposing DevMind AI to untrusted public tenants, deploy execution workers inside microVM isolation (e.g., Firecracker, Kata Containers, or gVisor) on dedicated ephemeral worker nodes with egress firewalling.

## 6. AI Security Analysis Disclosure
- Deterministic scanners (AST checks, regex secret detection, dependency CVE heuristics) and AI security reviews assist engineers in catching vulnerabilities, **but do not guarantee the absence of security flaws**. Always perform manual security review before production deployment.
