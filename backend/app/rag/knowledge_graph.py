from __future__ import annotations

import ast
import re
from typing import Any, Dict, List

from app.models.project import ProjectFile

_TS_SYMBOL_RE = re.compile(
    r"(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
_TS_IMPORT_RE = re.compile(r"""import\s+.*?\s+from\s+["']([^"']+)["']""")
_FASTAPI_ROUTE_RE = re.compile(r"""@(?:router|app)\.(get|post|put|patch|delete)\(\s*["']([^"']+)["']""")


def extract_file_intelligence(file_obj: ProjectFile) -> Dict[str, Any]:
    """Extract symbols, imports, endpoints, models, and tests using AST/static analysis."""
    symbols: List[str] = []
    imports: List[str] = []
    endpoints: List[str] = []
    db_models: List[str] = []
    classes: List[str] = []
    functions: List[str] = []

    if file_obj.path.endswith(".py"):
        try:
            tree = ast.parse(file_obj.content)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    classes.append(node.name)
                    symbols.append(node.name)
                    base_names = [getattr(b, "id", "") for b in node.bases]
                    if "Base" in base_names:
                        db_models.append(node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    functions.append(node.name)
                    symbols.append(node.name)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.append(alias.name)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module)
        except SyntaxError:
            pass
        for method, route in _FASTAPI_ROUTE_RE.findall(file_obj.content):
            endpoints.append(f"{method.upper()} {route}")
    else:
        symbols.extend(_TS_SYMBOL_RE.findall(file_obj.content))
        imports.extend(_TS_IMPORT_RE.findall(file_obj.content))

    is_test = "test" in file_obj.path.lower() or file_obj.path.endswith((".test.ts", ".test.tsx"))
    return {
        "path": file_obj.path,
        "language": file_obj.language,
        "symbols": sorted(set(symbols)),
        "classes": sorted(set(classes)),
        "functions": sorted(set(functions)),
        "imports": sorted(set(imports)),
        "endpoints": sorted(set(endpoints)),
        "db_models": sorted(set(db_models)),
        "is_test": is_test,
        "lines": len(file_obj.content.splitlines()),
    }


def build_repository_knowledge_graph(files: List[ProjectFile]) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    duplicate_blocks: List[Dict[str, Any]] = []

    file_infos = [extract_file_intelligence(f) for f in files]
    path_set = {f.path for f in files}

    # Detect duplicate code blocks (>= 6 non-trivial lines shared across files)
    line_block_map: Dict[str, List[str]] = {}
    for f in files:
        lines = [ln.strip() for ln in f.content.splitlines() if len(ln.strip()) > 20]
        for i in range(max(0, len(lines) - 5)):
            block = "\n".join(lines[i : i + 6])
            line_block_map.setdefault(block, []).append(f.path)
    seen_pairs = set()
    for block, paths in line_block_map.items():
        unique_paths = sorted(set(paths))
        if len(unique_paths) > 1:
            key = tuple(unique_paths)
            if key not in seen_pairs:
                seen_pairs.add(key)
                duplicate_blocks.append(
                    {"files": unique_paths, "preview": block[:180]}
                )

    for info in file_infos:
        nodes.append(
            {
                "id": info["path"],
                "type": "test" if info["is_test"] else "module",
                "language": info["language"],
                "symbols": info["symbols"],
                "endpoints": info["endpoints"],
                "db_models": info["db_models"],
                "lines": info["lines"],
            }
        )
        for imp in info["imports"]:
            normalized = imp.replace(".", "/")
            for candidate in path_set:
                if candidate.startswith(normalized) or normalized in candidate:
                    if candidate != info["path"]:
                        edges.append(
                            {"source": info["path"], "target": candidate, "relation": "imports"}
                        )

    return {
        "nodes": nodes,
        "edges": edges,
        "summary": {
            "total_files": len(files),
            "total_symbols": sum(len(n["symbols"]) for n in nodes),
            "total_endpoints": sum(len(n["endpoints"]) for n in nodes),
            "total_db_models": sum(len(n["db_models"]) for n in nodes),
            "total_tests": sum(1 for n in nodes if n["type"] == "test"),
            "duplicate_clusters": len(duplicate_blocks),
        },
        "duplicates": duplicate_blocks[:20],
    }
