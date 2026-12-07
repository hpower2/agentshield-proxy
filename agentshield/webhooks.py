"""Real webhook alerting for Slack, Discord, Telegram, and Generic JSON endpoints (workspace-isolated)."""

from __future__ import annotations

import datetime
import json
import threading
import urllib.error
import urllib.request
from typing import Any, Dict, List

from . import logging_util as log
from .db import Database


def build_webhook_payload(
    provider: str,
    event_type: str,
    severity: str,
    agent_name: str,
    message: str,
    metadata: Dict[str, Any],
    telegram_chat_id: str = "",
) -> Dict[str, Any]:
    """Format an alert payload tailored to Slack, Discord, Telegram, or Generic JSON."""
    ts_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    emoji = "🚨" if severity == "critical" else "⚠️"
    title = f"{emoji} AgentShield Alert: {event_type}"

    if provider == "slack":
        return {
            "text": f"*{title}*\nAgent: `{agent_name}`\n{message}",
            "blocks": [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": title},
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Agent:*\n{agent_name}"},
                        {"type": "mrkdwn", "text": f"*Severity:*\n{severity.upper()}"},
                    ],
                },
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": message},
                },
            ],
        }

    if provider == "discord":
        color = 0xEF4444 if severity == "critical" else 0xF59E0B
        return {
            "username": "AgentShield Proxy",
            "embeds": [
                {
                    "title": title,
                    "description": message,
                    "color": color,
                    "fields": [
                        {"name": "Agent", "value": agent_name, "inline": True},
                        {"name": "Event", "value": event_type, "inline": True},
                    ],
                    "timestamp": ts_iso,
                }
            ],
        }

    if provider == "telegram":
        return {
            "chat_id": telegram_chat_id,
            "text": f"{title}\nAgent: {agent_name}\n{message}",
            "parse_mode": "HTML",
        }

    return {
        "service": "agentshield-proxy",
        "event_type": event_type,
        "severity": severity,
        "agent_name": agent_name,
        "message": message,
        "metadata": metadata,
        "timestamp": ts_iso,
    }


class WebhookDispatcher:
    """Delivers real HTTP POST webhooks strictly scoped to a workspace."""

    def __init__(self, db: Database, timeout_sec: float = 8.0) -> None:
        self.db = db
        self.timeout_sec = timeout_sec

    def emit_alert(
        self,
        workspace_id: str,
        agent_id: str,
        agent_name: str,
        event_type: str,
        severity: str,
        message: str,
        metadata: Dict[str, Any] | None = None,
        sync: bool = False,
    ) -> Dict[str, Any]:
        """Persist alert in DB and dispatch to matching enabled webhooks in that workspace."""
        meta = metadata or {}
        alert_id = self.db.record_alert(
            workspace_id=workspace_id,
            agent_id=agent_id,
            agent_name=agent_name,
            event_type=event_type,
            severity=severity,
            message=message,
            webhook_delivered=0,
        )
        webhooks = self.db.list_webhooks(workspace_id, enabled_only=True)
        matching = [w for w in webhooks if self._matches_event(w["events"], event_type)]

        if not matching:
            return {"alert_id": alert_id, "dispatched": 0, "results": []}

        if sync:
            results = self._deliver_all(
                alert_id, matching, event_type, severity, agent_name, message, meta
            )
            ok_count = sum(1 for r in results if r["ok"])
            return {"alert_id": alert_id, "dispatched": ok_count, "results": results}

        thread = threading.Thread(
            target=self._deliver_all,
            args=(alert_id, matching, event_type, severity, agent_name, message, meta),
            daemon=True,
        )
        thread.start()
        return {"alert_id": alert_id, "dispatched": len(matching), "async": True}

    def _matches_event(self, configured: str, event_type: str) -> bool:
        if not configured or configured.strip() == "*":
            return True
        allowed = {e.strip().lower() for e in configured.split(",") if e.strip()}
        return event_type.lower() in allowed

    def _deliver_all(
        self,
        alert_id: int,
        webhooks: List[Dict[str, Any]],
        event_type: str,
        severity: str,
        agent_name: str,
        message: str,
        meta: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        results = []
        delivered = 0
        for wh in webhooks:
            payload = build_webhook_payload(
                provider=wh["provider"],
                event_type=event_type,
                severity=severity,
                agent_name=agent_name,
                message=message,
                metadata=meta,
                telegram_chat_id=wh.get("telegram_chat_id", ""),
            )
            ok, status_code, err = self._post_json(wh["url"], payload)
            if ok:
                delivered += 1
                log.info(
                    "Webhook delivered",
                    webhook=wh["name"],
                    provider=wh["provider"],
                    status=status_code,
                    event=event_type,
                )
            else:
                log.warn(
                    "Webhook delivery failed",
                    webhook=wh["name"],
                    provider=wh["provider"],
                    error=err,
                )
            results.append(
                {
                    "webhook_id": wh["id"],
                    "name": wh["name"],
                    "provider": wh["provider"],
                    "ok": ok,
                    "status_code": status_code,
                    "error": err,
                }
            )
        if delivered > 0:
            self.db.mark_alert_delivered(alert_id, delivered)
        return results

    def _post_json(self, url: str, payload: Dict[str, Any]) -> tuple[bool, int, str]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AgentShield-Proxy/2.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                return (200 <= resp.status < 300), int(resp.status), ""
        except urllib.error.HTTPError as e:
            return False, int(e.code), f"HTTP {e.code}: {e.reason}"
        except Exception as exc:  # noqa: BLE001
            return False, 0, str(exc)
