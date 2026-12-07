# AgentShield Proxy

**Production-grade, drop-in OpenAI-compatible AI Agent Spend-Cap, Runaway Loop Kill-Switch & Automatic Response Cache.**

Point any OpenAI SDK, LangChain, CrewAI, AutoGen, or OpenClaw agent at `AgentShield Proxy` instead of `api.openai.com` — get atomic dollar budgets, automatic loop circuit-breakers, deterministic response caching, real-time Slack/Discord/Telegram alerting, and a dark-mode control plane in one zero-dependency container.

---

## Core Capabilities

1. **Drop-In OpenAI-Compatible Proxy (`POST /v1/chat/completions`, `GET /v1/models`)**
   - Works with **OpenAI, OpenRouter, Anthropic-compat, Gemini OpenAI-compat**, or any OpenAI-compatible endpoint (`OPENAI_UPSTREAM_URL` globally or per-agent key).
   - Supports both non-streaming and **SSE streaming (`stream: true`)** responses, plus a built-in zero-key mock upstream (`AGENTSHIELD_MOCK_UPSTREAM=true`) for instant testing.
   - **Per-Agent API Keys (`as_live_...`)** stored as **SHA-256 hashes** in SQLite WAL (`agentshield.db`) — raw keys are shown once on creation and never persisted in plaintext.

2. **Hard Dollar Spend-Cap & Accurate Cost Engine**
   - Built-in pricing table for **GPT-4o, GPT-4o-mini, o3-mini, Claude 3.5/3.7 Sonnet, Gemini 2.5 Pro/Flash, DeepSeek V3/R1** (including provider-prefixed and dated snapshot IDs).
   - Tracks exact prompt/completion tokens and USD spend atomically per request.
   - Instantly blocks requests with `HTTP 429` (`code: "budget_exceeded"`) the moment an agent hits its `daily_budget_usd` or `monthly_budget_usd` cap.

3. **Runaway Agent Loop Kill-Switch**
   - Hashes normalized prompt + model per agent key over a configurable sliding window (`loop_window_sec`).
   - If an autonomous agent gets stuck repeating the same call (`>= loop_max_repeats`), trips a circuit-breaker (`HTTP 429`, `code: "runaway_loop_detected"`) and fires an immediate webhook alert.

4. **Automatic Response Cache (`X-AgentShield-Cache: HIT / MISS`)**
   - Caches deterministic (`temperature <= 0.2`) chat completions in SQLite with per-key TTL (`cache_ttl_sec`).
   - Tracks exact `saved_usd`, cache hit count, and cache hit rate in real time.

5. **Real Webhook Alerting + Polar.sh License Gating + Dark-Mode Dashboard**
   - Native payloads for **Slack**, **Discord**, **Telegram**, and **Generic JSON** webhooks.
   - **Polar.sh License Key Gating** (`POLAR_ORGANIZATION_ID`) supporting Free (3 agents), **Pro ($49/mo, 25 agents)**, and **Scale ($199/mo, unlimited agents)**.
   - Single-container dark-mode dashboard at `/` with live KPI cards, key management, inline guardrail editing, live request/alert logs, and upgrade CTA.

---

## Quick Start (Local)

```bash
# 1. Start with built-in mock upstream (zero API keys needed)
AGENTSHIELD_MOCK_UPSTREAM=true python3 -u run.py

# 2. Open the dashboard
open http://localhost:8787
```

Or with Docker Compose:

```bash
cp .env.example .env
# Edit .env with your OPENAI_API_KEY (or keep AGENTSHIELD_MOCK_UPSTREAM=true)
docker compose up -d --build
```

## SDK Usage (Drop-In Replacement)

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8787/v1",
    api_key="as_live_your_agent_key_here",
)

resp = client.chat.completions.create(
    model="gpt-4o-mini",
    temperature=0.0,  # deterministic -> automatically cached!
    messages=[{"role": "user", "content": "Summarize our Q4 billing policy."}],
)
print(resp.choices[0].message.content)
```

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Dark-mode SaaS Dashboard |
| `/healthz` | `GET` | Health check (`{"status": "ok"}`) |
| `/v1/models` | `GET` | OpenAI-compatible model listing |
| `/v1/chat/completions` | `POST` | Proxied chat completions (spend-cap, loop-guard, cache, streaming) |
| `/api/overview` | `GET` | KPI totals (spend, saved USD, cache hit rate, blocked loops, active agents) |
| `/api/agents` | `GET / POST` | List or create per-agent API keys |
| `/api/agents/:id` | `PATCH` | Edit spend caps, RPM, loop guard, or cache TTL |
| `/api/agents/:id/revoke` | `POST` | Immediately revoke an agent key |
| `/api/logs` | `GET` | Live request telemetry log |
| `/api/webhooks` | `GET / POST` | Configure Slack / Discord / Telegram / Generic JSON webhooks |
| `/api/webhooks/test` | `POST` | Dispatch a synchronous test alert |
| `/api/alerts` | `GET` | Recent guardrail alert history |
| `/api/license` | `GET` | Current Polar.sh plan tier & limits |
| `/api/license/activate` | `POST` | Validate & activate a Polar.sh license key |

---

## 1-Command Deploy on `mt5` (VPS)

```bash
ssh mt5 'git clone https://github.com/hpower2/agentshield-proxy.git /opt/agentshield-proxy && cd /opt/agentshield-proxy && cp .env.example .env && docker compose up -d --build'
```

## Running Tests

```bash
python3 -u -m unittest discover -s tests -v
```
