from __future__ import annotations

import uuid


def _register_and_headers(client, suffix: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user_{suffix}@example.com",
            "username": f"user_{suffix}",
            "full_name": f"User {suffix}",
            "password": "StrongPassword!123",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_auth_lifecycle_and_password_reset(client):
    uid = uuid.uuid4().hex[:8]
    email = f"alice_{uid}@example.com"
    r_reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": f"alice_{uid}",
            "full_name": "Alice Dev",
            "password": "InitialPassword!1",
        },
    )
    assert r_reg.status_code == 201
    token = r_reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Forgot & reset password
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    reset_tok = forgot.json()["dev_reset_token"]
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_tok, "new_password": "NewPassword!999"},
    )
    assert reset.status_code == 200

    # Login with new password
    login = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": email, "password": "NewPassword!999"},
    )
    assert login.status_code == 200

    # Logout revokes session
    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert logout.status_code == 200
    me_after = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert me_after.status_code == 401


def test_cross_project_access_isolation(client):
    h1 = _register_and_headers(client, uuid.uuid4().hex[:8])
    h2 = _register_and_headers(client, uuid.uuid4().hex[:8])

    p = client.post(
        "/api/v1/projects",
        headers=h1,
        json={"name": "Owner Private Repo", "description": "Secret code", "template_id": "python-cli"},
    )
    assert p.status_code == 201
    pid = p.json()["id"]

    # User 2 cannot read, update, delete, or read files of User 1's project
    assert client.get(f"/api/v1/projects/{pid}", headers=h2).status_code == 403
    assert client.get(f"/api/v1/files/{pid}", headers=h2).status_code == 403
    assert (
        client.put(
            f"/api/v1/files/{pid}",
            headers=h2,
            json={"path": "pwn.py", "content": "print(1)"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/projects/{pid}", headers=h2).status_code == 403
