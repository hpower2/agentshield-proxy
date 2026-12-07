"""Polar.sh license-key validation and per-workspace SaaS tier gating."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict

from . import logging_util as log
from .config import Settings
from .db import Database


def mask_license_key(key: str) -> str:
    k = key.strip()
    if len(k) <= 8:
        return "****"
    return f"{k[:4]}...{k[-4:]}"


class PolarLicenseManager:
    """Validates Polar.sh license keys and enforces per-workspace plan limits."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def get_plan_limits(self, workspace_id: str) -> Dict[str, Any]:
        state = self.db.get_license_state(workspace_id)
        tier = state.get("plan_tier", "free")
        if tier == "scale":
            max_agents = self.settings.scale_tier_max_agents
            max_calls_mo = self.settings.scale_tier_max_calls_mo
            price = "$199/mo"
        elif tier == "pro":
            max_agents = self.settings.pro_tier_max_agents
            max_calls_mo = self.settings.pro_tier_max_calls_mo
            price = "$49/mo"
        else:
            max_agents = self.settings.free_tier_max_agents
            max_calls_mo = self.settings.free_tier_max_calls_mo
            price = "$0/mo (Free)"

        return {
            "workspace_id": workspace_id,
            "plan_tier": tier,
            "price_label": price,
            "status": state.get("status", "free"),
            "max_agents": max_agents,
            "active_agents": self.db.count_active_agents(workspace_id),
            "max_calls_mo": max_calls_mo,
            "calls_this_month": self.db.count_workspace_monthly_calls(workspace_id),
            "license_key_masked": state.get("license_key_masked", ""),
            "customer_email": state.get("customer_email", ""),
            "polar_configured": bool(self.settings.polar_organization_id),
            "checkout_pro_url": self.settings.polar_pro_checkout_url,
            "checkout_scale_url": self.settings.polar_scale_checkout_url,
        }

    def can_create_agent(self, workspace_id: str) -> tuple[bool, str]:
        limits = self.get_plan_limits(workspace_id)
        if limits["active_agents"] >= limits["max_agents"]:
            return (
                False,
                f"Plan limit reached ({limits['active_agents']}/{limits['max_agents']} active agents on {limits['plan_tier'].upper()} tier). Upgrade via Polar.sh to unlock more agents.",
            )
        return True, ""

    def validate_and_activate(self, workspace_id: str, license_key: str) -> Dict[str, Any]:
        """Validate license key against Polar.sh Customer Portal API for a workspace."""
        key = (license_key or "").strip()
        if not key:
            return {"ok": False, "error": "License key is required."}

        org_id = self.settings.polar_organization_id
        if not org_id:
            return {
                "ok": False,
                "error": "POLAR_ORGANIZATION_ID is not configured on the server.",
            }

        url = f"{self.settings.polar_api_base}/v1/customer-portal/license-keys/validate"
        body = json.dumps(
            {
                "key": key,
                "organization_id": org_id,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "AgentShield-Proxy/2.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass
            finally:
                e.close()
            log.warn("Polar license validation failed", status=e.code, body=err_body[:200])
            return {
                "ok": False,
                "error": f"Polar.sh rejected license key (HTTP {e.code}).",
            }
        except Exception as exc:  # noqa: BLE001
            log.error("Polar API connection error", error=str(exc))
            return {"ok": False, "error": f"Failed to reach Polar.sh API: {exc}"}

        status = str(data.get("status", "granted")).lower()
        if status not in ("granted", "active"):
            return {"ok": False, "error": f"License key is not active (status: {status})."}

        benefit = data.get("benefit") or {}
        meta_text = json.dumps(benefit).lower() + " " + json.dumps(data.get("metadata", {})).lower()
        tier = "scale" if "scale" in meta_text or "199" in meta_text else "pro"

        customer = data.get("customer") or {}
        email = str(customer.get("email", ""))
        expires_at = str(data.get("expires_at") or "")

        saved = self.db.save_license_state(
            workspace_id=workspace_id,
            license_key_masked=mask_license_key(key),
            plan_tier=tier,
            status="active",
            customer_email=email,
            organization_id=org_id,
            expires_at=expires_at,
        )
        log.info("Polar license activated", workspace_id=workspace_id, tier=tier, email=email or "unknown")
        return {"ok": True, "license": saved, "limits": self.get_plan_limits(workspace_id)}
