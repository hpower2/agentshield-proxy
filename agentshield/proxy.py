"""OpenAI-compatible upstream proxy forwarder with streaming, BYOK workspace keys & built-in mock mode."""

from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, Optional, Tuple

from .config import Settings
from .db import Database
from .pricing import estimate_prompt_tokens


class UpstreamError(Exception):
    def __init__(self, status_code: int, body: bytes, content_type: str = "application/json") -> None:
        super().__init__(f"Upstream HTTP {status_code}")
        self.status_code = status_code
        self.body = body
        self.content_type = content_type


class UpstreamClient:
    """Forwards /v1/chat/completions and /v1/models using Agent -> Workspace BYOK -> Server fallback."""

    def __init__(self, settings: Settings, db: Optional[Database] = None) -> None:
        self.settings = settings
        self.db = db

    def resolve_upstream(self, agent: Dict[str, Any]) -> Tuple[str, str]:
        ws_url, ws_key = ("", "")
        if self.db is not None and agent.get("workspace_id"):
            ws_url, ws_key = self.db.get_workspace_upstream_decrypted(agent["workspace_id"])

        base = (
            agent.get("upstream_url")
            or ws_url
            or self.settings.openai_upstream_url
        ).rstrip("/")
        key = (
            agent.get("upstream_api_key")
            or ws_key
            or self.settings.openai_api_key
        )
        return base, key

    def is_mock(self, base_url: str) -> bool:
        return self.settings.enable_mock_upstream or base_url.startswith("mock://")

    def list_models(self, agent: Dict[str, Any]) -> Dict[str, Any]:
        base_url, api_key = self.resolve_upstream(agent)
        if self.is_mock(base_url):
            now = int(time.time())
            models = [
                "gpt-4o",
                "gpt-4o-mini",
                "o3-mini",
                "claude-3.5-sonnet",
                "claude-3.7-sonnet",
                "gemini-2.5-pro",
                "gemini-2.5-flash",
                "deepseek-v3",
                "deepseek-r1",
            ]
            return {
                "object": "list",
                "data": [
                    {"id": m, "object": "model", "created": now, "owned_by": "agentshield-mock"}
                    for m in models
                ],
            }

        url = f"{base_url}/models"
        headers = {"Accept": "application/json", "User-Agent": "AgentShield-Proxy/2.0"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.settings.upstream_timeout_sec) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise UpstreamError(
                int(e.code),
                e.read(),
                e.headers.get("Content-Type", "application/json"),
            ) from e

    def chat_completions(
        self, agent: Dict[str, Any], payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Forward a non-streaming POST /v1/chat/completions request."""
        base_url, api_key = self.resolve_upstream(agent)
        if self.is_mock(base_url):
            return self._mock_completion(payload)

        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "AgentShield-Proxy/2.0",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.settings.upstream_timeout_sec) as resp:
                raw = resp.read()
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise UpstreamError(
                int(e.code),
                e.read(),
                e.headers.get("Content-Type", "application/json"),
            ) from e

    def chat_completions_stream(
        self, agent: Dict[str, Any], payload: Dict[str, Any]
    ) -> Tuple[int, str, Iterable[bytes]]:
        """Forward a streaming POST /v1/chat/completions request, yielding raw SSE lines."""
        base_url, api_key = self.resolve_upstream(agent)
        if self.is_mock(base_url):
            return 200, "text/event-stream", self._mock_stream(payload)

        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "AgentShield-Proxy/2.0",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        fwd = dict(payload)
        if "stream_options" not in fwd:
            fwd["stream_options"] = {"include_usage": True}

        data = json.dumps(fwd).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=self.settings.upstream_timeout_sec)
        except urllib.error.HTTPError as e:
            raise UpstreamError(
                int(e.code),
                e.read(),
                e.headers.get("Content-Type", "application/json"),
            ) from e

        def _iter() -> Iterable[bytes]:
            try:
                while True:
                    line = resp.readline()
                    if not line:
                        break
                    yield line
            finally:
                resp.close()

        return int(resp.status), resp.headers.get("Content-Type", "text/event-stream"), _iter()

    def _mock_completion(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        model = str(payload.get("model", "gpt-4o-mini"))
        messages = payload.get("messages", [])
        last_user = ""
        if isinstance(messages, list):
            for m in reversed(messages):
                if isinstance(m, dict) and m.get("role") == "user":
                    last_user = str(m.get("content", ""))
                    break
        reply = f"[AgentShield Mock {model}] Echo: {last_user[:160]}"
        p_tok = estimate_prompt_tokens(messages)
        c_tok = max(8, len(reply) // 4)
        return {
            "id": f"chatcmpl-mock-{secrets.token_hex(6)}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": reply},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": p_tok + c_tok,
            },
        }

    def _mock_stream(self, payload: Dict[str, Any]) -> Iterable[bytes]:
        model = str(payload.get("model", "gpt-4o-mini"))
        p_tok = estimate_prompt_tokens(payload.get("messages", []))
        cid = f"chatcmpl-mock-{secrets.token_hex(6)}"
        now = int(time.time())
        tokens = ["[AgentShield ", "Mock ", "Stream] ", "OK."]
        for tok in tokens:
            chunk = {
                "id": cid,
                "object": "chat.completion.chunk",
                "created": now,
                "model": model,
                "choices": [{"index": 0, "delta": {"content": tok}, "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n".encode("utf-8")
        final_chunk = {
            "id": cid,
            "object": "chat.completion.chunk",
            "created": now,
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": p_tok,
                "completion_tokens": 12,
                "total_tokens": p_tok + 12,
            },
        }
        yield f"data: {json.dumps(final_chunk)}\n\n".encode("utf-8")
        yield b"data: [DONE]\n\n"
