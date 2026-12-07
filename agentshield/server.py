"""HTTP server & routing for AgentShield Proxy v2.0 (Multi-Tenant SaaS + OpenAI-compatible proxy)."""

from __future__ import annotations

import json
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple

from . import __version__
from . import logging_util as log
from .auth import (
    build_clear_session_cookie,
    build_session_cookie,
    extract_session_token,
    is_valid_email,
)
from .config import Settings
from .dashboard import render_app_html
from .db import Database
from .guard import GuardEngine
from .landing import render_landing_html
from .polar import PolarLicenseManager
from .pricing import calculate_cost_usd, estimate_prompt_tokens, list_pricing_table
from .proxy import UpstreamClient, UpstreamError
from .webhooks import WebhookDispatcher


class AgentShieldApp:
    """Container holding all shared services for the ThreadingHTTPServer."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = Database(settings.db_path, master_key=settings.master_key)
        self.guard = GuardEngine(self.db)
        self.webhooks = WebhookDispatcher(self.db, timeout_sec=settings.webhook_timeout_sec)
        self.polar = PolarLicenseManager(self.db, settings)
        self.upstream = UpstreamClient(settings, db=self.db)
        self.landing_html = render_landing_html(settings).encode("utf-8")
        self.app_html = render_app_html(settings).encode("utf-8")

    def close(self) -> None:
        self.db.close()


class AgentShieldHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: Tuple[str, int], app: AgentShieldApp) -> None:
        self.app = app
        super().__init__(server_address, AgentShieldHandler)


class AgentShieldHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass

    @property
    def app(self) -> AgentShieldApp:
        return self.server.app  # type: ignore[attr-defined]

    def _is_https_request(self) -> bool:
        proto = self.headers.get("X-Forwarded-Proto", "").strip().lower()
        return self.app.settings.secure_cookies or proto == "https"

    # ------------------------------------------------------------------
    # HTTP Verb Dispatch
    # ------------------------------------------------------------------
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/":
            self._send_html(200, self.app.landing_html)
            return

        if path == "/app":
            self._send_html(200, self.app.app_html)
            return

        if path == "/dashboard":
            self.send_response(302)
            self.send_header("Location", "/app")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if path == "/healthz":
            self._send_json(200, {"status": "ok", "version": __version__})
            return

        if path == "/v1/models":
            self._handle_v1_models()
            return

        if path == "/api/auth/me":
            ctx = self._resolve_session()
            if not ctx:
                self._send_json(401, {"authenticated": False, "error": "Not authenticated"})
                return
            self._send_json(
                200,
                {
                    "authenticated": True,
                    "user": ctx["user"],
                    "workspace": ctx["workspace"],
                },
            )
            return

        if path == "/api/pricing":
            self._send_json(200, {"models": list_pricing_table()})
            return

        if path.startswith("/api/"):
            ctx = self._require_session()
            if not ctx:
                return
            ws_id = ctx["workspace_id"]
            if path == "/api/overview":
                self._send_json(200, self.app.db.get_overview_stats(ws_id))
            elif path == "/api/agents":
                self._send_json(200, {"agents": self.app.db.list_agents(ws_id)})
            elif path == "/api/logs":
                limit = int(qs.get("limit", ["50"])[0])
                self._send_json(200, {"logs": self.app.db.get_recent_logs(ws_id, limit=limit)})
            elif path == "/api/alerts":
                limit = int(qs.get("limit", ["50"])[0])
                self._send_json(200, {"alerts": self.app.db.get_recent_alerts(ws_id, limit=limit)})
            elif path == "/api/webhooks":
                self._send_json(200, {"webhooks": self.app.db.list_webhooks(ws_id)})
            elif path == "/api/license":
                self._send_json(200, self.app.polar.get_plan_limits(ws_id))
            elif path == "/api/workspace/upstream":
                self._send_json(200, self.app.db.get_workspace_upstream_public(ws_id))
            else:
                self._send_json(404, {"error": "Not found"})
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/v1/chat/completions":
            self._handle_v1_chat_completions()
            return

        if path == "/api/auth/signup":
            self._handle_signup()
            return

        if path == "/api/auth/login":
            self._handle_login()
            return

        if path == "/api/auth/logout":
            self._handle_logout()
            return

        if path.startswith("/api/"):
            ctx = self._require_session()
            if not ctx:
                return
            ws_id = ctx["workspace_id"]

            if path == "/api/agents":
                self._handle_create_agent(ws_id)
            elif path.startswith("/api/agents/") and path.endswith("/revoke"):
                agent_id = path[len("/api/agents/") : -len("/revoke")].strip("/")
                updated = self.app.db.revoke_agent(ws_id, agent_id)
                if not updated:
                    self._send_json(404, {"error": "Agent not found"})
                else:
                    log.info("Agent key revoked", workspace_id=ws_id, agent_id=agent_id, name=updated["name"])
                    self._send_json(200, {"agent": updated})
            elif path == "/api/webhooks":
                self._handle_create_webhook(ws_id)
            elif path == "/api/webhooks/test":
                res = self.app.webhooks.emit_alert(
                    workspace_id=ws_id,
                    agent_id="system",
                    agent_name="AgentShield System",
                    event_type="test_alert",
                    severity="warning",
                    message="Test alert from AgentShield Proxy dashboard.",
                    metadata={"version": __version__, "workspace_id": ws_id},
                    sync=True,
                )
                self._send_json(200, res)
            elif path == "/api/license/activate":
                body = self._read_json_body()
                if body is None:
                    return
                res = self.app.polar.validate_and_activate(ws_id, str(body.get("license_key", "")))
                status = 200 if res.get("ok") else 400
                self._send_json(status, res)
            else:
                self._send_json(404, {"error": "Not found"})
            return

        self._send_json(404, {"error": "Not found"})

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/workspace/upstream":
            ctx = self._require_session()
            if not ctx:
                return
            ws_id = ctx["workspace_id"]
            body = self._read_json_body()
            if body is None:
                return

            upstream_url = body.get("upstream_url")
            if upstream_url is not None:
                u = str(upstream_url).strip()
                if u and not u.startswith(("http://", "https://", "mock://")):
                    self._send_json(
                        400,
                        {"error": "upstream_url must start with https://, http://, or mock://"},
                    )
                    return

            updated = self.app.db.update_workspace_upstream(
                workspace_id=ws_id,
                upstream_url=upstream_url,
                upstream_api_key=body.get("upstream_api_key"),
                clear_api_key=bool(body.get("clear_api_key", False)),
            )
            log.info(
                "Workspace BYOK upstream updated",
                workspace_id=ws_id,
                upstream_url=updated["upstream_url"] or "(default)",
                has_key=updated["has_upstream_api_key"],
            )
            self._send_json(200, updated)
            return

        self._send_json(404, {"error": "Not found"})

    def do_PATCH(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/agents/"):
            ctx = self._require_session()
            if not ctx:
                return
            ws_id = ctx["workspace_id"]
            agent_id = path[len("/api/agents/") :].strip("/")
            body = self._read_json_body()
            if body is None:
                return
            updated = self.app.db.update_agent(ws_id, agent_id, body)
            if not updated:
                self._send_json(404, {"error": "Agent not found"})
                return
            log.info("Agent guardrails updated", workspace_id=ws_id, agent_id=agent_id)
            self._send_json(200, {"agent": updated})
            return
        self._send_json(404, {"error": "Not found"})

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/webhooks/"):
            ctx = self._require_session()
            if not ctx:
                return
            ws_id = ctx["workspace_id"]
            wh_id = path[len("/api/webhooks/") :].strip("/")
            ok = self.app.db.delete_webhook(ws_id, wh_id)
            self._send_json(200 if ok else 404, {"deleted": ok})
            return
        self._send_json(404, {"error": "Not found"})

    # ------------------------------------------------------------------
    # Multi-Tenant Auth Handlers (/api/auth/*)
    # ------------------------------------------------------------------
    def _resolve_session(self) -> Optional[Dict[str, Any]]:
        token = extract_session_token(self.headers.get("Cookie", ""))
        if not token:
            token = self.headers.get("X-Session-Token", "").strip() or None
        if not token:
            return None
        return self.app.db.get_session_context(token)

    def _require_session(self) -> Optional[Dict[str, Any]]:
        ctx = self._resolve_session()
        if not ctx:
            self._send_json(401, {"error": "Authentication required. Please sign in at /app."})
            return None
        return ctx

    def _handle_signup(self) -> None:
        body = self._read_json_body()
        if body is None:
            return
        email = str(body.get("email", "")).strip()
        password = str(body.get("password", ""))
        workspace_name = str(body.get("workspace_name", "")).strip()

        if not is_valid_email(email):
            self._send_json(400, {"error": "Please enter a valid email address."})
            return
        if len(password) < 8:
            self._send_json(400, {"error": "Password must be at least 8 characters."})
            return

        result, err = self.app.db.signup_user(email, password, workspace_name)
        if err or not result:
            self._send_json(409, {"error": err or "Could not create account."})
            return

        cookie = build_session_cookie(result["session_token"], secure=self._is_https_request())
        log.info(
            "User signed up",
            user_id=result["user"]["id"],
            workspace_id=result["workspace"]["id"],
        )
        self._send_json(
            201,
            {
                "authenticated": True,
                "user": result["user"],
                "workspace": result["workspace"],
            },
            extra_headers={"Set-Cookie": cookie},
        )

    def _handle_login(self) -> None:
        body = self._read_json_body()
        if body is None:
            return
        email = str(body.get("email", "")).strip()
        password = str(body.get("password", ""))
        if not email or not password:
            self._send_json(400, {"error": "Email and password are required."})
            return

        result, err = self.app.db.login_user(email, password)
        if err or not result:
            self._send_json(401, {"error": err or "Invalid email or password."})
            return

        cookie = build_session_cookie(result["session_token"], secure=self._is_https_request())
        log.info(
            "User logged in",
            user_id=result["user"]["id"],
            workspace_id=result["workspace"]["id"],
        )
        self._send_json(
            200,
            {
                "authenticated": True,
                "user": result["user"],
                "workspace": result["workspace"],
            },
            extra_headers={"Set-Cookie": cookie},
        )

    def _handle_logout(self) -> None:
        token = extract_session_token(self.headers.get("Cookie", ""))
        if token:
            self.app.db.delete_session(token)
        cookie = build_clear_session_cookie(secure=self._is_https_request())
        self._send_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie})

    # ------------------------------------------------------------------
    # Proxy Endpoints (/v1/*)
    # ------------------------------------------------------------------
    def _authenticate_agent(self) -> Optional[Dict[str, Any]]:
        auth = self.headers.get("Authorization", "")
        raw_key = ""
        if auth.lower().startswith("bearer "):
            raw_key = auth[7:].strip()
        elif self.headers.get("X-API-Key"):
            raw_key = self.headers.get("X-API-Key", "").strip()

        if not raw_key:
            self._send_openai_error(
                401, "Missing AgentShield API key in Authorization header.", "invalid_api_key"
            )
            return None

        agent = self.app.db.get_agent_by_raw_key(raw_key)
        if not agent:
            self._send_openai_error(401, "Invalid AgentShield API key.", "invalid_api_key")
            return None
        if agent.get("status") != "active":
            self._send_openai_error(401, "AgentShield API key has been revoked.", "key_revoked")
            return None
        return agent

    def _handle_v1_models(self) -> None:
        agent = self._authenticate_agent()
        if not agent:
            return
        try:
            data = self.app.upstream.list_models(agent)
            self._send_json(200, data)
        except UpstreamError as e:
            self.send_response(e.status_code)
            self._send_cors_headers()
            self.send_header("Content-Type", e.content_type)
            self.send_header("Content-Length", str(len(e.body)))
            self.end_headers()
            self.wfile.write(e.body)
        except Exception as exc:  # noqa: BLE001
            self._send_openai_error(502, f"Upstream error: {exc}", "upstream_error")

    def _handle_v1_chat_completions(self) -> None:
        t0 = time.monotonic()
        agent = self._authenticate_agent()
        if not agent:
            return
        ws_id = agent.get("workspace_id", "")

        payload = self._read_json_body()
        if payload is None:
            return

        model = str(payload.get("model", "")).strip()
        if not model:
            self._send_openai_error(400, "Missing required field: 'model'.", "invalid_request_error")
            return

        # Resolve workspace monthly call quota
        plan = self.app.polar.get_plan_limits(ws_id)
        monthly_call_limit = int(plan.get("max_calls_mo", 0))

        # 1. Guardrails evaluation (Plan Quota, Budget Cap, Rate Limit, Loop Kill-Switch)
        guard = self.app.guard.evaluate_request(
            agent, model, payload, monthly_call_limit=monthly_call_limit
        )
        if not guard.allowed:
            latency_ms = int((time.monotonic() - t0) * 1000)
            self.app.db.log_request(
                workspace_id=ws_id,
                agent_id=agent["id"],
                agent_name=agent["name"],
                model=model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                saved_usd=0.0,
                cache_status="BYPASS",
                status_code=guard.http_status,
                blocked_reason=guard.code,
                latency_ms=latency_ms,
                prompt_hash=guard.prompt_hash,
            )
            log.warn(
                "Request blocked by guardrail",
                workspace_id=ws_id,
                agent=agent["name"],
                model=model,
                reason=guard.code,
            )
            if guard.code in ("runaway_loop_detected", "budget_exceeded"):
                severity = "critical" if guard.code == "runaway_loop_detected" else "warning"
                self.app.webhooks.emit_alert(
                    workspace_id=ws_id,
                    agent_id=agent["id"],
                    agent_name=agent["name"],
                    event_type=guard.code,
                    severity=severity,
                    message=guard.message,
                    metadata={"model": model, "prompt_hash": guard.prompt_hash[:16]},
                    sync=False,
                )
            self._send_openai_error(
                guard.http_status,
                guard.message,
                guard.code,
                extra_headers={"X-AgentShield-Block-Reason": guard.code},
            )
            return

        # 2. Automatic Response Cache check (workspace-isolated)
        if guard.cacheable:
            cached = self.app.db.get_cached_response(ws_id, guard.cache_key)
            if cached is not None:
                latency_ms = int((time.monotonic() - t0) * 1000)
                saved = float(cached["original_cost_usd"])
                self.app.db.log_request(
                    workspace_id=ws_id,
                    agent_id=agent["id"],
                    agent_name=agent["name"],
                    model=model,
                    prompt_tokens=cached["prompt_tokens"],
                    completion_tokens=cached["completion_tokens"],
                    cost_usd=0.0,
                    saved_usd=saved,
                    cache_status="HIT",
                    status_code=200,
                    blocked_reason="",
                    latency_ms=latency_ms,
                    prompt_hash=guard.prompt_hash,
                )
                log.info(
                    "Proxy cache HIT",
                    workspace_id=ws_id,
                    agent=agent["name"],
                    model=model,
                    saved_usd=f"{saved:.6f}",
                    latency_ms=latency_ms,
                )
                self._send_json(
                    200,
                    cached["response"],
                    extra_headers={
                        "X-AgentShield-Cache": "HIT",
                        "X-AgentShield-Cost-USD": "0.00000000",
                        "X-AgentShield-Saved-USD": f"{saved:.8f}",
                    },
                )
                return

        # 3. Streaming upstream forward
        if payload.get("stream"):
            self._handle_streaming_completion(ws_id, agent, model, payload, guard.prompt_hash, t0)
            return

        # 4. Non-streaming upstream forward
        try:
            resp_obj = self.app.upstream.chat_completions(agent, payload)
        except UpstreamError as e:
            latency_ms = int((time.monotonic() - t0) * 1000)
            self.app.db.log_request(
                workspace_id=ws_id,
                agent_id=agent["id"],
                agent_name=agent["name"],
                model=model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                saved_usd=0.0,
                cache_status="BYPASS",
                status_code=e.status_code,
                blocked_reason="upstream_error",
                latency_ms=latency_ms,
                prompt_hash=guard.prompt_hash,
            )
            self.send_response(e.status_code)
            self._send_cors_headers()
            self.send_header("Content-Type", e.content_type)
            self.send_header("Content-Length", str(len(e.body)))
            self.end_headers()
            self.wfile.write(e.body)
            return
        except Exception as exc:  # noqa: BLE001
            self._send_openai_error(502, f"Upstream connection error: {exc}", "upstream_error")
            return

        usage = resp_obj.get("usage") or {}
        p_tok = int(usage.get("prompt_tokens") or estimate_prompt_tokens(payload.get("messages")))
        c_tok = int(usage.get("completion_tokens") or 0)
        if c_tok == 0:
            choices = resp_obj.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                c_tok = max(1, len(str(msg.get("content", ""))) // 4)

        cost_usd = calculate_cost_usd(model, p_tok, c_tok)
        cache_label = "MISS" if guard.cacheable else "BYPASS"
        if guard.cacheable:
            self.app.db.set_cached_response(
                workspace_id=ws_id,
                cache_key=guard.cache_key,
                agent_id=agent["id"],
                model=model,
                response_obj=resp_obj,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                original_cost_usd=cost_usd,
                ttl_sec=int(agent["cache_ttl_sec"]),
            )

        latency_ms = int((time.monotonic() - t0) * 1000)
        self.app.db.log_request(
            workspace_id=ws_id,
            agent_id=agent["id"],
            agent_name=agent["name"],
            model=model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            cost_usd=cost_usd,
            saved_usd=0.0,
            cache_status=cache_label,
            status_code=200,
            blocked_reason="",
            latency_ms=latency_ms,
            prompt_hash=guard.prompt_hash,
        )
        log.info(
            "Proxy completion forwarded",
            workspace_id=ws_id,
            agent=agent["name"],
            model=model,
            tokens=f"{p_tok}+{c_tok}",
            cost_usd=f"{cost_usd:.6f}",
            cache=cache_label,
            latency_ms=latency_ms,
        )
        self._send_json(
            200,
            resp_obj,
            extra_headers={
                "X-AgentShield-Cache": cache_label,
                "X-AgentShield-Cost-USD": f"{cost_usd:.8f}",
            },
        )

    def _handle_streaming_completion(
        self,
        workspace_id: str,
        agent: Dict[str, Any],
        model: str,
        payload: Dict[str, Any],
        prompt_hash: str,
        t0: float,
    ) -> None:
        try:
            status, content_type, stream_iter = self.app.upstream.chat_completions_stream(
                agent, payload
            )
        except UpstreamError as e:
            self.send_response(e.status_code)
            self._send_cors_headers()
            self.send_header("Content-Type", e.content_type)
            self.send_header("Content-Length", str(len(e.body)))
            self.end_headers()
            self.wfile.write(e.body)
            return
        except Exception as exc:  # noqa: BLE001
            self._send_openai_error(502, f"Upstream stream error: {exc}", "upstream_error")
            return

        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-AgentShield-Cache", "BYPASS")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        p_tok = estimate_prompt_tokens(payload.get("messages"))
        c_tok = 0
        chunk_chars = 0
        for raw_line in stream_iter:
            try:
                self.wfile.write(raw_line)
                self.wfile.flush()
            except BrokenPipeError:
                break
            text = raw_line.decode("utf-8", errors="ignore").strip()
            if text.startswith("data:") and text != "data: [DONE]":
                try:
                    obj = json.loads(text[5:].strip())
                    if isinstance(obj.get("usage"), dict):
                        p_tok = int(obj["usage"].get("prompt_tokens") or p_tok)
                        c_tok = int(obj["usage"].get("completion_tokens") or c_tok)
                    else:
                        choices = obj.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            delta = choices[0].get("delta") or {}
                            chunk_chars += len(str(delta.get("content", "")))
                except Exception:  # noqa: BLE001
                    pass

        if c_tok == 0:
            c_tok = max(1, chunk_chars // 4)
        cost_usd = calculate_cost_usd(model, p_tok, c_tok)
        latency_ms = int((time.monotonic() - t0) * 1000)
        self.app.db.log_request(
            workspace_id=workspace_id,
            agent_id=agent["id"],
            agent_name=agent["name"],
            model=model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            cost_usd=cost_usd,
            saved_usd=0.0,
            cache_status="BYPASS",
            status_code=status,
            blocked_reason="",
            latency_ms=latency_ms,
            prompt_hash=prompt_hash,
        )

    # ------------------------------------------------------------------
    # Workspace API Helpers (/api/*)
    # ------------------------------------------------------------------
    def _handle_create_agent(self, workspace_id: str) -> None:
        allowed, reason = self.app.polar.can_create_agent(workspace_id)
        if not allowed:
            self._send_json(403, {"error": reason, "code": "plan_limit_reached"})
            return
        body = self._read_json_body()
        if body is None:
            return
        agent = self.app.db.create_agent_key(
            workspace_id=workspace_id,
            name=str(body.get("name", "Agent")),
            daily_budget_usd=float(body.get("daily_budget_usd", 10.0)),
            monthly_budget_usd=float(body.get("monthly_budget_usd", 100.0)),
            max_req_per_min=int(body.get("max_req_per_min", 60)),
            loop_window_sec=int(body.get("loop_window_sec", 60)),
            loop_max_repeats=int(body.get("loop_max_repeats", 4)),
            cache_ttl_sec=int(body.get("cache_ttl_sec", 300)),
            upstream_url=str(body.get("upstream_url", "")),
            upstream_api_key=str(body.get("upstream_api_key", "")),
        )
        log.info("Created new agent key", workspace_id=workspace_id, agent_id=agent["id"], name=agent["name"])
        self._send_json(201, {"agent": agent})

    def _handle_create_webhook(self, workspace_id: str) -> None:
        body = self._read_json_body()
        if body is None:
            return
        url = str(body.get("url", "")).strip()
        if not url.startswith(("http://", "https://")):
            self._send_json(400, {"error": "Webhook url must start with http:// or https://"})
            return
        wh = self.app.db.create_webhook(
            workspace_id=workspace_id,
            name=str(body.get("name", "Webhook")),
            provider=str(body.get("provider", "generic")),
            url=url,
            telegram_chat_id=str(body.get("telegram_chat_id", "")),
            events=str(body.get("events", "*")),
        )
        log.info("Registered webhook", workspace_id=workspace_id, id=wh["id"], provider=wh["provider"])
        self._send_json(201, {"webhook": wh})

    # ------------------------------------------------------------------
    # Response & Body Helpers
    # ------------------------------------------------------------------
    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                self._send_json(400, {"error": "JSON body must be an object"})
                return None
            return obj
        except Exception:  # noqa: BLE001
            self._send_json(400, {"error": "Invalid JSON body"})
            return None

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Authorization, Content-Type, X-API-Key, X-Session-Token",
        )

    def _send_html(self, status_code: int, body: bytes) -> None:
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(
        self,
        status_code: int,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_openai_error(
        self,
        status_code: int,
        message: str,
        code: str,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self._send_json(
            status_code,
            {
                "error": {
                    "message": message,
                    "type": "agentshield_error",
                    "code": code,
                }
            },
            extra_headers=extra_headers,
        )


def create_server(settings: Optional[Settings] = None) -> Tuple[AgentShieldHTTPServer, AgentShieldApp]:
    cfg = settings or Settings.from_env()
    app = AgentShieldApp(cfg)
    srv = AgentShieldHTTPServer((cfg.host, cfg.port), app)
    return srv, app
