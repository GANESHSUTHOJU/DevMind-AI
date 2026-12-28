from __future__ import annotations

import html
import json
import re
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.execution.sandbox import sandbox_client
from app.models.auth import User
from app.models.project import ProjectFile
from app.models.quality import ExecutionSession
from app.schemas.quality import ExecuteCodeRequest, ExecutionSessionResponse
from app.security.deps import get_current_user, verify_project_access

router = APIRouter(prefix="/execution", tags=["Execution & Preview"])


def _to_exec_response(s: ExecutionSession) -> ExecutionSessionResponse:
    return ExecutionSessionResponse(
        id=s.id,
        project_id=s.project_id,
        command=s.command,
        runtime=s.runtime,
        status=s.status,
        container_id=s.container_id,
        preview_url=s.preview_url,
        exit_code=s.exit_code,
        stdout_log=s.stdout_log,
        stderr_log=s.stderr_log,
        duration_ms=s.duration_ms,
        created_at=s.created_at,
    )


@router.post("/run", response_model=ExecutionSessionResponse)
async def execute_in_sandbox(
    body: ExecuteCodeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    session = await sandbox_client.execute(
        db=db,
        project=project,
        user_id=current_user.id,
        command=body.command,
        runtime=body.runtime,
        timeout_seconds=body.timeout_seconds,
    )
    return _to_exec_response(session)


@router.get("/{project_id}/history", response_model=List[ExecutionSessionResponse])
def get_execution_history(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(ExecutionSession)
            .where(ExecutionSession.project_id == project_id)
            .order_by(ExecutionSession.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [_to_exec_response(r) for r in rows]


@router.post("/{execution_id}/stop")
async def stop_execution(
    execution_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.execute(
        select(ExecutionSession).where(ExecutionSession.id == execution_id)
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution session not found")
    verify_project_access(db, session.project_id, current_user)
    res = await sandbox_client.stop_container(session.container_id)
    session.status = "stopped"
    db.commit()
    return {"execution_id": session.id, "status": session.status, "worker_result": res}


def _strip_ts_module_syntax(code: str) -> str:
    """Convert ES/TS module component code into global script code for sandboxed Babel evaluation."""
    # Remove single-line and multi-line ES imports robustly (with or without semicolons)
    cleaned_lines: List[str] = []
    in_multiline_import = False
    for line in code.splitlines():
        stripped = line.strip()
        if in_multiline_import:
            if "from " in stripped or stripped.endswith(("'", '"', "';", '";')):
                in_multiline_import = False
            continue
        if re.match(r"^import\s+", stripped):
            # Multi-line `import {\n ...\n } from '...'`
            if "{" in stripped and "}" not in stripped:
                in_multiline_import = True
            elif stripped.endswith(",") or stripped.endswith("{"):
                in_multiline_import = True
            continue
        cleaned_lines.append(line)

    cleaned = "\n".join(cleaned_lines)
    cleaned = re.sub(r"^\s*export\s+default\s+function\s+", "function ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*export\s+default\s+class\s+", "class ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(
        r"^\s*export\s+default\s+([A-Za-z_][A-Za-z0-9_]*)\s*;?\s*$",
        r"window.__DevMindDefault = \1;",
        cleaned,
        flags=re.MULTILINE,
    )
    cleaned = re.sub(r"^\s*export\s+(const|let|var|function|class|interface|type)\s+", r"\1 ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*export\s*\{[^}]*\}\s*;?\s*$", "", cleaned, flags=re.MULTILINE)
    return cleaned


def _compose_preview_html(project_name: str, files: List[ProjectFile]) -> str:
    file_map = {f.path: f for f in files}
    index_file = next((file_map[p] for p in ("index.html", "public/index.html") if p in file_map), None)
    css_blocks = "\n".join(f"/* {f.path} */\n{f.content}" for f in files if f.path.endswith(".css"))
    tsx_files = [
        f
        for f in sorted(files, key=lambda x: (x.path == "src/App.tsx", x.path))
        if f.path.endswith((".tsx", ".jsx"))
        and not f.path.endswith((".test.tsx", ".spec.tsx", "/main.tsx", "/main.jsx", "/index.tsx"))
        and f.path not in ("main.tsx", "main.jsx", "src/main.tsx", "src/main.jsx")
    ]

    # React / TSX project preview composition
    if tsx_files:
        icon_names: set[str] = set()
        ui_pkg_idents: set[str] = set()
        has_motion = False
        import_re = re.compile(
            r"import\s+(?:type\s+)?(?:([A-Za-z_][A-Za-z0-9_]*)\s*,?\s*)?(?:\{([^}]*)\})?\s*from\s*['\"]([^'\"]+)['\"]",
            re.MULTILINE,
        )
        for f in tsx_files:
            for m in import_re.finditer(f.content):
                default_name, named_block, pkg = m.group(1), m.group(2), m.group(3)
                if pkg in ("react", "react-dom", "react-dom/client") or pkg.startswith((".", "@/", "/")):
                    continue
                if pkg == "lucide-react":
                    if named_block:
                        for raw_name in named_block.split(","):
                            ident = raw_name.strip().split(" as ")[-1].strip()
                            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ident):
                                icon_names.add(ident)
                    continue
                if default_name:
                    if default_name == "motion":
                        has_motion = True
                    else:
                        ui_pkg_idents.add(default_name)
                if named_block:
                    for raw_name in named_block.split(","):
                        ident = raw_name.strip().split(" as ")[-1].strip()
                        if ident == "motion":
                            has_motion = True
                        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ident) and ident not in icon_names:
                            ui_pkg_idents.add(ident)

        stub_lines: List[str] = []
        for name in sorted(icon_names):
            stub_lines.append(
                f"const {name} = (props: any) => React.createElement('span', {{ className: (props && props.className) || 'inline-block', 'aria-hidden': true }}, '✦');"
            )
        if has_motion:
            stub_lines.append(
                "const motion: any = new Proxy({}, { get: (_t, tag) => (props: any) => React.createElement(String(tag || 'div'), props) });"
            )
        for name in sorted(ui_pkg_idents):
            if name in icon_names:
                continue
            if name[0].isupper():
                stub_lines.append(
                    f"const {name} = (props: any) => React.createElement('div', {{ className: (props && props.className) || 'inline-block' }}, props ? props.children : null);"
                )
            else:
                stub_lines.append(f"const {name}: any = () => null;")
        icon_stubs = "\n".join(stub_lines)
        combined_tsx = (icon_stubs + "\n\n" if icon_stubs else "") + "\n\n".join(
            f"// --- {f.path} ---\n{_strip_ts_module_syntax(f.content)}" for f in tsx_files
        )
        safe_code_json = json.dumps(combined_tsx)
        safe_title = html.escape(project_name)
        fallback_items = "".join(f"<li><code>{html.escape(f.path)}</code></li>" for f in files)
        return (
            "<!doctype html><html><head><meta charset='utf-8'/>"
            f"<title>{safe_title} — Preview</title>"
            "<script src='https://cdn.tailwindcss.com'></script>"
            "<style>"
            "body{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,sans-serif;background:#f8fafc;color:#0f172a;}"
            "#__preview_status{padding:16px 20px;font-size:13px;color:#475569;}"
            f"{css_blocks}"
            "</style>"
            "<script crossorigin src='https://unpkg.com/react@18/umd/react.production.min.js'></script>"
            "<script crossorigin src='https://unpkg.com/react-dom@18/umd/react-dom.production.min.js'></script>"
            "<script crossorigin src='https://unpkg.com/@babel/standalone@7.26.10/babel.min.js'></script>"
            "</head><body>"
            "<div id='root'><div id='__preview_status'>Rendering live workspace preview...</div></div>"
            "<script>"
            "window.onerror=function(msg,src,line){var el=document.getElementById('root');"
            "if(el){el.innerHTML='<div style=\"padding:20px;font-family:monospace;color:#b91c1c;background:#fef2f2;border:1px solid #fecaca;margin:16px;border-radius:10px\"><strong>Preview Runtime Error:</strong> '+msg+' (line '+line+')</div>';}};"
            "window.addEventListener('DOMContentLoaded',function(){"
            "var rootEl=document.getElementById('root');"
            "if(!window.React||!window.ReactDOM||!window.Babel){"
            f"rootEl.innerHTML='<div style=\"padding:24px;max-width:640px;margin:24px auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px\"><h2 style=\"margin:0 0 8px\">{safe_title}</h2><p style=\"color:#475569;font-size:13px\">React CDN runtime unavailable offline. Workspace components:</p><ul style=\"font-size:13px\">{fallback_items}</ul></div>';"
            "return;}"
            "var useState=React.useState,useEffect=React.useEffect,useMemo=React.useMemo,useRef=React.useRef,useCallback=React.useCallback,useReducer=React.useReducer,useContext=React.useContext,createContext=React.createContext,Fragment=React.Fragment;"
            f"var rawSource={safe_code_json};"
            "try{"
            "var compiled=Babel.transform(rawSource,{presets:[['react',{runtime:'classic'}],'typescript'],filename:'App.tsx'}).code;"
            "var runner=new Function('React','ReactDOM','useState','useEffect','useMemo','useRef','useCallback','useReducer','useContext','createContext','Fragment',compiled + '\\nreturn typeof App!==\"undefined\"?App:(window.__DevMindDefault||null);');"
            "var Comp=runner(React,ReactDOM,useState,useEffect,useMemo,useRef,useCallback,useReducer,useContext,createContext,Fragment);"
            "if(Comp){ReactDOM.createRoot(rootEl).render(React.createElement(Comp));}"
            "else{rootEl.innerHTML='<div style=\"padding:24px;font-size:13px;color:#475569\">Workspace TSX compiled cleanly. Export a component named <code>App</code> in <code>src/App.tsx</code> to mount it automatically.</div>';}"
            "}catch(err){"
            "rootEl.innerHTML='<div style=\"padding:20px;font-family:monospace;font-size:12px;color:#b91c1c;background:#fef2f2;border:1px solid #fecaca;margin:16px;border-radius:10px\"><strong>JSX/TSX Compile Error:</strong> '+String(err)+'</div>';"
            "}});"
            "</script></body></html>"
        )

    # Pure HTML / CSS / JS workspace
    if index_file:
        body = index_file.content
        if css_blocks and "</head>" in body:
            body = body.replace("</head>", f"<style>{css_blocks}</style></head>", 1)
        elif css_blocks:
            body = f"<style>{css_blocks}</style>{body}"

        js_files = [f for f in files if f.path.endswith(".js")]
        if js_files:
            js_inline = "\n".join(f"// {f.path}\n{f.content}" for f in js_files)
            if "</body>" in body:
                body = body.replace("</body>", f"<script>{js_inline}</script></body>", 1)
            else:
                body = f"{body}<script>{js_inline}</script>"
        return body

    file_items = "".join(
        f"<li><code>{html.escape(f.path)}</code> ({html.escape(f.language)})</li>" for f in files
    )
    return (
        "<!doctype html><html><body style='background:#f8fafc;color:#0f172a;"
        "font-family:Inter,sans-serif;padding:24px'>"
        f"<h2>{html.escape(project_name)} — Preview Sandbox</h2>"
        "<p style='color:#475569'>No HTML or React UI entrypoint found yet. Project files:</p>"
        f"<ul>{file_items or '<li>Empty workspace</li>'}</ul>"
        "</body></html>"
    )


@router.get("/preview/{project_id}", response_class=HTMLResponse)
def get_sandboxed_preview(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Serve static HTML/JS or compiled React TSX preview inside a strict CSP sandbox header."""
    project = verify_project_access(db, project_id, current_user)
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        .scalars()
        .all()
    )
    html_body = _compose_preview_html(project.name, files)
    return Response(
        content=html_body,
        media_type="text/html",
        headers={
            "Content-Security-Policy": (
                "sandbox allow-scripts; default-src 'self' 'unsafe-inline' 'unsafe-eval' "
                "https://unpkg.com https://cdn.jsdelivr.net https://cdn.tailwindcss.com data:"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )
