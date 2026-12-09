"""Signal in the Noise — research desk API.

Pipeline: load frozen dataset -> debate (Bull/Bear) -> fact-check ->
moderate (forecast) -> portfolio. All agents are deterministic and
rules-based (app/pipeline.py); the LLM adapter in app/llm.py is a stub
seam for later. The mock dataset lets the pipeline run end-to-end before
the real organiser data lands.
"""
import json
from pathlib import Path

from fastapi import FastAPI

from app.pipeline import (
    build_portfolio,
    load_dataset,
    run_all,
    run_company,
    run_shock,
)

app = FastAPI(title="Signal in the Noise — research desk")
OUT = Path(__file__).parent.parent / "data" / "outputs"


def _shock_log_path() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / "shock_log.json"


def _read_shock_log() -> list:
    p = _shock_log_path()
    if p.exists():
        try:
            return json.loads(p.read_text())
        except json.JSONDecodeError:
            return []
    return []


@app.get("/health")
def health():
    companies, docs = load_dataset()
    return {"status": "ok", "companies": len(companies), "documents": len(docs),
            "pipeline": "deterministic rules-based, no LLM"}


@app.get("/companies")
def companies():
    companies, _ = load_dataset()
    return [{"company_id": c["company_id"], "sector": c["sector"],
             "market_cap_cr": c["market_cap_cr"]} for c in companies]


@app.get("/run/all")
@app.post("/run/all")
def run_all_companies():
    """Full debate pipeline for all 50 companies + portfolio summary."""
    companies, docs = load_dataset()
    results = run_all(companies, docs)
    portfolio = build_portfolio(results)
    return {
        "companies": len(results),
        "forecasts": [
            {"company_id": r["forecast"]["company_id"],
             "sector": r["sector"],
             "p_outperform": r["forecast"]["p_outperform"],
             "confidence": r["forecast"]["confidence"],
             "horizon": r["forecast"]["horizon"],
             "citations": r["forecast"]["citations"],
             "manipulation_flags": r["forecast"]["manipulation_flags"]}
            for r in results
        ],
        "portfolio": portfolio,
    }


@app.get("/run/{company_id}")
@app.post("/run/{company_id}")
def run_one(company_id: str):
    """Full debate pipeline for one company (agents/prompts.md schemas)."""
    companies, docs = load_dataset()
    company = next((c for c in companies if c["company_id"] == company_id), None)
    if not company:
        return {"error": "unknown company"}
    return run_company(company, docs)


@app.get("/portfolio")
def portfolio():
    companies, docs = load_dataset()
    return build_portfolio(run_all(companies, docs))


@app.post("/shock")
def shock(document: dict):
    """Live Market Shock round: classify the shock doc, re-run affected debates."""
    companies, docs = load_dataset()
    entry = run_shock(document, companies, docs)
    log = _read_shock_log()
    log.append(entry)
    _shock_log_path().write_text(json.dumps(log, indent=2))
    return entry


@app.get("/shock/log")
def shock_log():
    return {"shocks": _read_shock_log()}
