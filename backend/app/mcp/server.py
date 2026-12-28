from __future__ import annotations

from typing import Any, Dict, List

from app.tools.registry import tool_registry


def get_mcp_manifest() -> Dict[str, Any]:
    """Expose DevMind AI's controlled tools as an MCP-compatible tool manifest."""
    tools: List[Dict[str, Any]] = []
    for d in tool_registry.list_definitions():
        tools.append(
            {
                "name": d["name"],
                "description": d["description"],
                "inputSchema": d["input_schema"],
                "annotations": {
                    "permissionLevel": d["permission_level"],
                    "timeoutSeconds": d["timeout_seconds"],
                },
            }
        )
    return {
        "protocolVersion": "2025-03-26",
        "serverInfo": {"name": "devmind-mcp-gateway", "version": "2.0.0"},
        "tools": tools,
        "externalServers": [],
    }
