"""Comprehensive end-to-end unittest suite for AgentShield Proxy."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Tuple

from agentshield.config import Settings
from agentshield.pricing import calculate_cost_usd
from agentshield.server import create_server


class MockUpstreamHandler(BaseHTTPRequestHandler):
    """Mock OpenAI-compatible upstream server for deterministic testing."""

    call_count = 0
    last_auth = ""
    lock = threading.Lock()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass

    def do_GET(self) -> None:
        if self.path == "/v1/models":
            body = json.dumps(
                {
                    "object": "list",
                    "data": [
                        {"id": "gpt-4o", "object": "model", "owned_by": "mock-openai"},
                        {"id": "gpt-4o-mini", "object": "model", "owned_by": "mock-openai"},
                    ],
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        if self.path != "/v1/chat/completions":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        with MockUpstreamHandler.lock:
            MockUpstreamHandler.call_count += 1
            MockUpstreamHandler.last_auth = self.headers.get("Authorization", "")

        model = payload.get("model", "gpt-4o")
        if payload.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunk1 = {
                "id": "chatcmpl-stream-1",
                "object": "chat.completion.chunk",
                "model": model,
                "choices": [{"index": 0, "delta": {"content": "Hello stream!"}, "finish_reason": None}],
            }
            chunk2 = {
                "id": "chatcmpl-stream-1",
                "object": "chat.completion.chunk",
                "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
            }
            self.wfile.write(f"data: {json.dumps(chunk1)}\n\n".encode("utf-8"))
            self.wfile.write(f"data: {json.dumps(chunk2)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return

        resp = {
            "id": f"chatcmpl-test-{MockUpstreamHandler.call_count}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": f"Mock answer #{MockUpstreamHandler.call_count}",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 1000,
                "completion_tokens": 1000,
                "total_tokens": 2000,
            },
        }
        body = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class MockWebhookAndPolarHandler(BaseHTTPRequestHandler):
    """Receives webhook POSTs and mocks Polar.sh license-key validation."""

    received_webhooks: List[Dict[str, Any]] = []
    lock = threading.Lock()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body_obj = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path == "/v1/customer-portal/license-keys/validate":
            key = body_obj.get("key", "")
            if key == "AGSHIELD-PRO-VALID":
                resp = {
                    "status": "granted",
                    "customer": {"email": "founder@acme.ai"},
                    "benefit": {"description": "AgentShield Pro ($49/mo)"},
                    "expires_at": "2027-01-01T00:00:00Z",
                }
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            raw = json.dumps({"detail": "Invalid license key"}).encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        with MockWebhookAndPolarHandler.lock:
            MockWebhookAndPolarHandler.received_webhooks.append(
                {"path": self.path, "payload": body_obj}
            )
        raw = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def http_json(
    url: str,
    method: str = "GET",
    body: Dict[str, Any] | None = None,
    headers: Dict[str, str] | None = None,
) -> Tuple[int, Dict[str, str], Any]:
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw.startswith("{") or raw.startswith("[") else raw
            return int(resp.status), {k.lower(): v for k, v in resp.headers.items()}, parsed
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        hdrs_out = {k.lower(): v for k, v in e.headers.items()}
        code = int(e.code)
        e.close()
        try:
            parsed = json.loads(raw)
        except Exception:  # noqa: BLE001
            parsed = raw
        return code, hdrs_out, parsed


class TestAgentShieldProxy(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_agentshield.db")

        MockUpstreamHandler.call_count = 0
        MockUpstreamHandler.last_auth = ""
        MockWebhookAndPolarHandler.received_webhooks = []

        # Start mock OpenAI upstream server
        self.upstream_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockUpstreamHandler)
        self.upstream_port = self.upstream_srv.server_address[1]
        threading.Thread(target=self.upstream_srv.serve_forever, daemon=True).start()

        # Start mock Webhook + Polar server
        self.wh_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockWebhookAndPolarHandler)
        self.wh_port = self.wh_srv.server_address[1]
        threading.Thread(target=self.wh_srv.serve_forever, daemon=True).start()

        # Start AgentShield Proxy server
        settings = Settings(
            host="127.0.0.1",
            port=0,
            db_path=self.db_path,
            openai_upstream_url=f"http://127.0.0.1:{self.upstream_port}/v1",
            openai_api_key="sk-upstream-secret",
            polar_organization_id="org_test_123",
            polar_api_base=f"http://127.0.0.1:{self.wh_port}",
            free_tier_max_agents=3,
            pro_tier_max_agents=25,
        )
        self.proxy_srv, self.app = create_server(settings)
        self.proxy_port = self.proxy_srv.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.proxy_port}"
        threading.Thread(target=self.proxy_srv.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.proxy_srv.shutdown()
        self.proxy_srv.server_close()
        self.app.close()
        self.upstream_srv.shutdown()
        self.upstream_srv.server_close()
        self.wh_srv.shutdown()
        self.wh_srv.server_close()
        self.tmpdir.cleanup()

    def _create_agent(self, **kwargs: Any) -> Dict[str, Any]:
        payload = {
            "name": "Test-Agent",
            "daily_budget_usd": 10.0,
            "monthly_budget_usd": 100.0,
            "max_req_per_min": 60,
            "loop_window_sec": 60,
            "loop_max_repeats": 4,
            "cache_ttl_sec": 300,
        }
        payload.update(kwargs)
        status, _, data = http_json(f"{self.base_url}/api/agents", method="POST", body=payload)
        self.assertEqual(status, 201, msg=f"Failed to create agent: {data}")
        return data["agent"]

    def test_01_pricing_engine_accuracy(self) -> None:
        # GPT-4o: $2.50 / 1M input, $10.00 / 1M output -> 1000 in + 1000 out = $0.0125
        self.assertAlmostEqual(calculate_cost_usd("gpt-4o", 1000, 1000), 0.0125, places=6)
        self.assertAlmostEqual(calculate_cost_usd("openai/gpt-4o-2024-08-06", 1000, 1000), 0.0125, places=6)
        # GPT-4o-mini: $0.15 / $0.60
        self.assertAlmostEqual(calculate_cost_usd("gpt-4o-mini", 1_000_000, 1_000_000), 0.75, places=6)
        # o3-mini: $1.10 / $4.40
        self.assertAlmostEqual(calculate_cost_usd("o3-mini", 1_000_000, 1_000_000), 5.50, places=6)
        # Claude 3.7 Sonnet: $3.00 / $15.00
        self.assertAlmostEqual(calculate_cost_usd("anthropic/claude-3.7-sonnet", 1_000_000, 1_000_000), 18.00, places=6)
        # Gemini 2.5 Pro & Flash
        self.assertAlmostEqual(calculate_cost_usd("gemini-2.5-pro", 1_000_000, 1_000_000), 11.25, places=6)
        self.assertAlmostEqual(calculate_cost_usd("gemini-2.5-flash", 1_000_000, 1_000_000), 0.75, places=6)
        # DeepSeek V3 & R1
        self.assertAlmostEqual(calculate_cost_usd("deepseek-v3", 1_000_000, 1_000_000), 1.37, places=6)
        self.assertAlmostEqual(calculate_cost_usd("deepseek-r1", 1_000_000, 1_000_000), 2.74, places=6)

    def test_02_sha256_key_storage_and_revocation(self) -> None:
        agent = self._create_agent(name="Key-Security-Agent")
        raw_key = agent["api_key"]
        self.assertTrue(raw_key.startswith("as_live_"))

        # Verify raw key is NOT stored anywhere in SQLite
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute("SELECT key_hash, key_prefix FROM agent_keys WHERE id = ?", (agent["id"],)).fetchall()
        conn.close()
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0][0], raw_key)
        self.assertEqual(len(rows[0][0]), 64)  # SHA-256 hex length

        # Revoke key and confirm proxy rejects it with 401
        status, _, _ = http_json(f"{self.base_url}/api/agents/{agent['id']}/revoke", method="POST")
        self.assertEqual(status, 200)

        status, _, err = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers={"Authorization": f"Bearer {raw_key}"},
            body={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        )
        self.assertEqual(status, 401)
        self.assertEqual(err["error"]["code"], "key_revoked")

    def test_03_proxy_forwarding_models_and_streaming(self) -> None:
        agent = self._create_agent(name="Forward-Agent")
        auth = {"Authorization": f"Bearer {agent['api_key']}"}

        # GET /v1/models
        status, _, models = http_json(f"{self.base_url}/v1/models", headers=auth)
        self.assertEqual(status, 200)
        self.assertEqual(models["object"], "list")
        self.assertGreaterEqual(len(models["data"]), 2)

        # Non-streaming POST /v1/chat/completions
        status, hdrs, data = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.7, "messages": [{"role": "user", "content": "Hello"}]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("x-agentshield-cache"), "BYPASS")
        self.assertEqual(MockUpstreamHandler.call_count, 1)
        self.assertEqual(MockUpstreamHandler.last_auth, "Bearer sk-upstream-secret")
        self.assertIn("Mock answer #1", data["choices"][0]["message"]["content"])

        # Streaming POST /v1/chat/completions
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(
                {"model": "gpt-4o-mini", "stream": True, "messages": [{"role": "user", "content": "Stream test"}]}
            ).encode("utf-8"),
            headers={"Authorization": f"Bearer {agent['api_key']}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            self.assertEqual(resp.status, 200)
            stream_text = resp.read().decode("utf-8")
        self.assertIn("Hello stream!", stream_text)
        self.assertIn("[DONE]", stream_text)
        self.assertEqual(MockUpstreamHandler.call_count, 2)

    def test_04_hard_budget_kill_switch(self) -> None:
        # Register webhook to confirm budget_exceeded fires alert
        http_json(
            f"{self.base_url}/api/webhooks",
            method="POST",
            body={"name": "Budget-Hook", "provider": "generic", "url": f"http://127.0.0.1:{self.wh_port}/hook"},
        )
        # Daily cap $0.005; first gpt-4o call costs $0.0125 -> second call MUST be blocked with 429
        agent = self._create_agent(name="Capped-Agent", daily_budget_usd=0.005, monthly_budget_usd=10.0)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}

        s1, _, _ = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.8, "messages": [{"role": "user", "content": "Call 1"}]},
        )
        self.assertEqual(s1, 200)
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        s2, hdrs2, err2 = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.8, "messages": [{"role": "user", "content": "Call 2"}]},
        )
        self.assertEqual(s2, 429)
        self.assertEqual(err2["error"]["code"], "budget_exceeded")
        self.assertEqual(hdrs2.get("x-agentshield-block-reason"), "budget_exceeded")
        # Upstream was NOT called a second time
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        # Wait briefly for async webhook thread
        time.sleep(0.25)
        self.assertTrue(
            any(w["payload"].get("event_type") == "budget_exceeded" for w in MockWebhookAndPolarHandler.received_webhooks),
            msg="Expected budget_exceeded webhook alert",
        )

    def test_05_runaway_loop_circuit_breaker_and_webhook(self) -> None:
        http_json(
            f"{self.base_url}/api/webhooks",
            method="POST",
            body={"name": "Slack-Loop-Alert", "provider": "slack", "url": f"http://127.0.0.1:{self.wh_port}/slack"},
        )
        agent = self._create_agent(name="Loopy-Agent", loop_window_sec=60, loop_max_repeats=3)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        body = {
            "model": "gpt-4o-mini",
            "temperature": 0.9,
            "messages": [{"role": "user", "content": "Retry tool call forever"}],
        }

        s1, _, _ = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        s2, _, _ = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        s3, hdrs3, err3 = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)

        self.assertEqual(s1, 200)
        self.assertEqual(s2, 200)
        self.assertEqual(s3, 429)
        self.assertEqual(err3["error"]["code"], "runaway_loop_detected")
        self.assertEqual(hdrs3.get("x-agentshield-block-reason"), "runaway_loop_detected")
        self.assertEqual(MockUpstreamHandler.call_count, 2)

        time.sleep(0.25)
        self.assertGreaterEqual(len(MockWebhookAndPolarHandler.received_webhooks), 1)
        slack_payload = MockWebhookAndPolarHandler.received_webhooks[-1]["payload"]
        self.assertIn("runaway_loop_detected", slack_payload.get("text", ""))

    def test_06_response_cache_hit_and_usd_savings(self) -> None:
        agent = self._create_agent(name="Cache-Agent", cache_ttl_sec=300, loop_max_repeats=10)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        body = {
            "model": "gpt-4o",
            "temperature": 0.0,
            "messages": [{"role": "user", "content": "What is 2+2?"}],
        }

        s1, h1, d1 = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        self.assertEqual(s1, 200)
        self.assertEqual(h1.get("x-agentshield-cache"), "MISS")
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        s2, h2, d2 = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        self.assertEqual(s2, 200)
        self.assertEqual(h2.get("x-agentshield-cache"), "HIT")
        self.assertEqual(h2.get("x-agentshield-cost-usd"), "0.00000000")
        self.assertAlmostEqual(float(h2.get("x-agentshield-saved-usd", "0")), 0.0125, places=6)
        self.assertEqual(d1["choices"][0]["message"]["content"], d2["choices"][0]["message"]["content"])
        # Upstream was called ONLY ONCE
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        # Verify overview stats reflect cache hit & savings
        _, _, ov = http_json(f"{self.base_url}/api/overview")
        self.assertEqual(ov["cache_hits"], 1)
        self.assertAlmostEqual(ov["cache_hit_rate_pct"], 50.0, places=1)
        self.assertAlmostEqual(ov["total_saved_usd"], 0.0125, places=6)

    def test_07_multi_provider_webhooks_dispatch(self) -> None:
        providers = [
            ("Slack", "slack", f"http://127.0.0.1:{self.wh_port}/slack", ""),
            ("Discord", "discord", f"http://127.0.0.1:{self.wh_port}/discord", ""),
            ("Telegram", "telegram", f"http://127.0.0.1:{self.wh_port}/telegram", "-100999"),
            ("Generic", "generic", f"http://127.0.0.1:{self.wh_port}/generic", ""),
        ]
        for name, prov, url, chat_id in providers:
            s, _, _ = http_json(
                f"{self.base_url}/api/webhooks",
                method="POST",
                body={"name": name, "provider": prov, "url": url, "telegram_chat_id": chat_id},
            )
            self.assertEqual(s, 201)

        s, _, res = http_json(f"{self.base_url}/api/webhooks/test", method="POST")
        self.assertEqual(s, 200)
        self.assertEqual(res["dispatched"], 4)
        self.assertEqual(len(MockWebhookAndPolarHandler.received_webhooks), 4)
        by_path = {w["path"]: w["payload"] for w in MockWebhookAndPolarHandler.received_webhooks}
        self.assertIn("blocks", by_path["/slack"])
        self.assertIn("embeds", by_path["/discord"])
        self.assertEqual(by_path["/telegram"]["chat_id"], "-100999")
        self.assertEqual(by_path["/generic"]["service"], "agentshield-proxy")

    def test_08_polar_license_gating_and_activation(self) -> None:
        # Free tier allows 3 active agents
        self._create_agent(name="Agent-1")
        self._create_agent(name="Agent-2")
        self._create_agent(name="Agent-3")

        # 4th agent blocked with 403 plan_limit_reached
        s4, _, err4 = http_json(f"{self.base_url}/api/agents", method="POST", body={"name": "Agent-4"})
        self.assertEqual(s4, 403)
        self.assertEqual(err4["code"], "plan_limit_reached")

        # Invalid license rejected
        s_bad, _, _ = http_json(
            f"{self.base_url}/api/license/activate",
            method="POST",
            body={"license_key": "INVALID-KEY"},
        )
        self.assertEqual(s_bad, 400)

        # Valid Polar.sh license activates Pro tier (25 agents)
        s_ok, _, lic = http_json(
            f"{self.base_url}/api/license/activate",
            method="POST",
            body={"license_key": "AGSHIELD-PRO-VALID"},
        )
        self.assertEqual(s_ok, 200)
        self.assertTrue(lic["ok"])
        self.assertEqual(lic["limits"]["plan_tier"], "pro")
        self.assertEqual(lic["limits"]["max_agents"], 25)

        # 4th agent now succeeds!
        agent4 = self._create_agent(name="Agent-4")
        self.assertEqual(agent4["name"], "Agent-4")

    def test_09_dashboard_html_and_admin_api(self) -> None:
        # Healthcheck
        s, _, health = http_json(f"{self.base_url}/healthz")
        self.assertEqual(s, 200)
        self.assertEqual(health["status"], "ok")

        # Dashboard HTML
        with urllib.request.urlopen(f"{self.base_url}/", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
        self.assertIn("AgentShield Proxy", html)
        self.assertIn("Saved by Cache", html)
        self.assertIn("Blocked Loops", html)
        self.assertIn("$49", html)
        self.assertIn("$199", html)

        # Edit spend cap via PATCH
        ag = self._create_agent(name="Editable-Agent", daily_budget_usd=5.0)
        s_patch, _, updated = http_json(
            f"{self.base_url}/api/agents/{ag['id']}",
            method="PATCH",
            body={"daily_budget_usd": 42.5, "loop_max_repeats": 7},
        )
        self.assertEqual(s_patch, 200)
        self.assertAlmostEqual(updated["agent"]["daily_budget_usd"], 42.5)
        self.assertEqual(updated["agent"]["loop_max_repeats"], 7)

        # Pricing, logs, alerts endpoints
        for ep in ("/api/pricing", "/api/logs", "/api/alerts", "/api/license", "/api/agents"):
            st, _, _ = http_json(f"{self.base_url}{ep}")
            self.assertEqual(st, 200, msg=f"Endpoint {ep} failed")

    def test_10_rate_limit_enforcement(self) -> None:
        agent = self._create_agent(name="RPM-Agent", max_req_per_min=2, loop_max_repeats=10)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        for i in range(2):
            st, _, _ = http_json(
                f"{self.base_url}/v1/chat/completions",
                method="POST",
                headers=auth,
                body={"model": "gpt-4o-mini", "temperature": 0.9, "messages": [{"role": "user", "content": f"msg {i}"}]},
            )
            self.assertEqual(st, 200)
        st3, hdrs3, err3 = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o-mini", "temperature": 0.9, "messages": [{"role": "user", "content": "msg 2"}]},
        )
        self.assertEqual(st3, 429)
        self.assertEqual(err3["error"]["code"], "rate_limit_exceeded")
        self.assertEqual(hdrs3.get("x-agentshield-block-reason"), "rate_limit_exceeded")

    def test_11_per_key_mock_upstream_zero_key_mode(self) -> None:
        agent = self._create_agent(name="ZeroKey-Mock-Agent", upstream_url="mock://local")
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        st, _, data = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "deepseek-v3", "messages": [{"role": "user", "content": "ping zero-key"}]},
        )
        self.assertEqual(st, 200)
        self.assertIn("[AgentShield Mock deepseek-v3]", data["choices"][0]["message"]["content"])
        self.assertEqual(MockUpstreamHandler.call_count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
