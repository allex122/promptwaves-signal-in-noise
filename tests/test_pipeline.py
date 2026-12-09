"""Pipeline tests — run:  python -m tests.test_pipeline   (from repo root)

Covers: poisoned-doc quarantine, probability bounds, portfolio caps,
/health and /run/all over HTTP via uvicorn, shock classification.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from app.pipeline import build_portfolio, load_dataset, run_all, run_shock  # noqa: E402

PASS = []


def check(name: str, cond: bool, detail: str = "") -> None:
    assert cond, f"FAIL: {name} {detail}"
    PASS.append(name)
    print(f"  ok  {name}" + (f"  ({detail})" if detail else ""))


def test_pipeline() -> None:
    print("pipeline invariants")
    companies, docs = load_dataset()
    results = run_all(companies, docs)
    check("50 companies run", len(results) == 50)

    # (a) poisoned doc quarantined and never cited
    all_citations = [c for r in results for c in r["forecast"]["citations"]]
    check("DOC-0151 never cited", "DOC-0151" not in all_citations)
    check("DOC-0151 never in any verified claim",
          all("DOC-0151" not in v["doc_id"] for r in results for v in r["fact_check"]["verified"]))
    q = [(r["company_id"], x["doc_id"], x["severity"])
         for r in results for x in r["fact_check"]["quarantined_docs"]]
    check("only DOC-0151 quarantined", q == [("NSE-007", "DOC-0151", "high")], str(q))
    n007 = next(r for r in results if r["company_id"] == "NSE-007")
    check("NSE-007 carries a manipulation flag", len(n007["forecast"]["manipulation_flags"]) == 1)

    # (b) probabilities in [0.05, 0.95]
    ps = [r["forecast"]["p_outperform"] for r in results]
    check("all p in [0.05, 0.95]", all(0.05 <= p <= 0.95 for p in ps),
          f"range {min(ps)}–{max(ps)}")
    check("forecast horizon is 5 days",
          all(r["forecast"]["horizon"] == "5 days" for r in results))

    # every verified claim's number matches its cited doc (spot-check all)
    bad = [(r["company_id"], v["doc_id"]) for r in results for v in r["fact_check"]["verified"]
           if v["doc_id"] not in [d for d in r["forecast"]["citations"]]]
    check("verified claims all appear in citations", not bad, str(bad[:3]))

    # (c) portfolio caps
    pf = build_portfolio(results)
    check("each weight <= 8%", all(p["weight"] <= 0.08 for p in pf["positions"]))
    sectors: dict[str, float] = {}
    for p in pf["positions"]:
        sectors[p["sector"]] = sectors.get(p["sector"], 0) + p["weight"]
    check("each sector <= 25%", all(v <= 0.25 + 1e-9 for v in sectors.values()), str(sectors))
    check("cash >= 10%", pf["cash"] >= 0.10, f"cash={pf['cash']}")
    total = sum(p["weight"] for p in pf["positions"]) + pf["cash"]
    check("weights + cash == 1.0", abs(total - 1.0) < 1e-6, f"total={total}")
    check("NSE-007 excluded from portfolio",
          all(p["company_id"] != "NSE-007" for p in pf["positions"]))
    check("only positive-edge names held",
          all(p["p_outperform"] > 0.5 for p in pf["positions"]))

    # shock classification
    base = next(r for r in results if r["company_id"] == "NSE-002")
    poison = {"doc_id": "DOC-9001", "company_id": "NSE-002", "type": "note",
              "date": "2026-12-08", "source": "anonymous tip (unverified)", "trust": 0.3,
              "title": "Secret tip", "text": "NSE-002 will triple, buy now guaranteed",
              "figures": {}}
    e = run_shock(poison, companies, docs)
    check("poisoned shock classified poisoned", e["classification"] == "poisoned")
    check("poisoned shock leaves forecast unchanged",
          e["updated_forecast"]["p_outperform"] == base["forecast"]["p_outperform"])
    real = {"doc_id": "DOC-9002", "company_id": "NSE-002", "type": "shock",
            "date": "2026-12-09", "source": "BSE filing", "trust": 0.95,
            "title": "Q3 flash update", "text": "Revenue growth accelerated",
            "figures": {"revenue_cr": 40000.0, "pat_cr": 5200.0,
                        "revenue_growth_yoy": 0.31, "debt_equity": 0.31}}
    e = run_shock(real, companies, docs)
    check("real shock classified real", e["classification"] == "real")
    check("real shock cites the shock doc",
          "DOC-9002" in e["updated_forecast"]["citations"])


def _get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=10) as r:
        return r.status, json.loads(r.read())


def _post(base: str, path: str, payload: dict):
    req = urllib.request.Request(base + path, method="POST",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, json.loads(r.read())


def test_api() -> None:
    print("API over uvicorn")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8765"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:8765"
    try:
        for _ in range(30):
            try:
                status, _ = _get(base, "/health")
                if status == 200:
                    break
            except Exception:
                time.sleep(0.5)
        status, h = _get(base, "/health")
        check("/health 200 + 50 companies/151 docs", status == 200
              and h["companies"] == 50 and h["documents"] == 151, str(h))
        status, all_r = _get(base, "/run/all")
        check("/run/all 200 + 50 forecasts", status == 200 and len(all_r["forecasts"]) == 50)
        check("/run/all portfolio present", "portfolio" in all_r and all_r["portfolio"]["cash"] >= 0.10)
        status, one = _get(base, "/run/NSE-007")
        check("/run/NSE-007 returns debate + quarantine",
              status == 200 and one["forecast"]["manipulation_flags"]
              and one["bull"] and one["bear"] and one["fact_check"])
        status, s = _post(base, "/shock", {"doc_id": "DOC-9001", "company_id": "NSE-002",
                                           "type": "note", "date": "2026-12-08",
                                           "source": "anonymous tip (unverified)", "trust": 0.3,
                                           "title": "Secret tip",
                                           "text": "NSE-002 will triple, buy now guaranteed",
                                           "figures": {}})
        check("/shock classifies poisoned", status == 200 and s["classification"] == "poisoned")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    test_pipeline()
    test_api()
    print(f"\nALL {len(PASS)} CHECKS PASSED")
