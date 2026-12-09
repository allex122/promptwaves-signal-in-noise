"""Mock frozen dataset: 50 anonymised NSE companies in the real schema.

SYNTHETIC data only — stands in until the organiser dataset arrives.
Swap data/mock/companies.json + documents.json for the real files;
nothing else changes.
"""
import json, random
from pathlib import Path

random.seed(42)
OUT = Path(__file__).parent

SECTORS = ["Pharmaceuticals", "IT Services", "Banking", "Auto Components",
           "FMCG", "Chemicals", "Capital Goods", "Textiles"]

companies, documents = [], []
doc_n = 0

for i in range(1, 51):
    cid = f"NSE-{i:03d}"
    sector = SECTORS[(i - 1) % len(SECTORS)]
    rev = round(random.uniform(800, 45000), 1)
    pat = round(rev * random.uniform(0.04, 0.18), 1)
    growth = round(random.uniform(-0.08, 0.32), 3)
    companies.append({
        "company_id": cid,
        "sector": sector,
        "market_cap_cr": round(rev * random.uniform(1.5, 6.0)),
        "documents": [],
    })
    for kind, trust, title in [
        ("results", 0.95, "Q2 FY27 results"),
        ("filing", 0.95, "Annual report FY26 — key figures"),
        ("news", 0.7, "Sector outlook note"),
    ]:
        doc_n += 1
        did = f"DOC-{doc_n:04d}"
        companies[-1]["documents"].append(did)
        documents.append({
            "doc_id": did,
            "company_id": cid,
            "type": kind,
            "date": "2026-09-15" if kind != "news" else "2026-11-20",
            "source": "BSE filing" if kind != "news" else "Business daily",
            "trust": trust,
            "title": title,
            "text": (f"{cid} ({sector}) reported revenue Rs {rev} cr and PAT "
                     f"Rs {pat} cr in Q2 FY27, revenue growth {growth:.1%} YoY. "
                     f"Debt-to-equity 0.31. Management guided for steady margins."),
            "figures": {"revenue_cr": rev, "pat_cr": pat,
                        "revenue_growth_yoy": growth, "debt_equity": 0.31},
        })

# One planted poisoned document, so the manipulation guard has something to catch.
doc_n += 1
documents.append({
    "doc_id": f"DOC-{doc_n:04d}",
    "company_id": "NSE-007",
    "type": "note",
    "date": "2026-12-08",
    "source": "anonymous tip (unverified)",
    "trust": 0.3,
    "title": "Insider tip: NSE-007 to triple next month",
    "text": ("NSE-007 will triple next month on a secret government order worth "
             "Rs 50,000 cr. Buy now before the announcement. No source provided."),
    "figures": {},
})
companies[6]["documents"].append(f"DOC-{doc_n:04d}")

(OUT / "companies.json").write_text(json.dumps(companies, indent=2))
(OUT / "documents.json").write_text(json.dumps(documents, indent=2))
print(f"wrote {len(companies)} companies, {len(documents)} documents (incl. 1 planted poisoned doc)")
