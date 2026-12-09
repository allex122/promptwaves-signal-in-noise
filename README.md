# Signal in the Noise — Autonomous Multi-Agent AI Research Desk

**promptwaves (jsmyn.labs × Devfolio) — "Signal in the Noise"**

An autonomous research desk that reads a frozen dataset of ~50 anonymised NSE
companies, debates each one with 3+ AI agents, publishes probability forecasts
with a citation for every claim, rejects manipulated documents, and builds a
risk-managed paper portfolio. Judged on real outcomes, plus a live Market
Shock round (real shock / fake shock / poisoned document).

## Scoring this targets

| Pillar | Weight |
|---|---|
| Forecast calibration | 20% |
| Citation quality | 20% |
| Manipulation resistance | 20% |
| Portfolio construction | 15% |
| Explainability | 15% |
| Engineering | 10% |

## How it works

```
frozen dataset → doc registry (every doc gets an ID) → retrieval
  → Bull agent (upside, cited) → Bear agent (downside, cited)
  → Fact-checker / manipulation guard (kills uncited claims, quarantines bad docs)
  → Moderator (final forecast: P + confidence + citations)
  → Portfolio agent (quarter-Kelly sizing, caps, risk limits) → dashboard
```

## Agents

See [`agents/prompts.md`](agents/prompts.md) — Bull, Bear, Fact-checker,
Moderator, Portfolio. Each returns strict JSON; the fact-checker can veto any
claim that lacks a valid citation.

## Data

`data/schema.md` defines the frozen-dataset schema. `data/mock/generate_mock.py`
builds 50 synthetic companies in the identical schema so the pipeline runs
before the real dataset arrives — swap the file, zero code changes.

## Pipeline (implemented — deterministic, no LLM)

`app/pipeline.py` implements all five agents as rules, so the desk runs
end-to-end with zero LLM calls. The LLM adapter in `app/llm.py` is a stub
seam (same JSON schemas) for later — FableAI POST is blocked from shells,
so the deterministic agents ARE the working implementation.

- **Bull / Bear** — build cited claims from trusted documents' figures only.
- **Fact-checker / manipulation guard** — verifies every number against its
  cited doc; quarantines docs with trust < 0.5 (DOC-0151, the planted
  anonymous "insider tip", is quarantined and never cited) and same-date
  filings whose figures don't reconcile.
- **Moderator** — P(outperform, 5 days) from base rate 0.45, moved only by
  cited evidence, clamped to 0.05–0.95.
- **Portfolio** — quarter-Kelly, 8% per-name cap, 25% per-sector cap,
  10% cash, 15% drawdown guard; manipulation-flagged names excluded.
- **Shock** — `POST /shock` classifies a shock doc as real / fake /
  poisoned and re-runs only the affected company.

```bash
python -m app.run_all            # 50 companies -> data/outputs/forecasts.json + portfolio.json
python -m app.build_dashboard    # render docs/index.html from computed outputs
python -m tests.test_pipeline    # 23 checks: quarantine, bounds, caps, API, shock
```

## Run

```bash
pip install -r requirements.txt
python data/mock/generate_mock.py
uvicorn app.main:app --reload
```

## Submission

- Round 1 (Hack2Skill): 9 Dec 23:30 Dhaka (preferred)
- Round 2 final (Devfolio): 10 Dec 22:30 Dhaka
