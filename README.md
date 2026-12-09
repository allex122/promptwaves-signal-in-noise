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

## Run

```bash
pip install -r requirements.txt
python data/mock/generate_mock.py
uvicorn app.main:app --reload
```

## Submission

- Round 1 (Hack2Skill): 9 Dec 23:30 Dhaka (preferred)
- Round 2 final (Devfolio): 10 Dec 22:30 Dhaka
