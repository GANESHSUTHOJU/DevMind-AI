from __future__ import annotations

from typing import Dict, Tuple

# Approximate USD per 1M tokens: (input_per_1m, output_per_1m)
# Used purely for telemetry estimation; actual billing depends on provider plan.
DEFAULT_MODEL_PRICING: Dict[str, Tuple[float, float]] = {
    "gemini-3-flash-preview": (0.15, 0.60),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-pro-preview": (1.25, 10.0),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.0),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "claude-sonnet-4-20250514": (3.00, 15.0),
    "claude-sonnet-4-5": (3.00, 15.0),
    "claude-haiku-4-5": (0.80, 4.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "openrouter/free": (0.0, 0.0),
    "llama-3.3-70b-versatile": (0.0, 0.0),
}


def estimate_cost_usd(
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    if provider == "ollama":
        return 0.0
    in_rate, out_rate = DEFAULT_MODEL_PRICING.get(model, (1.0, 3.0))
    cost = (prompt_tokens / 1_000_000.0) * in_rate + (completion_tokens / 1_000_000.0) * out_rate
    return round(cost, 6)
