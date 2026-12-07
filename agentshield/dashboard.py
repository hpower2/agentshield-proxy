"""Polished Dark-Mode SaaS Dashboard HTML/CSS/JS served at /."""

from __future__ import annotations

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>AgentShield Proxy — AI Agent Spend-Cap & Loop Kill-Switch</title>
<style>
  :root {
    --bg: #090d16;
    --bg-card: #111827;
    --bg-card-2: #0f172a;
    --border: #1f2937;
    --border-bright: #334155;
    --text: #f8fafc;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --accent-2: #6366f1;
    --green: #10b981;
    --amber: #f59e0b;
    --red: #ef4444;
    --radius: 12px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(circle at top right, #172554 0%, var(--bg) 42%);
    color: var(--text);
    min-height: 100vh;
    line-height: 1.5;
  }
  a { color: var(--accent); text-decoration: none; }
  .container { max-width: 1280px; margin: 0 auto; padding: 24px 20px 64px; }

  /* Header */
  header {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 16px; padding-bottom: 20px; border-bottom: 1px solid var(--border); margin-bottom: 24px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 40px; height: 40px; border-radius: 10px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    display: grid; place-items: center; font-weight: 800; font-size: 18px; color: #fff;
    box-shadow: 0 0 24px rgba(56,189,248,0.3);
  }
  .brand h1 { font-size: 20px; font-weight: 700; letter-spacing: -0.02em; }
  .brand p { font-size: 12px; color: var(--muted); }
  .header-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .badge {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600;
    background: rgba(56,189,248,0.12); color: var(--accent); border: 1px solid rgba(56,189,248,0.3);
  }
  .badge.green { background: rgba(16,185,129,0.12); color: var(--green); border-color: rgba(16,185,129,0.3); }
  .badge.red { background: rgba(239,68,68,0.12); color: var(--red); border-color: rgba(239,68,68,0.3); }
  .badge.amber { background: rgba(245,158,11,0.12); color: var(--amber); border-color: rgba(245,158,11,0.3); }

  /* KPI Grid */
  .kpi-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 16px; margin-bottom: 24px;
  }
  .kpi {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 18px 20px; position: relative; overflow: hidden;
  }
  .kpi-label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
  .kpi-value { font-size: 28px; font-weight: 700; margin-top: 6px; letter-spacing: -0.02em; }
  .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 4px; }
  .kpi-value.green { color: var(--green); }
  .kpi-value.red { color: var(--red); }
  .kpi-value.accent { color: var(--accent); }

  /* Cards & Sections */
  .grid-2 { display: grid; grid-template-columns: 1.4fr 1fr; gap: 20px; margin-bottom: 24px; }
  @media (max-width: 960px) { .grid-2 { grid-template-columns: 1fr; } }
  .card {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 20px; margin-bottom: 20px;
  }
  .card-header {
    display: flex; justify-content: space-between; align-items: center;
    gap: 12px; margin-bottom: 16px; flex-wrap: wrap;
  }
  .card-title { font-size: 15px; font-weight: 600; }

  /* Buttons & Inputs */
  .btn {
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff; border: none; border-radius: 8px; padding: 8px 14px;
    font-size: 13px; font-weight: 600; cursor: pointer; transition: opacity 0.15s;
  }
  .btn:hover { opacity: 0.9; }
  .btn-secondary {
    background: #1e293b; color: var(--text); border: 1px solid var(--border-bright);
  }
  .btn-danger {
    background: rgba(239,68,68,0.15); color: var(--red); border: 1px solid rgba(239,68,68,0.35);
  }
  .btn-sm { padding: 5px 10px; font-size: 12px; }

  input, select {
    background: var(--bg-card-2); color: var(--text); border: 1px solid var(--border-bright);
    border-radius: 8px; padding: 8px 10px; font-size: 13px; width: 100%;
  }
  input:focus, select:focus { outline: none; border-color: var(--accent); }
  .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
  .field label { display: block; font-size: 11px; color: var(--muted); margin-bottom: 4px; }

  /* Tables */
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 10px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
  th { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
  tr:hover td { background: rgba(255,255,255,0.02); }
  code {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px;
    background: #0b1220; padding: 2px 6px; border-radius: 5px; border: 1px solid var(--border);
  }

  /* Key Reveal Banner */
  .key-banner {
    display: none; background: rgba(16,185,129,0.1); border: 1px solid rgba(16,185,129,0.4);
    border-radius: 10px; padding: 14px; margin-bottom: 16px;
  }
  .key-banner.show { display: block; }
  .key-banner .key-row { display: flex; gap: 10px; align-items: center; margin-top: 8px; flex-wrap: wrap; }

  /* Pricing CTA */
  .pricing-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
  .plan-card {
    background: var(--bg-card-2); border: 1px solid var(--border-bright);
    border-radius: var(--radius); padding: 20px; display: flex; flex-direction: column; justify-content: space-between;
  }
  .plan-card.featured { border-color: var(--accent); box-shadow: 0 0 28px rgba(56,189,248,0.12); }
  .plan-price { font-size: 30px; font-weight: 800; margin: 8px 0; }
  .plan-price span { font-size: 13px; font-weight: 500; color: var(--muted); }
  .plan-list { list-style: none; margin: 12px 0 18px; font-size: 13px; color: var(--muted); }
  .plan-list li { margin-bottom: 6px; }
  .plan-list li::before { content: "✓ "; color: var(--green); font-weight: 700; }

  /* Modal */
  .modal-bg {
    display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.7);
    z-index: 50; place-items: center; padding: 16px;
  }
  .modal-bg.open { display: grid; }
  .modal {
    background: var(--bg-card); border: 1px solid var(--border-bright);
    border-radius: var(--radius); max-width: 520px; width: 100%; padding: 22px;
  }
  .toast {
    position: fixed; bottom: 20px; right: 20px; background: #1e293b; color: #fff;
    border: 1px solid var(--accent); padding: 10px 16px; border-radius: 8px;
    font-size: 13px; display: none; z-index: 60;
  }
  .toast.show { display: block; }
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="brand">
      <div class="logo">AS</div>
      <div>
        <h1>AgentShield Proxy</h1>
        <p>Drop-in OpenAI-Compatible Spend-Cap, Loop Kill-Switch &amp; Semantic Response Cache</p>
      </div>
    </div>
    <div class="header-right">
      <span id="planBadge" class="badge">Plan: FREE</span>
      <span class="badge green">● Proxy Online</span>
      <button class="btn btn-secondary btn-sm" onclick="refreshAll()">Refresh</button>
    </div>
  </header>

  <!-- KPI Cards -->
  <section class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Total Spend</div>
      <div id="kpiSpend" class="kpi-value">$0.0000</div>
      <div id="kpiSpendToday" class="kpi-sub">Today: $0.0000</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Saved by Cache</div>
      <div id="kpiSaved" class="kpi-value green">$0.0000</div>
      <div id="kpiHitRate" class="kpi-sub">Hit Rate: 0.0% (0 hits)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Blocked Loops</div>
      <div id="kpiLoops" class="kpi-value red">0</div>
      <div id="kpiBudgetBlocks" class="kpi-sub">Budget Blocks: 0</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Active Agents</div>
      <div id="kpiAgents" class="kpi-value accent">0</div>
      <div id="kpiReqs" class="kpi-sub">Total Requests: 0</div>
    </div>
  </section>

  <!-- Create Key Reveal Banner -->
  <div id="newKeyBanner" class="key-banner">
    <strong>New Agent API Key Created — Copy now (shown only once):</strong>
    <div class="key-row">
      <code id="newKeyValue" style="font-size:13px; padding:6px 10px;"></code>
      <button class="btn btn-sm" onclick="copyNewKey()">Copy Key</button>
      <button class="btn btn-secondary btn-sm" onclick="document.getElementById('newKeyBanner').classList.remove('show')">Dismiss</button>
    </div>
  </div>

  <!-- Agent Keys Management -->
  <section class="card">
    <div class="card-header">
      <div class="card-title">Agent API Keys &amp; Hard Spend Caps</div>
      <span style="font-size:12px; color:var(--muted);">Point your SDK <code>base_url</code> to <code>http://&lt;host&gt;/v1</code></span>
    </div>
    <form id="createAgentForm" class="form-grid" style="margin-bottom:18px;" onsubmit="createAgent(event)">
      <div class="field">
        <label>Agent Name</label>
        <input id="fName" placeholder="e.g. Support-Bot-Prod" required />
      </div>
      <div class="field">
        <label>Daily Cap ($ USD)</label>
        <input id="fDaily" type="number" step="0.01" min="0" value="10.00" required />
      </div>
      <div class="field">
        <label>Monthly Cap ($ USD)</label>
        <input id="fMonthly" type="number" step="0.01" min="0" value="100.00" required />
      </div>
      <div class="field">
        <label>Max Req / Min</label>
        <input id="fRpm" type="number" min="1" value="60" required />
      </div>
      <div class="field">
        <label>Loop Max Repeats</label>
        <input id="fLoopMax" type="number" min="2" value="4" required />
      </div>
      <div class="field">
        <label>Cache TTL (sec)</label>
        <input id="fCacheTtl" type="number" min="0" value="300" required />
      </div>
      <div class="field" style="display:flex; align-items:flex-end;">
        <button type="submit" class="btn" style="width:100%;">+ Create Key</button>
      </div>
    </form>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Agent</th>
            <th>Key Prefix</th>
            <th>Status</th>
            <th>Daily Spend / Cap</th>
            <th>Monthly Spend / Cap</th>
            <th>Loop Guard</th>
            <th>Cache TTL</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody id="agentsBody">
          <tr><td colspan="8" style="color:var(--muted);">Loading agents...</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- Live Logs + Alerts & Webhooks -->
  <div class="grid-2">
    <section class="card" style="margin-bottom:0;">
      <div class="card-header">
        <div class="card-title">Live Request Log</div>
        <span style="font-size:12px; color:var(--muted);">Auto-refreshes every 5s</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Agent</th>
              <th>Model</th>
              <th>Cache</th>
              <th>Cost</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody id="logsBody">
            <tr><td colspan="6" style="color:var(--muted);">No requests yet.</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" style="margin-bottom:0;">
      <div class="card-header">
        <div class="card-title">Webhook Alerting &amp; Recent Alerts</div>
        <button class="btn btn-secondary btn-sm" onclick="testWebhook()">Send Test Alert</button>
      </div>
      <form class="form-grid" style="margin-bottom:14px;" onsubmit="addWebhook(event)">
        <div class="field">
          <label>Name</label>
          <input id="wName" placeholder="Ops Slack" required />
        </div>
        <div class="field">
          <label>Provider</label>
          <select id="wProvider">
            <option value="slack">Slack</option>
            <option value="discord">Discord</option>
            <option value="telegram">Telegram</option>
            <option value="generic">Generic JSON</option>
          </select>
        </div>
        <div class="field" style="grid-column: span 2;">
          <label>Webhook URL</label>
          <input id="wUrl" placeholder="https://hooks.slack.com/services/..." required />
        </div>
        <div class="field">
          <label>Telegram Chat ID (optional)</label>
          <input id="wChatId" placeholder="-100123456" />
        </div>
        <div class="field" style="display:flex; align-items:flex-end;">
          <button type="submit" class="btn" style="width:100%;">Add Webhook</button>
        </div>
      </form>
      <div id="webhooksList" style="margin-bottom:14px; font-size:12px;"></div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Time</th><th>Event</th><th>Agent</th><th>Message</th></tr>
          </thead>
          <tbody id="alertsBody">
            <tr><td colspan="4" style="color:var(--muted);">No alerts fired.</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>

  <!-- Polar.sh License & Pricing CTA -->
  <section class="card" style="margin-top:24px;">
    <div class="card-header">
      <div class="card-title">License Activation (Polar.sh) &amp; Upgrade Plans</div>
      <span id="licenseStatusText" style="font-size:12px; color:var(--muted);">Tier: Free</span>
    </div>
    <form style="display:flex; gap:10px; margin-bottom:20px; flex-wrap:wrap;" onsubmit="activateLicense(event)">
      <input id="licenseKeyInput" placeholder="Enter Polar.sh License Key (e.g. AGSHIELD-XXXX-XXXX)" style="max-width:420px;" required />
      <button type="submit" class="btn">Activate License</button>
    </form>
    <div class="pricing-grid">
      <div class="plan-card">
        <div>
          <span class="badge">Starter</span>
          <div class="plan-price">$0<span>/mo</span></div>
          <p style="font-size:13px; color:var(--muted);">Self-hosted evaluation for solo builders.</p>
          <ul class="plan-list">
            <li>Up to 3 active agent keys</li>
            <li>Hard daily &amp; monthly spend caps</li>
            <li>Runaway loop circuit-breaker</li>
            <li>SQLite response cache</li>
          </ul>
        </div>
        <button class="btn btn-secondary" disabled>Current Base Tier</button>
      </div>
      <div class="plan-card featured">
        <div>
          <span class="badge green">Most Popular — Pro</span>
          <div class="plan-price">$49<span>/mo</span></div>
          <p style="font-size:13px; color:var(--muted);">For production AI agent teams.</p>
          <ul class="plan-list">
            <li>Up to 25 active agent keys</li>
            <li>Slack, Discord &amp; Telegram instant alerts</li>
            <li>Multi-provider upstream routing</li>
            <li>Priority Polar.sh license support</li>
          </ul>
        </div>
        <a id="ctaPro" href="https://polar.sh/agentshield/pro" target="_blank" class="btn" style="text-align:center;">Upgrade to Pro — $49/mo</a>
      </div>
      <div class="plan-card">
        <div>
          <span class="badge amber">Scale / Enterprise</span>
          <div class="plan-price">$199<span>/mo</span></div>
          <p style="font-size:13px; color:var(--muted);">For high-volume multi-tenant agent fleets.</p>
          <ul class="plan-list">
            <li>Unlimited active agent keys</li>
            <li>Custom webhook &amp; SIEM pipelines</li>
            <li>Dedicated SLA &amp; deployment support</li>
            <li>Volume cost optimization telemetry</li>
          </ul>
        </div>
        <a id="ctaScale" href="https://polar.sh/agentshield/scale" target="_blank" class="btn btn-secondary" style="text-align:center;">Upgrade to Scale — $199/mo</a>
      </div>
    </div>
  </section>
</div>

<!-- Edit Caps Modal -->
<div id="editModal" class="modal-bg">
  <div class="modal">
    <h3 style="margin-bottom:14px;">Edit Agent Guardrails</h3>
    <input type="hidden" id="eId" />
    <div class="form-grid" style="margin-bottom:16px;">
      <div class="field"><label>Daily Cap ($)</label><input id="eDaily" type="number" step="0.01" /></div>
      <div class="field"><label>Monthly Cap ($)</label><input id="eMonthly" type="number" step="0.01" /></div>
      <div class="field"><label>Max RPM</label><input id="eRpm" type="number" /></div>
      <div class="field"><label>Loop Window (s)</label><input id="eLoopWin" type="number" /></div>
      <div class="field"><label>Loop Max Repeats</label><input id="eLoopMax" type="number" /></div>
      <div class="field"><label>Cache TTL (s)</label><input id="eCacheTtl" type="number" /></div>
    </div>
    <div style="display:flex; justify-content:flex-end; gap:10px;">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn" onclick="saveAgentEdit()">Save Changes</button>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
const fmtUsd = (v) => '$' + Number(v || 0).toFixed(4);
const fmtTime = (ts) => new Date(ts * 1000).toLocaleTimeString();

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 3200);
}

async function api(path, opts = {}) {
  const headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
  const res = await fetch(path, Object.assign({}, opts, { headers }));
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}

async function refreshAll() {
  try {
    const [ov, ag, lg, wh, al, lic] = await Promise.all([
      api('/api/overview'),
      api('/api/agents'),
      api('/api/logs?limit=25'),
      api('/api/webhooks'),
      api('/api/alerts?limit=20'),
      api('/api/license')
    ]);
    renderOverview(ov);
    renderAgents(ag.agents || []);
    renderLogs(lg.logs || []);
    renderWebhooks(wh.webhooks || []);
    renderAlerts(al.alerts || []);
    renderLicense(lic);
  } catch (e) {
    console.error(e);
  }
}

function renderOverview(ov) {
  document.getElementById('kpiSpend').textContent = fmtUsd(ov.total_spend_usd);
  document.getElementById('kpiSpendToday').textContent = 'Today: ' + fmtUsd(ov.spend_today_usd);
  document.getElementById('kpiSaved').textContent = fmtUsd(ov.total_saved_usd);
  document.getElementById('kpiHitRate').textContent = `Hit Rate: ${ov.cache_hit_rate_pct}% (${ov.cache_hits} hits)`;
  document.getElementById('kpiLoops').textContent = ov.blocked_loops;
  document.getElementById('kpiBudgetBlocks').textContent = `Budget Blocks: ${ov.blocked_budget} | RPM: ${ov.blocked_rate}`;
  document.getElementById('kpiAgents').textContent = ov.active_agents;
  document.getElementById('kpiReqs').textContent = `Total Requests: ${ov.total_requests}`;
}

function renderAgents(agents) {
  const tb = document.getElementById('agentsBody');
  if (!agents.length) {
    tb.innerHTML = '<tr><td colspan="8" style="color:var(--muted);">No agent keys yet. Create one above.</td></tr>';
    return;
  }
  tb.innerHTML = agents.map(a => `
    <tr>
      <td><strong>${esc(a.name)}</strong><div style="font-size:11px;color:var(--muted)">${esc(a.id)}</div></td>
      <td><code>${esc(a.key_prefix)}</code></td>
      <td><span class="badge ${a.status === 'active' ? 'green' : 'red'}">${esc(a.status)}</span></td>
      <td>${fmtUsd(a.daily_spend_usd)} / $${Number(a.daily_budget_usd).toFixed(2)}</td>
      <td>${fmtUsd(a.monthly_spend_usd)} / $${Number(a.monthly_budget_usd).toFixed(2)}</td>
      <td>${a.loop_max_repeats}x / ${a.loop_window_sec}s</td>
      <td>${a.cache_ttl_sec}s</td>
      <td>
        <button class="btn btn-secondary btn-sm" onclick='openEdit(${JSON.stringify(a)})'>Edit</button>
        ${a.status === 'active' ? `<button class="btn btn-danger btn-sm" onclick="revokeAgent('${a.id}')">Revoke</button>` : ''}
      </td>
    </tr>
  `).join('');
}

function renderLogs(logs) {
  const tb = document.getElementById('logsBody');
  if (!logs.length) {
    tb.innerHTML = '<tr><td colspan="6" style="color:var(--muted);">No proxy requests recorded yet.</td></tr>';
    return;
  }
  tb.innerHTML = logs.map(l => {
    const cacheBadge = l.cache_status === 'HIT' ? 'green' : (l.cache_status === 'BYPASS' ? 'amber' : '');
    const statusBadge = l.status_code >= 400 ? 'red' : 'green';
    return `
      <tr>
        <td>${fmtTime(l.created_at)}</td>
        <td>${esc(l.agent_name)}</td>
        <td><code>${esc(l.model)}</code></td>
        <td><span class="badge ${cacheBadge}">${esc(l.cache_status)}</span></td>
        <td>${l.cache_status === 'HIT' ? '<span style="color:var(--green)">saved ' + fmtUsd(l.saved_usd) + '</span>' : fmtUsd(l.cost_usd)}</td>
        <td><span class="badge ${statusBadge}">${l.status_code}${l.blocked_reason ? ' ' + esc(l.blocked_reason) : ''}</span></td>
      </tr>
    `;
  }).join('');
}

function renderWebhooks(webhooks) {
  const el = document.getElementById('webhooksList');
  if (!webhooks.length) {
    el.innerHTML = '<span style="color:var(--muted);">No webhooks configured.</span>';
    return;
  }
  el.innerHTML = webhooks.map(w => `
    <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--border);">
      <div><strong>${esc(w.name)}</strong> <span class="badge">${esc(w.provider)}</span> <code style="margin-left:4px;">${esc(w.url.slice(0, 42))}...</code></div>
      <button class="btn btn-danger btn-sm" onclick="deleteWebhook('${w.id}')">Remove</button>
    </div>
  `).join('');
}

function renderAlerts(alerts) {
  const tb = document.getElementById('alertsBody');
  if (!alerts.length) {
    tb.innerHTML = '<tr><td colspan="4" style="color:var(--muted);">No alerts fired yet.</td></tr>';
    return;
  }
  tb.innerHTML = alerts.map(a => `
    <tr>
      <td>${fmtTime(a.created_at)}</td>
      <td><span class="badge ${a.severity === 'critical' ? 'red' : 'amber'}">${esc(a.event_type)}</span></td>
      <td>${esc(a.agent_name)}</td>
      <td style="white-space:normal;max-width:260px;">${esc(a.message)}</td>
    </tr>
  `).join('');
}

function renderLicense(lic) {
  document.getElementById('planBadge').textContent = `Plan: ${(lic.plan_tier || 'free').toUpperCase()} (${lic.active_agents}/${lic.max_agents})`;
  document.getElementById('licenseStatusText').textContent =
    `Active Tier: ${(lic.plan_tier || 'free').toUpperCase()} (${lic.price_label}) • Agents: ${lic.active_agents}/${lic.max_agents}`;
  if (lic.checkout_pro_url) document.getElementById('ctaPro').href = lic.checkout_pro_url;
  if (lic.checkout_scale_url) document.getElementById('ctaScale').href = lic.checkout_scale_url;
}

async function createAgent(ev) {
  ev.preventDefault();
  try {
    const res = await api('/api/agents', {
      method: 'POST',
      body: JSON.stringify({
        name: document.getElementById('fName').value,
        daily_budget_usd: parseFloat(document.getElementById('fDaily').value),
        monthly_budget_usd: parseFloat(document.getElementById('fMonthly').value),
        max_req_per_min: parseInt(document.getElementById('fRpm').value, 10),
        loop_max_repeats: parseInt(document.getElementById('fLoopMax').value, 10),
        cache_ttl_sec: parseInt(document.getElementById('fCacheTtl').value, 10)
      })
    });
    document.getElementById('newKeyValue').textContent = res.agent.api_key;
    document.getElementById('newKeyBanner').classList.add('show');
    document.getElementById('fName').value = '';
    showToast('Agent key created!');
    refreshAll();
  } catch (e) {
    showToast('Error: ' + e.message);
  }
}

function copyNewKey() {
  navigator.clipboard.writeText(document.getElementById('newKeyValue').textContent);
  showToast('API key copied to clipboard!');
}

function openEdit(a) {
  document.getElementById('eId').value = a.id;
  document.getElementById('eDaily').value = a.daily_budget_usd;
  document.getElementById('eMonthly').value = a.monthly_budget_usd;
  document.getElementById('eRpm').value = a.max_req_per_min;
  document.getElementById('eLoopWin').value = a.loop_window_sec;
  document.getElementById('eLoopMax').value = a.loop_max_repeats;
  document.getElementById('eCacheTtl').value = a.cache_ttl_sec;
  document.getElementById('editModal').classList.add('open');
}

function closeModal() { document.getElementById('editModal').classList.remove('open'); }

async function saveAgentEdit() {
  const id = document.getElementById('eId').value;
  try {
    await api('/api/agents/' + id, {
      method: 'PATCH',
      body: JSON.stringify({
        daily_budget_usd: parseFloat(document.getElementById('eDaily').value),
        monthly_budget_usd: parseFloat(document.getElementById('eMonthly').value),
        max_req_per_min: parseInt(document.getElementById('eRpm').value, 10),
        loop_window_sec: parseInt(document.getElementById('eLoopWin').value, 10),
        loop_max_repeats: parseInt(document.getElementById('eLoopMax').value, 10),
        cache_ttl_sec: parseInt(document.getElementById('eCacheTtl').value, 10)
      })
    });
    closeModal();
    showToast('Guardrails updated.');
    refreshAll();
  } catch (e) { showToast('Error: ' + e.message); }
}

async function revokeAgent(id) {
  if (!confirm('Revoke this agent key immediately?')) return;
  try {
    await api('/api/agents/' + id + '/revoke', { method: 'POST' });
    showToast('Agent key revoked.');
    refreshAll();
  } catch (e) { showToast('Error: ' + e.message); }
}

async function addWebhook(ev) {
  ev.preventDefault();
  try {
    await api('/api/webhooks', {
      method: 'POST',
      body: JSON.stringify({
        name: document.getElementById('wName').value,
        provider: document.getElementById('wProvider').value,
        url: document.getElementById('wUrl').value,
        telegram_chat_id: document.getElementById('wChatId').value
      })
    });
    document.getElementById('wName').value = '';
    document.getElementById('wUrl').value = '';
    showToast('Webhook added.');
    refreshAll();
  } catch (e) { showToast('Error: ' + e.message); }
}

async function deleteWebhook(id) {
  try {
    await api('/api/webhooks/' + id, { method: 'DELETE' });
    showToast('Webhook removed.');
    refreshAll();
  } catch (e) { showToast('Error: ' + e.message); }
}

async function testWebhook() {
  try {
    const res = await api('/api/webhooks/test', { method: 'POST' });
    showToast(`Test alert dispatched to ${res.dispatched} webhook(s).`);
    refreshAll();
  } catch (e) { showToast('Error: ' + e.message); }
}

async function activateLicense(ev) {
  ev.preventDefault();
  try {
    const key = document.getElementById('licenseKeyInput').value;
    const res = await api('/api/license/activate', {
      method: 'POST',
      body: JSON.stringify({ license_key: key })
    });
    showToast('License activated: ' + (res.limits?.plan_tier || 'pro').toUpperCase());
    document.getElementById('licenseKeyInput').value = '';
    refreshAll();
  } catch (e) { showToast('License error: ' + e.message); }
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

refreshAll();
setInterval(refreshAll, 5000);
</script>
</body>
</html>
"""
