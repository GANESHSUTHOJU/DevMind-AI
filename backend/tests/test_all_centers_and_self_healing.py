from __future__ import annotations

import uuid


def _auth_headers(client) -> dict[str, str]:
    uid = uuid.uuid4().hex[:8]
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"qa_{uid}@example.com",
            "username": f"qa_{uid}",
            "password": "StrongPassword!123",
        },
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_eighteen_agents_and_mcp_manifest(client):
    headers = _auth_headers(client)
    profiles = client.get("/api/v1/agents/profiles", headers=headers)
    assert profiles.status_code == 200
    assert len(profiles.json()["agents"]) == 18

    tools = client.get("/api/v1/agents/tools", headers=headers)
    assert tools.status_code == 200
    assert len(tools.json()["tools"]) >= 5

    mcp = client.get("/api/v1/agents/mcp-manifest", headers=headers)
    assert mcp.status_code == 200
    assert mcp.json()["serverInfo"]["name"] == "devmind-mcp-gateway"


def test_bounded_self_healing_testing_and_docs_studio(client):
    headers = _auth_headers(client)
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "SelfHealProj", "template_id": "python-api"},
    ).json()["id"]

    # Introduce deterministic syntax error that bounded self-healing can patch cleanly
    client.put(
        f"/api/v1/files/{pid}",
        headers=headers,
        json={"path": "broken_stub.py", "content": "def stub_fn():"},
    )
    run_resp = client.post(
        "/api/v1/testing/run",
        headers=headers,
        json={"project_id": pid, "suite_type": "unit", "auto_heal": True, "max_repair_attempts": 3},
    )
    assert run_resp.status_code == 200
    data = run_resp.json()
    assert 1 <= data["repair_attempts"] <= 3
    assert data["failed_tests"] == 0

    # Documentation Studio generation across all 5 kinds
    for kind in ("readme", "api", "architecture", "deployment", "changelog"):
        d = client.post(f"/api/v1/docs/{pid}/generate", headers=headers, params={"doc_kind": kind})
        assert d.status_code == 200
        assert d.json()["content"]

    adrs = client.get(f"/api/v1/docs/{pid}/adrs", headers=headers)
    assert adrs.status_code == 200


def test_git_deployments_observability_and_upload_safety(client):
    headers = _auth_headers(client)
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "OpsProj", "template_id": "python-cli"},
    ).json()["id"]

    # Local Git operations
    branch = client.post(
        "/api/v1/github/branch",
        headers=headers,
        json={"project_id": pid, "branch_name": "feature/ops"},
    )
    assert branch.status_code == 200
    commit = client.post(
        "/api/v1/github/commit",
        headers=headers,
        json={"project_id": pid, "message": "Initial ops commit"},
    )
    assert commit.status_code == 200
    status_r = client.get(f"/api/v1/github/{pid}/status", headers=headers)
    assert status_r.status_code == 200
    assert status_r.json()["current_branch"] == "feature/ops"
    diffs = client.get(f"/api/v1/github/{pid}/diffs", headers=headers)
    assert diffs.status_code == 200

    # Deployment local works; production without approval_id returns 403
    dep_local = client.post(
        "/api/v1/deployments",
        headers=headers,
        json={"project_id": pid, "environment": "local", "version_tag": "v0.1.0"},
    )
    assert dep_local.status_code == 200
    dep_prod = client.post(
        "/api/v1/deployments",
        headers=headers,
        json={"project_id": pid, "environment": "production", "version_tag": "v1.0.0"},
    )
    assert dep_prod.status_code == 403
    assert len(client.get(f"/api/v1/deployments/{pid}", headers=headers).json()) == 1

    # Multimodal upload: source file saved directly; .exe rejected
    up_ok = client.post(
        f"/api/v1/projects/{pid}/upload",
        headers=headers,
        files={"file": ("helper.py", b"def ping():\n    return 'pong'\n", "text/x-python")},
    )
    assert up_ok.status_code == 200
    assert up_ok.json()["path"] == "helper.py"

    up_bad = client.post(
        f"/api/v1/projects/{pid}/upload",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert up_bad.status_code == 400

    # Observability & Provider Test endpoint
    metrics = client.get("/api/v1/observability/metrics", headers=headers)
    assert metrics.status_code == 200
    traces = client.get("/api/v1/observability/traces", headers=headers)
    assert traces.status_code == 200
    prov_test = client.post("/api/v1/llm/test-provider", headers=headers, params={"provider": "gemini"})
    assert prov_test.status_code == 200
    assert prov_test.json()["ok"] is False


def test_github_import_and_approval_gated_pr(client, monkeypatch):
    import io
    import zipfile

    import httpx

    headers = _auth_headers(client)
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "ImportRepoProj"},
    ).json()["id"]

    # Build an in-memory GitHub zipball archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("acme-demo-abc123/README.md", "# Imported Demo\n")
        zf.writestr("acme-demo-abc123/src/app.py", "def hello():\n    return 'world'\n")
    zip_bytes = buf.getvalue()

    class _FakeResp:
        status_code = 200
        content = zip_bytes

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    imp = client.post(
        "/api/v1/github/import",
        headers=headers,
        json={"project_id": pid, "repo_full_name": "acme/demo", "branch": "main"},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 2

    files = client.get(f"/api/v1/files/{pid}", headers=headers).json()
    paths = {f["path"] for f in files}
    assert "README.md" in paths
    assert "src/app.py" in paths

    # Pull Request without approval returns approval_required and creates pending ApprovalRequest
    pr_blocked = client.post(
        "/api/v1/github/pull-request",
        headers=headers,
        json={
            "project_id": pid,
            "title": "feat: AI updates",
            "head_branch": "feature/ai",
            "base_branch": "main",
        },
    )
    assert pr_blocked.status_code == 200
    pr_data = pr_blocked.json()
    assert pr_data["status"] == "approval_required"
    assert pr_data["approval_id"]


def test_parallel_engineering_llm_self_healing_and_embedding_fallback(client, monkeypatch):
    import asyncio
    import json
    from unittest.mock import AsyncMock

    from app.database.session import SessionLocal
    from app.execution.testing_engine import _attempt_llm_patch, _is_patch_safe
    from app.llm.gateway import llm_gateway
    from app.models.auth import User
    from app.models.project import Project, ProjectFile
    from app.models.workflow import Workflow
    from app.rag.embeddings import compute_embedding, compute_local_embedding
    from app.schemas.llm import LLMResponse

    # 1. Verify _is_patch_safe blocks test weakening / assertion removal
    old_test = ProjectFile(project_id="p", path="tests/test_api.py", content="def test_ok():\n    assert 1 == 1\n    assert 2 == 2\n", language="python")
    assert _is_patch_safe(old_test, "def test_ok():\n    pass\n", "tests/test_api.py") is False
    assert _is_patch_safe(old_test, "def test_ok():\n    assert 1 == 1\n    assert 2 == 2\n", "tests/test_api.py") is True

    # 2. Verify external embedding fallback works cleanly offline / without keys
    vec, used_model = compute_embedding("def authenticate_user(): return True", model_spec="gemini:text-embedding-004")
    assert used_model == "local:tfidf-hash-384"
    assert len(vec) == len(compute_local_embedding("x"))

    # 3. Verify parallel LangGraph engineering_node and _attempt_llm_patch with mocked LLMGateway
    headers = _auth_headers(client)
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "ParallelAgentProj"},
    ).json()["id"]

    async def _fake_generate(req, db=None, user_id=None, project_id=None, workflow_id=None, agent_id="gateway", user_settings=None):
        if agent_id == "requirement_analyst":
            payload = {
                "functional_requirements": ["Create React UI and Python service"],
                "non_functional_requirements": ["Modular"],
                "ambiguities": [],
                "acceptance_criteria": ["src/App.tsx and app/service.py created"],
                "target_stack": {"frontend": "react", "backend": "python"},
            }
        elif agent_id == "planner":
            payload = {
                "milestones": ["m1"],
                "tasks": [
                    {"key": "fe", "title": "Frontend UI", "description": "Build App.tsx", "assigned_agent": "frontend_engineer", "depends_on": [], "milestone": "m1", "priority": 1},
                    {"key": "be", "title": "Backend Service", "description": "Build service.py", "assigned_agent": "backend_engineer", "depends_on": [], "milestone": "m1", "priority": 1},
                ],
                "risks": [],
                "estimated_tokens": 1000,
                "estimated_cost_usd": 0.01,
            }
        elif agent_id == "architect":
            payload = {"overview": "Fullstack modular architecture", "components": [], "database_schema": [], "api_endpoints": [], "adrs": []}
        elif agent_id == "debugger":
            payload = {
                "root_cause": "Fixed return value",
                "patches": [{"path": "app/main.py", "content": "def add(a, b):\n    return a + b\n"}],
            }
        elif agent_id == "frontend_engineer":
            payload = {
                "files": [{"path": "src/App.tsx", "language": "typescript", "content": "export default function App() { return null; }\n", "summary": "Frontend App"}],
            }
        else:
            payload = {
                "files": [{"path": "app/service.py", "language": "python", "content": "def service_ok():\n    return True\n", "summary": "Backend service"}],
            }
        raw = json.dumps(payload)
        return LLMResponse(
            provider="mock-gemini",
            model="gemini-2.5-flash",
            content=raw,
            parsed_json=payload,
            prompt_tokens=40,
            output_tokens=60,
            total_tokens=100,
            estimated_cost_usd=0.0001,
            latency_ms=12,
        )

    monkeypatch.setattr(llm_gateway, "generate", AsyncMock(side_effect=_fake_generate))

    wf_resp = client.post(
        "/api/v1/workflows/start",
        headers=headers,
        json={"project_id": pid, "user_request": "Build React App.tsx and Python service.py"},
    )
    assert wf_resp.status_code == 200
    wf_id = wf_resp.json()["id"]
    app_resp = client.post(f"/api/v1/workflows/{wf_id}/approve", headers=headers)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "completed"

    paths = {f["path"] for f in client.get(f"/api/v1/files/{pid}", headers=headers).json()}
    assert "src/App.tsx" in paths
    assert "app/service.py" in paths

    with SessionLocal() as db:
        proj = db.get(Project, pid)
        user = db.query(User).filter(User.id == proj.owner_id).first()
        wf = db.get(Workflow, wf_id)
        healed, root_cause = asyncio.run(
            _attempt_llm_patch(db, proj, user.id, [], "AssertionError: 1 != 3", None, 1, wf.id)
        )
        assert healed is True
        assert "Fixed" in root_cause

    # 4. Verify Live Preview endpoint compiles React TSX & HTML cleanly
    web_pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "ReactPreviewProj", "template_id": "react-web"},
    ).json()["id"]
    prev = client.get(f"/api/v1/execution/preview/{web_pid}", headers=headers)
    assert prev.status_code == 200
    assert "DevMind Web Starter" in prev.text
    assert "ReactDOM.createRoot" in prev.text

    # 5. Verify /workflows/chat writes multi-file fenced or JSON generated artifacts
    async def _chat_fake(req, **kwargs):
        return LLMResponse(
            provider="mock-gemini",
            model="gemini-2.5-flash",
            content="Built Login component:\n```tsx src/Login.tsx\nexport function Login() { return <form />; }\n```",
            parsed_json=None,
            prompt_tokens=20,
            completion_tokens=40,
            total_tokens=60,
            estimated_cost_usd=0.0001,
            latency_ms=5,
        )

    monkeypatch.setattr(llm_gateway, "generate", AsyncMock(side_effect=_chat_fake))
    chat_res = client.post(
        "/api/v1/workflows/chat",
        headers=headers,
        json={"project_id": web_pid, "message": "build login page", "apply_edits": True},
    )
    assert chat_res.status_code == 200
    assert "src/Login.tsx" in (chat_res.json()["architecture_json"].get("files_written") or [])

    # 6. Verify partial JSON recovery + import/lucide stripping in preview
    from app.llm.providers import extract_partial_json_files

    partial = '{"reply": "Done building app", "files": [{"path": "src/App.tsx", "content": "import { Search } from \'lucide-react\';\\nexport default function App() { return <div><Search /></div>; }", "summary": "ok"}, {"path": "broken.tsx", "content": "trunc'
    rep, rec = extract_partial_json_files(partial)
    assert rep == "Done building app"
    assert len(rec) == 1 and rec[0]["path"] == "src/App.tsx"

    client.put(
        f"/api/v1/files/{web_pid}",
        headers=headers,
        json={"path": "src/App.tsx", "content": rec[0]["content"]},
    )
    prev2 = client.get(f"/api/v1/execution/preview/{web_pid}", headers=headers)
    assert prev2.status_code == 200
    assert "import { Search }" not in prev2.text
    assert "const Search =" in prev2.text
    assert "cdn.tailwindcss.com" in prev2.text


def test_develop_deploy_rollback_and_approved_github_push_pr(client, monkeypatch):
    import subprocess

    import httpx

    headers = _auth_headers(client)

    # 1. Create / develop app with starter files + edits
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "ShipApp", "template_id": "react-web"},
    ).json()["id"]

    # 2. Readiness check & Dockerfile + CI generation
    r_before = client.get(f"/api/v1/deployments/{pid}/readiness", headers=headers)
    assert r_before.status_code == 200
    assert r_before.json()["ready_score"] < 100

    gen = client.post(f"/api/v1/deployments/{pid}/generate-configs", headers=headers)
    assert gen.status_code == 200
    assert "Dockerfile" in gen.json()["generated_files"]
    assert ".github/workflows/ci.yml" in gen.json()["generated_files"]

    # 3. Local deployment + Production approval gate + Rollback
    dep_local = client.post(
        "/api/v1/deployments",
        headers=headers,
        json={"project_id": pid, "environment": "local", "version_tag": "v0.1.0"},
    )
    assert dep_local.status_code == 200
    local_id = dep_local.json()["id"]

    prod_req = client.post(
        "/api/v1/deployments/request-production-approval",
        headers=headers,
        json={"project_id": pid, "environment": "production", "version_tag": "v1.0.0"},
    )
    assert prod_req.status_code == 200
    prod_approval_id = prod_req.json()["approval_id"]

    # Unapproved id still blocked
    assert (
        client.post(
            "/api/v1/deployments",
            headers=headers,
            json={"project_id": pid, "environment": "production", "version_tag": "v1.0.0", "approval_id": prod_approval_id},
        ).status_code
        == 403
    )

    assert (
        client.post(
            f"/api/v1/workflows/approvals/{prod_approval_id}/decide",
            headers=headers,
            json={"decision": "approved"},
        ).status_code
        == 200
    )

    dep_prod = client.post(
        "/api/v1/deployments",
        headers=headers,
        json={"project_id": pid, "environment": "production", "version_tag": "v1.0.0", "approval_id": prod_approval_id},
    )
    assert dep_prod.status_code == 200
    assert dep_prod.json()["environment"] == "production"

    rb = client.post(f"/api/v1/deployments/{local_id}/rollback", headers=headers)
    assert rb.status_code == 200
    assert rb.json()["status"] == "rolled_back"

    # 4. GitHub PAT connect + set target repo + commit + approved push + approved PR (mocked git/GitHub)
    conn = client.post(
        "/api/v1/github/connect",
        headers=headers,
        json={"username": "devmind_bot", "access_token": "ghp_secret_dummy_token_12345"},
    )
    assert conn.status_code == 200
    conn_status = client.get("/api/v1/github/connection", headers=headers).json()
    assert conn_status["connected"] is True
    assert conn_status["github_username"] == "devmind_bot"
    assert "ghp_secret" not in str(conn_status)

    upd = client.patch(
        f"/api/v1/projects/{pid}",
        headers=headers,
        json={"github_repo": "https://github.com/acme/ship-app.git"},
    )
    assert upd.status_code == 200
    assert upd.json()["github_repo"] == "acme/ship-app"

    commit = client.post(
        "/api/v1/github/commit",
        headers=headers,
        json={"project_id": pid, "message": "feat: ready for deploy & push"},
    )
    assert commit.status_code == 200

    push_req = client.post(
        "/api/v1/github/push",
        headers=headers,
        json={"project_id": pid, "branch": "main"},
    )
    assert push_req.status_code == 200
    push_app_id = push_req.json()["approval_id"]
    client.post(
        f"/api/v1/workflows/approvals/{push_app_id}/decide",
        headers=headers,
        json={"decision": "approved"},
    )

    real_run = subprocess.run

    def _mock_run(cmd, *args, **kwargs):
        if isinstance(cmd, list) and len(cmd) >= 2 and cmd[0] == "git" and cmd[1] == "push":
            return subprocess.CompletedProcess(cmd, 0, stdout="To github.com:acme/ship-app.git\n", stderr="")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", _mock_run)

    pushed = client.post(
        "/api/v1/github/push",
        headers=headers,
        json={"project_id": pid, "branch": "main", "approval_id": push_app_id},
    )
    assert pushed.status_code == 200
    assert pushed.json()["pushed"] is True
    assert pushed.json()["repo"] == "acme/ship-app"

    class _MockPRResp:
        status_code = 201

        @staticmethod
        def json():
            return {"number": 42, "html_url": "https://github.com/acme/ship-app/pull/42", "state": "open"}

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return _MockPRResp()

    monkeypatch.setattr(httpx, "AsyncClient", _MockAsyncClient)
    pr_req = client.post(
        "/api/v1/github/pull-request",
        headers=headers,
        json={"project_id": pid, "title": "Release v1.0", "head_branch": "main", "base_branch": "main"},
    )
    pr_app_id = pr_req.json()["approval_id"]
    client.post(f"/api/v1/workflows/approvals/{pr_app_id}/decide", headers=headers, json={"decision": "approved"})

    pr_done = client.post(
        "/api/v1/github/pull-request",
        headers=headers,
        json={"project_id": pid, "title": "Release v1.0", "head_branch": "main", "base_branch": "main", "approval_id": pr_app_id},
    )
    assert pr_done.status_code == 200
    assert pr_done.json()["status"] == "created"
    assert pr_done.json()["number"] == 42


