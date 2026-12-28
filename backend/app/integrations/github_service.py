from __future__ import annotations

import difflib
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models.operations import GitHubConnection
from app.models.project import FileVersion, Project, ProjectFile
from app.security.upload_guard import safe_extract_zip_to_memory, strip_common_zip_root
from app.services.project_service import get_project_workspace_dir, upsert_project_file


def _run_git(ws: Path, args: List[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(ws),
        capture_output=True,
        text=True,
        shell=False,
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


def ensure_git_repo(project: Project) -> Path:
    ws = get_project_workspace_dir(project)
    if not (ws / ".git").exists():
        _run_git(ws, ["init", "-b", project.default_branch or "main"])
        _run_git(ws, ["config", "user.name", "DevMind AI"])
        _run_git(ws, ["config", "user.email", "devmind@local.dev"])
    return ws


def get_git_status(db: Session, project: Project) -> Dict[str, Any]:
    ws = ensure_git_repo(project)
    _, status_out, _ = _run_git(ws, ["status", "--porcelain"])
    _, branch_out, _ = _run_git(ws, ["rev-parse", "--abbrev-ref", "HEAD"])
    _, branches_out, _ = _run_git(ws, ["branch", "--list"])
    _, log_out, _ = _run_git(ws, ["log", "-n", "20", "--pretty=format:%H|%an|%ad|%s", "--date=iso"])

    changed = []
    for line in status_out.splitlines():
        if line.strip():
            changed.append({"code": line[:2].strip(), "path": line[3:].strip()})

    commits = []
    for line in log_out.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            commits.append(
                {"hash": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]}
            )

    branches = [b.replace("*", "").strip() for b in branches_out.splitlines() if b.strip()]
    return {
        "current_branch": branch_out.strip() or "main",
        "branches": branches or ["main"],
        "changed_files": changed,
        "commits": commits,
    }


def generate_file_diffs(db: Session, project: Project) -> List[Dict[str, Any]]:
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        .scalars()
        .all()
    )
    diffs: List[Dict[str, Any]] = []
    for f in files:
        prev = (
            db.execute(
                select(FileVersion)
                .where(FileVersion.file_id == f.id, FileVersion.version_number < f.version)
                .order_by(FileVersion.version_number.desc())
            )
            .scalars()
            .first()
        )
        old_lines = prev.content.splitlines(keepends=True) if prev else []
        new_lines = f.content.splitlines(keepends=True)
        unified = "".join(
            difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{f.path}", tofile=f"b/{f.path}")
        )
        if unified or prev is None:
            diffs.append(
                {
                    "path": f.path,
                    "version": f.version,
                    "old_content": prev.content if prev else "",
                    "new_content": f.content,
                    "unified_diff": unified,
                }
            )
    return diffs


def create_branch(project: Project, branch_name: str) -> Dict[str, Any]:
    ws = ensure_git_repo(project)
    code, out, err = _run_git(ws, ["checkout", "-b", branch_name])
    if code != 0:
        # Branch may exist
        code2, out2, err2 = _run_git(ws, ["checkout", branch_name])
        if code2 != 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Git branch error: {err or err2}",
            )
        return {"branch": branch_name, "output": out2.strip()}
    return {"branch": branch_name, "output": out.strip()}


def commit_changes(project: Project, message: str) -> Dict[str, Any]:
    ws = ensure_git_repo(project)
    _run_git(ws, ["add", "-A"])
    code, out, err = _run_git(ws, ["commit", "-m", message])
    if code != 0 and "nothing to commit" not in (out + err).lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Commit failed: {err}")
    _, sha_out, _ = _run_git(ws, ["rev-parse", "HEAD"])
    return {"committed": code == 0, "commit_sha": sha_out.strip(), "output": (out or err).strip()}


async def list_github_repos(db: Session, user_id: str) -> List[Dict[str, Any]]:
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None or not conn.encrypted_access_token:
        return []
    token = decrypt_secret(conn.encrypted_access_token)
    if not token:
        return []
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get("https://api.github.com/user/repos?per_page=50&sort=updated", headers=headers)
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub API error {resp.status_code}",
        )
    return [
        {
            "full_name": r["full_name"],
            "default_branch": r.get("default_branch", "main"),
            "private": r.get("private", False),
            "html_url": r.get("html_url", ""),
            "description": r.get("description") or "",
        }
        for r in resp.json()
    ]


def _get_github_token(db: Session, user_id: str) -> str:
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None or not conn.encrypted_access_token:
        return ""
    return decrypt_secret(conn.encrypted_access_token)


async def import_github_repo_into_project(
    db: Session,
    project: Project,
    user_id: str,
    repo_full_name: str,
    branch: str = "main",
) -> Dict[str, Any]:
    clean_repo = repo_full_name.strip().strip("/")
    for prefix in ("https://github.com/", "http://github.com/"):
        if clean_repo.lower().startswith(prefix):
            clean_repo = clean_repo[len(prefix) :]
    if clean_repo.endswith(".git"):
        clean_repo = clean_repo[:-4]
    clean_repo = clean_repo.strip("/")
    if "/" not in clean_repo or len(clean_repo.split("/")) != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be in 'owner/repo' format",
        )
    token = _get_github_token(db, user_id)
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"https://api.github.com/repos/{clean_repo}/zipball/{branch}"
    try:
        async with httpx.AsyncClient(timeout=45, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub download failed: {exc}",
        )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub API returned HTTP {resp.status_code}",
        )

    max_bytes = get_settings().MAX_UPLOAD_SIZE_MB * 1024 * 1024
    entries = strip_common_zip_root(safe_extract_zip_to_memory(resp.content, max_bytes))
    imported: List[str] = []
    for path, content in entries:
        saved = upsert_project_file(
            db,
            project,
            path=path,
            content=content,
            author_type="user",
            author_id=user_id,
            commit_message=f"Import {path} from GitHub {clean_repo}@{branch}",
        )
        imported.append(saved.path)
    project.github_repo = clean_repo
    project.default_branch = branch
    db.commit()
    return {"imported_count": len(imported), "repo": clean_repo, "branch": branch, "paths": imported[:50]}


async def execute_approved_git_push(
    db: Session,
    project: Project,
    user_id: str,
    branch: str,
) -> Dict[str, Any]:
    token = _get_github_token(db, user_id)
    if not token or not project.github_repo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub PAT connection and project github_repo (owner/repo) are required to push.",
        )
    ws = ensure_git_repo(project)
    remote_url = f"https://x-access-token:{token}@github.com/{project.github_repo}.git"
    proc = subprocess.run(
        ["git", "push", remote_url, f"HEAD:{branch}"],
        cwd=str(ws),
        capture_output=True,
        text=True,
        shell=False,
        timeout=45,
    )
    if proc.returncode != 0:
        safe_err = proc.stderr.replace(token, "[REDACTED]")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Git push failed: {safe_err}")
    return {"pushed": True, "branch": branch, "repo": project.github_repo}


async def create_github_pull_request(
    db: Session,
    project: Project,
    user_id: str,
    title: str,
    body: str,
    head_branch: str,
    base_branch: str = "main",
) -> Dict[str, Any]:
    token = _get_github_token(db, user_id)
    if not token or not project.github_repo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connect GitHub PAT and configure project github_repo (owner/repo) first.",
        )
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    payload = {"title": title, "body": body, "head": head_branch, "base": base_branch}
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"https://api.github.com/repos/{project.github_repo}/pulls",
            headers=headers,
            json=payload,
        )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub PR API error {resp.status_code}: {resp.text[:300]}",
        )
    data = resp.json()
    return {"number": data.get("number"), "html_url": data.get("html_url"), "state": data.get("state")}
