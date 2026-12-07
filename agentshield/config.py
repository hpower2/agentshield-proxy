"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Settings:
    host: str = "0.0.0.0"
    port: int = 8787
    db_path: str = "agentshield.db"
    openai_upstream_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    admin_api_key: str = ""
    polar_organization_id: str = ""
    polar_api_base: str = "https://api.polar.sh"
    polar_checkout_pro_url: str = "https://polar.sh/agentshield/pro"
    polar_checkout_scale_url: str = "https://polar.sh/agentshield/scale"
    upstream_timeout_sec: float = 90.0
    webhook_timeout_sec: float = 8.0
    free_tier_max_agents: int = 3
    pro_tier_max_agents: int = 25
    scale_tier_max_agents: int = 10000
    enable_mock_upstream: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host=os.environ.get("AGENTSHIELD_HOST", os.environ.get("HOST", "0.0.0.0")),
            port=int(os.environ.get("AGENTSHIELD_PORT", os.environ.get("PORT", "8787"))),
            db_path=os.environ.get("AGENTSHIELD_DB_PATH", "agentshield.db"),
            openai_upstream_url=os.environ.get(
                "OPENAI_UPSTREAM_URL", "https://api.openai.com/v1"
            ).rstrip("/"),
            openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
            admin_api_key=os.environ.get("ADMIN_API_KEY", ""),
            polar_organization_id=os.environ.get("POLAR_ORGANIZATION_ID", ""),
            polar_api_base=os.environ.get("POLAR_API_BASE", "https://api.polar.sh").rstrip("/"),
            polar_checkout_pro_url=os.environ.get(
                "POLAR_CHECKOUT_PRO_URL", "https://polar.sh/agentshield/pro"
            ),
            polar_checkout_scale_url=os.environ.get(
                "POLAR_CHECKOUT_SCALE_URL", "https://polar.sh/agentshield/scale"
            ),
            upstream_timeout_sec=float(os.environ.get("UPSTREAM_TIMEOUT_SEC", "90")),
            webhook_timeout_sec=float(os.environ.get("WEBHOOK_TIMEOUT_SEC", "8")),
            free_tier_max_agents=int(os.environ.get("FREE_TIER_MAX_AGENTS", "3")),
            pro_tier_max_agents=int(os.environ.get("PRO_TIER_MAX_AGENTS", "25")),
            scale_tier_max_agents=int(os.environ.get("SCALE_TIER_MAX_AGENTS", "10000")),
            enable_mock_upstream=os.environ.get("AGENTSHIELD_MOCK_UPSTREAM", "").lower()
            in ("1", "true", "yes"),
        )
