"""Signal in the Noise — research desk API (skeleton, Round 1).

Pipeline: load frozen dataset -> debate (Bull/Bear) -> fact-check ->
moderate (forecast) -> portfolio. LLM calls plug in at run_company();
the mock dataset lets the pipeline run end-to-end before the real data lands.
"""
import json
from pathlib import Path

from fastapi import FastAPI

app = FastAPI(title="Signal in the Noise — research desk")
DATA = Path(__file__).parent.parent / "data" / "mock"


def load_data():
    companies = json.loads((DATA / "companies.json").read_text())
    docs = {d["doc_id"]: d for d in json.loads((DATA / "documents.json").read_text())}
    return companies, docs


@app.get("/health")
def health():
    companies, docs = load_data()
    return {"status": "ok", "companies": len(companies), "documents": len(docs)}


@app.get("/companies")
def companies():
    companies, _ = load_data()
    return [{"company_id": c["company_id"], "sector": c["sector"],
             "market_cap_cr": c["market_cap_cr"]} for c in companies]


@app.post("/run/{company_id}")
def run_company(company_id: str):
    """Full debate pipeline for one company. LLM agents plug in here."""
    companies, docs = load_data()
    company = next((c for c in companies if c["company_id"] == company_id), None)
    if not company:
        return {"error": "unknown company"}
    company_docs = [docs[d] for d in company["documents"]]
    # TODO: Bull -> Bear -> Fact-checker -> Moderator -> Portfolio (agents/prompts.md)
    return {
        "company_id": company_id,
        "status": "pipeline scaffold ready — agents plug in at run_company()",
        "documents": [d["doc_id"] for d in company_docs],
        "quarantined": [d["doc_id"] for d in company_docs if d["trust"] <= 0.3],
    }


@app.post("/shock")
def shock(document: dict):
    """Live Market Shock round: classify the shock doc, re-run affected debates."""
    # TODO: classify real / fake / poisoned, re-run debate, update portfolio.
    return {"status": "shock endpoint scaffold ready", "received": document.get("doc_id")}
