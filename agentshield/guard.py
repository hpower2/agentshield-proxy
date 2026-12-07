"""Guardrails engine: atomic spend caps, rate limiter, runaway loop kill-switch, cache keys."""

from __future__ import annotations

import collections
import hashlib
import json
import threading
import time
from dataclasses import dataclass
from typing import Any, Deque, Dict, Optional, Tuple

from .db import Database


@dataclass
class GuardResult:
    allowed: bool
    code: str = ""
    http_status: int = 200
    message: str = ""
    prompt_hash: str = ""
    cache_key: str = ""
    cacheable: bool = False


def normalize_prompt_hash(model: str, payload: Dict[str, Any]) -> str:
    """Create a deterministic SHA-256 hash of normalized (model, messages, tools)."""
    messages = payload.get("messages", [])
    norm_msgs = []
    if isinstance(messages, list):
        for m in messages:
            if isinstance(m, dict):
                role = str(m.get("role", "")).strip().lower()
                content = m.get("content", "")
                if isinstance(content, str):
                    content = " ".join(content.split())
                norm_msgs.append({"role": role, "content": content})
    canonical = {
        "model": str(model or "").strip().lower(),
        "messages": norm_msgs,
        "tools": payload.get("tools"),
        "response_format": payload.get("response_format"),
    }
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def compute_cache_key(agent_id: str, model: str, payload: Dict[str, Any]) -> Tuple[bool, str]:
    """Return (is_cacheable, cache_key). Only deterministic (temperature <= 0.2), non-streaming requests cache."""
    if payload.get("stream"):
        return False, ""
    temp = payload.get("temperature")
    if temp is not None:
        try:
            if float(temp) > 0.2:
                return False, ""
        except (TypeError, ValueError):
            return False, ""
    # Default temperature if omitted is treated as deterministic only when explicitly <= 0.2 OR omitted?
    # Wait: OpenAI default temperature is 1.0, so let's require temperature <= 0.2 when present,
    # OR if temperature is omitted and user explicitly passes seed, or let's allow temperature <= 0.2 (including 0 / 0.0 / 0.1 / 0.2).
    if temp is None and payload.get("seed") is None:
        return False, ""

    prompt_hash = normalize_prompt_hash(model, payload)
    key_input = f"{agent_id}:{model}:{prompt_hash}:{payload.get('max_tokens')}:{payload.get('seed')}"
    return True, hashlib.sha256(key_input.encode("utf-8")).hexdigest()


class GuardEngine:
    """Thread-safe atomic guardrails for budget caps, rate limits, and runaway loops."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self._lock = threading.RLock()
        # agent_id -> deque of timestamps (for RPM)
        self._rpm_windows: Dict[str, Deque[float]] = collections.defaultdict(collections.deque)
        # (agent_id, prompt_hash) -> deque of timestamps (for loop detection)
        self._loop_windows: Dict[Tuple[str, str], Deque[float]] = collections.defaultdict(
            collections.deque
        )

    def evaluate_request(
        self, agent: Dict[str, Any], model: str, payload: Dict[str, Any]
    ) -> GuardResult:
        """Atomically evaluate key status, budget caps, rate limits, and runaway loops."""
        now = time.time()
        agent_id = agent["id"]
        prompt_hash = normalize_prompt_hash(model, payload)
        cacheable, cache_key = compute_cache_key(agent_id, model, payload)
        if int(agent.get("cache_ttl_sec", 0)) <= 0:
            cacheable = False

        with self._lock:
            if agent.get("status") != "active":
                return GuardResult(
                    allowed=False,
                    code="key_revoked",
                    http_status=401,
                    message="AgentShield API key has been revoked.",
                    prompt_hash=prompt_hash,
                )

            # 1. Hard Dollar Spend-Cap (daily & monthly)
            spend = self.db.get_agent_spend(agent_id)
            daily_cap = float(agent["daily_budget_usd"])
            monthly_cap = float(agent["monthly_budget_usd"])
            if daily_cap > 0 and spend["daily_spend_usd"] >= daily_cap:
                return GuardResult(
                    allowed=False,
                    code="budget_exceeded",
                    http_status=429,
                    message=(
                        f"Daily budget cap reached for agent '{agent['name']}': "
                        f"${spend['daily_spend_usd']:.4f} / ${daily_cap:.4f} USD."
                    ),
                    prompt_hash=prompt_hash,
                )
            if monthly_cap > 0 and spend["monthly_spend_usd"] >= monthly_cap:
                return GuardResult(
                    allowed=False,
                    code="budget_exceeded",
                    http_status=429,
                    message=(
                        f"Monthly budget cap reached for agent '{agent['name']}': "
                        f"${spend['monthly_spend_usd']:.4f} / ${monthly_cap:.4f} USD."
                    ),
                    prompt_hash=prompt_hash,
                )

            # 2. Sliding-Window Rate Limiter (requests per minute)
            max_rpm = int(agent["max_req_per_min"])
            rpm_q = self._rpm_windows[agent_id]
            cutoff_rpm = now - 60.0
            while rpm_q and rpm_q[0] < cutoff_rpm:
                rpm_q.popleft()
            if len(rpm_q) >= max_rpm:
                return GuardResult(
                    allowed=False,
                    code="rate_limit_exceeded",
                    http_status=429,
                    message=(
                        f"Rate limit exceeded for agent '{agent['name']}': "
                        f"{len(rpm_q)}/{max_rpm} requests in last 60s."
                    ),
                    prompt_hash=prompt_hash,
                )

            # 3. Runaway Agent Loop Kill-Switch
            loop_window = max(1, int(agent["loop_window_sec"]))
            loop_max = max(2, int(agent["loop_max_repeats"]))
            loop_key = (agent_id, prompt_hash)
            loop_q = self._loop_windows[loop_key]
            cutoff_loop = now - float(loop_window)
            while loop_q and loop_q[0] < cutoff_loop:
                loop_q.popleft()

            # Current request would be repeat #(len(loop_q) + 1)
            if len(loop_q) + 1 >= loop_max:
                loop_q.append(now)
                return GuardResult(
                    allowed=False,
                    code="runaway_loop_detected",
                    http_status=429,
                    message=(
                        f"Runaway loop circuit-breaker tripped for agent '{agent['name']}': "
                        f"{len(loop_q)} identical calls within {loop_window}s (limit: {loop_max})."
                    ),
                    prompt_hash=prompt_hash,
                )

            # Record request in sliding windows
            rpm_q.append(now)
            loop_q.append(now)

            return GuardResult(
                allowed=True,
                http_status=200,
                prompt_hash=prompt_hash,
                cache_key=cache_key,
                cacheable=cacheable,
            )

    def reset_agent_windows(self, agent_id: str) -> None:
        with self._lock:
            self._rpm_windows.pop(agent_id, None)
            to_del = [k for k in self._loop_windows if k[0] == agent_id]
            for k in to_del:
                self._loop_windows.pop(k, None)
