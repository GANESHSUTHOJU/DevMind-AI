from __future__ import annotations

import asyncio
import logging
from typing import AsyncGenerator, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.llm.providers import (
    AnthropicProvider,
    BaseLLMProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIProvider,
    ProviderError,
    extract_json_object,
)
from app.models.auth import UserSettings
from app.models.operations import UsageRecord
from app.schemas.llm import LLMRequest, LLMResponse, ProviderInfo

logger = logging.getLogger(__name__)


def _split_provider_model(spec: str) -> Tuple[str, str]:
    if ":" in spec:
        prov, mod = spec.split(":", 1)
        return prov.strip(), mod.strip()
    return "gemini", spec.strip()


class LLMGateway:
    """Centralized intelligent model routing engine with retries, fallback, and accounting."""

    def __init__(self) -> None:
        self._providers: Dict[str, BaseLLMProvider] = {
            "gemini": GeminiProvider(),
            "openai": OpenAIProvider(),
            "anthropic": AnthropicProvider(),
            "groq": OpenAICompatibleProvider("groq", "https://api.groq.com/openai/v1/chat/completions"),
            "openrouter": OpenAICompatibleProvider("openrouter", "https://openrouter.ai/api/v1/chat/completions"),
            "ollama": OllamaProvider(get_settings().OLLAMA_BASE_URL),
        }

    def resolve_keys(self, user_settings: Optional[UserSettings]) -> Dict[str, str]:
        settings = get_settings()
        keys = {
            "gemini": settings.GEMINI_API_KEY,
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "groq": settings.GROQ_API_KEY,
            "openrouter": settings.OPENROUTER_API_KEY,
            "ollama": "",
        }
        if user_settings:
            if user_settings.encrypted_gemini_key:
                keys["gemini"] = decrypt_secret(user_settings.encrypted_gemini_key) or keys["gemini"]
            if user_settings.encrypted_openai_key:
                keys["openai"] = decrypt_secret(user_settings.encrypted_openai_key) or keys["openai"]
            if user_settings.encrypted_anthropic_key:
                keys["anthropic"] = (
                    decrypt_secret(user_settings.encrypted_anthropic_key) or keys["anthropic"]
                )
            extra = (user_settings.agent_permissions_json or {}).get("_provider_keys", {})
            if isinstance(extra, dict):
                if extra.get("groq"):
                    keys["groq"] = decrypt_secret(str(extra["groq"])) or keys["groq"]
                if extra.get("openrouter"):
                    keys["openrouter"] = decrypt_secret(str(extra["openrouter"])) or keys["openrouter"]
        return keys

    def list_providers(self, user_settings: Optional[UserSettings] = None) -> List[ProviderInfo]:
        keys = self.resolve_keys(user_settings)
        settings = get_settings()
        return [
            ProviderInfo(
                provider="gemini",
                configured=bool(keys["gemini"]),
                default_models=[
                    _split_provider_model(settings.DEFAULT_FAST_MODEL)[1],
                    "gemini-3.1-flash-lite",
                    "gemini-3.1-pro-preview",
                ],
                supports_vision=True,
                supports_streaming=True,
                is_local=False,
            ),
            ProviderInfo(
                provider="openai",
                configured=bool(keys["openai"]),
                default_models=["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
                supports_vision=True,
                supports_streaming=True,
                is_local=False,
            ),
            ProviderInfo(
                provider="anthropic",
                configured=bool(keys["anthropic"]),
                default_models=[
                    _split_provider_model(settings.DEFAULT_DEEP_MODEL)[1],
                    "claude-sonnet-4-5",
                    "claude-haiku-4-5",
                ],
                supports_vision=True,
                supports_streaming=True,
                is_local=False,
            ),
            ProviderInfo(
                provider="groq",
                configured=bool(keys["groq"]),
                default_models=["llama-3.3-70b-versatile", "qwen/qwen3-32b", "llama-3.1-8b-instant"],
                supports_vision=False,
                supports_streaming=True,
                is_local=False,
            ),
            ProviderInfo(
                provider="openrouter",
                configured=bool(keys["openrouter"]),
                default_models=["openrouter/free", "meta-llama/llama-3.3-70b-instruct:free", "qwen/qwen3-coder:free"],
                supports_vision=False,
                supports_streaming=True,
                is_local=False,
            ),
            ProviderInfo(
                provider="ollama",
                configured=True,
                default_models=[_split_provider_model(settings.DEFAULT_LOCAL_MODEL)[1]],
                supports_vision=True,
                supports_streaming=True,
                is_local=True,
            ),
        ]

    def select_route(
        self,
        req: LLMRequest,
        keys: Dict[str, str],
        user_settings: Optional[UserSettings] = None,
    ) -> List[Tuple[str, str]]:
        """Build ordered candidate (provider, model) routes respecting privacy & budget."""
        settings = get_settings()

        # Strict Local / Privacy boundary: NEVER switch to a cloud provider
        if req.mode == "local" or req.respect_privacy_local_only:
            local_spec = _split_provider_model(settings.DEFAULT_LOCAL_MODEL)
            if req.provider_override == "ollama" and req.model_override:
                return [("ollama", req.model_override)]
            return [local_spec]

        default_by_provider = {
            "gemini": _split_provider_model(settings.DEFAULT_FAST_MODEL)[1],
            "groq": "llama-3.3-70b-versatile",
            "openrouter": "openrouter/free",
            "openai": "gpt-4o-mini",
            "anthropic": _split_provider_model(settings.DEFAULT_DEEP_MODEL)[1],
            "ollama": _split_provider_model(settings.DEFAULT_LOCAL_MODEL)[1],
        }

        candidates: List[Tuple[str, str]] = []
        if req.mode == "custom" and req.provider_override:
            candidates.append(
                (req.provider_override, req.model_override or default_by_provider.get(req.provider_override, ""))
            )
        elif req.provider_override:
            candidates.append(
                (req.provider_override, req.model_override or default_by_provider.get(req.provider_override, ""))
            )
        else:
            if user_settings and user_settings.preferred_provider:
                pref = user_settings.preferred_provider
                candidates.append((pref, user_settings.preferred_model or default_by_provider.get(pref, "")))
            if req.mode == "fast":
                candidates.append(_split_provider_model(settings.DEFAULT_FAST_MODEL))
                candidates.append(("groq", "llama-3.3-70b-versatile"))
                candidates.append(("openrouter", "openrouter/free"))
                candidates.append(("openai", "gpt-4o-mini"))
            elif req.mode == "deep" or req.task_complexity == "high":
                candidates.append(_split_provider_model(settings.DEFAULT_DEEP_MODEL))
                candidates.append(_split_provider_model(settings.DEFAULT_BALANCED_MODEL))
                candidates.append(("openai", "gpt-4o"))
                candidates.append(("openai", "gpt-4o-mini"))
                candidates.append(("groq", "llama-3.3-70b-versatile"))
                candidates.append(("openrouter", "openrouter/free"))
            else:  # balanced
                candidates.append(_split_provider_model(settings.DEFAULT_BALANCED_MODEL))
                candidates.append(_split_provider_model(settings.DEFAULT_FAST_MODEL))
                candidates.append(("groq", "llama-3.3-70b-versatile"))
                candidates.append(("openrouter", "openrouter/free"))
                candidates.append(("openai", "gpt-4o-mini"))
                candidates.append(("openai", "gpt-4o"))
                candidates.append(_split_provider_model(settings.DEFAULT_DEEP_MODEL))
                candidates.append(("anthropic", "claude-haiku-4-5"))

        # Filter to configured providers (keep local ollama only if explicitly requested or fallback allowed)
        configured_routes: List[Tuple[str, str]] = []
        seen = set()
        for prov, mod in candidates:
            if (prov, mod) in seen:
                continue
            seen.add((prov, mod))
            if prov == "ollama" or keys.get(prov):
                configured_routes.append((prov, mod))

        if not configured_routes and req.allow_fallback:
            configured_routes.append(_split_provider_model(settings.DEFAULT_LOCAL_MODEL))
        return configured_routes

    async def test_provider(
        self,
        provider_name: str,
        model_name: Optional[str] = None,
        user_settings: Optional[UserSettings] = None,
    ) -> Dict[str, object]:
        keys = self.resolve_keys(user_settings)
        settings = get_settings()
        default_models = {
            "gemini": _split_provider_model(settings.DEFAULT_FAST_MODEL)[1],
            "openai": "gpt-4o-mini",
            "anthropic": _split_provider_model(settings.DEFAULT_DEEP_MODEL)[1],
            "groq": "llama-3.3-70b-versatile",
            "openrouter": "openrouter/free",
            "ollama": _split_provider_model(settings.DEFAULT_LOCAL_MODEL)[1],
        }
        if provider_name not in self._providers:
            return {"ok": False, "provider": provider_name, "detail": "Unsupported provider"}
        if user_settings and user_settings.ollama_base_url:
            self._providers["ollama"] = OllamaProvider(user_settings.ollama_base_url)

        chosen_model = model_name or default_models[provider_name]
        req = LLMRequest(
            prompt="Reply with the single word OK.",
            mode="custom",
            provider_override=provider_name,  # type: ignore[arg-type]
            model_override=chosen_model,
            max_tokens=64,
            timeout_seconds=15.0,
            allow_fallback=False,
        )
        try:
            resp = await self._providers[provider_name].generate(
                req, chosen_model, keys.get(provider_name, "")
            )
            return {
                "ok": True,
                "provider": provider_name,
                "model": resp.model or chosen_model,
                "latency_ms": resp.latency_ms,
                "detail": "Connection verified",
            }
        except ProviderError as exc:
            return {
                "ok": False,
                "provider": provider_name,
                "model": chosen_model,
                "status_code": exc.status_code,
                "detail": str(exc),
            }

    async def generate(
        self,
        req: LLMRequest,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        agent_id: str = "gateway",
        user_settings: Optional[UserSettings] = None,
    ) -> LLMResponse:
        keys = self.resolve_keys(user_settings)
        routes = self.select_route(req, keys, user_settings)
        if not routes:
            raise ProviderError(
                "gateway",
                "No configured AI providers available for this mode.",
                status_code=503,
            )

        # Update Ollama URL if user customized it
        if user_settings and user_settings.ollama_base_url:
            self._providers["ollama"] = OllamaProvider(user_settings.ollama_base_url)

        last_error: Optional[ProviderError] = None
        for route_idx, (provider_name, model_name) in enumerate(routes):
            provider = self._providers[provider_name]
            api_key = keys.get(provider_name, "")

            for attempt in range(2):
                try:
                    resp = await provider.generate(req, model_name, api_key)
                    if req.json_schema is not None:
                        resp.parsed_json = extract_json_object(resp.content)
                    resp.fallback_used = route_idx > 0
                    self._record_usage(
                        db=db,
                        user_id=user_id,
                        project_id=project_id,
                        workflow_id=workflow_id,
                        agent_id=agent_id,
                        resp=resp,
                        status="success",
                    )
                    return resp
                except asyncio.CancelledError:
                    raise
                except ProviderError as exc:
                    last_error = exc
                    logger.warning(
                        "LLM call failed provider=%s model=%s attempt=%d: %s",
                        provider_name,
                        model_name,
                        attempt + 1,
                        exc,
                    )
                    if exc.retryable and attempt == 0:
                        await asyncio.sleep(0.5)
                        continue
                    break
            if not req.allow_fallback:
                break

        raise last_error or ProviderError("gateway", "All provider attempts failed", 502)

    async def stream(
        self,
        req: LLMRequest,
        user_settings: Optional[UserSettings] = None,
    ) -> AsyncGenerator[str, None]:
        keys = self.resolve_keys(user_settings)
        routes = self.select_route(req, keys, user_settings)
        if not routes:
            raise ProviderError("gateway", "No configured AI providers available.", 503)
        provider_name, model_name = routes[0]
        provider = self._providers[provider_name]
        async for chunk in provider.stream(req, model_name, keys.get(provider_name, "")):
            yield chunk

    def _record_usage(
        self,
        db: Optional[Session],
        user_id: Optional[str],
        project_id: Optional[str],
        workflow_id: Optional[str],
        agent_id: str,
        resp: LLMResponse,
        status: str,
    ) -> None:
        if db is None or not user_id:
            return
        rec = UsageRecord(
            user_id=user_id,
            project_id=project_id,
            workflow_id=workflow_id,
            provider=resp.provider,
            model=resp.model,
            agent_id=agent_id,
            prompt_tokens=resp.prompt_tokens,
            completion_tokens=resp.completion_tokens,
            total_tokens=resp.total_tokens,
            estimated_cost_usd=resp.estimated_cost_usd,
            latency_ms=resp.latency_ms,
            status=status,
        )
        db.add(rec)
        db.commit()


llm_gateway = LLMGateway()
