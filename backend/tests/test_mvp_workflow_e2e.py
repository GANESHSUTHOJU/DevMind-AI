from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock

from app.llm.gateway import llm_gateway
from app.schemas.llm import LLMResponse


def _auth_headers(client) -> dict[str, str]:
    uid = uuid.uuid4().hex[:8]
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"mvp_{uid}@example.com",
            "username": f"mvp_{uid}",
            "password": "StrongPassword!123",
        },
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_mvp_end_to_end_workflow_with_mocked_llm_provider(client, monkeypatch):
    """
    Deterministic MVP workflow test using mocked LLM provider outputs (explicitly mocked;
    does not claim live external AI provider connectivity).
    """
    headers = _auth_headers(client)

    async def fake_generate(req, db=None, user_id=None, project_id=None, workflow_id=None, agent_id="gateway", user_settings=None):
        if agent_id == "requirement_analyst":
            payload = {
                "functional_requirements": ["Provide add(a, b) and multiply(a, b) functions"],
                "non_functional_requirements": ["Type hints and pytest unit tests"],
                "ambiguities": [],
                "acceptance_criteria": ["add(2, 3) == 5", "multiply(3, 4) == 12"],
                "target_stack": {"language": "python"},
            }
        elif agent_id == "planner":
            payload = {
                "milestones": ["milestone-1"],
                "tasks": [
                    {
                        "key": "impl",
                        "title": "Implement math_utils.py",
                        "description": "Create add and multiply helpers",
                        "assigned_agent": "backend_engineer",
                        "depends_on": [],
                        "milestone": "milestone-1",
                        "priority": 1,
                    },
                    {
                        "key": "test",
                        "title": "Write test_math_utils.py",
                        "description": "Verify add and multiply",
                        "assigned_agent": "tester",
                        "depends_on": ["impl"],
                        "milestone": "milestone-1",
                        "priority": 2,
                    },
                ],
                "risks": ["Zero edge case"],
                "estimated_tokens": 2000,
                "estimated_cost_usd": 0.01,
            }
        elif agent_id == "architect":
            payload = {
                "overview": "Single-module math utilities with pytest test suite",
                "components": [{"name": "math_utils", "responsibility": "arithmetic"}],
                "database_schema": [],
                "api_endpoints": [],
                "adrs": [{"title": "Use pure functions", "decision": "Stateless pure Python functions"}],
            }
        else:
            payload = {
                "files": [
                    {
                        "path": "src/math_utils.py",
                        "language": "python",
                        "content": "def add(a: int, b: int) -> int:\n    return a + b\n\ndef multiply(a: int, b: int) -> int:\n    return a * b\n",
                        "summary": "Implement math utilities",
                    },
                    {
                        "path": "tests/test_math_utils.py",
                        "language": "python",
                        "content": "from src.math_utils import add, multiply\n\ndef test_ops():\n    assert add(2, 3) == 5\n    assert multiply(3, 4) == 12\n",
                        "summary": "Unit tests",
                    },
                ]
            }
        raw = json.dumps(payload)
        return LLMResponse(
            provider="mock-gemini",
            model="mock-flash",
            content=raw,
            parsed_json=payload,
            prompt_tokens=100,
            completion_tokens=150,
            total_tokens=250,
            estimated_cost_usd=0.001,
            latency_ms=10,
        )

    monkeypatch.setattr(llm_gateway, "generate", AsyncMock(side_effect=fake_generate))

    # 1. Create project
    p_resp = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Math Engine", "description": "Arithmetic utilities"},
    )
    assert p_resp.status_code == 201
    pid = p_resp.json()["id"]

    # 2. Start workflow -> pauses at human approval gate
    wf_resp = client.post(
        "/api/v1/workflows/start",
        headers=headers,
        json={"project_id": pid, "user_request": "Build a Python math utility with add and multiply"},
    )
    assert wf_resp.status_code == 200
    wf = wf_resp.json()
    assert wf["status"] == "waiting_for_approval"
    assert len(wf["requirements_json"]["functional_requirements"]) >= 1
    assert len(wf["plan_json"]["tasks"]) == 2
    wf_id = wf["id"]

    # 3. Approve plan -> resumes engineering, quality, and documentation
    app_resp = client.post(f"/api/v1/workflows/{wf_id}/approve", headers=headers)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "completed"

    # 4. Verify generated files + README + checkpoints
    files = client.get(f"/api/v1/files/{pid}", headers=headers).json()
    paths = {f["path"] for f in files}
    assert "src/math_utils.py" in paths
    assert "tests/test_math_utils.py" in paths
    assert "README.md" in paths

    # 5. Edit and save file
    edit_resp = client.put(
        f"/api/v1/files/{pid}",
        headers=headers,
        json={
            "path": "src/math_utils.py",
            "content": "def add(a: int, b: int) -> int:\n    return a + b\n\ndef multiply(a: int, b: int) -> int:\n    return a * b\n\ndef subtract(a: int, b: int) -> int:\n    return a - b\n",
            "commit_message": "Add subtract",
        },
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["version"] == 2

    # 6. Export project ZIP
    zip_resp = client.get(f"/api/v1/projects/{pid}/export", headers=headers)
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"

    # 7. Check dashboard & observability metrics
    dash = client.get("/api/v1/projects/dashboard", headers=headers).json()
    assert dash["total_projects"] >= 1
    cps = client.get(f"/api/v1/workflows/{wf_id}/checkpoints", headers=headers).json()
    assert len(cps["checkpoints"]) >= 4

    # 8. WebSocket live event replay check
    token = headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/api/v1/ws/projects/{pid}?after_sequence=0&token={token}") as ws:
        ev = json.loads(ws.receive_text())
        assert ev["project_id"] == pid
        assert ev["sequence_number"] >= 1
        ws.send_text("ping")
        seen_types = [ev["event_type"]]
        for _ in range(30):
            msg = json.loads(ws.receive_text())
            seen_types.append(msg["event_type"])
            if msg["event_type"] == "pong":
                break
        assert "pong" in seen_types
        assert "workflow.started" in seen_types

    # 9. Interactive Antigravity-style chat turn with @file context
    chat_resp = client.post(
        "/api/v1/workflows/chat",
        headers=headers,
        json={
            "project_id": pid,
            "message": "Update src/math_utils.py to include divide",
            "context_files": ["src/math_utils.py"],
            "apply_edits": True,
        },
    )
    assert chat_resp.status_code == 200
    assert chat_resp.json()["status"] == "completed"
