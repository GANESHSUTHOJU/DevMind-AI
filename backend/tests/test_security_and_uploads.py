from __future__ import annotations

import io
import uuid
import zipfile


def _auth_headers(client) -> dict[str, str]:
    uid = uuid.uuid4().hex[:8]
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"sec_{uid}@example.com",
            "username": f"sec_{uid}",
            "password": "StrongPassword!123",
        },
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_path_traversal_and_unsafe_zip_prevention(client):
    headers = _auth_headers(client)
    pid = client.post("/api/v1/projects", headers=headers, json={"name": "SecProj"}).json()["id"]

    # Traversal on file upsert
    bad = client.put(
        f"/api/v1/files/{pid}",
        headers=headers,
        json={"path": "../../etc/passwd", "content": "root"},
    )
    assert bad.status_code == 400

    # Absolute path rejected
    abs_bad = client.put(
        f"/api/v1/files/{pid}",
        headers=headers,
        json={"path": "/etc/shadow", "content": "x"},
    )
    assert abs_bad.status_code == 400

    # ZIP with path traversal entry
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../evil.txt", "owned")
    z_resp = client.post(
        f"/api/v1/projects/{pid}/import-zip",
        headers=headers,
        files={"file": ("evil.zip", buf.getvalue(), "application/zip")},
    )
    assert z_resp.status_code == 400


def test_secret_masking_in_settings_and_scanner_detection(client):
    headers = _auth_headers(client)
    # Save secret key in settings
    upd = client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"gemini_api_key": "AIzaSyDummyKeyForTestingOnly1234567890"},
    )
    assert upd.status_code == 200
    assert upd.json()["has_gemini_key"] is True
    assert "AIzaSyDummy" not in upd.text

    # Project with exposed secret + eval() triggers deterministic scanner
    pid = client.post("/api/v1/projects", headers=headers, json={"name": "ScanProj"}).json()["id"]
    client.put(
        f"/api/v1/files/{pid}",
        headers=headers,
        json={
            "path": "leaky.py",
            "content": "API_KEY = 'sk-proj-1234567890abcdef1234567890'\nresult = eval('1+1')\n",
        },
    )
    scan = client.post(f"/api/v1/security/{pid}/scan", headers=headers)
    assert scan.status_code == 200
    assert scan.json()["security_findings_added"] >= 2

    findings = client.get(f"/api/v1/security/{pid}/findings", headers=headers).json()
    assert any(f["source_type"] == "deterministic" for f in findings)
    # Scanner never echoes raw secret back
    assert all("sk-proj-1234567890" not in f["evidence"] for f in findings)


def test_sandbox_never_falls_back_to_host_and_remote_push_requires_approval(client):
    headers = _auth_headers(client)
    pid = client.post("/api/v1/projects", headers=headers, json={"name": "ExecProj"}).json()["id"]

    exec_resp = client.post(
        "/api/v1/execution/run",
        headers=headers,
        json={"project_id": pid, "command": "python -c \"print('host_pwn')\"", "runtime": "python"},
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["status"] == "unavailable"
    assert "Host fallback is strictly prohibited" in exec_resp.json()["stderr_log"]

    # Remote push without approval returns approval_required
    push = client.post(
        "/api/v1/github/push",
        headers=headers,
        json={"project_id": pid, "branch": "main"},
    )
    assert push.status_code == 200
    assert push.json()["status"] == "approval_required"
