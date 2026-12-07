"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field


@dataclass
class Settings:
    host: str = "0.0.0.0"
    port: int = 8787
    db_path: str = "agentshield.db"
    master_key: str = field(default_factory=lambda: secrets.token_hex(32))
    openai_upstream_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    admin_api_key: str = ""
    polar_organization_id: str = ""
    polar_api_base: str = "https://api.polar.sh"
    polar_pro_checkout_url: str = "https://buy.polar.sh/polar_cl_Rr44vvpq52AYilSqfWlcxtrHspFGT2oC2tIQi0dHKOk"
    polar_scale_checkout_url: str = "https://buy.polar.sh/polar_cl_eDx4V7bdSfwWVKLacgp38cXT9fXsQkokLzrSm3MLLnT"
    upstream_timeout_sec: float = 90.0
    webhook_timeout_sec: float = 8.0
    free_tier_max_agents: int = 2
    pro_tier_max_agents: int = 25
    scale_tier_max_agents: int = 10000
    free_tier_max_calls_mo: int = 1000
    pro_tier_max_calls_mo: int = 100000
    scale_tier_max_calls_mo: int = 0  # 0 = unlimited
    enable_mock_upstream: bool = False
    public_base_url: str = "https://agentshield.iafri.com"
    secure_cookies: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        master_key = os.environ.get("AGENTSHIELD_MASTER_KEY", "").strip()
        if not master_key:
            key_file = os.environ.get("AGENTSHIELD_MASTER_KEY_FILE", "").strip()
            if key_file and os.path.exists(key_file):
                with open(key_file, "r", encoding="utf-8") as fh:
                    master_key = fh.read().strip()
        if not master_key:
            master_key = secrets.token_hex(32)

        pro_url = (
            os.environ.get("POLAR_PRO_CHECKOUT_URL")
            or os.environ.get("POLAR_CHECKOUT_PRO_URL")
            or "https://buy.polar.sh/polar_cl_Rr44vvpq52AYilSqfWlcxtrHspFGT2oC2tIQi0dHKOk"
        )
        scale_url = (
            os.environ.get("POLAR_SCALE_CHECKOUT_URL")
            or os.environ.get("POLAR_CHECKOUT_SCALE_URL")
            or "https://buy.polar.sh/polar_cl_eDx4V7bdSfwWVKLacgp38cXT9fXsQkokLzrSm3MLLnT"
        )

        return cls(
            host=os.environ.get("AGENTSHIELD_HOST", os.environ.get("HOST", "0.0.0.0")),
            port=int(os.environ.get("AGENTSHIELD_PORT", os.environ.get("PORT", "8787"))),
            db_path=os.environ.get("AGENTSHIELD_DB_PATH", "agentshield.db"),
            master_key=master_key,
            openai_upstream_url=os.environ.get(
                "OPENAI_UPSTREAM_URL", "https://api.openai.com/v1"
            ).rstrip("/"),
            openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
            admin_api_key=os.environ.get("ADMIN_API_KEY", ""),
            polar_organization_id=os.environ.get("POLAR_ORGANIZATION_ID", ""),
            polar_api_base=os.environ.get("POLAR_API_BASE", "https://api.polar.sh").rstrip("/"),
            polar_pro_checkout_url=pro_url,
            polar_scale_checkout_url=scale_url,
            upstream_timeout_sec=float(os.environ.get("UPSTREAM_TIMEOUT_SEC", "90")),
            webhook_timeout_sec=float(os.environ.get("WEBHOOK_TIMEOUT_SEC", "8")),
            free_tier_max_agents=int(os.environ.get("FREE_TIER_MAX_AGENTS", "2")),
            pro_tier_max_agents=int(os.environ.get("PRO_TIER_MAX_AGENTS", "25")),
            scale_tier_max_agents=int(os.environ.get("SCALE_TIER_MAX_AGENTS", "10000")),
            free_tier_max_calls_mo=int(os.environ.get("FREE_TIER_MAX_CALLS_MO", "1000")),
            pro_tier_max_calls_mo=int(os.environ.get("PRO_TIER_MAX_CALLS_MO", "100000")),
            scale_tier_max_calls_mo=int(os.environ.get("SCALE_TIER_MAX_CALLS_MO", "0")),
            enable_mock_upstream=os.environ.get("AGENTSHIELD_MOCK_UPSTREAM", "").lower()
            in ("1", "true", "yes"),
            public_base_url=os.environ.get(
                "AGENTSHIELD_PUBLIC_URL", "https://agentshield.iafri.com"
            ).rstrip("/"),
            secure_cookies=os.environ.get("AGENTSHIELD_SECURE_COOKIES", "").lower()
            in ("1", "true", "yes"),
        )
