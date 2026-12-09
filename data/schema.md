# Frozen dataset schema

The real dataset (~50 anonymised NSE companies) arrives from the organisers
(WhatsApp group / Hack2Skill login). Until then the mock generator builds the
identical schema, so swapping in the real file needs zero code changes.

## `companies.json` — one object per company

```json
{
  "company_id": "NSE-001",
  "sector": "Pharmaceuticals",
  "market_cap_cr": 12500,
  "documents": ["DOC-0001", "DOC-0002"]
}
```

## `documents.json` — one object per document (the citation registry)

```json
{
  "doc_id": "DOC-0001",
  "company_id": "NSE-001",
  "type": "filing | results | exchange_notice | news | note",
  "date": "2026-09-15",
  "source": "BSE filing",
  "trust": 0.95,
  "title": "Q2 FY27 results",
  "text": "...",
  "figures": {"revenue_cr": 412.5, "pat_cr": 58.2, "debt_equity": 0.31}
}
```

Rules:
- Every claim an agent makes must cite a `doc_id` that exists here.
- `figures` is the ONLY place numbers live — agents must not invent numbers.
- A document with `type: note` and no verifiable source starts at trust 0.3.
- The shock round appends new documents here with `type: shock` and the
  shock handler classifies them before they enter any debate.
