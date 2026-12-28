from __future__ import annotations

import hashlib
import io
import posixpath
import zipfile
from pathlib import Path, PurePosixPath
from typing import List, Tuple

from fastapi import HTTPException, status

MAX_FILES_IN_ARCHIVE = 1500
MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024  # 80 MB
MAX_SINGLE_FILE_BYTES = 5 * 1024 * 1024  # 5 MB

TEXT_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".md", ".txt",
    ".yml", ".yaml", ".toml", ".ini", ".cfg", ".env.example", ".html", ".css",
    ".scss", ".sql", ".sh", ".ps1", ".dockerfile", ".gitignore", ".xml", ".svg",
    ".csv", ".rs", ".go", ".java", ".rb", ".php", ".c", ".cpp", ".h",
}

BLOCKED_ARCHIVE_EXTENSIONS = {".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".msi"}


def sanitize_relative_path(raw_path: str) -> str:
    """Validate and normalize a workspace-relative POSIX path, preventing traversal."""
    if not raw_path or "\x00" in raw_path:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path")
    normalized = raw_path.replace("\\", "/").strip()
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Absolute file paths are not allowed",
        )
    cleaned = posixpath.normpath(normalized)
    if cleaned in (".", "..") or cleaned.startswith("../") or "/../" in f"/{cleaned}/":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path traversal detected",
        )
    parts = PurePosixPath(cleaned).parts
    if any(part in ("..", "") for part in parts):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid path segments")
    return cleaned


def resolve_safe_workspace_path(workspace_root: Path, relative_path: str) -> Path:
    rel = sanitize_relative_path(relative_path)
    root_resolved = workspace_root.resolve()
    target = (root_resolved / rel).resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target escapes project workspace",
        )
    return target


def detect_language(path: str) -> str:
    name = Path(path).name.lower()
    if name == "dockerfile":
        return "dockerfile"
    ext = Path(path).suffix.lower()
    mapping = {
        ".py": "python",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".js": "javascript",
        ".jsx": "javascript",
        ".json": "json",
        ".md": "markdown",
        ".html": "html",
        ".css": "css",
        ".scss": "scss",
        ".sql": "sql",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".toml": "toml",
        ".sh": "shell",
        ".ps1": "powershell",
        ".xml": "xml",
        ".svg": "xml",
    }
    return mapping.get(ext, "plaintext")


def safe_extract_zip_to_memory(zip_bytes: bytes, max_upload_bytes: int) -> List[Tuple[str, str]]:
    """Safely extract text source files from a ZIP archive without touching host execution."""
    if len(zip_bytes) > max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded archive exceeds maximum allowed size",
        )
    extracted: List[Tuple[str, str]] = []
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_FILES_IN_ARCHIVE:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Archive contains too many files",
                )
            for info in infos:
                if info.is_dir():
                    continue
                # Reject symlinks (Unix mode 0120000)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Symbolic links in archives are disallowed",
                    )
                safe_path = sanitize_relative_path(info.filename)
                if safe_path.startswith("__MACOSX/") or "/.git/" in f"/{safe_path}/":
                    continue
                ext = Path(safe_path).suffix.lower()
                if ext in BLOCKED_ARCHIVE_EXTENSIONS:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Disallowed binary extension in archive: {ext}",
                    )
                if info.file_size > MAX_SINGLE_FILE_BYTES:
                    continue
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Archive uncompressed size exceeds safety limit",
                    )
                raw = zf.read(info.filename)
                if b"\x00" in raw[:1024]:
                    continue  # skip binary blobs safely
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    text = raw.decode("latin-1", errors="replace")
                extracted.append((safe_path, text))
    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ZIP archive",
        )
    return extracted


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def strip_common_zip_root(files: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    if not files:
        return files
    first_parts = {p.split("/", 1)[0] for p, _ in files if "/" in p}
    if len(first_parts) == 1 and all("/" in p for p, _ in files):
        prefix = next(iter(first_parts)) + "/"
        return [(p[len(prefix) :], c) for p, c in files]
    return files
