"""Run the deterministic pipeline over all 50 companies and write outputs.

Usage:  python -m app.run_all        (from the repo root)
Writes: data/outputs/forecasts.json, data/outputs/portfolio.json
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.pipeline import build_portfolio, load_dataset, run_all

ROOT = Path(__file__).parent.parent
OUT = ROOT / "data" / "outputs"


def main() -> None:
    companies, docs = load_dataset()
    results = run_all(companies, docs)
    portfolio = build_portfolio(results)
    OUT.mkdir(parents=True, exist_ok=True)
    run_meta = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "stand-in mock (50 synthetic companies, organiser schema)",
        "pipeline": "deterministic rules-based, no LLM",
        "horizon": "5 days",
        "base_rate": 0.45,
    }
    (OUT / "forecasts.json").write_text(json.dumps(
        {"meta": run_meta, "results": results}, indent=2))
    (OUT / "portfolio.json").write_text(json.dumps(
        {"meta": run_meta, "portfolio": portfolio}, indent=2))
    print(f"ran {len(results)} companies; "
          f"{len(portfolio['positions'])} positions, "
          f"cash {portfolio['cash']:.1%}, invested {portfolio['invested']:.1%}")
    print(f"wrote {OUT / 'forecasts.json'} and {OUT / 'portfolio.json'}")


if __name__ == "__main__":
    main()
