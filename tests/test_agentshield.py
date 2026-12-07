"""Comprehensive end-to-end unittest suite for AgentShield Proxy v2.0 Multi-Tenant SaaS."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from agentshield.config import Settings
from agentshield.crypto import CryptoError, decrypt_secret, encrypt_secret, mask_api_key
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
            if key == "polar_as_PRO-VALID-KEY":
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
    body: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    cookie: Optional[str] = None,
) -> Tuple[int, Dict[str, str], Any]:
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    if cookie:
        hdrs["Cookie"] = cookie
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


class TestAgentShieldProxyV2(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_agentshield_v2.db")
        self.master_key = secrets.token_hex(32)

        MockUpstreamHandler.call_count = 0
        MockUpstreamHandler.last_auth = ""
        MockWebhookAndPolarHandler.received_webhooks = []

        self.upstream_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockUpstreamHandler)
        self.upstream_port = self.upstream_srv.server_address[1]
        threading.Thread(target=self.upstream_srv.serve_forever, daemon=True).start()

        self.wh_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockWebhookAndPolarHandler)
        self.wh_port = self.wh_srv.server_address[1]
        threading.Thread(target=self.wh_srv.serve_forever, daemon=True).start()

        settings = Settings(
            host="127.0.0.1",
            port=0,
            db_path=self.db_path,
            master_key=self.master_key,
            openai_upstream_url=f"http://127.0.0.1:{self.upstream_port}/v1",
            openai_api_key="sk-server-fallback-key",
            polar_organization_id="5211fb23-3163-4838-8d71-3ec64a02b563",
            polar_api_base=f"http://127.0.0.1:{self.wh_port}",
            free_tier_max_agents=2,
            pro_tier_max_agents=25,
            free_tier_max_calls_mo=1000,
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

    def _signup(self, email: str, password: str = "StrongPass123!", ws_name: str = "Acme") -> Tuple[str, Dict[str, Any]]:
        st, hdrs, data = http_json(
            f"{self.base_url}/api/auth/signup",
            method="POST",
            body={"email": email, "password": password, "workspace_name": ws_name},
        )
        self.assertEqual(st, 201, msg=f"Signup failed: {data}")
        set_cookie = hdrs.get("set-cookie", "")
        self.assertIn("agentshield_session=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Lax", set_cookie)
        self.assertIn("Path=/", set_cookie)
        cookie_pair = set_cookie.split(";", 1)[0]
        return cookie_pair, data

    def _create_agent(self, cookie: str, **kwargs: Any) -> Dict[str, Any]:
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
        status, _, data = http_json(
            f"{self.base_url}/api/agents", method="POST", body=payload, cookie=cookie
        )
        self.assertEqual(status, 201, msg=f"Failed to create agent: {data}")
        return data["agent"]

    def test_01_pricing_engine_accuracy(self) -> None:
        self.assertAlmostEqual(calculate_cost_usd("gpt-4o", 1000, 1000), 0.0125, places=6)
        self.assertAlmostEqual(calculate_cost_usd("openai/gpt-4o-2024-08-06", 1000, 1000), 0.0125, places=6)
        self.assertAlmostEqual(calculate_cost_usd("gpt-4o-mini", 1_000_000, 1_000_000), 0.75, places=6)
        self.assertAlmostEqual(calculate_cost_usd("o3-mini", 1_000_000, 1_000_000), 5.50, places=6)
        self.assertAlmostEqual(calculate_cost_usd("anthropic/claude-3.7-sonnet", 1_000_000, 1_000_000), 18.00, places=6)
        self.assertAlmostEqual(calculate_cost_usd("gemini-2.5-pro", 1_000_000, 1_000_000), 11.25, places=6)
        self.assertAlmostEqual(calculate_cost_usd("gemini-2.5-flash", 1_000_000, 1_000_000), 0.75, places=6)
        self.assertAlmostEqual(calculate_cost_usd("deepseek-v3", 1_000_000, 1_000_000), 1.37, places=6)
        self.assertAlmostEqual(calculate_cost_usd("deepseek-r1", 1_000_000, 1_000_000), 2.74, places=6)

    def test_02_crypto_authenticated_encryption_and_masking(self) -> None:
        secret = "sk-proj-supersecret-9876"
        c1 = encrypt_secret(secret, self.master_key)
        c2 = encrypt_secret(secret, self.master_key)
        self.assertTrue(c1.startswith("enc:v1:"))
        self.assertNotEqual(c1, c2)  # random 16-byte nonce ensures different ciphertexts
        self.assertNotIn(secret, c1)
        self.assertEqual(decrypt_secret(c1, self.master_key), secret)
        self.assertEqual(decrypt_secret(c2, self.master_key), secret)

        # Wrong key fails MAC check
        with self.assertRaises(CryptoError):
            decrypt_secret(c1, secrets.token_hex(32))

        # Tampered ciphertext fails MAC check
        tampered = c1[:-2] + ("AA" if not c1.endswith("AA") else "BB")
        with self.assertRaises(CryptoError):
            decrypt_secret(tampered, self.master_key)

        self.assertEqual(mask_api_key("sk-proj-supersecret-9876"), "sk-...9876")
        self.assertEqual(mask_api_key("or-v1-12345678abcd"), "or-...abcd")
        self.assertEqual(mask_api_key("short"), "****")

    def test_03_auth_signup_login_session_logout(self) -> None:
        # Unauthenticated /api/auth/me -> 401
        s_unauth, _, _ = http_json(f"{self.base_url}/api/auth/me")
        self.assertEqual(s_unauth, 401)
        s_agents_unauth, _, _ = http_json(f"{self.base_url}/api/agents")
        self.assertEqual(s_agents_unauth, 401)

        cookie, signup_data = self._signup("alice@acme.ai", "Password123!", "Alice Labs")
        self.assertEqual(signup_data["user"]["email"], "alice@acme.ai")
        self.assertEqual(signup_data["workspace"]["name"], "Alice Labs")

        # Duplicate email -> 409
        s_dup, _, _ = http_json(
            f"{self.base_url}/api/auth/signup",
            method="POST",
            body={"email": "alice@acme.ai", "password": "Password123!"},
        )
        self.assertEqual(s_dup, 409)

        # /api/auth/me with cookie -> 200
        s_me, _, me = http_json(f"{self.base_url}/api/auth/me", cookie=cookie)
        self.assertEqual(s_me, 200)
        self.assertTrue(me["authenticated"])
        self.assertEqual(me["user"]["email"], "alice@acme.ai")

        # Verify password is PBKDF2-SHA256 200000 iterations in SQLite (not plaintext)
        conn = sqlite3.connect(self.db_path)
        pw_hash = conn.execute("SELECT password_hash FROM users WHERE email = ?", ("alice@acme.ai",)).fetchone()[0]
        conn.close()
        self.assertTrue(pw_hash.startswith("pbkdf2_sha256$200000$"))
        self.assertNotIn("Password123!", pw_hash)

        # Logout invalidates session
        s_out, hdrs_out, _ = http_json(f"{self.base_url}/api/auth/logout", method="POST", cookie=cookie)
        self.assertEqual(s_out, 200)
        self.assertIn("Max-Age=0", hdrs_out.get("set-cookie", ""))

        s_after_out, _, _ = http_json(f"{self.base_url}/api/auth/me", cookie=cookie)
        self.assertEqual(s_after_out, 401)

        # Wrong password -> 401
        s_bad, _, _ = http_json(
            f"{self.base_url}/api/auth/login",
            method="POST",
            body={"email": "alice@acme.ai", "password": "WrongPassword!"},
        )
        self.assertEqual(s_bad, 401)

        # Valid login -> 200 + fresh session cookie
        s_in, hdrs_in, login_data = http_json(
            f"{self.base_url}/api/auth/login",
            method="POST",
            body={"email": "alice@acme.ai", "password": "Password123!"},
        )
        self.assertEqual(s_in, 200)
        self.assertEqual(login_data["workspace"]["name"], "Alice Labs")
        new_cookie = hdrs_in.get("set-cookie", "").split(";", 1)[0]
        s_me2, _, _ = http_json(f"{self.base_url}/api/auth/me", cookie=new_cookie)
        self.assertEqual(s_me2, 200)

    def test_04_strict_multi_tenant_workspace_isolation(self) -> None:
        cookie_a, _ = self._signup("tenantA@acme.ai", "PassA1234!", "Tenant A")
        cookie_b, _ = self._signup("tenantB@beta.ai", "PassB1234!", "Tenant B")

        # Tenant A creates an agent & webhook & sends a proxy request
        agent_a = self._create_agent(cookie_a, name="A-Secret-Agent", cache_ttl_sec=300)
        s_wh, _, wh_a = http_json(
            f"{self.base_url}/api/webhooks",
            method="POST",
            body={"name": "A-Hook", "provider": "generic", "url": f"http://127.0.0.1:{self.wh_port}/a"},
            cookie=cookie_a,
        )
        self.assertEqual(s_wh, 201)
        http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers={"Authorization": f"Bearer {agent_a['api_key']}"},
            body={"model": "gpt-4o", "temperature": 0.0, "messages": [{"role": "user", "content": "Tenant A secret"}]},
        )

        # Tenant B MUST see ZERO of Tenant A's agents, logs, webhooks, alerts, or spend
        _, _, b_agents = http_json(f"{self.base_url}/api/agents", cookie=cookie_b)
        _, _, b_logs = http_json(f"{self.base_url}/api/logs", cookie=cookie_b)
        _, _, b_whs = http_json(f"{self.base_url}/api/webhooks", cookie=cookie_b)
        _, _, b_ov = http_json(f"{self.base_url}/api/overview", cookie=cookie_b)
        self.assertEqual(len(b_agents["agents"]), 0)
        self.assertEqual(len(b_logs["logs"]), 0)
        self.assertEqual(len(b_whs["webhooks"]), 0)
        self.assertEqual(b_ov["total_requests"], 0)
        self.assertEqual(b_ov["total_spend_usd"], 0.0)

        # Tenant B CANNOT edit or revoke Tenant A's agent, or delete Tenant A's webhook -> 404
        s_patch, _, _ = http_json(
            f"{self.base_url}/api/agents/{agent_a['id']}",
            method="PATCH",
            body={"daily_budget_usd": 9999.0},
            cookie=cookie_b,
        )
        self.assertEqual(s_patch, 404)

        s_rev, _, _ = http_json(
            f"{self.base_url}/api/agents/{agent_a['id']}/revoke",
            method="POST",
            cookie=cookie_b,
        )
        self.assertEqual(s_rev, 404)

        s_del_wh, _, _ = http_json(
            f"{self.base_url}/api/webhooks/{wh_a['webhook']['id']}",
            method="DELETE",
            cookie=cookie_b,
        )
        self.assertEqual(s_del_wh, 404)

        # Tenant A's agent is still active & untouched
        _, _, a_agents = http_json(f"{self.base_url}/api/agents", cookie=cookie_a)
        self.assertEqual(len(a_agents["agents"]), 1)
        self.assertEqual(a_agents["agents"][0]["status"], "active")
        self.assertAlmostEqual(a_agents["agents"][0]["daily_budget_usd"], 10.0)

    def test_05_encrypted_byok_upstream_roundtrip_and_masking(self) -> None:
        cookie, signup_data = self._signup("byok@acme.ai", "ByokPass123!", "BYOK Corp")
        ws_id = signup_data["workspace"]["id"]

        raw_upstream_key = "sk-byok-workspace-live-7788"
        st, _, saved = http_json(
            f"{self.base_url}/api/workspace/upstream",
            method="PUT",
            body={
                "upstream_url": f"http://127.0.0.1:{self.upstream_port}/v1",
                "upstream_api_key": raw_upstream_key,
            },
            cookie=cookie,
        )
        self.assertEqual(st, 200)
        self.assertTrue(saved["has_upstream_api_key"])
        self.assertEqual(saved["upstream_api_key_masked"], "sk-...7788")
        self.assertNotIn(raw_upstream_key, json.dumps(saved))

        # GET also returns ONLY masked key
        st_get, _, fetched = http_json(f"{self.base_url}/api/workspace/upstream", cookie=cookie)
        self.assertEqual(st_get, 200)
        self.assertEqual(fetched["upstream_api_key_masked"], "sk-...7788")
        self.assertNotIn(raw_upstream_key, json.dumps(fetched))

        # Raw key is encrypted in SQLite (enc:v1:...)
        conn = sqlite3.connect(self.db_path)
        enc_val = conn.execute(
            "SELECT upstream_api_key_enc FROM workspace_settings WHERE workspace_id = ?", (ws_id,)
        ).fetchone()[0]
        conn.close()
        self.assertTrue(enc_val.startswith("enc:v1:"))
        self.assertNotIn(raw_upstream_key, enc_val)

        # Proxy forwards using decrypted workspace BYOK key!
        agent = self._create_agent(cookie, name="BYOK-Agent")
        s_call, _, _ = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers={"Authorization": f"Bearer {agent['api_key']}"},
            body={"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Hello BYOK"}]},
        )
        self.assertEqual(s_call, 200)
        self.assertEqual(MockUpstreamHandler.last_auth, f"Bearer {raw_upstream_key}")

    def test_06_sha256_key_storage_and_revocation(self) -> None:
        cookie, _ = self._signup("keys@acme.ai")
        agent = self._create_agent(cookie, name="Key-Security-Agent")
        raw_key = agent["api_key"]
        self.assertTrue(raw_key.startswith("as_live_"))

        conn = sqlite3.connect(self.db_path)
        rows = conn.execute("SELECT key_hash, key_prefix FROM agent_keys WHERE id = ?", (agent["id"],)).fetchall()
        conn.close()
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0][0], raw_key)
        self.assertEqual(len(rows[0][0]), 64)

        status, _, _ = http_json(
            f"{self.base_url}/api/agents/{agent['id']}/revoke", method="POST", cookie=cookie
        )
        self.assertEqual(status, 200)

        status, _, err = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers={"Authorization": f"Bearer {raw_key}"},
            body={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        )
        self.assertEqual(status, 401)
        self.assertEqual(err["error"]["code"], "key_revoked")

    def test_07_proxy_forwarding_models_and_streaming(self) -> None:
        cookie, _ = self._signup("stream@acme.ai")
        agent = self._create_agent(cookie, name="Forward-Agent")
        auth = {"Authorization": f"Bearer {agent['api_key']}"}

        status, _, models = http_json(f"{self.base_url}/v1/models", headers=auth)
        self.assertEqual(status, 200)
        self.assertEqual(models["object"], "list")

        status, hdrs, data = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.7, "messages": [{"role": "user", "content": "Hello"}]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("x-agentshield-cache"), "BYPASS")
        self.assertIn("Mock answer #1", data["choices"][0]["message"]["content"])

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

    def test_08_hard_budget_kill_switch(self) -> None:
        cookie, _ = self._signup("budget@acme.ai")
        http_json(
            f"{self.base_url}/api/webhooks",
            method="POST",
            body={"name": "Budget-Hook", "provider": "generic", "url": f"http://127.0.0.1:{self.wh_port}/hook"},
            cookie=cookie,
        )
        agent = self._create_agent(cookie, name="Capped-Agent", daily_budget_usd=0.005, monthly_budget_usd=10.0)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}

        s1, _, _ = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.8, "messages": [{"role": "user", "content": "Call 1"}]},
        )
        self.assertEqual(s1, 200)

        s2, hdrs2, err2 = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "gpt-4o", "temperature": 0.8, "messages": [{"role": "user", "content": "Call 2"}]},
        )
        self.assertEqual(s2, 429)
        self.assertEqual(err2["error"]["code"], "budget_exceeded")
        self.assertEqual(hdrs2.get("x-agentshield-block-reason"), "budget_exceeded")
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        time.sleep(0.25)
        self.assertTrue(
            any(w["payload"].get("event_type") == "budget_exceeded" for w in MockWebhookAndPolarHandler.received_webhooks)
        )

    def test_09_runaway_loop_circuit_breaker_and_webhook(self) -> None:
        cookie, _ = self._signup("loop@acme.ai")
        http_json(
            f"{self.base_url}/api/webhooks",
            method="POST",
            body={"name": "Slack-Loop-Alert", "provider": "slack", "url": f"http://127.0.0.1:{self.wh_port}/slack"},
            cookie=cookie,
        )
        agent = self._create_agent(cookie, name="Loopy-Agent", loop_window_sec=60, loop_max_repeats=3)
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

    def test_10_response_cache_hit_and_usd_savings(self) -> None:
        cookie, _ = self._signup("cache@acme.ai")
        agent = self._create_agent(cookie, name="Cache-Agent", cache_ttl_sec=300, loop_max_repeats=10)
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        body = {
            "model": "gpt-4o",
            "temperature": 0.0,
            "messages": [{"role": "user", "content": "What is 2+2?"}],
        }

        s1, h1, d1 = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        self.assertEqual(s1, 200)
        self.assertEqual(h1.get("x-agentshield-cache"), "MISS")

        s2, h2, d2 = http_json(f"{self.base_url}/v1/chat/completions", method="POST", headers=auth, body=body)
        self.assertEqual(s2, 200)
        self.assertEqual(h2.get("x-agentshield-cache"), "HIT")
        self.assertEqual(h2.get("x-agentshield-cost-usd"), "0.00000000")
        self.assertAlmostEqual(float(h2.get("x-agentshield-saved-usd", "0")), 0.0125, places=6)
        self.assertEqual(d1["choices"][0]["message"]["content"], d2["choices"][0]["message"]["content"])
        self.assertEqual(MockUpstreamHandler.call_count, 1)

        _, _, ov = http_json(f"{self.base_url}/api/overview", cookie=cookie)
        self.assertEqual(ov["cache_hits"], 1)
        self.assertAlmostEqual(ov["cache_hit_rate_pct"], 50.0, places=1)
        self.assertAlmostEqual(ov["total_saved_usd"], 0.0125, places=6)

    def test_11_multi_provider_webhooks_dispatch(self) -> None:
        cookie, _ = self._signup("wh@acme.ai")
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
                cookie=cookie,
            )
            self.assertEqual(s, 201)

        s, _, res = http_json(f"{self.base_url}/api/webhooks/test", method="POST", cookie=cookie)
        self.assertEqual(s, 200)
        self.assertEqual(res["dispatched"], 4)
        by_path = {w["path"]: w["payload"] for w in MockWebhookAndPolarHandler.received_webhooks}
        self.assertIn("blocks", by_path["/slack"])
        self.assertIn("embeds", by_path["/discord"])
        self.assertEqual(by_path["/telegram"]["chat_id"], "-100999")
        self.assertEqual(by_path["/generic"]["service"], "agentshield-proxy")

    def test_12_polar_license_gating_per_workspace(self) -> None:
        cookie_a, _ = self._signup("pro@acme.ai", ws_name="Pro Workspace")
        cookie_b, _ = self._signup("free@beta.ai", ws_name="Free Workspace")

        # Free tier allows 2 active agents
        self._create_agent(cookie_a, name="Agent-1")
        self._create_agent(cookie_a, name="Agent-2")

        s3, _, err3 = http_json(
            f"{self.base_url}/api/agents", method="POST", body={"name": "Agent-3"}, cookie=cookie_a
        )
        self.assertEqual(s3, 403)
        self.assertEqual(err3["code"], "plan_limit_reached")

        # Invalid license rejected
        s_bad, _, _ = http_json(
            f"{self.base_url}/api/license/activate",
            method="POST",
            body={"license_key": "INVALID-KEY"},
            cookie=cookie_a,
        )
        self.assertEqual(s_bad, 400)

        # Valid Polar.sh license upgrades ONLY Workspace A
        s_ok, _, lic = http_json(
            f"{self.base_url}/api/license/activate",
            method="POST",
            body={"license_key": "polar_as_PRO-VALID-KEY"},
            cookie=cookie_a,
        )
        self.assertEqual(s_ok, 200)
        self.assertTrue(lic["ok"])
        self.assertEqual(lic["limits"]["plan_tier"], "pro")
        self.assertEqual(lic["limits"]["max_agents"], 25)

        # Workspace A can now create Agent-3
        agent3 = self._create_agent(cookie_a, name="Agent-3")
        self.assertEqual(agent3["name"], "Agent-3")

        # Workspace B is STILL on free tier (2 agents max)
        _, _, lic_b = http_json(f"{self.base_url}/api/license", cookie=cookie_b)
        self.assertEqual(lic_b["plan_tier"], "free")
        self.assertEqual(lic_b["max_agents"], 2)

    def test_13_landing_page_vs_app_and_healthz(self) -> None:
        s, _, health = http_json(f"{self.base_url}/healthz")
        self.assertEqual(s, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["version"], "2.0.0")

        # GET / -> SaaS Landing Page
        with urllib.request.urlopen(f"{self.base_url}/", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            landing = resp.read().decode("utf-8")
        self.assertIn("Stop Runaway AI Agent Loops Before They Burn $500 Overnight", landing)
        self.assertIn("Start Free (1,000 calls/mo)", landing)
        self.assertIn("https://agentshield.iafri.com/v1", landing)
        self.assertIn("polar_cl_Rr44vvpq52AYilSqfWlcxtrHspFGT2oC2tIQi0dHKOk", landing)
        self.assertIn("polar_cl_eDx4V7bdSfwWVKLacgp38cXT9fXsQkokLzrSm3MLLnT", landing)

        # GET /app -> Authenticated Dashboard App
        with urllib.request.urlopen(f"{self.base_url}/app", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            app_html = resp.read().decode("utf-8")
        self.assertIn("Encrypted BYOK Upstream Provider", app_html)
        self.assertIn("Create Account", app_html)
        self.assertIn("polar_cl_Rr44vvpq52AYilSqfWlcxtrHspFGT2oC2tIQi0dHKOk", app_html)

    def test_14_rate_limit_and_mock_sandbox(self) -> None:
        cookie, _ = self._signup("rpm@acme.ai")
        agent = self._create_agent(
            cookie,
            name="ZeroKey-Mock-RPM",
            max_req_per_min=2,
            loop_max_repeats=10,
            upstream_url="mock://local",
        )
        auth = {"Authorization": f"Bearer {agent['api_key']}"}
        for i in range(2):
            st, _, data = http_json(
                f"{self.base_url}/v1/chat/completions",
                method="POST",
                headers=auth,
                body={"model": "deepseek-v3", "temperature": 0.9, "messages": [{"role": "user", "content": f"msg {i}"}]},
            )
            self.assertEqual(st, 200)
            self.assertIn("[AgentShield Mock deepseek-v3]", data["choices"][0]["message"]["content"])
        self.assertEqual(MockUpstreamHandler.call_count, 0)

        st3, hdrs3, err3 = http_json(
            f"{self.base_url}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={"model": "deepseek-v3", "temperature": 0.9, "messages": [{"role": "user", "content": "msg 2"}]},
        )
        self.assertEqual(st3, 429)
        self.assertEqual(err3["error"]["code"], "rate_limit_exceeded")
        self.assertEqual(hdrs3.get("x-agentshield-block-reason"), "rate_limit_exceeded")


if __name__ == "__main__":
    unittest.main(verbosity=2)
