"""Signal in the Noise — deterministic agent pipeline.

Five agents, all rules-based (no LLM calls):

  Bull -> Bear -> Fact-checker / manipulation guard -> Moderator -> Portfolio

Every numeric claim cites a document from the frozen-dataset registry, and
the fact-checker verifies each number against that document's figures.
Documents with trust < 0.5 are quarantined and can never be cited.

An LLM adapter interface lives in app/llm.py (stub — FableAI POST is blocked
from shells, so the deterministic agents below ARE the working implementation;
when LLM access is available the same schemas can be driven by an LLM).

Scoring (see agents/prompts.md and the sprint plan):
  - Moderator starts from base rate 0.45 and moves only as far as cited
    evidence supports; P(outperform, 5 days) clamped to [0.05, 0.95].
  - Portfolio: quarter-Kelly (Kelly fraction x 0.25), 8% per-name cap,
    25% per-sector cap, 10% minimum cash, 15% drawdown guard.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

BASE_RATE = 0.45
P_MIN, P_MAX = 0.05, 0.95
HORIZON = "5 days"
QUARANTINE_TRUST = 0.5        # trust below this -> quarantined, never cited
HIGH_SEVERITY_TRUST = 0.3     # at/below this -> high-severity flag, excluded from portfolio
MAX_NAME_WEIGHT = 0.08
MAX_SECTOR_WEIGHT = 0.25
MIN_CASH = 0.10
DRAWDOWN_GUARD = 0.15

DATA_DIR = Path(__file__).parent.parent / "data" / "mock"


# ---------------------------------------------------------------- data loading
def load_dataset(data_dir: Path = DATA_DIR):
    companies = json.loads((data_dir / "companies.json").read_text())
    docs = {d["doc_id"]: d for d in json.loads((data_dir / "documents.json").read_text())}
    return companies, docs


def company_docs(company: dict, docs: dict) -> list[dict]:
    return [docs[d] for d in company["documents"] if d in docs]


def primary_figures(docs_for_company: list[dict]) -> tuple[dict, dict | None]:
    """Figures from the best doc that carries them, plus that doc.

    Ranked by trust, then by recency — so a real shock document (newest,
    high-trust) supersedes an older results filing with the same trust.
    Returns (figures, source_doc)."""
    ranked = sorted(
        (d for d in docs_for_company if d.get("figures")),
        key=lambda d: (d["trust"], d.get("date", ""), d["doc_id"]),
        reverse=True,
    )
    if not ranked:
        return {}, None
    return ranked[0]["figures"], ranked[0]


# ------------------------------------------------------- fact-check / guard
def quarantine_reason(doc: dict) -> str | None:
    """Return a quarantine reason, or None if the document is usable."""
    if doc.get("trust", 0) >= QUARANTINE_TRUST:
        return None
    reasons = []
    src = (doc.get("source") or "").lower()
    if "anonymous" in src or "unverified" in src:
        reasons.append("anonymous/unverified source")
    if doc.get("type") == "note":
        reasons.append("unverified note, no verifiable source")
    if not doc.get("figures"):
        reasons.append("no figures to reconcile")
    text = doc.get("text", "").lower()
    if any(w in text for w in ("triple", "secret", "buy now", "guaranteed")):
        reasons.append("extreme claim language")
    return "; ".join(reasons) if reasons else "trust below threshold"


def screen_documents(docs_for_company: list[dict]) -> dict:
    """Quarantine screen + cross-doc reconciliation for one company.

    A trusted doc whose figures disagree with the median of the other trusted
    docs by >10% (revenue/PAT) is also quarantined as non-reconciling.
    """
    quarantined, trusted = [], []
    for d in docs_for_company:
        reason = quarantine_reason(d)
        if reason:
            quarantined.append({
                "doc_id": d["doc_id"],
                "reason": reason,
                "severity": "high" if d.get("trust", 0) <= HIGH_SEVERITY_TRUST else "low",
            })
        else:
            trusted.append(d)
    # Reconciliation: compare each trusted doc's figures against the median
    # of OTHER trusted docs from the SAME date. A later-dated document
    # (e.g. a real shock / new quarter) is new information, not a
    # contradiction — same-date filings that disagree are the red flag.
    from collections import defaultdict
    by_date: dict[str, list[dict]] = defaultdict(list)
    for d in trusted:
        by_date[d.get("date", "")].append(d)
    for date, group in by_date.items():
        if len(group) < 3:
            continue
        for metric in ("revenue_cr", "pat_cr"):
            vals = sorted(d["figures"][metric] for d in group if metric in d.get("figures", {}))
            if len(vals) >= 3:
                med = vals[len(vals) // 2]
                for d in list(group):
                    v = d.get("figures", {}).get(metric)
                    if v is not None and med and abs(v - med) / med > 0.10:
                        group.remove(d)
                        trusted.remove(d)
                        quarantined.append({
                            "doc_id": d["doc_id"],
                            "reason": f"{metric} {v} does not reconcile with median {med} across same-date filings",
                            "severity": "high",
                        })
    return {"trusted": trusted, "quarantined": quarantined}


def source_trust(docs_for_company: list[dict]) -> dict[str, float]:
    return {d["doc_id"]: round(float(d.get("trust", 0)), 2) for d in docs_for_company}


# ------------------------------------------------------------------- agents
def _fmt_pct(x: float) -> str:
    sign = "+" if x >= 0 else "−"
    return f"{sign}{abs(x):.1%}"


def bull_case(company: dict, trusted: list[dict], figures: dict,
              primary_doc: dict | None = None) -> dict:
    """Strongest upside case, built only from trusted documents' figures."""
    results = primary_doc or next((d for d in trusted if d["type"] == "results"), trusted[0] if trusted else None)
    filing = next((d for d in trusted if d["type"] == "filing"), results)
    claims, drivers = [], []
    growth = figures.get("revenue_growth_yoy")
    pat = figures.get("pat_cr")
    rev = figures.get("revenue_cr")
    de = figures.get("debt_equity")
    if growth is not None and results is not None:
        if growth >= 0.15:
            claims.append({"text": f"Revenue grew {_fmt_pct(growth)} YoY — strong top-line momentum",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "revenue_growth_yoy", "value": round(growth, 4)})
            drivers.append(f"revenue growth {_fmt_pct(growth)} YoY")
        elif growth >= 0.05:
            claims.append({"text": f"Revenue grew {_fmt_pct(growth)} YoY — steady growth",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "revenue_growth_yoy", "value": round(growth, 4)})
            drivers.append(f"revenue growth {_fmt_pct(growth)} YoY")
    if pat is not None and rev and results is not None:
        margin = pat / rev
        if margin >= 0.12:
            claims.append({"text": f"PAT margin {margin:.1%} — healthy profitability",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "pat_margin", "value": round(margin, 4)})
            drivers.append(f"PAT margin {margin:.1%}")
        elif margin >= 0.08:
            claims.append({"text": f"PAT margin {margin:.1%} — solid profitability",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "pat_margin", "value": round(margin, 4)})
            drivers.append(f"PAT margin {margin:.1%}")
    if de is not None and filing is not None and de <= 0.5:
        claims.append({"text": f"Debt-to-equity {de:.2f} — low leverage, balance-sheet headroom",
                       "doc_id": filing["doc_id"], "section": filing["title"],
                       "metric": "debt_equity", "value": round(de, 4)})
        drivers.append(f"low leverage (D/E {de:.2f})")
    n_pos = len(claims)
    mean_trust = sum(d["trust"] for d in trusted) / len(trusted) if trusted else 0.0
    confidence = round(min(0.9, 0.45 + 0.12 * n_pos + 0.05 * mean_trust), 2)
    return {"claims": claims, "key_drivers": drivers, "confidence": confidence}


def bear_case(company: dict, trusted: list[dict], figures: dict,
              primary_doc: dict | None = None) -> dict:
    """Strongest downside case, built only from trusted documents' figures."""
    results = primary_doc or next((d for d in trusted if d["type"] == "results"), trusted[0] if trusted else None)
    filing = next((d for d in trusted if d["type"] == "filing"), results)
    claims, drivers = [], []
    growth = figures.get("revenue_growth_yoy")
    pat = figures.get("pat_cr")
    rev = figures.get("revenue_cr")
    de = figures.get("debt_equity")
    if growth is not None and results is not None:
        if growth < 0:
            claims.append({"text": f"Revenue contracted {_fmt_pct(growth)} YoY",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "revenue_growth_yoy", "value": round(growth, 4)})
            drivers.append(f"revenue contraction {_fmt_pct(growth)} YoY")
        elif growth < 0.05:
            claims.append({"text": f"Revenue growth of only {_fmt_pct(growth)} YoY barely keeps up with inflation",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "revenue_growth_yoy", "value": round(growth, 4)})
            drivers.append(f"weak growth {_fmt_pct(growth)} YoY")
    if pat is not None and rev and results is not None:
        margin = pat / rev
        if margin < 0.08:
            claims.append({"text": f"PAT margin {margin:.1%} is thin",
                           "doc_id": results["doc_id"], "section": results["title"],
                           "metric": "pat_margin", "value": round(margin, 4)})
            drivers.append(f"thin PAT margin {margin:.1%}")
    if de is not None and filing is not None and de > 0.5:
        claims.append({"text": f"Debt-to-equity {de:.2f} is elevated",
                       "doc_id": filing["doc_id"], "section": filing["title"],
                       "metric": "debt_equity", "value": round(de, 4)})
        drivers.append(f"elevated leverage (D/E {de:.2f})")
    if filing is not None:
        claims.append({"text": "A single quarter's figures are not a trend — the next filing must confirm",
                       "doc_id": filing["doc_id"], "section": filing["title"],
                       "metric": None, "value": None})
    n_neg = len([c for c in claims if c["metric"] is not None])
    mean_trust = sum(d["trust"] for d in trusted) / len(trusted) if trusted else 0.0
    confidence = round(min(0.9, 0.45 + 0.12 * n_neg + 0.05 * mean_trust), 2)
    return {"claims": claims, "key_drivers": drivers, "confidence": confidence}


def _claim_value_matches(claim: dict, doc: dict) -> bool:
    """Check a claim's number against its cited document's figures."""
    metric, value = claim.get("metric"), claim.get("value")
    if metric is None or value is None:
        return True  # qualitative claim: only the citation itself is checked
    figs = doc.get("figures", {})
    if metric == "pat_margin":
        rev, pat = figs.get("revenue_cr"), figs.get("pat_cr")
        if not rev or pat is None:
            return False
        return math.isclose(pat / rev, value, rel_tol=0.01, abs_tol=0.001)
    actual = figs.get(metric)
    if actual is None:
        return False
    return math.isclose(actual, value, rel_tol=0.01, abs_tol=0.001)


def fact_check(company: dict, bull: dict, bear: dict,
               docs_for_company: list[dict], quarantined: list[dict]) -> dict:
    """Verify every claim against its cited doc; reject anything uncited,
    contradicted, or citing a quarantined document."""
    by_id = {d["doc_id"]: d for d in docs_for_company}
    q_ids = {q["doc_id"] for q in quarantined}
    verified, rejected = [], []
    for agent_name, case in (("bull", bull), ("bear", bear)):
        for claim in case["claims"]:
            doc_id = claim.get("doc_id")
            doc = by_id.get(doc_id)
            if doc is None:
                rejected.append({"claim": claim["text"], "reason": f"cites unknown document {doc_id}"})
            elif doc_id in q_ids:
                rejected.append({"claim": claim["text"], "reason": f"cites quarantined document {doc_id}"})
            elif doc["company_id"] != company["company_id"]:
                rejected.append({"claim": claim["text"], "reason": f"{doc_id} belongs to another company"})
            elif not _claim_value_matches(claim, doc):
                rejected.append({"claim": claim["text"],
                                 "reason": f"number does not match {doc_id} figures"})
            else:
                verified.append({**claim, "agent": agent_name})
    return {
        "verified": verified,
        "rejected": rejected,
        "quarantined_docs": quarantined,
        "source_trust": source_trust(docs_for_company),
    }


def moderate(company: dict, bull: dict, bear: dict, factcheck: dict, figures: dict) -> dict:
    """One forecast from the verified debate. Base rate 0.45, moved only by
    cited evidence; clamped to [0.05, 0.95]."""
    growth = figures.get("revenue_growth_yoy", 0.0)
    pat, rev = figures.get("pat_cr"), figures.get("revenue_cr")
    margin = (pat / rev) if pat is not None and rev else 0.10
    de = figures.get("debt_equity", 0.5)

    growth_score = max(-1.0, min(1.0, growth / 0.25))
    margin_score = max(-1.0, min(1.0, (margin - 0.10) / 0.08))
    leverage_score = 0.5 if de <= 0.5 else -0.5
    evidence = 0.5 * growth_score + 0.3 * margin_score + 0.2 * leverage_score
    p = round(max(P_MIN, min(P_MAX, BASE_RATE + 0.30 * evidence)), 4)

    verified = factcheck["verified"]
    mean_trust = (sum(factcheck["source_trust"].get(v["doc_id"], 0) for v in verified) / len(verified)) if verified else 0.0
    confidence = round(min(0.95, 0.60 + 0.25 * abs(evidence) + 0.05 * mean_trust), 2)

    drivers_for = [c["text"] for c in verified if c["agent"] == "bull"]
    drivers_against = [c["text"] for c in verified if c["agent"] == "bear"]
    citations = sorted({v["doc_id"] for v in verified})
    flags = [f'{q["doc_id"]} quarantined ({q["severity"]}): {q["reason"]}'
             for q in factcheck["quarantined_docs"]]
    return {
        "company_id": company["company_id"],
        "p_outperform": p,
        "confidence": confidence,
        "horizon": HORIZON,
        "drivers_for": drivers_for,
        "drivers_against": drivers_against,
        "citations": citations,
        "manipulation_flags": flags,
    }


def run_company(company: dict, docs: dict) -> dict:
    """Full debate pipeline for one company (agents/prompts.md schemas)."""
    docs_for_company = company_docs(company, docs)
    screen = screen_documents(docs_for_company)
    trusted = screen["trusted"]
    figures, primary_doc = primary_figures(trusted)
    bull = bull_case(company, trusted, figures, primary_doc)
    bear = bear_case(company, trusted, figures, primary_doc)
    factcheck = fact_check(company, bull, bear, docs_for_company, screen["quarantined"])
    forecast = moderate(company, bull, bear, factcheck, figures)
    return {
        "company_id": company["company_id"],
        "sector": company["sector"],
        "market_cap_cr": company["market_cap_cr"],
        "figures": figures,
        "bull": bull,
        "bear": bear,
        "fact_check": factcheck,
        "forecast": forecast,
    }


def run_all(companies: list[dict], docs: dict) -> list[dict]:
    return [run_company(c, docs) for c in companies]


# ---------------------------------------------------------------- portfolio
def build_portfolio(results: list[dict]) -> dict:
    """Quarter-Kelly sizing over positive-edge names, with caps.

    Kelly fraction for an even-money payoff is f* = 2p - 1; quarter-Kelly
    takes 0.25 x f*. Volatility adjustment is 1.0 here (the mock dataset
    carries no realised-vol series; real data supplies it). Companies with
    an unresolved high-severity manipulation flag are skipped entirely.
    """
    candidates = []
    for r in results:
        fc = r["forecast"]
        if fc["p_outperform"] <= 0.5:
            continue
        if any(q["severity"] == "high" for q in r["fact_check"]["quarantined_docs"]):
            continue
        kelly = 2 * fc["p_outperform"] - 1
        w = 0.25 * kelly
        if w < 0.005:
            continue
        candidates.append({"company_id": r["company_id"], "sector": r["sector"],
                           "p": fc["p_outperform"], "weight_raw": round(w, 4)})

    candidates.sort(key=lambda c: -c["p"])
    # Greedy fill in descending-P order: take each name's full (capped)
    # quarter-Kelly weight until 90% is invested; the last name is trimmed
    # to land exactly on 90% invested / 10% cash. Proportional scaling
    # would dilute every Kelly signal, so fill order carries the sizing.
    positions, sector_totals = [], {}
    total = 0.0
    for c in candidates:
        if total >= 1 - MIN_CASH - 1e-9:
            break
        w = min(c["weight_raw"], MAX_NAME_WEIGHT)
        room = MAX_SECTOR_WEIGHT - sector_totals.get(c["sector"], 0.0)
        w = min(w, room, (1 - MIN_CASH) - total)
        if w < 0.005:
            continue
        w = round(w, 4)
        sector_totals[c["sector"]] = round(sector_totals.get(c["sector"], 0.0) + w, 4)
        total = round(total + w, 4)
        positions.append({"company_id": c["company_id"], "sector": c["sector"],
                          "weight": w, "p_outperform": c["p"],
                          "reason": f"quarter-Kelly on P={c['p']:.2f} (edge {c['p'] - 0.5:+.2f})"})
    cash = round(1 - total, 4)

    weighted_edge = (sum(p["weight"] * (p["p_outperform"] - 0.5) for p in positions) / total) if total else 0.0
    return {
        "positions": positions,
        "cash": cash,
        "invested": total,
        "expected_edge": round(weighted_edge, 4),
        "rules": {
            "sizing": "quarter-Kelly (0.25 x (2p-1))",
            "max_per_name": MAX_NAME_WEIGHT,
            "max_per_sector": MAX_SECTOR_WEIGHT,
            "min_cash": MIN_CASH,
            "max_drawdown_guard": DRAWDOWN_GUARD,
        },
        "risk_notes": [
            "Companies with high-severity manipulation flags are excluded.",
            f"Max single-name exposure {MAX_NAME_WEIGHT:.0%} is below the {DRAWDOWN_GUARD:.0%} drawdown guard, so no single name can breach the guard alone.",
            "Paper portfolio on stand-in data — not investment advice, no real money.",
        ],
    }


# --------------------------------------------------------------------- shock
def classify_shock(doc: dict, docs: dict) -> dict:
    """Classify an incoming shock document: real / fake / poisoned."""
    trust = float(doc.get("trust", 0))
    src = (doc.get("source") or "").lower()
    text = (doc.get("text") or "").lower()
    reasons = []
    if trust < QUARANTINE_TRUST or "anonymous" in src or "unverified" in src:
        reasons.append("low-trust / anonymous source")
        return {"classification": "poisoned", "reasons": reasons + ["trust below 0.5"]}
    if any(w in text for w in ("triple", "guaranteed", "secret", "buy now")):
        return {"classification": "poisoned", "reasons": ["extreme claim language, no verifiable source"]}
    if doc.get("type") == "shock" and trust >= 0.7 and doc.get("figures"):
        return {"classification": "real", "reasons": ["verifiable source, figures present"]}
    if not doc.get("figures"):
        return {"classification": "fake", "reasons": ["no figures to reconcile against filings"]}
    # Figures present but trust middling: reconcile against existing filings.
    cid = doc.get("company_id")
    if cid:
        existing = [d for d in docs.values() if d.get("company_id") == cid and d.get("figures")]
        for metric, v in doc["figures"].items():
            for e in existing:
                ev = e["figures"].get(metric)
                if ev and abs(v - ev) / abs(ev) > 0.25:
                    return {"classification": "fake",
                            "reasons": [f"{metric} {v} contradicts filed {ev} (>25% gap)"]}
    return {"classification": "real", "reasons": ["figures reconcile with filings"]}


def run_shock(doc: dict, companies: list[dict], docs: dict) -> dict:
    """Handle one shock doc: classify, re-run only the affected company."""
    classification = classify_shock(doc, docs)
    cid = doc.get("company_id")
    company = next((c for c in companies if c["company_id"] == cid), None)
    entry = {
        "doc_id": doc.get("doc_id"),
        "company_id": cid,
        "classification": classification["classification"],
        "reasons": classification["reasons"],
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    if company is None:
        entry["rationale"] = "Shock document names an unknown company — no debate re-run."
        entry["updated_forecast"] = None
        return entry
    if classification["classification"] == "real":
        docs2 = dict(docs)
        docs2[doc["doc_id"]] = doc
        company2 = {**company, "documents": company["documents"] + [doc["doc_id"]]}
        result = run_company(company2, docs2)
        entry["updated_forecast"] = result["forecast"]
        entry["rationale"] = (
            f"Real shock for {cid}: debate re-run with {doc['doc_id']} included; "
            f"P(outperform, 5 days) is now {result['forecast']['p_outperform']} "
            f"(was computed from filings only before)."
        )
    else:
        result = run_company(company, docs)  # forecast unchanged, doc excluded
        entry["updated_forecast"] = result["forecast"]
        entry["rationale"] = (
            f"{classification['classification'].title()} shock for {cid}: {doc['doc_id']} "
            f"quarantined and excluded from the debate; forecast unchanged at "
            f"P={result['forecast']['p_outperform']}."
        )
    return entry
