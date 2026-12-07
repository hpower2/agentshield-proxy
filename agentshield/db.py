"""SQLite WAL persistence layer for AgentShield Proxy."""

from __future__ import annotations

import datetime
import hashlib
import json
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple


def hash_api_key(raw_key: str) -> str:
    """Return SHA-256 hex digest of an AgentShield API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> Tuple[str, str, str]:
    """Generate a new `as_live_...` API key, returning (raw_key, key_prefix, key_hash)."""
    token = secrets.token_urlsafe(32).replace("-", "").replace("_", "")[:36]
    raw_key = f"as_live_{token}"
    key_prefix = raw_key[:16] + "..."
    return raw_key, key_prefix, hash_api_key(raw_key)


class Database:
    """Thread-safe SQLite WAL database wrapper."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_keys (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    key_prefix TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'active',
                    daily_budget_usd REAL NOT NULL DEFAULT 10.0,
                    monthly_budget_usd REAL NOT NULL DEFAULT 100.0,
                    max_req_per_min INTEGER NOT NULL DEFAULT 60,
                    loop_window_sec INTEGER NOT NULL DEFAULT 60,
                    loop_max_repeats INTEGER NOT NULL DEFAULT 4,
                    cache_ttl_sec INTEGER NOT NULL DEFAULT 300,
                    upstream_url TEXT NOT NULL DEFAULT '',
                    upstream_api_key TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_agent_keys_hash ON agent_keys(key_hash);

                CREATE TABLE IF NOT EXISTS request_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    cost_usd REAL NOT NULL DEFAULT 0.0,
                    saved_usd REAL NOT NULL DEFAULT 0.0,
                    cache_status TEXT NOT NULL DEFAULT 'MISS',
                    status_code INTEGER NOT NULL DEFAULT 200,
                    blocked_reason TEXT NOT NULL DEFAULT '',
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    prompt_hash TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_req_logs_agent_time ON request_logs(agent_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_req_logs_created ON request_logs(created_at DESC);

                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    model TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    original_cost_usd REAL NOT NULL DEFAULT 0.0,
                    expires_at REAL NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cache_expires ON response_cache(expires_at);

                CREATE TABLE IF NOT EXISTS webhooks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    provider TEXT NOT NULL DEFAULT 'generic',
                    url TEXT NOT NULL,
                    telegram_chat_id TEXT NOT NULL DEFAULT '',
                    events TEXT NOT NULL DEFAULT '*',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_id TEXT NOT NULL DEFAULT '',
                    agent_name TEXT NOT NULL DEFAULT '',
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'warning',
                    message TEXT NOT NULL,
                    webhook_delivered INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);

                CREATE TABLE IF NOT EXISTS license_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    license_key_masked TEXT NOT NULL DEFAULT '',
                    plan_tier TEXT NOT NULL DEFAULT 'free',
                    status TEXT NOT NULL DEFAULT 'free',
                    customer_email TEXT NOT NULL DEFAULT '',
                    organization_id TEXT NOT NULL DEFAULT '',
                    validated_at REAL NOT NULL DEFAULT 0,
                    expires_at TEXT NOT NULL DEFAULT ''
                );

                INSERT OR IGNORE INTO license_state (id, plan_tier, status)
                VALUES (1, 'free', 'free');
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Agent Keys
    # ------------------------------------------------------------------
    def count_active_agents(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM agent_keys WHERE status = 'active'"
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def create_agent_key(
        self,
        name: str,
        daily_budget_usd: float = 10.0,
        monthly_budget_usd: float = 100.0,
        max_req_per_min: int = 60,
        loop_window_sec: int = 60,
        loop_max_repeats: int = 4,
        cache_ttl_sec: int = 300,
        upstream_url: str = "",
        upstream_api_key: str = "",
    ) -> Dict[str, Any]:
        raw_key, key_prefix, key_hash = generate_api_key()
        agent_id = "ag_" + secrets.token_hex(6)
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO agent_keys (
                    id, name, key_prefix, key_hash, status,
                    daily_budget_usd, monthly_budget_usd, max_req_per_min,
                    loop_window_sec, loop_max_repeats, cache_ttl_sec,
                    upstream_url, upstream_api_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent_id,
                    name.strip() or "Unnamed Agent",
                    key_prefix,
                    key_hash,
                    float(daily_budget_usd),
                    float(monthly_budget_usd),
                    max(1, int(max_req_per_min)),
                    max(1, int(loop_window_sec)),
                    max(2, int(loop_max_repeats)),
                    max(0, int(cache_ttl_sec)),
                    upstream_url.strip().rstrip("/"),
                    upstream_api_key.strip(),
                    now,
                    now,
                ),
            )
            self._conn.commit()
        record = self.get_agent_by_id(agent_id)
        assert record is not None
        record["api_key"] = raw_key
        return record

    def get_agent_by_raw_key(self, raw_key: str) -> Optional[Dict[str, Any]]:
        if not raw_key:
            return None
        key_hash = hash_api_key(raw_key)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_keys WHERE key_hash = ?", (key_hash,)
            ).fetchone()
            return dict(row) if row else None

    def get_agent_by_id(self, agent_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_keys WHERE id = ?", (agent_id,)
            ).fetchone()
            if not row:
                return None
            return self._sanitize_agent(dict(row))

    def list_agents(self) -> List[Dict[str, Any]]:
        day_start, month_start = _utc_period_starts()
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM agent_keys ORDER BY created_at DESC"
            ).fetchall()
            agents = []
            for r in rows:
                d = self._sanitize_agent(dict(r))
                spend = self.get_agent_spend(d["id"], day_start, month_start)
                d["daily_spend_usd"] = round(spend["daily_spend_usd"], 6)
                d["monthly_spend_usd"] = round(spend["monthly_spend_usd"], 6)
                d["saved_usd"] = round(spend["saved_usd"], 6)
                d["total_requests"] = spend["total_requests"]
                agents.append(d)
            return agents

    def update_agent(self, agent_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "name",
            "status",
            "daily_budget_usd",
            "monthly_budget_usd",
            "max_req_per_min",
            "loop_window_sec",
            "loop_max_repeats",
            "cache_ttl_sec",
            "upstream_url",
            "upstream_api_key",
        }
        sets = []
        params: List[Any] = []
        for k, v in updates.items():
            if k not in allowed:
                continue
            if k in ("daily_budget_usd", "monthly_budget_usd"):
                v = max(0.0, float(v))
            elif k in ("max_req_per_min", "loop_window_sec"):
                v = max(1, int(v))
            elif k == "loop_max_repeats":
                v = max(2, int(v))
            elif k == "cache_ttl_sec":
                v = max(0, int(v))
            elif k == "upstream_url":
                v = str(v).strip().rstrip("/")
            elif k == "status" and v not in ("active", "revoked"):
                continue
            sets.append(f"{k} = ?")
            params.append(v)
        if not sets:
            return self.get_agent_by_id(agent_id)
        sets.append("updated_at = ?")
        params.append(time.time())
        params.append(agent_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE agent_keys SET {', '.join(sets)} WHERE id = ?", params
            )
            self._conn.commit()
        return self.get_agent_by_id(agent_id)

    def revoke_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        return self.update_agent(agent_id, {"status": "revoked"})

    def _sanitize_agent(self, row: Dict[str, Any]) -> Dict[str, Any]:
        row.pop("key_hash", None)
        has_custom_key = bool(row.pop("upstream_api_key", ""))
        row["has_custom_upstream_key"] = has_custom_key
        return row

    # ------------------------------------------------------------------
    # Spend & Request Logging
    # ------------------------------------------------------------------
    def get_agent_spend(
        self,
        agent_id: str,
        day_start: Optional[float] = None,
        month_start: Optional[float] = None,
    ) -> Dict[str, Any]:
        if day_start is None or month_start is None:
            day_start, month_start = _utc_period_starts()
        with self._lock:
            daily_row = self._conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS spend
                FROM request_logs
                WHERE agent_id = ? AND created_at >= ?
                """,
                (agent_id, day_start),
            ).fetchone()
            monthly_row = self._conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS spend,
                       COALESCE(SUM(saved_usd), 0.0) AS saved,
                       COUNT(*) AS cnt
                FROM request_logs
                WHERE agent_id = ? AND created_at >= ?
                """,
                (agent_id, month_start),
            ).fetchone()
            return {
                "daily_spend_usd": float(daily_row["spend"]),
                "monthly_spend_usd": float(monthly_row["spend"]),
                "saved_usd": float(monthly_row["saved"]),
                "total_requests": int(monthly_row["cnt"]),
            }

    def log_request(
        self,
        agent_id: str,
        agent_name: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        saved_usd: float,
        cache_status: str,
        status_code: int,
        blocked_reason: str,
        latency_ms: int,
        prompt_hash: str = "",
    ) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO request_logs (
                    agent_id, agent_name, model, prompt_tokens, completion_tokens,
                    cost_usd, saved_usd, cache_status, status_code, blocked_reason,
                    latency_ms, prompt_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent_id,
                    agent_name,
                    model,
                    int(prompt_tokens),
                    int(completion_tokens),
                    float(cost_usd),
                    float(saved_usd),
                    cache_status,
                    int(status_code),
                    blocked_reason,
                    int(latency_ms),
                    prompt_hash,
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_recent_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM request_logs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, min(500, int(limit))),),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Response Cache
    # ------------------------------------------------------------------
    def get_cached_response(self, cache_key: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM response_cache WHERE cache_key = ?", (cache_key,)
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= now:
                self._conn.execute(
                    "DELETE FROM response_cache WHERE cache_key = ?", (cache_key,)
                )
                self._conn.commit()
                return None
            self._conn.execute(
                "UPDATE response_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
                (cache_key,),
            )
            self._conn.commit()
            return {
                "response": json.loads(row["response_json"]),
                "prompt_tokens": int(row["prompt_tokens"]),
                "completion_tokens": int(row["completion_tokens"]),
                "original_cost_usd": float(row["original_cost_usd"]),
            }

    def set_cached_response(
        self,
        cache_key: str,
        agent_id: str,
        model: str,
        response_obj: Dict[str, Any],
        prompt_tokens: int,
        completion_tokens: int,
        original_cost_usd: float,
        ttl_sec: int,
    ) -> None:
        if ttl_sec <= 0:
            return
        now = time.time()
        expires_at = now + ttl_sec
        payload = json.dumps(response_obj, separators=(",", ":"))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO response_cache (
                    cache_key, agent_id, model, response_json,
                    prompt_tokens, completion_tokens, original_cost_usd,
                    expires_at, hit_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    response_json = excluded.response_json,
                    prompt_tokens = excluded.prompt_tokens,
                    completion_tokens = excluded.completion_tokens,
                    original_cost_usd = excluded.original_cost_usd,
                    expires_at = excluded.expires_at,
                    created_at = excluded.created_at
                """,
                (
                    cache_key,
                    agent_id,
                    model,
                    payload,
                    int(prompt_tokens),
                    int(completion_tokens),
                    float(original_cost_usd),
                    expires_at,
                    now,
                ),
            )
            # Prune expired entries opportunistically
            self._conn.execute(
                "DELETE FROM response_cache WHERE expires_at <= ?", (now,)
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Webhooks & Alerts
    # ------------------------------------------------------------------
    def create_webhook(
        self,
        name: str,
        provider: str,
        url: str,
        telegram_chat_id: str = "",
        events: str = "*",
    ) -> Dict[str, Any]:
        wh_id = "wh_" + secrets.token_hex(6)
        now = time.time()
        prov = provider.strip().lower()
        if prov not in ("slack", "discord", "telegram", "generic"):
            prov = "generic"
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO webhooks (id, name, provider, url, telegram_chat_id, events, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (wh_id, name.strip() or f"{prov}-webhook", prov, url.strip(), telegram_chat_id.strip(), events.strip() or "*", now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM webhooks WHERE id = ?", (wh_id,)
            ).fetchone()
            return dict(row)

    def list_webhooks(self, enabled_only: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            sql = "SELECT * FROM webhooks"
            if enabled_only:
                sql += " WHERE enabled = 1"
            sql += " ORDER BY created_at DESC"
            rows = self._conn.execute(sql).fetchall()
            return [dict(r) for r in rows]

    def delete_webhook(self, wh_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM webhooks WHERE id = ?", (wh_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def record_alert(
        self,
        agent_id: str,
        agent_name: str,
        event_type: str,
        severity: str,
        message: str,
        webhook_delivered: int = 0,
    ) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO alerts (agent_id, agent_name, event_type, severity, message, webhook_delivered, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (agent_id, agent_name, event_type, severity, message, int(webhook_delivered), now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def mark_alert_delivered(self, alert_id: int, count: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE alerts SET webhook_delivered = ? WHERE id = ?",
                (int(count), int(alert_id)),
            )
            self._conn.commit()

    def get_recent_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # License State (Polar.sh)
    # ------------------------------------------------------------------
    def get_license_state(self) -> Dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM license_state WHERE id = 1"
            ).fetchone()
            return dict(row) if row else {"plan_tier": "free", "status": "free"}

    def save_license_state(
        self,
        license_key_masked: str,
        plan_tier: str,
        status: str,
        customer_email: str,
        organization_id: str,
        expires_at: str = "",
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                UPDATE license_state
                SET license_key_masked = ?,
                    plan_tier = ?,
                    status = ?,
                    customer_email = ?,
                    organization_id = ?,
                    validated_at = ?,
                    expires_at = ?
                WHERE id = 1
                """,
                (
                    license_key_masked,
                    plan_tier,
                    status,
                    customer_email,
                    organization_id,
                    now,
                    expires_at,
                ),
            )
            self._conn.commit()
        return self.get_license_state()

    # ------------------------------------------------------------------
    # Dashboard KPIs & Overview
    # ------------------------------------------------------------------
    def get_overview_stats(self) -> Dict[str, Any]:
        day_start, _ = _utc_period_starts()
        with self._lock:
            totals = self._conn.execute(
                """
                SELECT
                    COALESCE(SUM(cost_usd), 0.0) AS total_spend_usd,
                    COALESCE(SUM(saved_usd), 0.0) AS total_saved_usd,
                    COUNT(*) AS total_requests,
                    SUM(CASE WHEN cache_status = 'HIT' THEN 1 ELSE 0 END) AS cache_hits,
                    SUM(CASE WHEN cache_status IN ('HIT', 'MISS') THEN 1 ELSE 0 END) AS cacheable_requests,
                    SUM(CASE WHEN blocked_reason = 'runaway_loop_detected' THEN 1 ELSE 0 END) AS blocked_loops,
                    SUM(CASE WHEN blocked_reason = 'budget_exceeded' THEN 1 ELSE 0 END) AS blocked_budget,
                    SUM(CASE WHEN blocked_reason = 'rate_limit_exceeded' THEN 1 ELSE 0 END) AS blocked_rate
                FROM request_logs
                """
            ).fetchone()
            today = self._conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS spend_today,
                       COUNT(*) AS reqs_today
                FROM request_logs
                WHERE created_at >= ?
                """,
                (day_start,),
            ).fetchone()
            active_agents = self.count_active_agents()
            cache_entries = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM response_cache WHERE expires_at > ?",
                (time.time(),),
            ).fetchone()["cnt"]

            cache_hits = int(totals["cache_hits"] or 0)
            cacheable = int(totals["cacheable_requests"] or 0)
            hit_rate = round((cache_hits / cacheable) * 100.0, 2) if cacheable > 0 else 0.0

            return {
                "total_spend_usd": round(float(totals["total_spend_usd"] or 0.0), 6),
                "spend_today_usd": round(float(today["spend_today"] or 0.0), 6),
                "total_saved_usd": round(float(totals["total_saved_usd"] or 0.0), 6),
                "total_requests": int(totals["total_requests"] or 0),
                "requests_today": int(today["reqs_today"] or 0),
                "cache_hits": cache_hits,
                "cache_hit_rate_pct": hit_rate,
                "cache_entries": int(cache_entries or 0),
                "blocked_loops": int(totals["blocked_loops"] or 0),
                "blocked_budget": int(totals["blocked_budget"] or 0),
                "blocked_rate": int(totals["blocked_rate"] or 0),
                "active_agents": active_agents,
            }


def _utc_period_starts() -> Tuple[float, float]:
    now = datetime.datetime.now(datetime.timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    return day_start, month_start
