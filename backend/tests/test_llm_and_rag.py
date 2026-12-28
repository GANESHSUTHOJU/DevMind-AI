from __future__ import annotations

import uuid

from app.llm.gateway import LLMGateway
from app.schemas.llm import LLMRequest


def _auth_headers(client) -> dict[str, str]:
    uid = uuid.uuid4().hex[:8]
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"rag_{uid}@example.com",
            "username": f"rag_{uid}",
            "password": "StrongPassword!123",
        },
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_local_mode_never_routes_to_cloud_providers():
    gw = LLMGateway()
    keys = {"gemini": "fake-gem", "openai": "fake-oai", "anthropic": "fake-ant", "ollama": ""}
    routes = gw.select_route(
        LLMRequest(prompt="test", mode="local", respect_privacy_local_only=True),
        keys=keys,
    )
    assert all(prov == "ollama" for prov, _ in routes)


def test_rag_indexing_knowledge_graph_and_four_tier_memory(client):
    headers = _auth_headers(client)
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "RagProj", "template_id": "python-api"},
    ).json()["id"]

    idx = client.post(f"/api/v1/intelligence/{pid}/index", headers=headers)
    assert idx.status_code == 200
    assert idx.json()["total_files"] >= 3

    graph = client.get(f"/api/v1/intelligence/{pid}/graph", headers=headers).json()
    assert graph["summary"]["total_files"] >= 3
    assert graph["summary"]["total_endpoints"] >= 1

    rag = client.post(
        "/api/v1/intelligence/retrieve",
        headers=headers,
        json={"project_id": pid, "query": "health endpoint FastAPI", "strategy": "adaptive"},
    )
    assert rag.status_code == 200
    assert len(rag.json()["hits"]) >= 1

    # Memory creation with secret redaction
    mem = client.post(
        "/api/v1/memory",
        headers=headers,
        json={
            "project_id": pid,
            "memory_type": "procedural",
            "title": "Auth convention",
            "content": "Use Argon2id. Never store AIzaSyDummySecretKey123456789012345",
        },
    )
    assert mem.status_code == 201
    assert "[REDACTED_SECRET]" in mem.json()["content"]
    assert "AIzaSyDummy" not in mem.json()["content"]


def test_all_six_ai_providers_resilience_and_preferred_routing(monkeypatch):
    import asyncio

    import httpx

    from app.llm.providers import (
        AnthropicProvider,
        GeminiProvider,
        OllamaProvider,
        OpenAICompatibleProvider,
        OpenAIProvider,
    )
    from app.models.auth import UserSettings

    # 1. Preferred provider is respected even when preferred_model is empty string ""
    gw = LLMGateway()
    us = UserSettings(user_id="u1", preferred_provider="groq", preferred_model="")
    keys = {"gemini": "", "openai": "oai-key", "anthropic": "ant-key", "groq": "groq-key", "openrouter": "or-key", "ollama": ""}
    for mode in ("fast", "balanced", "deep"):
        routes = gw.select_route(LLMRequest(prompt="build ui", mode=mode), keys=keys, user_settings=us)
        assert routes[0][0] == "groq"

    # 2. Mock httpx.AsyncClient to test resilience & fallbacks across all 6 provider adapters
    calls: list[dict] = []

    class _MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None, headers=None):
            if "generativelanguage.googleapis.com" in url:
                return _MockResp(200, {"models": [{"name": "models/gemini-3-flash-preview", "supportedGenerationMethods": ["generateContent"]}]})
            if url.endswith("/api/tags"):
                return _MockResp(200, {"models": [{"name": "llama3.2:latest"}]})
            return _MockResp(404, {})

        async def post(self, url, params=None, headers=None, json=None):
            calls.append({"url": url, "headers": headers or {}, "json": json or {}})
            model = (json or {}).get("model", "")

            if "generativelanguage.googleapis.com" in url:
                if "gemini-2.5-flash" in url:
                    return _MockResp(404, {"error": {"message": "retired"}})
                return _MockResp(200, {"candidates": [{"content": {"parts": [{"text": "GEM_OK"}]}}]})

            if "api.openai.com" in url:
                if "max_tokens" in (json or {}):
                    return _MockResp(400, {"error": {"message": "Use max_completion_tokens instead of max_tokens"}})
                return _MockResp(200, {"choices": [{"message": {"content": "OAI_OK"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 3}})

            if "api.anthropic.com" in url:
                if model == "claude-sonnet-4-20250514":
                    return _MockResp(404, {"error": {"message": "not found"}})
                return _MockResp(200, {"content": [{"type": "text", "text": "ANT_OK"}], "usage": {"input_tokens": 5, "output_tokens": 3}})

            if "api.groq.com" in url:
                assert (json or {}).get("max_tokens", 0) <= 8192
                if model == "llama-3.3-70b-versatile":
                    return _MockResp(404, {"error": {"message": "model unavailable"}})
                return _MockResp(200, {"choices": [{"message": {"content": "GROQ_OK"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 3}})

            if "openrouter.ai" in url:
                assert headers.get("X-Title") == "DevMind AI"
                if model == "meta-llama/llama-3.3-70b-instruct:free":
                    return _MockResp(429, {"error": {"message": "upstream rate limit"}})
                return _MockResp(200, {"choices": [{"message": {"content": "OR_OK"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 3}})

            if url.endswith("/api/chat"):
                assert model == "llama3.2:latest"
                return _MockResp(200, {"message": {"content": "OLLAMA_OK"}, "prompt_eval_count": 4, "eval_count": 2})

            return _MockResp(500, {})

    monkeypatch.setattr(httpx, "AsyncClient", _MockAsyncClient)

    r_gem = asyncio.run(GeminiProvider().generate(LLMRequest(prompt="hi"), "gemini-2.5-flash", "k"))
    assert r_gem.content == "GEM_OK" and r_gem.model == "gemini-3-flash-preview"

    r_oai = asyncio.run(OpenAIProvider().generate(LLMRequest(prompt="hi"), "gpt-4o-mini", "k"))
    assert r_oai.content == "OAI_OK"

    r_ant = asyncio.run(AnthropicProvider().generate(LLMRequest(prompt="hi"), "claude-sonnet-4-20250514", "k"))
    assert r_ant.content == "ANT_OK" and r_ant.model == "claude-sonnet-4-5"

    r_groq = asyncio.run(
        OpenAICompatibleProvider("groq", "https://api.groq.com/openai/v1/chat/completions").generate(
            LLMRequest(prompt="hi", max_tokens=16384), "llama-3.3-70b-versatile", "k"
        )
    )
    assert r_groq.content == "GROQ_OK"

    r_or = asyncio.run(
        OpenAICompatibleProvider("openrouter", "https://openrouter.ai/api/v1/chat/completions").generate(
            LLMRequest(prompt="hi"), "meta-llama/llama-3.3-70b-instruct:free", "k"
        )
    )
    assert r_or.content == "OR_OK" and r_or.model == "openrouter/free"

    r_oll = asyncio.run(OllamaProvider().generate(LLMRequest(prompt="hi"), "qwen2.5-coder:7b", ""))
    assert r_oll.content == "OLLAMA_OK" and r_oll.model == "llama3.2:latest"

