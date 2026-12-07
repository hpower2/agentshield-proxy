"""High-converting dark-mode SaaS landing page served at GET /."""

from __future__ import annotations

import html

from .config import Settings


def render_landing_html(settings: Settings) -> str:
    pro_url = html.escape(settings.polar_pro_checkout_url, quote=True)
    scale_url = html.escape(settings.polar_scale_checkout_url, quote=True)
    public_url = html.escape(settings.public_base_url, quote=True)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AgentShield Proxy — Stop Runaway AI Agent Loops Before They Burn $500 Overnight</title>
  <meta name="description" content="Drop-in OpenAI-compatible firewall for AI agents: hard dollar kill-switches, runaway loop circuit-breakers, SQLite response caching saving 30-60%, and instant Slack/Discord/Telegram alerts." />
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
    html {{ scroll-behavior: smooth; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at 18% 0%, rgba(56,189,248,0.12), transparent 38%),
                  radial-gradient(circle at 82% 8%, rgba(99,102,241,0.14), transparent 40%),
                  var(--bg);
      color: var(--text);
      line-height: 1.55;
      min-height: 100vh;
    }}
    a {{ color: inherit; text-decoration: none; }}
    .container {{ max-width: 1120px; margin: 0 auto; padding: 0 24px; }}

    /* Nav */
    header {{
      position: sticky; top: 0; z-index: 40;
      backdrop-filter: blur(12px);
      background: rgba(7, 9, 15, 0.8);
      border-bottom: 1px solid rgba(30, 41, 59, 0.7);
    }}
    .nav {{
      display: flex; align-items: center; justify-content: space-between;
      height: 68px; gap: 16px;
    }}
    .brand {{
      display: flex; align-items: center; gap: 10px;
      font-weight: 800; font-size: 1.08rem; letter-spacing: -0.02em;
    }}
    .brand-icon {{
      width: 32px; height: 32px; border-radius: 8px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      display: grid; place-items: center; font-size: 16px;
      box-shadow: 0 0 24px rgba(56,189,248,0.3);
    }}
    .nav-links {{ display: flex; align-items: center; gap: 24px; font-size: 0.92rem; color: var(--muted); }}
    .nav-links a:hover {{ color: var(--text); }}
    .nav-actions {{ display: flex; align-items: center; gap: 12px; }}

    /* Buttons */
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      padding: 10px 18px; border-radius: 10px; font-weight: 600; font-size: 0.92rem;
      border: 1px solid transparent; cursor: pointer; transition: all 0.16s ease;
    }}
    .btn-primary {{
      background: linear-gradient(135deg, #38bdf8, #6366f1);
      color: #fff;
      box-shadow: 0 8px 28px rgba(56,189,248,0.25);
    }}
    .btn-primary:hover {{ transform: translateY(-1px); filter: brightness(1.08); }}
    .btn-secondary {{
      background: rgba(255,255,255,0.04);
      border-color: var(--border);
      color: var(--text);
    }}
    .btn-secondary:hover {{ border-color: #475569; background: rgba(255,255,255,0.08); }}
    .btn-lg {{ padding: 14px 24px; font-size: 1rem; border-radius: 12px; }}

    /* Hero */
    .hero {{ padding: 84px 0 56px; text-align: center; }}
    .pill {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 14px; border-radius: 999px;
      background: rgba(56,189,248,0.1); border: 1px solid rgba(56,189,248,0.28);
      color: #7dd3fc; font-size: 0.82rem; font-weight: 600; margin-bottom: 24px;
    }}
    .hero h1 {{
      font-size: clamp(2.2rem, 5vw, 3.7rem);
      font-weight: 800; letter-spacing: -0.035em; line-height: 1.08;
      max-width: 880px; margin: 0 auto 20px;
      background: linear-gradient(180deg, #ffffff 0%, #cbd5e1 100%);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }}
    .hero p {{
      max-width: 680px; margin: 0 auto 32px;
      color: var(--muted); font-size: 1.12rem;
    }}
    .hero-cta {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; margin-bottom: 44px; }}
    .trust-strip {{
      display: flex; flex-wrap: wrap; justify-content: center; gap: 28px;
      color: #64748b; font-size: 0.86rem; font-weight: 600;
    }}
    .trust-strip span {{ display: inline-flex; align-items: center; gap: 6px; }}
    .dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--green); display: inline-block; }}

    /* Code Box */
    .code-section {{ padding: 24px 0 72px; }}
    .code-card {{
      max-width: 820px; margin: 0 auto;
      background: var(--bg-elev);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 24px 70px rgba(0,0,0,0.55);
    }}
    .code-head {{
      display: flex; align-items: center; justify-content: space-between;
      padding: 12px 18px; border-bottom: 1px solid var(--border);
      background: rgba(17,23,38,0.85);
    }}
    .code-tabs {{ display: flex; gap: 8px; }}
    .code-tab {{
      background: transparent; border: 1px solid transparent; color: var(--muted);
      padding: 6px 12px; border-radius: 8px; font-size: 0.84rem; font-weight: 600; cursor: pointer;
    }}
    .code-tab.active {{
      color: var(--text); background: rgba(56,189,248,0.12); border-color: rgba(56,189,248,0.3);
    }}
    .copy-btn {{
      background: rgba(255,255,255,0.05); border: 1px solid var(--border);
      color: var(--muted); padding: 6px 12px; border-radius: 8px;
      font-size: 0.8rem; font-weight: 600; cursor: pointer;
    }}
    .copy-btn:hover {{ color: var(--text); border-color: #475569; }}
    pre {{
      padding: 22px 24px; overflow-x: auto; font-size: 0.9rem; line-height: 1.65;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      color: #e2e8f0;
    }}
    .hl-add {{
      display: inline-block; width: 100%;
      background: rgba(16,185,129,0.14); border-left: 3px solid var(--green);
      padding-left: 10px; margin-left: -13px; color: #6ee7b7;
    }}
    .c-muted {{ color: #64748b; }}
    .c-kw {{ color: #c084fc; }}
    .c-str {{ color: #38bdf8; }}

    /* Features */
    section.block {{ padding: 68px 0; }}
    .section-head {{ text-align: center; max-width: 660px; margin: 0 auto 44px; }}
    .section-head h2 {{ font-size: clamp(1.7rem, 3.2vw, 2.35rem); font-weight: 800; letter-spacing: -0.025em; margin-bottom: 12px; }}
    .section-head p {{ color: var(--muted); font-size: 1.02rem; }}
    .grid-4 {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px;
    }}
    .feat-card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 14px; padding: 24px;
      transition: border-color 0.16s ease, transform 0.16s ease;
    }}
    .feat-card:hover {{ border-color: rgba(56,189,248,0.45); transform: translateY(-2px); }}
    .feat-icon {{
      width: 42px; height: 42px; border-radius: 10px;
      display: grid; place-items: center; font-size: 1.2rem; margin-bottom: 16px;
      background: rgba(56,189,248,0.12); border: 1px solid rgba(56,189,248,0.22);
    }}
    .feat-card h3 {{ font-size: 1.08rem; font-weight: 700; margin-bottom: 8px; }}
    .feat-card p {{ color: var(--muted); font-size: 0.92rem; }}

    /* Pricing */
    .pricing-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 22px;
      align-items: stretch;
    }}
    .price-card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 16px; padding: 28px; display: flex; flex-direction: column;
      position: relative;
    }}
    .price-card.popular {{
      border-color: var(--accent);
      background: linear-gradient(180deg, rgba(56,189,248,0.09) 0%, var(--card) 42%);
      box-shadow: 0 20px 60px rgba(56,189,248,0.14);
    }}
    .pop-badge {{
      position: absolute; top: -12px; right: 20px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: #fff; font-size: 0.74rem; font-weight: 800; letter-spacing: 0.04em;
      padding: 4px 12px; border-radius: 999px; text-transform: uppercase;
    }}
    .price-tier {{ font-size: 1.05rem; font-weight: 700; color: #cbd5e1; margin-bottom: 8px; }}
    .price-amt {{ font-size: 2.5rem; font-weight: 800; letter-spacing: -0.03em; margin-bottom: 6px; }}
    .price-amt span {{ font-size: 0.95rem; font-weight: 500; color: var(--muted); }}
    .price-desc {{ color: var(--muted); font-size: 0.9rem; margin-bottom: 22px; }}
    .price-list {{ list-style: none; display: flex; flex-direction: column; gap: 11px; margin-bottom: 28px; flex: 1; }}
    .price-list li {{ font-size: 0.92rem; color: #cbd5e1; display: flex; align-items: center; gap: 10px; }}
    .check {{ color: var(--green); font-weight: 800; }}

    footer {{
      border-top: 1px solid var(--border);
      padding: 36px 0; margin-top: 40px;
      color: #64748b; font-size: 0.88rem;
    }}
    .foot-row {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; }}
    @media (max-width: 720px) {{
      .nav-links {{ display: none; }}
      .hero {{ padding: 56px 0 36px; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="container nav">
      <a class="brand" href="/">
        <span class="brand-icon">🛡️</span>
        <span>AgentShield Proxy</span>
      </a>
      <nav class="nav-links">
        <a href="#quickstart">1-Line Setup</a>
        <a href="#features">Features</a>
        <a href="#pricing">Pricing</a>
        <a href="https://github.com/hpower2/agentshield-proxy" target="_blank" rel="noopener">GitHub</a>
      </nav>
      <div class="nav-actions">
        <a class="btn btn-secondary" href="/app">Sign In</a>
        <a class="btn btn-primary" href="/app?mode=signup">Start Free</a>
      </div>
    </div>
  </header>

  <main>
    <section class="hero">
      <div class="container">
        <div class="pill">⚡ v2.0 Multi-Tenant Cloud &amp; Self-Hosted Firewall</div>
        <h1>Stop Runaway AI Agent Loops Before They Burn $500 Overnight</h1>
        <p>
          Drop-in OpenAI-compatible proxy for autonomous agents. Enforce hard daily &amp; monthly dollar caps,
          auto-kill infinite retry loops, cache deterministic responses to cut LLM bills by 30–60%, and get
          instant Slack, Discord &amp; Telegram alerts.
        </p>
        <div class="hero-cta">
          <a class="btn btn-primary btn-lg" href="/app?mode=signup">Start Free (1,000 calls/mo) →</a>
          <a class="btn btn-secondary btn-lg" href="https://github.com/hpower2/agentshield-proxy" target="_blank" rel="noopener">View GitHub Open-Source</a>
        </div>
        <div class="trust-strip">
          <span><i class="dot"></i> Encrypted BYOK (OpenAI, OpenRouter, Anthropic, Gemini)</span>
          <span><i class="dot"></i> Zero-Key <code>mock://local</code> Sandbox Included</span>
          <span><i class="dot"></i> Sub-2ms SQLite WAL Proxy Overhead</span>
        </div>
      </div>
    </section>

    <section id="quickstart" class="code-section">
      <div class="container">
        <div class="code-card">
          <div class="code-head">
            <div class="code-tabs">
              <button class="code-tab active" onclick="showTab('ts', this)">TypeScript / Node</button>
              <button class="code-tab" onclick="showTab('py', this)">Python</button>
              <button class="code-tab" onclick="showTab('curl', this)">cURL</button>
            </div>
            <button class="copy-btn" id="copyBtn" onclick="copyCode()">Copy Snippet</button>
          </div>
          <pre id="code-ts"><span class="c-kw">import</span> OpenAI <span class="c-kw">from</span> <span class="c-str">"openai"</span>;

<span class="c-kw">const</span> client = <span class="c-kw">new</span> OpenAI({{
  apiKey: process.env.AGENTSHIELD_API_KEY, <span class="c-muted">// as_live_...</span>
<span class="hl-add">  baseURL: "{public_url}/v1",</span>
}});

<span class="c-kw">const</span> res = <span class="c-kw">await</span> client.chat.completions.create({{
  model: <span class="c-str">"gpt-4o-mini"</span>,
  temperature: 0,
  messages: [{{ role: <span class="c-str">"user"</span>, content: <span class="c-str">"Summarize today's billing alerts"</span> }}],
}});</pre>
          <pre id="code-py" style="display:none"><span class="c-kw">from</span> openai <span class="c-kw">import</span> OpenAI

client = OpenAI(
    api_key=<span class="c-str">"as_live_your_agent_key"</span>,
<span class="hl-add">    base_url="{public_url}/v1",</span>
)

resp = client.chat.completions.create(
    model=<span class="c-str">"gpt-4o-mini"</span>,
    temperature=0,
    messages=[{{"role": <span class="c-str">"user"</span>, "content": <span class="c-str">"Summarize today's billing alerts"</span>}}],
)</pre>
          <pre id="code-curl" style="display:none">curl {public_url}/v1/chat/completions \\
  -H <span class="c-str">"Authorization: Bearer as_live_your_agent_key"</span> \\
  -H <span class="c-str">"Content-Type: application/json"</span> \\
  -d '{{"model":"gpt-4o-mini","temperature":0,"messages":[{{"role":"user","content":"Hello!"}}]}}'</pre>
        </div>
      </div>
    </section>

    <section id="features" class="block">
      <div class="container">
        <div class="section-head">
          <h2>Production Guardrails Built for Autonomous Agents</h2>
          <p>Everything you need to ship LangGraph, CrewAI, AutoGen, or custom tool-calling agents without waking up to a surprise invoice.</p>
        </div>
        <div class="grid-4">
          <div class="feat-card">
            <div class="feat-icon">🛑</div>
            <h3>Hard Dollar Kill-Switch</h3>
            <p>Set exact daily and monthly USD budgets per agent key. When an agent hits its cap, AgentShield returns HTTP 429 before the upstream call is ever billed.</p>
          </div>
          <div class="feat-card">
            <div class="feat-icon">🔁</div>
            <h3>Loop Circuit-Breaker</h3>
            <p>Detects identical normalized prompts repeating inside a sliding window and trips an atomic circuit-breaker before runaway retries drain your balance.</p>
          </div>
          <div class="feat-card">
            <div class="feat-icon">⚡</div>
            <h3>SQLite Response Cache (30–60% Savings)</h3>
            <p>Deterministic calls (temperature ≤ 0.2) are cached automatically with per-agent TTLs, returning instant HITs and tracking exact USD saved.</p>
          </div>
          <div class="feat-card">
            <div class="feat-icon">📣</div>
            <h3>Slack, Discord &amp; Telegram Alerts</h3>
            <p>Real-time webhook notifications the second a budget cap or runaway loop trips, with encrypted BYOK upstream keys isolated per workspace.</p>
          </div>
        </div>
      </div>
    </section>

    <section id="pricing" class="block">
      <div class="container">
        <div class="section-head">
          <h2>Simple, Predictable Pricing</h2>
          <p>Start free with 1,000 calls/mo. Upgrade anytime with instant Polar.sh license key activation.</p>
        </div>
        <div class="pricing-grid">
          <div class="price-card">
            <div class="price-tier">Free</div>
            <div class="price-amt">$0<span>/mo</span></div>
            <div class="price-desc">Perfect for solo builders testing agent guardrails.</div>
            <ul class="price-list">
              <li><span class="check">✓</span> Up to 2 active agent keys</li>
              <li><span class="check">✓</span> 1,000 proxy calls / month</li>
              <li><span class="check">✓</span> Hard budget caps &amp; loop breaker</li>
              <li><span class="check">✓</span> SQLite response cache + mock sandbox</li>
            </ul>
            <a class="btn btn-secondary" href="/app?mode=signup">Start Free</a>
          </div>

          <div class="price-card popular">
            <span class="pop-badge">Popular</span>
            <div class="price-tier">Pro</div>
            <div class="price-amt">$49<span>/mo</span></div>
            <div class="price-desc">For production AI teams running autonomous workflows 24/7.</div>
            <ul class="price-list">
              <li><span class="check">✓</span> Up to 25 active agent keys</li>
              <li><span class="check">✓</span> 100,000 proxy calls / month</li>
              <li><span class="check">✓</span> Encrypted BYOK OpenAI / OpenRouter / Anthropic / Gemini</li>
              <li><span class="check">✓</span> Unlimited Slack, Discord &amp; Telegram alerts</li>
            </ul>
            <a class="btn btn-primary" href="{pro_url}" target="_blank" rel="noopener">Upgrade to Pro ($49/mo)</a>
          </div>

          <div class="price-card">
            <div class="price-tier">Scale</div>
            <div class="price-amt">$199<span>/mo</span></div>
            <div class="price-desc">Unlimited scale for high-volume multi-agent fleets.</div>
            <ul class="price-list">
              <li><span class="check">✓</span> Unlimited active agent keys</li>
              <li><span class="check">✓</span> Unlimited proxy calls / month</li>
              <li><span class="check">✓</span> Priority support &amp; dedicated self-host Docker image</li>
              <li><span class="check">✓</span> Full Polar.sh team license key</li>
            </ul>
            <a class="btn btn-secondary" href="{scale_url}" target="_blank" rel="noopener">Upgrade to Scale ($199/mo)</a>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer>
    <div class="container foot-row">
      <div>© 2026 AgentShield Proxy · Multi-Tenant AI Agent Firewall</div>
      <div style="display:flex;gap:18px;">
        <a href="/app">Dashboard</a>
        <a href="/healthz">Status</a>
        <a href="https://github.com/hpower2/agentshield-proxy" target="_blank" rel="noopener">GitHub</a>
      </div>
    </div>
  </footer>

  <script>
    let currentTab = 'ts';
    function showTab(tab, btn) {{
      currentTab = tab;
      ['ts', 'py', 'curl'].forEach(t => {{
        document.getElementById('code-' + t).style.display = (t === tab) ? 'block' : 'none';
      }});
      document.querySelectorAll('.code-tab').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }}
    function copyCode() {{
      const el = document.getElementById('code-' + currentTab);
      navigator.clipboard.writeText(el.innerText).then(() => {{
        const b = document.getElementById('copyBtn');
        b.textContent = 'Copied!';
        setTimeout(() => b.textContent = 'Copy Snippet', 1600);
      }});
    }}
  </script>
</body>
</html>
"""
