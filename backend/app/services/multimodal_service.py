from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.llm.gateway import llm_gateway
from app.models.auth import UserSettings
from app.models.project import Project
from app.schemas.llm import LLMRequest
from app.services.project_service import upsert_project_file

ALLOWED_UPLOAD_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".pdf", ".md", ".txt", ".json", ".py", ".ts", ".tsx", ".js", ".zip"
}


async def process_multimodal_upload(
    db: Session,
    project: Project,
    user_id: str,
    filename: str,
    raw_bytes: bytes,
    instruction: str = "Analyze this uploaded artifact and extract engineering requirements.",
    user_settings: Optional[UserSettings] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported upload extension: {ext}",
        )

    # Save reference artifact safely inside project docs/uploads/
    safe_name = Path(filename).name
    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        try:
            resp = await llm_gateway.generate(
                LLMRequest(
                    prompt=instruction,
                    system_prompt=(
                        "Analyze the UI mockup, screenshot, or architecture diagram. "
                        "Produce structured components, layout notes, and implementation recommendations."
                    ),
                    mode="balanced",
                    image_base64=b64,
                    image_mime_type=mime,
                ),
                db=db,
                user_id=user_id,
                project_id=project.id,
                agent_id="ui_ux_designer",
                user_settings=user_settings,
            )
            analysis = resp.content
        except Exception as exc:
            analysis = f"Visual artifact uploaded ({len(raw_bytes)} bytes). AI vision analysis unavailable: {exc}"
        return {"filename": safe_name, "kind": "image", "size_bytes": len(raw_bytes), "analysis": analysis}

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        extracted_text = "\n\n".join(page.extract_text() or "" for page in reader.pages[:40]).strip()
        upsert_project_file(
            db,
            project,
            path=f"docs/uploads/{safe_name}.md",
            content=f"# Extracted from {safe_name}\n\n{extracted_text}",
            author_type="user",
            author_id=user_id,
            commit_message=f"Upload and extract PDF {safe_name}",
        )
        return {
            "filename": safe_name,
            "kind": "pdf",
            "pages": len(reader.pages),
            "extracted_chars": len(extracted_text),
            "analysis": extracted_text[:1500],
        }

    # Text / Markdown / JSON / Code -> save directly to project root so it appears cleanly in Explorer
    text = raw_bytes.decode("utf-8", errors="replace")
    target_path = f"docs/uploads/{safe_name}" if ext in {".md", ".txt"} else safe_name
    upsert_project_file(
        db,
        project,
        path=target_path,
        content=text,
        author_type="user",
        author_id=user_id,
        commit_message=f"Upload {safe_name}",
    )
    return {
        "filename": safe_name,
        "path": target_path,
        "kind": "text",
        "size_bytes": len(raw_bytes),
        "analysis": text[:1500],
    }
