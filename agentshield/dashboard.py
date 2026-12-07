"""Authenticated multi-tenant SaaS workspace dashboard served at GET /app."""

from __future__ import annotations

import html

from .config import Settings


def render_app_html(settings: Settings) -> str:
    pro_url = html.escape(settings.polar_pro_checkout_url, quote=True)
    scale_url = html.escape(settings.polar_scale_checkout_url, quote=True)
    public_url = html.escape(settings.public_base_url, quote=True)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AgentShield Proxy — Workspace Dashboard</title>
  <style>
    :root {{
      --bg: #07090f;
      --bg-elev: #0d111a;
      --card: #111726;
      --border: #1e293b;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-2: #6366f1;
      --green: #10b981;
      --red: #f43f5e;
      --amber: #f59e0b;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    .hidden {{ display: none !important; }}
    .container {{ max-width: 1220px; margin: 0 auto; padding: 24px; }}

    /* Auth Gate */
    .auth-wrap {{
      min-height: 100vh; display: flex; align-items: center; justify-content: center;
      padding: 24px;
      background: radial-gradient(circle at 20% 0%, rgba(56,189,248,0.12), transparent 40%),
                  radial-gradient(circle at 80% 100%, rgba(99,102,241,0.12), transparent 40%),
                  var(--bg);
    }}
    .auth-card {{
      width: 100%; max-width: 430px; background: var(--card);
      border: 1px solid var(--border); border-radius: 16px; padding: 30px;
      box-shadow: 0 24px 70px rgba(0,0,0,0.55);
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 1.08rem; }}
    .brand-icon {{
      width: 30px; height: 30px; border-radius: 8px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      display: grid; place-items: center; font-size: 15px;
    }}
    .auth-tabs {{
      display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
      background: var(--bg-elev); padding: 4px; border-radius: 10px; margin: 20px 0;
      border: 1px solid var(--border);
    }}
    .auth-tab {{
      border: none; background: transparent; color: var(--muted);
      padding: 9px; border-radius: 8px; font-weight: 600; cursor: pointer;
    }}
    .auth-tab.active {{ background: rgba(56,189,248,0.15); color: var(--text); }}

    /* Form Controls */
    label {{ display: block; font-size: 0.82rem; font-weight: 600; color: var(--muted); margin-bottom: 6px; }}
    input, select {{
      width: 100%; padding: 10px 12px; border-radius: 9px;
      background: var(--bg-elev); border: 1px solid var(--border);
      color: var(--text); font-size: 0.92rem; margin-bottom: 14px;
    }}
    input:focus, select:focus {{ outline: none; border-color: var(--accent); }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 6px;
      padding: 9px 15px; border-radius: 9px; font-weight: 600; font-size: 0.88rem;
      border: 1px solid transparent; cursor: pointer; transition: all 0.14s ease;
    }}
    .btn-primary {{ background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #fff; }}
    .btn-primary:hover {{ filter: brightness(1.08); }}
    .btn-secondary {{ background: rgba(255,255,255,0.05); border-color: var(--border); color: var(--text); }}
    .btn-secondary:hover {{ border-color: #475569; }}
    .btn-danger {{ background: rgba(244,63,94,0.14); border-color: rgba(244,63,94,0.35); color: #fda4af; }}
    .btn-sm {{ padding: 6px 10px; font-size: 0.8rem; border-radius: 7px; }}
    .btn-full {{ width: 100%; padding: 11px; }}

    /* Topbar */
    .topbar {{
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 14px; padding: 16px 24px; border-bottom: 1px solid var(--border);
      background: rgba(13,17,26,0.9); position: sticky; top: 0; z-index: 30;
      backdrop-filter: blur(10px);
    }}
    .top-meta {{ display: flex; align-items: center; gap: 12px; flex-wrap: wrap; font-size: 0.86rem; color: var(--muted); }}
    .badge {{
      display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px;
      font-size: 0.74rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em;
    }}
    .badge-free {{ background: rgba(148,163,184,0.16); color: #cbd5e1; }}
    .badge-pro {{ background: rgba(56,189,248,0.18); color: #7dd3fc; }}
    .badge-scale {{ background: rgba(16,185,129,0.18); color: #6ee7b7; }}
    .badge-ok {{ background: rgba(16,185,129,0.15); color: #6ee7b7; }}
    .badge-warn {{ background: rgba(245,158,11,0.18); color: #fcd34d; }}
    .badge-err {{ background: rgba(244,63,94,0.18); color: #fda4af; }}

    /* KPI Grid */
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 14px; margin-bottom: 22px;
    }}
    .kpi {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 12px; padding: 16px;
    }}
    .kpi-label {{ font-size: 0.78rem; color: var(--muted); font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-val {{ font-size: 1.55rem; font-weight: 800; margin-top: 6px; letter-spacing: -0.02em; }}
    .kpi-sub {{ font-size: 0.78rem; color: var(--muted); margin-top: 2px; }}

    /* Cards & Layout */
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 18px; margin-bottom: 18px; }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px; margin-bottom: 18px;
    }}
    .card-head {{
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      margin-bottom: 16px; flex-wrap: wrap;
    }}
    .card h2 {{ font-size: 1.05rem; font-weight: 700; }}
    .form-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; }}

    .alert-box {{
      padding: 12px 14px; border-radius: 10px; font-size: 0.86rem; margin-bottom: 14px;
      border: 1px solid var(--border); background: var(--bg-elev);
    }}
    .alert-err {{ border-color: rgba(244,63,94,0.45); background: rgba(244,63,94,0.1); color: #fecdd3; }}
    .alert-ok {{ border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.1); color: #a7f3d0; }}

    table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
    th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid rgba(30,41,59,0.7); }}
    th {{ color: var(--muted); font-weight: 600; font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.04em; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.82rem; }}
    .table-wrap {{ overflow-x: auto; }}

    /* Modal */
    .modal-bg {{
      position: fixed; inset: 0; background: rgba(0,0,0,0.65);
      display: flex; align-items: center; justify-content: center; padding: 20px; z-index: 60;
    }}
    .modal {{
      width: 100%; max-width: 480px; background: var(--card);
      border: 1px solid var(--border); border-radius: 14px; padding: 24px;
    }}
  </style>
</head>
<body>
  <!-- AUTH GATE -->
  <div id="authView" class="auth-wrap">
    <div class="auth-card">
      <div style="display:flex;align-items:center;justify-content:space-between;">
        <a class="brand" href="/">
          <span class="brand-icon">🛡️</span>
          <span>AgentShield Proxy</span>
        </a>
        <a href="/" style="font-size:0.82rem;color:var(--muted);">← Back</a>
      </div>
      <div class="auth-tabs">
        <button id="tabLogin" class="auth-tab active" onclick="switchAuthTab('login')">Sign In</button>
        <button id="tabSignup" class="auth-tab" onclick="switchAuthTab('signup')">Create Account</button>
      </div>
      <div id="authError" class="alert-box alert-err hidden"></div>
      <form id="authForm" onsubmit="submitAuth(event)">
        <div id="wsField" class="hidden">
          <label for="authWorkspace">Workspace Name</label>
          <input id="authWorkspace" type="text" placeholder="Acme AI Agents" />
        </div>
        <label for="authEmail">Work Email</label>
        <input id="authEmail" type="email" required placeholder="you@company.com" autocomplete="email" />
        <label for="authPassword">Password (min 8 chars)</label>
        <input id="authPassword" type="password" required minlength="8" placeholder="••••••••" autocomplete="current-password" />
        <button id="authSubmitBtn" class="btn btn-primary btn-full" type="submit">Sign In</button>
      </form>
      <p style="margin-top:16px;font-size:0.8rem;color:var(--muted);text-align:center;">
        Free tier includes 2 agents, 1,000 calls/mo &amp; zero-key <code>mock://local</code> sandbox.
      </p>
    </div>
  </div>

  <!-- AUTHENTICATED WORKSPACE DASHBOARD -->
  <div id="appView" class="hidden">
    <div class="topbar">
      <div style="display:flex;align-items:center;gap:14px;">
        <a class="brand" href="/">
          <span class="brand-icon">🛡️</span>
          <span>AgentShield</span>
        </a>
        <span id="wsNameLabel" style="font-weight:700;color:#cbd5e1;"></span>
        <span id="planBadge" class="badge badge-free">FREE</span>
      </div>
      <div class="top-meta">
        <span id="userEmailLabel"></span>
        <button class="btn btn-secondary btn-sm" onclick="refreshAll()">↻ Refresh</button>
        <button class="btn btn-secondary btn-sm" onclick="logout()">Sign Out</button>
      </div>
    </div>

    <div class="container">
      <!-- KPIs -->
      <div class="kpi-grid">
        <div class="kpi">
          <div class="kpi-label">Total Spend</div>
          <div class="kpi-val" id="kpiTotalSpend">$0.00</div>
          <div class="kpi-sub">Today: <span id="kpiTodaySpend">$0.00</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Saved by Cache</div>
          <div class="kpi-val" style="color:var(--green)" id="kpiSaved">$0.00</div>
          <div class="kpi-sub">Hit Rate: <span id="kpiHitRate">0%</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Blocked Loops</div>
          <div class="kpi-val" style="color:var(--red)" id="kpiLoops">0</div>
          <div class="kpi-sub">Budget Blocks: <span id="kpiBudgetBlocks">0</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Active Agents</div>
          <div class="kpi-val" id="kpiAgents">0 / 2</div>
          <div class="kpi-sub">Workspace isolated</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Monthly Calls</div>
          <div class="kpi-val" id="kpiCalls">0</div>
          <div class="kpi-sub">Quota: <span id="kpiQuota">1,000/mo</span></div>
        </div>
      </div>

      <!-- BYOK Upstream + Polar License -->
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2>🔐 Encrypted BYOK Upstream Provider</h2>
            <span id="upstreamStatusBadge" class="badge badge-free">DEFAULT</span>
          </div>
          <div id="upstreamMsg" class="alert-box hidden"></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;">
            <button class="btn btn-secondary btn-sm" type="button" onclick="presetUpstream('https://api.openai.com/v1')">OpenAI</button>
            <button class="btn btn-secondary btn-sm" type="button" onclick="presetUpstream('https://openrouter.ai/api/v1')">OpenRouter</button>
            <button class="btn btn-secondary btn-sm" type="button" onclick="presetUpstream('https://generativelanguage.googleapis.com/v1beta/openai')">Gemini</button>
            <button class="btn btn-secondary btn-sm" type="button" onclick="presetUpstream('mock://local')">mock://local (Zero-Key)</button>
          </div>
          <form onsubmit="saveUpstream(event)">
            <label for="upUrl">Upstream Base URL</label>
            <input id="upUrl" type="text" placeholder="https://api.openai.com/v1 or mock://local" />
            <label for="upKey">Upstream API Key (encrypted at rest; leave blank to keep current)</label>
            <input id="upKey" type="password" placeholder="sk-..." autocomplete="off" />
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
              <span class="mono" style="color:var(--muted)" id="upKeyMasked">No BYOK key saved</span>
              <div style="display:flex;gap:8px;">
                <button class="btn btn-secondary btn-sm" type="button" onclick="clearUpstreamKey()">Clear Key</button>
                <button class="btn btn-primary btn-sm" type="submit">Save Encrypted BYOK</button>
              </div>
            </div>
          </form>
        </div>

        <div class="card">
          <div class="card-head">
            <h2>💳 Plan &amp; Polar.sh License Activation</h2>
            <span id="licTierLabel" class="badge badge-free">FREE</span>
          </div>
          <p style="font-size:0.86rem;color:var(--muted);margin-bottom:14px;">
            Upgrade this workspace via Polar.sh, then paste your <code class="mono">polar_as_...</code> license key below to unlock immediately.
          </p>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px;">
            <a id="btnProUpgrade" class="btn btn-primary btn-sm" href="{pro_url}" target="_blank" rel="noopener">Upgrade Pro ($49/mo)</a>
            <a id="btnScaleUpgrade" class="btn btn-secondary btn-sm" href="{scale_url}" target="_blank" rel="noopener">Upgrade Scale ($199/mo)</a>
          </div>
          <div id="licMsg" class="alert-box hidden"></div>
          <form onsubmit="activateLicense(event)" style="display:flex;gap:8px;">
            <input id="licKeyInput" style="margin-bottom:0;" type="text" placeholder="Paste Polar.sh license key..." required />
            <button class="btn btn-primary btn-sm" type="submit">Activate</button>
          </form>
          <div id="licMeta" style="margin-top:10px;font-size:0.8rem;color:var(--muted);"></div>
        </div>
      </div>

      <!-- Create & Manage Agent Keys -->
      <div class="card">
        <div class="card-head">
          <h2>🔑 Agent API Keys (<code class="mono">{public_url}/v1</code>)</h2>
        </div>
        <div id="newKeyBanner" class="alert-box alert-ok hidden"></div>
        <div id="agentErr" class="alert-box alert-err hidden"></div>
        <form onsubmit="createAgent(event)" style="margin-bottom:18px;">
          <div class="form-row">
            <div>
              <label>Agent Name</label>
              <input id="agName" type="text" required placeholder="Support-Bot" />
            </div>
            <div>
              <label>Daily Cap ($)</label>
              <input id="agDaily" type="number" step="0.01" value="10" />
            </div>
            <div>
              <label>Monthly Cap ($)</label>
              <input id="agMonthly" type="number" step="0.01" value="100" />
            </div>
            <div>
              <label>Max RPM</label>
              <input id="agRpm" type="number" value="60" />
            </div>
            <div>
              <label>Loop Repeats</label>
              <input id="agLoopMax" type="number" value="4" min="2" />
            </div>
            <div>
              <label>Cache TTL (s)</label>
              <input id="agCacheTtl" type="number" value="300" min="0" />
            </div>
            <div>
              <label>Override Upstream (opt.)</label>
              <input id="agUpstream" type="text" placeholder="mock://local" />
            </div>
          </div>
          <button class="btn btn-primary btn-sm" type="submit">+ Create Agent Key</button>
        </form>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Key Prefix</th>
                <th>Status</th>
                <th>Daily / Monthly Spend</th>
                <th>Saved</th>
                <th>Loop Guard</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody id="agentsBody"></tbody>
          </table>
        </div>
      </div>

      <!-- Webhooks & Alerts -->
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2>📣 Alert Webhooks (Slack / Discord / Telegram)</h2>
            <button class="btn btn-secondary btn-sm" onclick="testWebhooks()">Send Test Alert</button>
          </div>
          <div id="whMsg" class="alert-box hidden"></div>
          <form onsubmit="createWebhook(event)" style="margin-bottom:14px;">
            <div class="form-row">
              <div>
                <label>Name</label>
                <input id="whName" type="text" required placeholder="Ops Slack" />
              </div>
              <div>
                <label>Provider</label>
                <select id="whProvider">
                  <option value="slack">Slack</option>
                  <option value="discord">Discord</option>
                  <option value="telegram">Telegram</option>
                  <option value="generic">Generic JSON</option>
                </select>
              </div>
            </div>
            <label>Webhook URL</label>
            <input id="whUrl" type="url" required placeholder="https://hooks.slack.com/services/..." />
            <label>Telegram Chat ID (Telegram only)</label>
            <input id="whChatId" type="text" placeholder="-1001234567890" />
            <button class="btn btn-primary btn-sm" type="submit">+ Add Webhook</button>
          </form>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Provider</th><th>URL</th><th></th></tr></thead>
              <tbody id="webhooksBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h2>🚨 Recent Alerts</h2></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Time</th><th>Agent</th><th>Event</th><th>Message</th></tr></thead>
              <tbody id="alertsBody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- Request Logs -->
      <div class="card">
        <div class="card-head"><h2>📊 Recent Proxy Requests</h2></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th><th>Agent</th><th>Model</th><th>Tokens</th>
                <th>Cost</th><th>Saved</th><th>Cache</th><th>Status</th><th>Latency</th>
              </tr>
            </thead>
            <tbody id="logsBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </div>

  <!-- Edit Agent Modal -->
  <div id="editModal" class="modal-bg hidden">
    <div class="modal">
      <div class="card-head">
        <h2>Edit Agent Guardrails</h2>
        <button class="btn btn-secondary btn-sm" onclick="closeEditModal()">✕</button>
      </div>
      <form onsubmit="saveEditAgent(event)">
        <input id="editAgentId" type="hidden" />
        <label>Daily Budget ($)</label>
        <input id="editDaily" type="number" step="0.01" required />
        <label>Monthly Budget ($)</label>
        <input id="editMonthly" type="number" step="0.01" required />
        <label>Max Requests / Min</label>
        <input id="editRpm" type="number" min="1" required />
        <label>Loop Max Repeats</label>
        <input id="editLoopMax" type="number" min="2" required />
        <label>Cache TTL (sec)</label>
        <input id="editCacheTtl" type="number" min="0" required />
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button class="btn btn-secondary btn-sm" type="button" onclick="closeEditModal()">Cancel</button>
          <button class="btn btn-primary btn-sm" type="submit">Save Changes</button>
        </div>
      </form>
    </div>
  </div>

  <script>
    let authMode = 'login';
    let cachedAgents = [];

    function esc(s) {{
      return String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
    }}
    function fmtTime(ts) {{
      if (!ts) return '-';
      return new Date(ts * 1000).toLocaleTimeString();
    }}
    function fmtUsd(v) {{ return '$' + Number(v || 0).toFixed(4); }}

    function switchAuthTab(mode) {{
      authMode = mode;
      document.getElementById('tabLogin').classList.toggle('active', mode === 'login');
      document.getElementById('tabSignup').classList.toggle('active', mode === 'signup');
      document.getElementById('wsField').classList.toggle('hidden', mode !== 'signup');
      document.getElementById('authSubmitBtn').textContent = mode === 'signup' ? 'Create Free Workspace' : 'Sign In';
      document.getElementById('authError').classList.add('hidden');
    }}

    async function api(path, opts = {{}}) {{
      const res = await fetch(path, {{
        credentials: 'same-origin',
        headers: {{ 'Content-Type': 'application/json', ...(opts.headers || {{}}) }},
        ...opts,
      }});
      const data = await res.json().catch(() => ({{}}));
      return {{ status: res.status, ok: res.ok, data }};
    }}

    async function submitAuth(e) {{
      e.preventDefault();
      const errBox = document.getElementById('authError');
      errBox.classList.add('hidden');
      const email = document.getElementById('authEmail').value.trim();
      const password = document.getElementById('authPassword').value;
      const workspace_name = document.getElementById('authWorkspace').value.trim();
      const ep = authMode === 'signup' ? '/api/auth/signup' : '/api/auth/login';
      const payload = authMode === 'signup' ? {{ email, password, workspace_name }} : {{ email, password }};
      const r = await api(ep, {{ method: 'POST', body: JSON.stringify(payload) }});
      if (!r.ok) {{
        errBox.textContent = r.data.error || 'Authentication failed.';
        errBox.classList.remove('hidden');
        return;
      }}
      enterApp(r.data);
    }}

    async function logout() {{
      await api('/api/auth/logout', {{ method: 'POST' }});
      document.getElementById('appView').classList.add('hidden');
      document.getElementById('authView').classList.remove('hidden');
    }}

    function enterApp(me) {{
      document.getElementById('authView').classList.add('hidden');
      document.getElementById('appView').classList.remove('hidden');
      document.getElementById('wsNameLabel').textContent = me.workspace.name;
      document.getElementById('userEmailLabel').textContent = me.user.email;
      refreshAll();
    }}

    async function refreshAll() {{
      const [ov, ag, up, lic, wh, al, lg] = await Promise.all([
        api('/api/overview'),
        api('/api/agents'),
        api('/api/workspace/upstream'),
        api('/api/license'),
        api('/api/webhooks'),
        api('/api/alerts?limit=25'),
        api('/api/logs?limit=40'),
      ]);
      if (ov.status === 401) {{ logout(); return; }}

      if (ov.ok) {{
        document.getElementById('kpiTotalSpend').textContent = fmtUsd(ov.data.total_spend_usd);
        document.getElementById('kpiTodaySpend').textContent = fmtUsd(ov.data.spend_today_usd);
        document.getElementById('kpiSaved').textContent = fmtUsd(ov.data.total_saved_usd);
        document.getElementById('kpiHitRate').textContent = ov.data.cache_hit_rate_pct + '%';
        document.getElementById('kpiLoops').textContent = ov.data.blocked_loops;
        document.getElementById('kpiBudgetBlocks').textContent = ov.data.blocked_budget;
        document.getElementById('kpiCalls').textContent = ov.data.requests_this_month;
      }}

      if (lic.ok) {{
        const L = lic.data;
        const tier = (L.plan_tier || 'free').toUpperCase();
        const cls = L.plan_tier === 'scale' ? 'badge badge-scale' : (L.plan_tier === 'pro' ? 'badge badge-pro' : 'badge badge-free');
        document.getElementById('planBadge').className = cls;
        document.getElementById('planBadge').textContent = tier;
        document.getElementById('licTierLabel').className = cls;
        document.getElementById('licTierLabel').textContent = tier + ' · ' + L.price_label;
        document.getElementById('kpiAgents').textContent = L.active_agents + ' / ' + (L.max_agents >= 10000 ? '∞' : L.max_agents);
        document.getElementById('kpiQuota').textContent = L.max_calls_mo > 0 ? (L.max_calls_mo.toLocaleString() + '/mo') : 'Unlimited';
        document.getElementById('btnProUpgrade').href = L.checkout_pro_url;
        document.getElementById('btnScaleUpgrade').href = L.checkout_scale_url;
        document.getElementById('licMeta').textContent = L.license_key_masked
          ? ('Active license: ' + L.license_key_masked + (L.customer_email ? ' (' + L.customer_email + ')' : ''))
          : 'No paid license active on this workspace.';
      }}

      if (up.ok) {{
        const U = up.data;
        document.getElementById('upUrl').value = U.upstream_url || '';
        document.getElementById('upKeyMasked').textContent = U.has_upstream_api_key
          ? ('Saved key: ' + U.upstream_api_key_masked)
          : 'No BYOK key saved';
        const b = document.getElementById('upstreamStatusBadge');
        if (U.is_mock) {{ b.className = 'badge badge-warn'; b.textContent = 'MOCK SANDBOX'; }}
        else if (U.has_upstream_api_key) {{ b.className = 'badge badge-ok'; b.textContent = 'ENCRYPTED BYOK'; }}
        else {{ b.className = 'badge badge-free'; b.textContent = 'NOT SET'; }}
      }}

      if (ag.ok) {{
        cachedAgents = ag.data.agents || [];
        document.getElementById('agentsBody').innerHTML = cachedAgents.length ? cachedAgents.map(a => `
          <tr>
            <td><strong>${{esc(a.name)}}</strong>${{a.upstream_url ? '<div class="mono" style="color:var(--muted);font-size:0.74rem;">' + esc(a.upstream_url) + '</div>' : ''}}</td>
            <td class="mono">${{esc(a.key_prefix)}}</td>
            <td><span class="badge ${{a.status === 'active' ? 'badge-ok' : 'badge-err'}}">${{esc(a.status)}}</span></td>
            <td class="mono">$${{Number(a.daily_spend_usd||0).toFixed(4)}} / $${{a.daily_budget_usd}}<br><span style="color:var(--muted)">$${{Number(a.monthly_spend_usd||0).toFixed(4)}} / $${{a.monthly_budget_usd}}</span></td>
            <td class="mono" style="color:var(--green)">$${{Number(a.saved_usd||0).toFixed(4)}}</td>
            <td class="mono">${{a.loop_max_repeats}}x / ${{a.loop_window_sec}}s</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-secondary btn-sm" onclick="openEditModal('${{esc(a.id)}}')">Edit</button>
              ${{a.status === 'active' ? `<button class="btn btn-danger btn-sm" onclick="revokeAgent('${{esc(a.id)}}')">Revoke</button>` : ''}}
            </td>
          </tr>
        `).join('') : '<tr><td colspan="7" style="color:var(--muted);text-align:center;">No agent keys yet. Create your first key above.</td></tr>';
      }}

      if (wh.ok) {{
        const list = wh.data.webhooks || [];
        document.getElementById('webhooksBody').innerHTML = list.length ? list.map(w => `
          <tr>
            <td>${{esc(w.name)}}</td>
            <td><span class="badge badge-free">${{esc(w.provider)}}</span></td>
            <td class="mono" style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${{esc(w.url)}}</td>
            <td><button class="btn btn-danger btn-sm" onclick="deleteWebhook('${{esc(w.id)}}')">Del</button></td>
          </tr>
        `).join('') : '<tr><td colspan="4" style="color:var(--muted);text-align:center;">No webhooks configured.</td></tr>';
      }}

      if (al.ok) {{
        const list = al.data.alerts || [];
        document.getElementById('alertsBody').innerHTML = list.length ? list.map(x => `
          <tr>
            <td class="mono">${{fmtTime(x.created_at)}}</td>
            <td>${{esc(x.agent_name)}}</td>
            <td><span class="badge ${{x.severity === 'critical' ? 'badge-err' : 'badge-warn'}}">${{esc(x.event_type)}}</span></td>
            <td>${{esc(x.message)}}</td>
          </tr>
        `).join('') : '<tr><td colspan="4" style="color:var(--muted);text-align:center;">No alerts fired yet.</td></tr>';
      }}

      if (lg.ok) {{
        const list = lg.data.logs || [];
        document.getElementById('logsBody').innerHTML = list.length ? list.map(x => `
          <tr>
            <td class="mono">${{fmtTime(x.created_at)}}</td>
            <td>${{esc(x.agent_name)}}</td>
            <td class="mono">${{esc(x.model)}}</td>
            <td class="mono">${{x.prompt_tokens}}+${{x.completion_tokens}}</td>
            <td class="mono">${{fmtUsd(x.cost_usd)}}</td>
            <td class="mono" style="color:var(--green)">${{fmtUsd(x.saved_usd)}}</td>
            <td><span class="badge ${{x.cache_status === 'HIT' ? 'badge-ok' : 'badge-free'}}">${{esc(x.cache_status)}}</span></td>
            <td><span class="badge ${{x.status_code === 200 ? 'badge-ok' : 'badge-err'}}">${{x.status_code}}${{x.blocked_reason ? ' ' + esc(x.blocked_reason) : ''}}</span></td>
            <td class="mono">${{x.latency_ms}}ms</td>
          </tr>
        `).join('') : '<tr><td colspan="9" style="color:var(--muted);text-align:center;">No proxy requests yet.</td></tr>';
      }}
    }}

    function presetUpstream(url) {{ document.getElementById('upUrl').value = url; }}

    async function saveUpstream(e) {{
      e.preventDefault();
      const box = document.getElementById('upstreamMsg');
      box.classList.add('hidden');
      const body = {{ upstream_url: document.getElementById('upUrl').value.trim() }};
      const k = document.getElementById('upKey').value.trim();
      if (k) body.upstream_api_key = k;
      const r = await api('/api/workspace/upstream', {{ method: 'PUT', body: JSON.stringify(body) }});
      box.className = 'alert-box ' + (r.ok ? 'alert-ok' : 'alert-err');
      box.textContent = r.ok ? 'Encrypted BYOK upstream saved.' : (r.data.error || 'Failed to save.');
      box.classList.remove('hidden');
      document.getElementById('upKey').value = '';
      if (r.ok) refreshAll();
    }}

    async function clearUpstreamKey() {{
      const r = await api('/api/workspace/upstream', {{ method: 'PUT', body: JSON.stringify({{ clear_api_key: true }}) }});
      if (r.ok) refreshAll();
    }}

    async function activateLicense(e) {{
      e.preventDefault();
      const box = document.getElementById('licMsg');
      box.classList.add('hidden');
      const key = document.getElementById('licKeyInput').value.trim();
      const r = await api('/api/license/activate', {{ method: 'POST', body: JSON.stringify({{ license_key: key }}) }});
      box.className = 'alert-box ' + (r.ok ? 'alert-ok' : 'alert-err');
      box.textContent = r.ok ? ('Activated ' + r.data.limits.plan_tier.toUpperCase() + ' tier!') : (r.data.error || 'Activation failed.');
      box.classList.remove('hidden');
      if (r.ok) {{ document.getElementById('licKeyInput').value = ''; refreshAll(); }}
    }}

    async function createAgent(e) {{
      e.preventDefault();
      const err = document.getElementById('agentErr');
      const banner = document.getElementById('newKeyBanner');
      err.classList.add('hidden');
      const payload = {{
        name: document.getElementById('agName').value.trim(),
        daily_budget_usd: parseFloat(document.getElementById('agDaily').value || '10'),
        monthly_budget_usd: parseFloat(document.getElementById('agMonthly').value || '100'),
        max_req_per_min: parseInt(document.getElementById('agRpm').value || '60', 10),
        loop_max_repeats: parseInt(document.getElementById('agLoopMax').value || '4', 10),
        cache_ttl_sec: parseInt(document.getElementById('agCacheTtl').value || '300', 10),
        upstream_url: document.getElementById('agUpstream').value.trim(),
      }};
      const r = await api('/api/agents', {{ method: 'POST', body: JSON.stringify(payload) }});
      if (!r.ok) {{
        err.textContent = r.data.error || 'Failed to create agent key.';
        err.classList.remove('hidden');
        return;
      }}
      banner.innerHTML = '<strong>New Agent Key (copy now — shown once):</strong> <code class="mono">' + esc(r.data.agent.api_key) + '</code>';
      banner.classList.remove('hidden');
      document.getElementById('agName').value = '';
      document.getElementById('agUpstream').value = '';
      refreshAll();
    }}

    function openEditModal(id) {{
      const a = cachedAgents.find(x => x.id === id);
      if (!a) return;
      document.getElementById('editAgentId').value = a.id;
      document.getElementById('editDaily').value = a.daily_budget_usd;
      document.getElementById('editMonthly').value = a.monthly_budget_usd;
      document.getElementById('editRpm').value = a.max_req_per_min;
      document.getElementById('editLoopMax').value = a.loop_max_repeats;
      document.getElementById('editCacheTtl').value = a.cache_ttl_sec;
      document.getElementById('editModal').classList.remove('hidden');
    }}
    function closeEditModal() {{ document.getElementById('editModal').classList.add('hidden'); }}

    async function saveEditAgent(e) {{
      e.preventDefault();
      const id = document.getElementById('editAgentId').value;
      const r = await api('/api/agents/' + encodeURIComponent(id), {{
        method: 'PATCH',
        body: JSON.stringify({{
          daily_budget_usd: parseFloat(document.getElementById('editDaily').value),
          monthly_budget_usd: parseFloat(document.getElementById('editMonthly').value),
          max_req_per_min: parseInt(document.getElementById('editRpm').value, 10),
          loop_max_repeats: parseInt(document.getElementById('editLoopMax').value, 10),
          cache_ttl_sec: parseInt(document.getElementById('editCacheTtl').value, 10),
        }})
      }});
      if (r.ok) {{ closeEditModal(); refreshAll(); }}
    }}

    async function revokeAgent(id) {{
      if (!confirm('Revoke this agent key immediately?')) return;
      await api('/api/agents/' + encodeURIComponent(id) + '/revoke', {{ method: 'POST' }});
      refreshAll();
    }}

    async function createWebhook(e) {{
      e.preventDefault();
      const r = await api('/api/webhooks', {{
        method: 'POST',
        body: JSON.stringify({{
          name: document.getElementById('whName').value.trim(),
          provider: document.getElementById('whProvider').value,
          url: document.getElementById('whUrl').value.trim(),
          telegram_chat_id: document.getElementById('whChatId').value.trim(),
        }})
      }});
      const box = document.getElementById('whMsg');
      box.className = 'alert-box ' + (r.ok ? 'alert-ok' : 'alert-err');
      box.textContent = r.ok ? 'Webhook registered.' : (r.data.error || 'Failed to add webhook.');
      box.classList.remove('hidden');
      if (r.ok) {{
        document.getElementById('whName').value = '';
        document.getElementById('whUrl').value = '';
        refreshAll();
      }}
    }}

    async function deleteWebhook(id) {{
      await api('/api/webhooks/' + encodeURIComponent(id), {{ method: 'DELETE' }});
      refreshAll();
    }}

    async function testWebhooks() {{
      const r = await api('/api/webhooks/test', {{ method: 'POST' }});
      const box = document.getElementById('whMsg');
      box.className = 'alert-box alert-ok';
      box.textContent = 'Test alert dispatched to ' + (r.data.dispatched || 0) + ' webhook(s).';
      box.classList.remove('hidden');
      refreshAll();
    }}

    (async function boot() {{
      const params = new URLSearchParams(window.location.search);
      if (params.get('mode') === 'signup') switchAuthTab('signup');
      const me = await api('/api/auth/me');
      if (me.ok && me.data.authenticated) enterApp(me.data);
    }})();
  </script>
</body>
</html>
"""
