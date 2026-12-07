"""Accurate per-token USD cost calculation for major LLM models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class ModelPrice:
    """USD per 1,000,000 tokens."""
    input_per_1m: float
    output_per_1m: float


# Pricing table (USD per 1M input / output tokens)
MODEL_PRICING: Dict[str, ModelPrice] = {
    # OpenAI
    "gpt-4o": ModelPrice(2.50, 10.00),
    "gpt-4o-mini": ModelPrice(0.15, 0.60),
    "o3-mini": ModelPrice(1.10, 4.40),
    "o1": ModelPrice(15.00, 60.00),
    "o1-mini": ModelPrice(1.10, 4.40),
    # Anthropic Claude
    "claude-3-5-sonnet": ModelPrice(3.00, 15.00),
    "claude-3.5-sonnet": ModelPrice(3.00, 15.00),
    "claude-3-7-sonnet": ModelPrice(3.00, 15.00),
    "claude-3.7-sonnet": ModelPrice(3.00, 15.00),
    "claude-3-5-haiku": ModelPrice(0.80, 4.00),
    # Google Gemini
    "gemini-2.5-pro": ModelPrice(1.25, 10.00),
    "gemini-2.5-flash": ModelPrice(0.15, 0.60),
    "gemini-2.0-flash": ModelPrice(0.10, 0.40),
    # DeepSeek
    "deepseek-chat": ModelPrice(0.27, 1.10),
    "deepseek-v3": ModelPrice(0.27, 1.10),
    "deepseek-reasoner": ModelPrice(0.55, 2.19),
    "deepseek-r1": ModelPrice(0.55, 2.19),
}

DEFAULT_PRICE = ModelPrice(1.00, 3.00)

# Order longest keys first for prefix/substring matching
_SORTED_MODELS = sorted(MODEL_PRICING.keys(), key=len, reverse=True)


def normalize_model_name(model: str) -> str:
    """Strip provider prefixes like 'openai/gpt-4o-2024-08-06' -> 'gpt-4o-2024-08-06'."""
    m = (model or "").strip().lower()
    if "/" in m:
        m = m.split("/")[-1]
    return m


def get_model_price(model: str) -> ModelPrice:
    """Resolve pricing for exact, prefixed, or dated model snapshots."""
    norm = normalize_model_name(model)
    if norm in MODEL_PRICING:
        return MODEL_PRICING[norm]
    for key in _SORTED_MODELS:
        if norm.startswith(key) or key in norm:
            return MODEL_PRICING[key]
    return DEFAULT_PRICE


def calculate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Compute exact USD cost rounded to 8 decimal places."""
    price = get_model_price(model)
    p_tok = max(0, int(prompt_tokens or 0))
    c_tok = max(0, int(completion_tokens or 0))
    cost = (p_tok / 1_000_000.0) * price.input_per_1m + (
        c_tok / 1_000_000.0
    ) * price.output_per_1m
    return round(cost, 8)


def estimate_prompt_tokens(messages: object) -> int:
    """Fast heuristic token estimator (~4 chars per token) when upstream omits usage."""
    if not isinstance(messages, list):
        return 16
    chars = 0
    for msg in messages:
        if isinstance(msg, dict):
            content = msg.get("content", "")
            if isinstance(content, str):
                chars += len(content)
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        chars += len(str(part.get("text", "")))
    return max(1, chars // 4)


def list_pricing_table() -> list[dict[str, object]]:
    """Return pricing catalog for the dashboard and /api/pricing endpoint."""
    seen: set[Tuple[str, float, float]] = set()
    rows = []
    canonical = [
        ("gpt-4o", "OpenAI GPT-4o"),
        ("gpt-4o-mini", "OpenAI GPT-4o mini"),
        ("o3-mini", "OpenAI o3-mini"),
        ("claude-3.5-sonnet", "Anthropic Claude 3.5 Sonnet"),
        ("claude-3.7-sonnet", "Anthropic Claude 3.7 Sonnet"),
        ("gemini-2.5-pro", "Google Gemini 2.5 Pro"),
        ("gemini-2.5-flash", "Google Gemini 2.5 Flash"),
        ("deepseek-v3", "DeepSeek V3"),
        ("deepseek-r1", "DeepSeek R1"),
    ]
    for model_id, label in canonical:
        p = MODEL_PRICING[model_id]
        key = (model_id, p.input_per_1m, p.output_per_1m)
        if key not in seen:
            seen.add(key)
            rows.append(
                {
                    "model": model_id,
                    "label": label,
                    "input_per_1m_usd": p.input_per_1m,
                    "output_per_1m_usd": p.output_per_1m,
                }
            )
    return rows
