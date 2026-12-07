"""SQLite WAL multi-tenant persistence layer for AgentShield Proxy v2.0."""

from __future__ import annotations

import datetime
import hashlib
import json
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .auth import (
    SESSION_TTL_SEC,
    generate_session_token,
    hash_password,
    hash_session_token,
    normalize_email,
    verify_password,
)
from .crypto import CryptoError, decrypt_secret, encrypt_secret, mask_api_key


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
    """Thread-safe SQLite WAL database wrapper with strict workspace_id isolation."""

    def __init__(self, db_path: str, master_key: str = "") -> None:
        self.db_path = db_path
        self._master_key = master_key or secrets.token_hex(32)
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
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);

                CREATE TABLE IF NOT EXISTS workspace_settings (
                    workspace_id TEXT PRIMARY KEY,
                    upstream_url TEXT NOT NULL DEFAULT '',
                    upstream_api_key_enc TEXT NOT NULL DEFAULT '',
                    upstream_api_key_masked TEXT NOT NULL DEFAULT '',
                    plan_tier TEXT NOT NULL DEFAULT 'free',
                    license_status TEXT NOT NULL DEFAULT 'free',
                    license_key_masked TEXT NOT NULL DEFAULT '',
                    customer_email TEXT NOT NULL DEFAULT '',
                    organization_id TEXT NOT NULL DEFAULT '',
                    license_validated_at REAL NOT NULL DEFAULT 0,
                    license_expires_at TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL DEFAULT 0,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS agent_keys (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT '',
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
                    upstream_api_key_masked TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_agent_keys_hash ON agent_keys(key_hash);

                CREATE TABLE IF NOT EXISTS request_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL DEFAULT '',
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

                CREATE TABLE IF NOT EXISTS cache_entries (
                    cache_key TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT '',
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

                CREATE INDEX IF NOT EXISTS idx_cache_expires ON cache_entries(expires_at);

                CREATE TABLE IF NOT EXISTS webhooks (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL DEFAULT '',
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
                    workspace_id TEXT NOT NULL DEFAULT '',
                    agent_id TEXT NOT NULL DEFAULT '',
                    agent_name TEXT NOT NULL DEFAULT '',
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'warning',
                    message TEXT NOT NULL,
                    webhook_delivered INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);
                """
            )
            self._migrate_v1_columns(cur)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_keys_ws ON agent_keys(workspace_id);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_req_logs_ws_time ON request_logs(workspace_id, created_at DESC);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cache_ws ON cache_entries(workspace_id);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_webhooks_ws ON webhooks(workspace_id);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_alerts_ws_time ON alerts(workspace_id, created_at DESC);")
            self._conn.commit()

    def _migrate_v1_columns(self, cur: sqlite3.Cursor) -> None:
        """Safely add v2.0 columns when upgrading an existing v1.0 SQLite DB."""
        migrations = [
            ("agent_keys", "workspace_id", "TEXT NOT NULL DEFAULT ''"),
            ("agent_keys", "upstream_api_key_masked", "TEXT NOT NULL DEFAULT ''"),
            ("request_logs", "workspace_id", "TEXT NOT NULL DEFAULT ''"),
            ("webhooks", "workspace_id", "TEXT NOT NULL DEFAULT ''"),
            ("alerts", "workspace_id", "TEXT NOT NULL DEFAULT ''"),
        ]
        for table, col, col_def in migrations:
            cols = {
                row["name"]
                for row in cur.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if col not in cols:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Users, Workspaces & Sessions (Multi-Tenant Auth)
    # ------------------------------------------------------------------
    def signup_user(
        self, email: str, password: str, workspace_name: str = ""
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Create a new user + default workspace + settings + session token."""
        norm_email = normalize_email(email)
        user_id = "usr_" + secrets.token_hex(6)
        workspace_id = "ws_" + secrets.token_hex(6)
        ws_name = (workspace_name or "").strip() or f"{norm_email.split('@')[0]}'s Workspace"
        pw_hash = hash_password(password)
        raw_token, token_hash = generate_session_token()
        now = time.time()
        expires_at = now + SESSION_TTL_SEC

        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM users WHERE email = ?", (norm_email,)
            ).fetchone()
            if existing:
                return None, "An account with this email already exists."

            self._conn.execute(
                "INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (user_id, norm_email, pw_hash, now),
            )
            self._conn.execute(
                "INSERT INTO workspaces (id, name, owner_user_id, created_at) VALUES (?, ?, ?, ?)",
                (workspace_id, ws_name, user_id, now),
            )
            self._conn.execute(
                """
                INSERT INTO workspace_settings (workspace_id, plan_tier, license_status, updated_at)
                VALUES (?, 'free', 'free', ?)
                """,
                (workspace_id, now),
            )
            self._conn.execute(
                """
                INSERT INTO sessions (token_hash, user_id, workspace_id, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token_hash, user_id, workspace_id, expires_at, now),
            )
            self._conn.commit()

        return (
            {
                "session_token": raw_token,
                "user": {"id": user_id, "email": norm_email, "created_at": now},
                "workspace": {"id": workspace_id, "name": ws_name, "created_at": now},
            },
            None,
        )

    def login_user(
        self, email: str, password: str
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Verify credentials and issue a fresh session token."""
        norm_email = normalize_email(email)
        now = time.time()
        with self._lock:
            user = self._conn.execute(
                "SELECT * FROM users WHERE email = ?", (norm_email,)
            ).fetchone()
            if not user or not verify_password(password, user["password_hash"]):
                return None, "Invalid email or password."

            ws = self._conn.execute(
                "SELECT * FROM workspaces WHERE owner_user_id = ? ORDER BY created_at ASC LIMIT 1",
                (user["id"],),
            ).fetchone()
            if not ws:
                return None, "Workspace not found for user."

            raw_token, token_hash = generate_session_token()
            expires_at = now + SESSION_TTL_SEC
            self._conn.execute(
                """
                INSERT INTO sessions (token_hash, user_id, workspace_id, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token_hash, user["id"], ws["id"], expires_at, now),
            )
            # Prune expired sessions opportunistically
            self._conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            self._conn.commit()

        return (
            {
                "session_token": raw_token,
                "user": {
                    "id": user["id"],
                    "email": user["email"],
                    "created_at": user["created_at"],
                },
                "workspace": {
                    "id": ws["id"],
                    "name": ws["name"],
                    "created_at": ws["created_at"],
                },
            },
            None,
        )

    def get_session_context(self, raw_token: str) -> Optional[Dict[str, Any]]:
        """Resolve a raw session token into {user, workspace, workspace_id}."""
        if not raw_token:
            return None
        token_hash = hash_session_token(raw_token)
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT s.token_hash, s.expires_at,
                       u.id AS user_id, u.email AS user_email, u.created_at AS user_created_at,
                       w.id AS workspace_id, w.name AS workspace_name, w.created_at AS workspace_created_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                JOIN workspaces w ON w.id = s.workspace_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= now:
                self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                self._conn.commit()
                return None
            return {
                "workspace_id": row["workspace_id"],
                "user": {
                    "id": row["user_id"],
                    "email": row["user_email"],
                    "created_at": row["user_created_at"],
                },
                "workspace": {
                    "id": row["workspace_id"],
                    "name": row["workspace_name"],
                    "created_at": row["workspace_created_at"],
                },
            }

    def delete_session(self, raw_token: str) -> None:
        if not raw_token:
            return
        token_hash = hash_session_token(raw_token)
        with self._lock:
            self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Workspace Settings (Encrypted BYOK Upstream + Polar License State)
    # ------------------------------------------------------------------
    def _ensure_workspace_settings(self, workspace_id: str) -> None:
        self._conn.execute(
            """
            INSERT OR IGNORE INTO workspace_settings (workspace_id, plan_tier, license_status, updated_at)
            VALUES (?, 'free', 'free', ?)
            """,
            (workspace_id, time.time()),
        )

    def get_workspace_upstream_public(self, workspace_id: str) -> Dict[str, Any]:
        """Return workspace upstream config with MASKED key only (never raw key)."""
        with self._lock:
            self._ensure_workspace_settings(workspace_id)
            row = self._conn.execute(
                """
                SELECT upstream_url, upstream_api_key_enc, upstream_api_key_masked, updated_at
                FROM workspace_settings
                WHERE workspace_id = ?
                """,
                (workspace_id,),
            ).fetchone()
            url = row["upstream_url"] if row else ""
            has_key = bool(row["upstream_api_key_enc"]) if row else False
            masked = row["upstream_api_key_masked"] if row else ""
            return {
                "workspace_id": workspace_id,
                "upstream_url": url,
                "has_upstream_api_key": has_key,
                "upstream_api_key_masked": masked,
                "is_mock": url.startswith("mock://"),
                "updated_at": row["updated_at"] if row else 0,
            }

    def update_workspace_upstream(
        self,
        workspace_id: str,
        upstream_url: Optional[str] = None,
        upstream_api_key: Optional[str] = None,
        clear_api_key: bool = False,
    ) -> Dict[str, Any]:
        """Encrypt and persist workspace BYOK upstream URL & API key."""
        now = time.time()
        with self._lock:
            self._ensure_workspace_settings(workspace_id)
            sets: List[str] = []
            params: List[Any] = []
            if upstream_url is not None:
                sets.append("upstream_url = ?")
                params.append(str(upstream_url).strip().rstrip("/"))
            if clear_api_key:
                sets.append("upstream_api_key_enc = ?")
                params.append("")
                sets.append("upstream_api_key_masked = ?")
                params.append("")
            elif upstream_api_key is not None and str(upstream_api_key).strip() != "":
                raw = str(upstream_api_key).strip()
                enc = encrypt_secret(raw, self._master_key)
                masked = mask_api_key(raw)
                sets.append("upstream_api_key_enc = ?")
                params.append(enc)
                sets.append("upstream_api_key_masked = ?")
                params.append(masked)

            if sets:
                sets.append("updated_at = ?")
                params.append(now)
                params.append(workspace_id)
                self._conn.execute(
                    f"UPDATE workspace_settings SET {', '.join(sets)} WHERE workspace_id = ?",
                    params,
                )
                self._conn.commit()
        return self.get_workspace_upstream_public(workspace_id)

    def get_workspace_upstream_decrypted(self, workspace_id: str) -> Tuple[str, str]:
        """Internal proxy-only helper returning (upstream_url, decrypted_api_key)."""
        if not workspace_id:
            return "", ""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT upstream_url, upstream_api_key_enc
                FROM workspace_settings
                WHERE workspace_id = ?
                """,
                (workspace_id,),
            ).fetchone()
            if not row:
                return "", ""
            url = row["upstream_url"] or ""
            enc = row["upstream_api_key_enc"] or ""
            if not enc:
                return url, ""
            try:
                return url, decrypt_secret(enc, self._master_key)
            except CryptoError:
                return url, ""

    def get_license_state(self, workspace_id: str) -> Dict[str, Any]:
        with self._lock:
            self._ensure_workspace_settings(workspace_id)
            row = self._conn.execute(
                """
                SELECT workspace_id, plan_tier, license_status AS status,
                       license_key_masked, customer_email, organization_id,
                       license_validated_at AS validated_at,
                       license_expires_at AS expires_at
                FROM workspace_settings
                WHERE workspace_id = ?
                """,
                (workspace_id,),
            ).fetchone()
            return dict(row) if row else {"plan_tier": "free", "status": "free"}

    def save_license_state(
        self,
        workspace_id: str,
        license_key_masked: str,
        plan_tier: str,
        status: str,
        customer_email: str,
        organization_id: str,
        expires_at: str = "",
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._ensure_workspace_settings(workspace_id)
            self._conn.execute(
                """
                UPDATE workspace_settings
                SET license_key_masked = ?,
                    plan_tier = ?,
                    license_status = ?,
                    customer_email = ?,
                    organization_id = ?,
                    license_validated_at = ?,
                    license_expires_at = ?,
                    updated_at = ?
                WHERE workspace_id = ?
                """,
                (
                    license_key_masked,
                    plan_tier,
                    status,
                    customer_email,
                    organization_id,
                    now,
                    expires_at,
                    now,
                    workspace_id,
                ),
            )
            self._conn.commit()
        return self.get_license_state(workspace_id)

    # ------------------------------------------------------------------
    # Agent Keys (Workspace-Isolated)
    # ------------------------------------------------------------------
    def count_active_agents(self, workspace_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM agent_keys WHERE workspace_id = ? AND status = 'active'",
                (workspace_id,),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def count_workspace_monthly_calls(self, workspace_id: str) -> int:
        _, month_start = _utc_period_starts()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM request_logs
                WHERE workspace_id = ? AND created_at >= ?
                """,
                (workspace_id, month_start),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def create_agent_key(
        self,
        workspace_id: str,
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
        clean_up_key = (upstream_api_key or "").strip()
        enc_up_key = encrypt_secret(clean_up_key, self._master_key) if clean_up_key else ""
        masked_up_key = mask_api_key(clean_up_key) if clean_up_key else ""

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO agent_keys (
                    id, workspace_id, name, key_prefix, key_hash, status,
                    daily_budget_usd, monthly_budget_usd, max_req_per_min,
                    loop_window_sec, loop_max_repeats, cache_ttl_sec,
                    upstream_url, upstream_api_key, upstream_api_key_masked,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent_id,
                    workspace_id,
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
                    enc_up_key,
                    masked_up_key,
                    now,
                    now,
                ),
            )
            self._conn.commit()
        record = self.get_agent_by_id(workspace_id, agent_id)
        assert record is not None
        record["api_key"] = raw_key
        return record

    def get_agent_by_raw_key(self, raw_key: str) -> Optional[Dict[str, Any]]:
        """Proxy auth lookup: returns internal agent record including decrypted per-agent upstream key."""
        if not raw_key:
            return None
        key_hash = hash_api_key(raw_key)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_keys WHERE key_hash = ?", (key_hash,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            enc = d.get("upstream_api_key") or ""
            if enc.startswith("enc:v1:"):
                try:
                    d["upstream_api_key"] = decrypt_secret(enc, self._master_key)
                except CryptoError:
                    d["upstream_api_key"] = ""
            return d

    def get_agent_by_id(self, workspace_id: str, agent_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM agent_keys WHERE id = ? AND workspace_id = ?",
                (agent_id, workspace_id),
            ).fetchone()
            if not row:
                return None
            return self._sanitize_agent(dict(row))

    def list_agents(self, workspace_id: str) -> List[Dict[str, Any]]:
        day_start, month_start = _utc_period_starts()
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM agent_keys WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            agents = []
            for r in rows:
                d = self._sanitize_agent(dict(r))
                spend = self.get_agent_spend(workspace_id, d["id"], day_start, month_start)
                d["daily_spend_usd"] = round(spend["daily_spend_usd"], 6)
                d["monthly_spend_usd"] = round(spend["monthly_spend_usd"], 6)
                d["saved_usd"] = round(spend["saved_usd"], 6)
                d["total_requests"] = spend["total_requests"]
                agents.append(d)
            return agents

    def update_agent(
        self, workspace_id: str, agent_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        if not self.get_agent_by_id(workspace_id, agent_id):
            return None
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
        sets: List[str] = []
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
            elif k == "upstream_api_key":
                raw = str(v).strip()
                if raw:
                    sets.append("upstream_api_key = ?")
                    params.append(encrypt_secret(raw, self._master_key))
                    sets.append("upstream_api_key_masked = ?")
                    params.append(mask_api_key(raw))
                else:
                    sets.append("upstream_api_key = ?")
                    params.append("")
                    sets.append("upstream_api_key_masked = ?")
                    params.append("")
                continue
            elif k == "status" and v not in ("active", "revoked"):
                continue
            sets.append(f"{k} = ?")
            params.append(v)

        if not sets:
            return self.get_agent_by_id(workspace_id, agent_id)

        sets.append("updated_at = ?")
        params.append(time.time())
        params.append(agent_id)
        params.append(workspace_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE agent_keys SET {', '.join(sets)} WHERE id = ? AND workspace_id = ?",
                params,
            )
            self._conn.commit()
        return self.get_agent_by_id(workspace_id, agent_id)

    def revoke_agent(self, workspace_id: str, agent_id: str) -> Optional[Dict[str, Any]]:
        return self.update_agent(workspace_id, agent_id, {"status": "revoked"})

    def _sanitize_agent(self, row: Dict[str, Any]) -> Dict[str, Any]:
        row.pop("key_hash", None)
        has_custom_key = bool(row.pop("upstream_api_key", ""))
        row["has_custom_upstream_key"] = has_custom_key
        return row

    # ------------------------------------------------------------------
    # Spend & Request Logging (Workspace-Isolated)
    # ------------------------------------------------------------------
    def get_agent_spend(
        self,
        workspace_id: str,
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
                WHERE workspace_id = ? AND agent_id = ? AND created_at >= ?
                """,
                (workspace_id, agent_id, day_start),
            ).fetchone()
            monthly_row = self._conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS spend,
                       COALESCE(SUM(saved_usd), 0.0) AS saved,
                       COUNT(*) AS cnt
                FROM request_logs
                WHERE workspace_id = ? AND agent_id = ? AND created_at >= ?
                """,
                (workspace_id, agent_id, month_start),
            ).fetchone()
            return {
                "daily_spend_usd": float(daily_row["spend"]),
                "monthly_spend_usd": float(monthly_row["spend"]),
                "saved_usd": float(monthly_row["saved"]),
                "total_requests": int(monthly_row["cnt"]),
            }

    def log_request(
        self,
        workspace_id: str,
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
                    workspace_id, agent_id, agent_name, model, prompt_tokens, completion_tokens,
                    cost_usd, saved_usd, cache_status, status_code, blocked_reason,
                    latency_ms, prompt_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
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

    def get_recent_logs(self, workspace_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM request_logs
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, max(1, min(500, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Response Cache (Workspace-Isolated)
    # ------------------------------------------------------------------
    def get_cached_response(self, workspace_id: str, cache_key: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cache_entries WHERE cache_key = ? AND workspace_id = ?",
                (cache_key, workspace_id),
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= now:
                self._conn.execute(
                    "DELETE FROM cache_entries WHERE cache_key = ? AND workspace_id = ?",
                    (cache_key, workspace_id),
                )
                self._conn.commit()
                return None
            self._conn.execute(
                "UPDATE cache_entries SET hit_count = hit_count + 1 WHERE cache_key = ? AND workspace_id = ?",
                (cache_key, workspace_id),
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
        workspace_id: str,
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
                INSERT INTO cache_entries (
                    cache_key, workspace_id, agent_id, model, response_json,
                    prompt_tokens, completion_tokens, original_cost_usd,
                    expires_at, hit_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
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
                    workspace_id,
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
            self._conn.execute(
                "DELETE FROM cache_entries WHERE expires_at <= ?", (now,)
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Webhooks & Alerts (Workspace-Isolated)
    # ------------------------------------------------------------------
    def create_webhook(
        self,
        workspace_id: str,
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
                INSERT INTO webhooks (id, workspace_id, name, provider, url, telegram_chat_id, events, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    wh_id,
                    workspace_id,
                    name.strip() or f"{prov}-webhook",
                    prov,
                    url.strip(),
                    telegram_chat_id.strip(),
                    events.strip() or "*",
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM webhooks WHERE id = ? AND workspace_id = ?",
                (wh_id, workspace_id),
            ).fetchone()
            return dict(row)

    def list_webhooks(self, workspace_id: str, enabled_only: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            sql = "SELECT * FROM webhooks WHERE workspace_id = ?"
            if enabled_only:
                sql += " AND enabled = 1"
            sql += " ORDER BY created_at DESC"
            rows = self._conn.execute(sql, (workspace_id,)).fetchall()
            return [dict(r) for r in rows]

    def delete_webhook(self, workspace_id: str, wh_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM webhooks WHERE id = ? AND workspace_id = ?",
                (wh_id, workspace_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def record_alert(
        self,
        workspace_id: str,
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
                INSERT INTO alerts (workspace_id, agent_id, agent_name, event_type, severity, message, webhook_delivered, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (workspace_id, agent_id, agent_name, event_type, severity, message, int(webhook_delivered), now),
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

    def get_recent_alerts(self, workspace_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM alerts WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, max(1, min(200, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Dashboard KPIs & Overview (Workspace-Isolated)
    # ------------------------------------------------------------------
    def get_overview_stats(self, workspace_id: str) -> Dict[str, Any]:
        day_start, month_start = _utc_period_starts()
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
                WHERE workspace_id = ?
                """,
                (workspace_id,),
            ).fetchone()
            today = self._conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS spend_today,
                       COUNT(*) AS reqs_today
                FROM request_logs
                WHERE workspace_id = ? AND created_at >= ?
                """,
                (workspace_id, day_start),
            ).fetchone()
            month = self._conn.execute(
                """
                SELECT COUNT(*) AS reqs_month
                FROM request_logs
                WHERE workspace_id = ? AND created_at >= ?
                """,
                (workspace_id, month_start),
            ).fetchone()
            active_agents = self.count_active_agents(workspace_id)
            cache_entries = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM cache_entries WHERE workspace_id = ? AND expires_at > ?",
                (workspace_id, time.time()),
            ).fetchone()["cnt"]

            cache_hits = int(totals["cache_hits"] or 0)
            cacheable = int(totals["cacheable_requests"] or 0)
            hit_rate = round((cache_hits / cacheable) * 100.0, 2) if cacheable > 0 else 0.0

            return {
                "workspace_id": workspace_id,
                "total_spend_usd": round(float(totals["total_spend_usd"] or 0.0), 6),
                "spend_today_usd": round(float(today["spend_today"] or 0.0), 6),
                "total_saved_usd": round(float(totals["total_saved_usd"] or 0.0), 6),
                "total_requests": int(totals["total_requests"] or 0),
                "requests_today": int(today["reqs_today"] or 0),
                "requests_this_month": int(month["reqs_month"] or 0),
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
