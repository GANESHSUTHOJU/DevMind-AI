from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, Optional

import httpx

from app.llm.pricing import estimate_cost_usd
from app.schemas.llm import LLMRequest, LLMResponse


class ProviderError(Exception):
    def __init__(self, provider: str, message: str, status_code: int = 500, retryable: bool = False):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


class BaseLLMProvider(ABC):
    name: str = "base"
    is_local: bool = False

    @abstractmethod
    async def generate(self, req: LLMRequest, model: str, api_key: str) -> LLMResponse:
        raise NotImplementedError

    async def stream(self, req: LLMRequest, model: str, api_key: str) -> AsyncGenerator[str, None]:
        resp = await self.generate(req, model, api_key)
        for i in range(0, len(resp.content), 80):
            yield resp.content[i : i + 80]


def _extract_error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if data.get("message"):
                return str(data["message"])
    except Exception:
        pass
    return resp.text[:300]


class GeminiProvider(BaseLLMProvider):
    name = "gemini"
    is_local = False

    _FALLBACK_MODELS = (
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
        "gemini-3.1-pro-preview",
        "gemini-pro-latest",
    )

    async def _discover_models(self, client: httpx.AsyncClient, api_key: str) -> list[str]:
        try:
            r = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": api_key},
            )
            if r.status_code != 200:
                return []
            discovered: list[str] = []
            for m in r.json().get("models", []):
                methods = m.get("supportedGenerationMethods") or []
                name = str(m.get("name", "")).removeprefix("models/")
                if "generateContent" in methods and "gemini" in name and "tts" not in name and "image" not in name:
                    discovered.append(name)
            return discovered
        except Exception:
            return []

    async def generate(self, req: LLMRequest, model: str, api_key: str) -> LLMResponse:
        if not api_key:
            raise ProviderError("gemini", "Gemini API key not configured", 401, retryable=False)
        t0 = time.perf_counter()
        parts: list[Dict[str, Any]] = [{"text": req.prompt}]
        if req.image_base64 and req.image_mime_type:
            parts.append(
                {"inlineData": {"mimeType": req.image_mime_type, "data": req.image_base64}}
            )

        body: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": req.temperature,
                "maxOutputTokens": req.max_tokens,
            },
        }
        if req.system_prompt:
            body["systemInstruction"] = {"parts": [{"text": req.system_prompt}]}
        if req.json_schema is not None:
            body["generationConfig"]["responseMimeType"] = "application/json"

        candidates_to_try: list[str] = [model] + [m for m in self._FALLBACK_MODELS if m != model]
        tried: set[str] = set()
        last_exc: Optional[ProviderError] = None
        resp: Optional[httpx.Response] = None
        used_model = model

        async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
            idx = 0
            discovered_added = False
            while idx < len(candidates_to_try):
                cand = candidates_to_try[idx]
                idx += 1
                if cand in tried:
                    continue
                tried.add(cand)
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent"
                resp = await client.post(url, params={"key": api_key}, json=body)
                if resp.status_code < 400:
                    used_model = cand
                    break

                detail = _extract_error_message(resp)
                is_quota = "quota" in detail.lower() or "billing" in detail.lower()
                last_exc = ProviderError(
                    "gemini",
                    f"Gemini HTTP {resp.status_code}: {detail}",
                    resp.status_code,
                    retryable=not is_quota,
                )
                # Auto-discover active models if a model was retired (404) or overloaded (503)
                if resp.status_code in (404, 503):
                    if not discovered_added:
                        discovered_added = True
                        for dm in await self._discover_models(client, api_key):
                            if dm not in tried and dm not in candidates_to_try:
                                candidates_to_try.append(dm)
                    continue
                raise last_exc

        if resp is None or resp.status_code >= 400:
            raise last_exc or ProviderError("gemini", "Gemini request failed", 502)

        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            c_parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in c_parts)
        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount", max(1, len(req.prompt) // 4)))
        completion_tokens = int(usage.get("candidatesTokenCount", max(1, len(text) // 4)))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        return LLMResponse(
            provider="gemini",
            model=used_model,
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=estimate_cost_usd("gemini", used_model, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )


class OpenAIProvider(BaseLLMProvider):
    name = "openai"
    is_local = False

    _FALLBACK_MODELS = ("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1")

    async def generate(self, req: LLMRequest, model: str, api_key: str) -> LLMResponse:
        if not api_key:
            raise ProviderError("openai", "OpenAI API key not configured", 401, retryable=False)
        t0 = time.perf_counter()
        messages = []
        if req.system_prompt:
            messages.append({"role": "system", "content": req.system_prompt})
        if req.image_base64 and req.image_mime_type:
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": req.prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{req.image_mime_type};base64,{req.image_base64}"},
                        },
                    ],
                }
            )
        else:
            messages.append({"role": "user", "content": req.prompt})

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        candidates = [model] + [m for m in self._FALLBACK_MODELS if m != model]
        resp: Optional[httpx.Response] = None
        last_exc: Optional[ProviderError] = None
        used_model = model

        async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
            for cand in candidates:
                use_completion_tokens = cand.startswith(("o1", "o3", "o4", "gpt-5"))
                allow_json_mode = req.json_schema is not None and (
                    "json" in req.prompt.lower() or "json" in req.system_prompt.lower()
                )
                allow_temp = not cand.startswith(("o1", "o3", "o4"))

                for _retry in range(2):
                    body: Dict[str, Any] = {"model": cand, "messages": messages}
                    if allow_temp:
                        body["temperature"] = req.temperature
                    if use_completion_tokens:
                        body["max_completion_tokens"] = req.max_tokens
                    else:
                        body["max_tokens"] = req.max_tokens
                    if allow_json_mode:
                        body["response_format"] = {"type": "json_object"}

                    resp = await client.post(
                        "https://api.openai.com/v1/chat/completions", headers=headers, json=body
                    )
                    if resp.status_code < 400:
                        used_model = cand
                        break

                    detail = _extract_error_message(resp)
                    low = detail.lower()
                    if resp.status_code == 400:
                        if "max_completion_tokens" in low and not use_completion_tokens:
                            use_completion_tokens = True
                            continue
                        if "temperature" in low and allow_temp:
                            allow_temp = False
                            continue
                        if "response_format" in low and allow_json_mode:
                            allow_json_mode = False
                            continue

                    is_quota = "quota" in low or "billing" in low or "insufficient" in low
                    last_exc = ProviderError(
                        "openai",
                        f"OpenAI HTTP {resp.status_code}: {detail}",
                        resp.status_code,
                        retryable=not is_quota,
                    )
                    if resp.status_code in (404, 503):
                        break  # try next model
                    raise last_exc
                if resp is not None and resp.status_code < 400:
                    break

        if resp is None or resp.status_code >= 400:
            raise last_exc or ProviderError("openai", "OpenAI request failed", 502)

        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens", max(1, len(req.prompt) // 4)))
        completion_tokens = int(usage.get("completion_tokens", max(1, len(text) // 4)))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        return LLMResponse(
            provider="openai",
            model=used_model,
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=estimate_cost_usd("openai", used_model, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )


class AnthropicProvider(BaseLLMProvider):
    name = "anthropic"
    is_local = False

    _FALLBACK_MODELS = (
        "claude-sonnet-4-20250514",
        "claude-sonnet-4-5",
        "claude-haiku-4-5",
        "claude-3-7-sonnet-latest",
    )

    async def generate(self, req: LLMRequest, model: str, api_key: str) -> LLMResponse:
        if not api_key:
            raise ProviderError("anthropic", "Anthropic API key not configured", 401, retryable=False)
        t0 = time.perf_counter()
        content_blocks: list[Dict[str, Any]] = []
        if req.image_base64 and req.image_mime_type:
            content_blocks.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": req.image_mime_type,
                        "data": req.image_base64,
                    },
                }
            )
        content_blocks.append({"type": "text", "text": req.prompt})

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        candidates = [model] + [m for m in self._FALLBACK_MODELS if m != model]
        resp: Optional[httpx.Response] = None
        last_exc: Optional[ProviderError] = None
        used_model = model

        async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
            for cand in candidates:
                max_tok = min(req.max_tokens, 8192)
                for _retry in range(2):
                    body: Dict[str, Any] = {
                        "model": cand,
                        "max_tokens": max_tok,
                        "temperature": req.temperature,
                        "messages": [{"role": "user", "content": content_blocks}],
                    }
                    if req.system_prompt:
                        body["system"] = req.system_prompt

                    resp = await client.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
                    if resp.status_code < 400:
                        used_model = cand
                        break
                    detail = _extract_error_message(resp)
                    low = detail.lower()
                    if resp.status_code == 400 and "max_tokens" in low and max_tok > 4096:
                        max_tok = 4096
                        continue
                    is_quota = "quota" in low or "credit" in low
                    last_exc = ProviderError(
                        "anthropic",
                        f"Anthropic HTTP {resp.status_code}: {detail}",
                        resp.status_code,
                        retryable=not is_quota,
                    )
                    if resp.status_code in (404, 503):
                        break
                    raise last_exc
                if resp is not None and resp.status_code < 400:
                    break

        if resp is None or resp.status_code >= 400:
            raise last_exc or ProviderError("anthropic", "Anthropic request failed", 502)

        data = resp.json()
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("input_tokens", max(1, len(req.prompt) // 4)))
        completion_tokens = int(usage.get("output_tokens", max(1, len(text) // 4)))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        return LLMResponse(
            provider="anthropic",
            model=used_model,
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=estimate_cost_usd("anthropic", used_model, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )


class OllamaProvider(BaseLLMProvider):
    name = "ollama"
    is_local = True

    def __init__(self, base_url: str = "http://localhost:11434") -> None:
        self.base_url = base_url.rstrip("/")

    async def list_local_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
            if r.status_code == 200:
                return [str(m.get("name")) for m in r.json().get("models", []) if m.get("name")]
        except Exception:
            pass
        return []

    async def generate(self, req: LLMRequest, model: str, api_key: str = "") -> LLMResponse:  # noqa: ARG002
        t0 = time.perf_counter()
        messages = []
        if req.system_prompt:
            messages.append({"role": "system", "content": req.system_prompt})
        msg: Dict[str, Any] = {"role": "user", "content": req.prompt}
        if req.image_base64:
            msg["images"] = [req.image_base64]
        messages.append(msg)

        installed = await self.list_local_models()
        chosen_model = model
        if installed and model not in installed:
            # Prefer coder models if available, else first pulled model
            coder = next((m for m in installed if "coder" in m.lower() or "qwen" in m.lower()), installed[0])
            chosen_model = coder

        body: Dict[str, Any] = {
            "model": chosen_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": req.temperature, "num_predict": req.max_tokens},
        }
        if req.json_schema is not None:
            body["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.HTTPError as exc:
            raise ProviderError(
                "ollama",
                f"Ollama unavailable at {self.base_url}: {exc}. Start Ollama and run `ollama pull qwen2.5-coder:7b`.",
                503,
                retryable=True,
            )

        if resp.status_code == 404 and not installed:
            raise ProviderError(
                "ollama",
                f"Ollama is running but no model matching '{chosen_model}' is pulled. Run `ollama pull {chosen_model}`.",
                404,
            )
        if resp.status_code >= 400:
            raise ProviderError("ollama", f"Ollama error {resp.status_code}: {resp.text[:300]}", resp.status_code)

        data = resp.json()
        text = data.get("message", {}).get("content", "")
        prompt_tokens = int(data.get("prompt_eval_count", max(1, len(req.prompt) // 4)))
        completion_tokens = int(data.get("eval_count", max(1, len(text) // 4)))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        return LLMResponse(
            provider="ollama",
            model=chosen_model,
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
        )


class OpenAICompatibleProvider(BaseLLMProvider):
    """Generic OpenAI-compatible chat completions provider (Groq, OpenRouter)."""

    is_local = False
    _PROVIDER_FALLBACKS: Dict[str, tuple[str, ...]] = {
        "groq": (
            "llama-3.3-70b-versatile",
            "qwen/qwen3-32b",
            "openai/gpt-oss-120b",
            "llama-3.1-8b-instant",
        ),
        "openrouter": (
            "openrouter/free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-coder:free",
            "google/gemma-3-27b-it:free",
        ),
    }

    def __init__(self, name: str, endpoint_url: str) -> None:
        self.name = name
        self.endpoint_url = endpoint_url

    async def generate(self, req: LLMRequest, model: str, api_key: str) -> LLMResponse:
        if not api_key:
            raise ProviderError(self.name, f"{self.name.title()} API key not configured", 401, retryable=False)
        t0 = time.perf_counter()
        messages = []
        if req.system_prompt:
            messages.append({"role": "system", "content": req.system_prompt})
        messages.append({"role": "user", "content": req.prompt})

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if self.name == "openrouter":
            headers["HTTP-Referer"] = "http://localhost:5173"
            headers["X-Title"] = "DevMind AI"

        fallbacks = self._PROVIDER_FALLBACKS.get(self.name, ())
        candidates = [model] + [m for m in fallbacks if m != model]
        resp: Optional[httpx.Response] = None
        last_exc: Optional[ProviderError] = None
        used_model = model

        async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
            for cand in candidates:
                max_tok = min(req.max_tokens, 8192) if self.name == "groq" else req.max_tokens
                use_json_mode = (
                    req.json_schema is not None
                    and self.name == "groq"
                    and ("json" in req.prompt.lower() or "json" in req.system_prompt.lower())
                )
                for _retry in range(2):
                    body: Dict[str, Any] = {
                        "model": cand,
                        "messages": messages,
                        "temperature": req.temperature,
                        "max_tokens": max_tok,
                    }
                    if use_json_mode:
                        body["response_format"] = {"type": "json_object"}

                    resp = await client.post(self.endpoint_url, headers=headers, json=body)
                    if resp.status_code < 400:
                        used_model = cand
                        break

                    detail = _extract_error_message(resp)
                    low = detail.lower()
                    if resp.status_code == 400:
                        if "response_format" in low or "json" in low:
                            if use_json_mode:
                                use_json_mode = False
                                continue
                        if "max_tokens" in low and max_tok > 4096:
                            max_tok = 4096
                            continue

                    is_quota = "quota" in low or "credit" in low
                    last_exc = ProviderError(
                        self.name,
                        f"{self.name.title()} HTTP {resp.status_code}: {detail}",
                        resp.status_code,
                        retryable=not is_quota,
                    )
                    if resp.status_code in (404, 429, 503) and not is_quota:
                        break  # try next fallback model
                    raise last_exc
                if resp is not None and resp.status_code < 400:
                    break

        if resp is None or resp.status_code >= 400:
            raise last_exc or ProviderError(self.name, f"{self.name.title()} request failed", 502)

        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens", max(1, len(req.prompt) // 4)))
        completion_tokens = int(usage.get("completion_tokens", max(1, len(text) // 4)))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        return LLMResponse(
            provider=self.name,
            model=used_model,
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=0.0 if self.name == "groq" else estimate_cost_usd("openai", used_model, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )


def extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return None
    return None


def extract_partial_json_files(raw_text: str) -> tuple[str, list[Dict[str, str]]]:
    """Recover clean reply text and any complete file objects even if LLM JSON truncated mid-stream."""
    reply_text = ""
    reply_match = re.search(r'"reply"\s*:\s*"((?:\\.|[^"\\])*)"', raw_text)
    if reply_match:
        try:
            reply_text = json.loads(f'"{reply_match.group(1)}"')
        except Exception:
            reply_text = reply_match.group(1)

    recovered: list[Dict[str, str]] = []
    decoder = json.JSONDecoder()
    idx = raw_text.find('"files"')
    if idx != -1:
        pos = raw_text.find("[", idx)
        while pos != -1 and pos < len(raw_text):
            obj_start = raw_text.find("{", pos)
            if obj_start == -1:
                break
            try:
                item, end_offset = decoder.raw_decode(raw_text, obj_start)
                if isinstance(item, dict) and item.get("path") and item.get("content") is not None:
                    recovered.append(
                        {
                            "path": str(item["path"]),
                            "content": str(item["content"]),
                            "summary": str(item.get("summary", f"Generated {item['path']}")),
                        }
                    )
                pos = end_offset
            except json.JSONDecodeError:
                break
    return reply_text, recovered
