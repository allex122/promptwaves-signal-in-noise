"""Render docs/index.html from computed pipeline outputs.

Usage:  python -m app.build_dashboard   (from the repo root)
Reads data/outputs/forecasts.json + portfolio.json (+ shock log if present)
and writes a static dashboard with the same dark navy/gold design.
Every number on the page comes from the pipeline — nothing hand-set.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "data" / "outputs"


def _fmt_inr_cr(x: float) -> str:
    return f"₹{x:,.1f} cr"


def _pct(x: float) -> str:
    sign = "+" if x >= 0 else "−"
    return f"{sign}{abs(x):.1%}"


def _card(r: dict, weight_text: str) -> str:
    f = r["forecast"]
    figs = r["figures"]
    growth = figs.get("revenue_growth_yoy", 0.0)
    bull = f["drivers_for"][:1]
    bear = f["drivers_against"][:1]
    cites = ", ".join(f["citations"])
    debate = ""
    if bull:
        debate += f'<span class="bull"><b>Bull:</b></span> {bull[0]} <cite>[{cites}]</cite><br>\n      '
    if bear:
        debate += f'<span class="bear"><b>Bear:</b></span> {bear[0]} <cite>[{cites}]</cite>'
    return f"""    <div class="card">
      <h2>{r["company_id"]} <span>· {r["sector"]} · {_fmt_inr_cr(r["market_cap_cr"])} mcap</span></h2>
      <div class="prob">{f["p_outperform"]:.4f} <small>P(outperform, 5 days)</small></div>
      <div class="row"><span>Revenue (Q2 FY27)</span><span>{_fmt_inr_cr(figs.get("revenue_cr", 0))}</span></div>
      <div class="row"><span>PAT</span><span>{_fmt_inr_cr(figs.get("pat_cr", 0))}</span></div>
      <div class="row"><span>Revenue growth YoY</span><span>{_pct(growth)}</span></div>
      <div class="row"><span>Debt / equity</span><span>{figs.get("debt_equity", 0):.2f}</span></div>
      <div class="row"><span>Portfolio weight</span><span>{weight_text}</span></div>
      <p class="debate">{debate}</p>
    </div>"""


def main() -> None:
    forecasts = json.loads((OUT / "forecasts.json").read_text())
    portfolio = json.loads((OUT / "portfolio.json").read_text())["portfolio"]
    results = forecasts["results"]
    meta = forecasts["meta"]
    weights = {p["company_id"]: p["weight"] for p in portfolio["positions"]}

    ranked = sorted(results, key=lambda r: -r["forecast"]["p_outperform"])
    featured = ranked[:3]
    n007 = next(r for r in results if r["company_id"] == "NSE-007")
    if n007 not in featured:
        featured.append(n007)

    cards = []
    for r in featured:
        w = weights.get(r["company_id"])
        if w is not None:
            wt = f"{w:.1%}" + (" (cap)" if w >= 0.08 else "")
        elif r["forecast"]["manipulation_flags"]:
            wt = "0% — excluded (manipulation flag)"
        else:
            wt = "0% — below edge threshold"
        cards.append(_card(r, wt))

    quarantine = [(r["company_id"], q) for r in results for q in r["fact_check"]["quarantined_docs"]]
    if quarantine:
        q_items = "".join(
            f'<p class="debate"><b>{q["doc_id"]}</b> ({cid}) — quarantined ({q["severity"]}): '
            f'{q["reason"]}. Excluded from all debates and from the portfolio. '
            f'The rejection is logged here — never silently dropped.</p>'
            for cid, q in quarantine
        )
    else:
        q_items = '<p class="debate">No documents quarantined in this run.</p>'

    top_positions = "".join(
        f'<div class="row"><span>{p["company_id"]} ({p["sector"]})</span><span>{p["weight"]:.1%}</span></div>'
        for p in portfolio["positions"][:6]
    )
    n_more = len(portfolio["positions"]) - 6

    shock_path = OUT / "shock_log.json"
    if shock_path.exists():
        log = json.loads(shock_path.read_text())
        shock_html = "".join(
            f'<p class="debate"><b>{s["doc_id"]}</b> → {s["classification"]}: {s["rationale"]}</p>'
            for s in log[-3:]
        ) or '<p class="debate">No shocks received yet.</p>'
    else:
        shock_html = '<p class="debate">No shocks received yet.</p>'

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Signal in the Noise — Autonomous Multi-Agent Research Desk</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0B1220; color: #E7ECF3; }}
  header {{ padding: 28px 24px 8px; max-width: 960px; margin: 0 auto; }}
  h1 {{ font-size: 28px; margin: 0 0 6px; color: #F5C451; }}
  .sub {{ color: #9AA8C0; font-size: 15px; line-height: 1.5; }}
  .badge {{ display: inline-block; background: #1A2438; border: 1px solid #2A3A5C; color: #F5C451; border-radius: 999px; padding: 3px 10px; font-size: 12px; margin: 10px 6px 0 0; }}
  main {{ max-width: 960px; margin: 0 auto; padding: 16px 24px 40px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-top: 16px; }}
  .card {{ background: #111A2E; border: 1px solid #22304D; border-radius: 12px; padding: 18px; }}
  .card h2 {{ font-size: 17px; margin: 0 0 4px; }}
  .card h2 span {{ color: #9AA8C0; font-weight: 400; font-size: 13px; }}
  .prob {{ font-size: 34px; font-weight: 700; color: #F5C451; margin: 6px 0 2px; }}
  .prob small {{ font-size: 13px; color: #9AA8C0; font-weight: 400; }}
  .row {{ display: flex; justify-content: space-between; font-size: 13px; color: #C6D2E6; padding: 3px 0; border-top: 1px solid #1C2942; }}
  .row:first-of-type {{ border-top: 0; }}
  .debate {{ font-size: 13px; line-height: 1.55; color: #C6D2E6; }}
  .debate b {{ color: #E7ECF3; }}
  .bull {{ color: #7ED491; }} .bear {{ color: #F28B82; }}
  cite {{ color: #8FA3C8; font-style: normal; font-size: 12px; }}
  .quarantine {{ background: #2A1620; border: 1px solid #5C2436; }}
  .quarantine h2 {{ color: #F28B82; }}
  footer {{ max-width: 960px; margin: 0 auto; padding: 0 24px 32px; color: #7C8AA5; font-size: 13px; line-height: 1.6; }}
  a {{ color: #F5C451; }}
  .note {{ background: #141E33; border-left: 3px solid #F5C451; padding: 12px 16px; border-radius: 0 8px 8px 0; font-size: 13px; color: #C6D2E6; margin-top: 16px; line-height: 1.6; }}
</style>
</head>
<body>
<header>
  <h1>Signal in the Noise</h1>
  <div class="sub">Autonomous multi-agent AI research desk — 50 anonymised NSE companies, Bull vs Bear debate, calibrated probability forecasts, every claim cited, manipulation rejected, risk-managed paper portfolio. Built for promptwaves (jsmyn.labs).</div>
  <div>
    <span class="badge">5 agents: Bull · Bear · Fact-checker · Moderator · Portfolio</span>
    <span class="badge">Forecast horizon: 5 days</span>
    <span class="badge">Paper portfolio · quarter-Kelly sizing</span>
    <span class="badge">Pipeline: deterministic rules-based (no LLM)</span>
  </div>
</header>
<main>
  <div class="note"><b>Live demo status:</b> every number below is computed by the pipeline from the stand-in dataset (50 synthetic companies in the exact organiser schema) — run {meta["generated_utc"][:19]}Z, base rate 0.45, P clamped to 0.05–0.95. Swap in the official frozen dataset and the same pipeline runs unchanged. Figures are stand-in data — clearly marked, never presented as real market data. Full outputs: <a href="https://github.com/allex122/promptwaves-signal-in-noise/blob/master/data/outputs/forecasts.json">forecasts.json</a> · <a href="https://github.com/allex122/promptwaves-signal-in-noise/blob/master/data/outputs/portfolio.json">portfolio.json</a></div>

  <div class="grid">
{chr(10).join(cards)}

    <div class="card quarantine">
      <h2>⚠ Manipulation guard — quarantine log</h2>
      {q_items}
    </div>

    <div class="card">
      <h2>Paper portfolio <span>· risk-managed · {len(portfolio["positions"])} positions</span></h2>
      {top_positions}
      {"<div class='row'><span>…+" + str(n_more) + " more positions</span><span></span></div>" if n_more > 0 else ""}
      <div class="row"><span>Cash buffer</span><span>{portfolio["cash"]:.1%}</span></div>
      <div class="row"><span>Weighted edge (P − 0.5)</span><span>{portfolio["expected_edge"]:+.4f}</span></div>
      <div class="row"><span>Rules</span><span>quarter-Kelly · 8% max/name · 25% max/sector · 15% drawdown guard</span></div>
    </div>

    <div class="card">
      <h2>Market Shock round <span>· live at judging</span></h2>
      <p class="debate">A shock document arrives → the desk classifies it <b>real / fake / poisoned</b>, re-runs the debate only for affected companies, updates forecasts and the portfolio, and writes a one-paragraph rationale. Shock log stays visible here. Endpoint: <code>POST /shock</code> in the API.</p>
      {shock_html}
    </div>
  </div>
</main>
<footer>
  Repo: <a href="https://github.com/allex122/promptwaves-signal-in-noise">github.com/allex122/promptwaves-signal-in-noise</a> ·
  Agents, schemas and the full pipeline: see <a href="https://github.com/allex122/promptwaves-signal-in-noise/blob/master/agents/prompts.md">agents/prompts.md</a> ·
  Solo build — Provash Sarker, promptwaves 2026.
</footer>
</body>
</html>
"""
    (ROOT / "docs" / "index.html").write_text(html)
    print(f"wrote docs/index.html ({len(html)} bytes) from {len(results)} computed forecasts")


if __name__ == "__main__":
    main()
