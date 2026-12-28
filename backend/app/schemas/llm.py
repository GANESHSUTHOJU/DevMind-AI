from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


ExecutionMode = Literal["fast", "balanced", "deep", "local", "custom"]
ProviderName = Literal["gemini", "openai", "anthropic", "groq", "openrouter", "ollama"]


class LLMRequest(BaseModel):
    prompt: str
    system_prompt: str = ""
    mode: ExecutionMode = "balanced"
    task_complexity: Literal["low", "medium", "high"] = "medium"
    provider_override: Optional[ProviderName] = None
    model_override: Optional[str] = None
    max_tokens: int = Field(default=2048, ge=64, le=32768)
    temperature: float = Field(default=0.2, ge=0.0, le=1.5)
    timeout_seconds: float = Field(default=45.0, ge=5.0, le=180.0)
    json_schema: Optional[Dict[str, Any]] = None
    allow_fallback: bool = True
    respect_privacy_local_only: bool = False
    image_base64: Optional[str] = None
    image_mime_type: Optional[str] = None


class LLMResponse(BaseModel):
    provider: str
    model: str
    content: str
    parsed_json: Optional[Dict[str, Any]] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    fallback_used: bool = False
    finish_reason: str = "stop"


class ProviderInfo(BaseModel):
    provider: str
    configured: bool
    default_models: List[str]
    supports_vision: bool
    supports_streaming: bool
    is_local: bool
