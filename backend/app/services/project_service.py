from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.project import FileVersion, Project, ProjectFile, ProjectMember
from app.security.upload_guard import (
    detect_language,
    resolve_safe_workspace_path,
    sanitize_relative_path,
    sha256_text,
)

PROJECT_TEMPLATES: Dict[str, Dict[str, str]] = {
    "python-api": {
        "README.md": "# Python FastAPI Service\n\nGenerated with DevMind AI.\n",
        "requirements.txt": "fastapi>=0.115.0\nuvicorn>=0.32.0\npytest>=8.3.0\n",
        "app/main.py": (
            "from fastapi import FastAPI\n\n"
            "app = FastAPI(title='Starter API')\n\n\n"
            "@app.get('/health')\n"
            "def health():\n"
            "    return {'status': 'ok'}\n"
        ),
        "tests/test_health.py": (
            "from app.main import health\n\n\n"
            "def test_health():\n"
            "    assert health() == {'status': 'ok'}\n"
        ),
    },
    "python-cli": {
        "README.md": "# Python Calculator & CLI\n\nStarter project.\n",
        "src/calculator.py": (
            "def add(a: float, b: float) -> float:\n"
            "    return a + b\n\n\n"
            "def divide(a: float, b: float) -> float:\n"
            "    if b == 0:\n"
            "        raise ValueError('Cannot divide by zero')\n"
            "    return a / b\n"
        ),
        "tests/test_calculator.py": (
            "import pytest\n"
            "from src.calculator import add, divide\n\n\n"
            "def test_add():\n"
            "    assert add(2, 3) == 5\n\n\n"
            "def test_divide():\n"
            "    assert divide(10, 2) == 5\n"
            "    with pytest.raises(ValueError):\n"
            "        divide(1, 0)\n"
        ),
    },
    "react-web": {
        "README.md": "# React Vite Starter\n\nFrontend application.\n",
        "index.html": (
            "<!doctype html>\n<html><head><title>App</title></head>"
            "<body><div id='root'></div></body></html>\n"
        ),
        "src/App.tsx": (
            "export function App() {\n"
            "  return (\n"
            "    <main style={{ padding: 32, fontFamily: 'Inter, sans-serif', maxWidth: 640, margin: '32px auto', background: '#ffffff', borderRadius: 14, border: '1px solid #e2e8f0', boxShadow: '0 8px 24px rgba(15,23,42,0.06)' }}>\n"
            "      <span style={{ fontSize: 12, fontWeight: 600, color: '#7c3aed', textTransform: 'uppercase', letterSpacing: 1 }}>DevMind AI Workspace</span>\n"
            "      <h1 style={{ marginTop: 8, marginBottom: 8, fontSize: 26, color: '#0f172a' }}>DevMind Web Starter</h1>\n"
            "      <p style={{ color: '#475569', lineHeight: 1.6 }}>Edit <code>src/App.tsx</code> or ask Agent Chat to build features and click Live Preview.</p>\n"
            "    </main>\n"
            "  );\n"
            "}\n"
            "export default App;\n"
        ),
    },
    "login-ui": {
        "README.md": "# Modern React Login UI\n\nInteractive sign-in template.\n",
        "index.html": (
            "<!doctype html>\n<html><head><title>Login UI</title></head>"
            "<body><div id='root'></div></body></html>\n"
        ),
        "src/App.tsx": (
            "import { useState } from 'react';\n\n"
            "export function App() {\n"
            "  const [email, setEmail] = useState('');\n"
            "  const [password, setPassword] = useState('');\n"
            "  const [status, setStatus] = useState('');\n"
            "  const submit = (e) => {\n"
            "    e.preventDefault();\n"
            "    if (!email || password.length < 6) {\n"
            "      setStatus('Enter a valid email and 6+ character password.');\n"
            "      return;\n"
            "    }\n"
            "    setStatus('Signed in locally as ' + email);\n"
            "  };\n"
            "  return (\n"
            "    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f1f5f9', fontFamily: 'Inter, sans-serif', padding: 16 }}>\n"
            "      <form onSubmit={submit} style={{ width: '100%', maxWidth: 380, background: '#fff', padding: 28, borderRadius: 16, border: '1px solid #e2e8f0', boxShadow: '0 12px 30px rgba(15,23,42,0.08)' }}>\n"
            "        <h2 style={{ margin: '0 0 6px', fontSize: 22, color: '#0f172a' }}>Welcome back</h2>\n"
            "        <p style={{ margin: '0 0 18px', fontSize: 13, color: '#64748b' }}>Sign in to continue to your workspace</p>\n"
            "        <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#334155', marginBottom: 6 }}>Email</label>\n"
            "        <input type='email' value={email} onChange={(e) => setEmail(e.target.value)} placeholder='you@example.com' style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', borderRadius: 10, border: '1px solid #cbd5e1', marginBottom: 14, fontSize: 13 }} />\n"
            "        <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#334155', marginBottom: 6 }}>Password</label>\n"
            "        <input type='password' value={password} onChange={(e) => setPassword(e.target.value)} placeholder='••••••••' style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', borderRadius: 10, border: '1px solid #cbd5e1', marginBottom: 16, fontSize: 13 }} />\n"
            "        <button type='submit' style={{ width: '100%', padding: '10px 14px', borderRadius: 10, border: 'none', background: '#7c3aed', color: '#fff', fontWeight: 600, fontSize: 14, cursor: 'pointer' }}>Sign In</button>\n"
            "        {status && <p style={{ marginTop: 14, fontSize: 12, color: '#0f766e', background: '#f0fdfa', padding: '8px 10px', borderRadius: 8 }}>{status}</p>}\n"
            "      </form>\n"
            "    </div>\n"
            "  );\n"
            "}\n"
            "export default App;\n"
        ),
    },
}


def slugify(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "-", name.lower()).strip("-") or "project"
    return base[:120]


def get_project_workspace_dir(project: Project) -> Path:
    settings = get_settings()
    ws = Path(settings.PROJECTS_STORAGE_DIR) / project.id
    ws.mkdir(parents=True, exist_ok=True)
    return ws


def create_project(
    db: Session,
    owner_id: str,
    name: str,
    description: str = "",
    source_type: str = "natural_language",
    template_id: Optional[str] = None,
    github_repo: Optional[str] = None,
    autonomy_mode: str = "collaborative",
    tech_stack: Optional[Dict] = None,
) -> Project:
    project = Project(
        owner_id=owner_id,
        name=name,
        slug=slugify(name),
        description=description,
        source_type=source_type,
        github_repo=github_repo,
        autonomy_mode=autonomy_mode,
        tech_stack=tech_stack or {},
    )
    db.add(project)
    db.flush()
    project.workspace_path = str(get_project_workspace_dir(project).resolve())
    db.add(ProjectMember(project_id=project.id, user_id=owner_id, role="owner"))
    db.commit()
    db.refresh(project)

    if template_id and template_id in PROJECT_TEMPLATES:
        for path, content in PROJECT_TEMPLATES[template_id].items():
            upsert_project_file(
                db,
                project,
                path=path,
                content=content,
                author_type="system",
                author_id="template",
                commit_message=f"Initialize from template {template_id}",
            )
    return project


def upsert_project_file(
    db: Session,
    project: Project,
    path: str,
    content: str,
    author_type: str = "user",
    author_id: str = "",
    commit_message: str = "Update file",
) -> ProjectFile:
    safe_path = sanitize_relative_path(path)
    ws_root = get_project_workspace_dir(project)
    disk_path = resolve_safe_workspace_path(ws_root, safe_path)
    disk_path.parent.mkdir(parents=True, exist_ok=True)
    disk_path.write_text(content, encoding="utf-8")

    digest = sha256_text(content)
    lang = detect_language(safe_path)
    size_bytes = len(content.encode("utf-8"))

    existing = db.execute(
        select(ProjectFile).where(
            ProjectFile.project_id == project.id,
            ProjectFile.path == safe_path,
        )
    ).scalar_one_or_none()

    if existing:
        if existing.sha256 == digest:
            return existing
        existing.content = content
        existing.language = lang
        existing.size_bytes = size_bytes
        existing.sha256 = digest
        existing.version += 1
        db.add(
            FileVersion(
                file_id=existing.id,
                project_id=project.id,
                version_number=existing.version,
                content=content,
                sha256=digest,
                author_type=author_type,
                author_id=author_id,
                commit_message=commit_message[:255],
            )
        )
        db.commit()
        db.refresh(existing)
        return existing

    file_obj = ProjectFile(
        project_id=project.id,
        path=safe_path,
        language=lang,
        content=content,
        size_bytes=size_bytes,
        sha256=digest,
        version=1,
    )
    db.add(file_obj)
    db.flush()
    db.add(
        FileVersion(
            file_id=file_obj.id,
            project_id=project.id,
            version_number=1,
            content=content,
            sha256=digest,
            author_type=author_type,
            author_id=author_id,
            commit_message=commit_message[:255],
        )
    )
    db.commit()
    db.refresh(file_obj)
    return file_obj


def delete_project_file(db: Session, project: Project, path: str) -> None:
    safe_path = sanitize_relative_path(path)
    file_obj = db.execute(
        select(ProjectFile).where(
            ProjectFile.project_id == project.id,
            ProjectFile.path == safe_path,
        )
    ).scalar_one_or_none()
    if file_obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    ws_root = get_project_workspace_dir(project)
    disk_path = resolve_safe_workspace_path(ws_root, safe_path)
    if disk_path.exists() and disk_path.is_file():
        disk_path.unlink()

    db.delete(file_obj)
    db.commit()


def export_project_zip(db: Session, project: Project) -> bytes:
    files = (
        db.execute(
            select(ProjectFile)
            .where(ProjectFile.project_id == project.id)
            .order_by(ProjectFile.path.asc())
        )
        .scalars()
        .all()
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.writestr(f"{project.slug}/{f.path}", f.content.encode("utf-8"))
    return buf.getvalue()


def search_project_files(
    db: Session, project_id: str, query: str, limit: int = 100
) -> List[Tuple[str, int, str]]:
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        .scalars()
        .all()
    )
    q_lower = query.lower()
    hits: List[Tuple[str, int, str]] = []
    for f in files:
        for idx, line in enumerate(f.content.splitlines(), start=1):
            if q_lower in line.lower():
                hits.append((f.path, idx, line.strip()[:220]))
                if len(hits) >= limit:
                    return hits
    return hits
