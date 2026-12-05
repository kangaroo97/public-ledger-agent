# The Public Ledger — an agent that publishes its refusals

An autonomous market agent that acts only when calibrated evidence clears a pre-registered threshold — and publishes its refusals with the same care as its trades.

Most trading agents always act. This one outputs a calibrated probability that the next hourly ETH close is up, with an 80% bootstrap interval, and follows one rule fixed before evaluation:

> **ACT only when the interval lower bound > 0.50. Otherwise ABSTAIN.**

Every cycle — act or refusal — is logged with its inputs, probability, interval, and verdict. On the walk-forward evaluation shipped in this repo, the agent refused 97.7% of cycles, and the underlying model does **not** beat the base-rate baseline (Brier 0.2518 vs 0.2470). That honesty is the point: an always-act agent with this signal would trade on noise; this one says so, in public. See `results/RESULTS.md`.

## How to run

Requires Python 3 with numpy. No API keys needed for the decision engine (public market data).

```bash
# Fetch ETH hourly OHLCV (Binance, falls back to Kraken) and cache a snapshot
python3 src/data.py

# Walk-forward evaluation -> results/walkforward_results.json
python3 src/walkforward.py

# One live decision cycle -> appends to decisions.jsonl
python3 src/live_cycle.py
```

## Layout

- `SPEC.md` — specification with the pre-registered decision policy
- `src/data.py` — hourly OHLCV ingestion (Binance → Kraken fallback), cached snapshots in `data/`
- `src/features.py` — past-only features (returns, momentum, volatility, RSI, volume, range)
- `src/model.py` — numpy logistic regression, Platt scaling, bootstrap intervals
- `src/walkforward.py` — expanding-window evaluation, no leakage
- `src/live_cycle.py` — live decision runner
- `results/` — walk-forward results JSON + honest RESULTS.md
- `decisions.jsonl` — append-only log of live decision records

## Uniswap integration (Sepolia)

_TODO (build in progress):_ quote → approval check → swap execution via Uniswap Trading API on Sepolia with a dedicated testnet wallet; tx hashes and quoted-vs-executed values recorded here.

- Trading API integration code: _path/line refs to be filled_
- Swap tx hashes: _to be filled from real runs_
- FEEDBACK.md: _to be added_

## ENS integration (Sepolia ENSv2)

_TODO (build in progress):_ agent name registration, ENSIP-26/25 text records, calibration scorecard keys, Universal Resolver reads.

- Agent ENS name: _to be filled_
- Text records: _to be filled_
- Resolver read code: _path/line refs to be filled_

## AI Disclosure

This project was built with substantial assistance from an AI coding agent (Muse, operating as "AETHER"), under the direction of the human participant. AI generated implementation code from written specs, ran tests, and drafted docs; the human made all design and product decisions, reviewed every result, and narrated the demo video in his own voice. Full disclosure in `AI-DISCLOSURE.md`; build prompts summarized in `PROMPTS.md`; incremental git history in this repo. No pre-existing project code; work began after hackathon kick-off.

## Honest limits

- ~30 days of hourly data from one venue; the model shows no skill over the base rate on this window (see `results/RESULTS.md`).
- Testnet pool prices are not market prices; calibration claims cover the evaluation harness and logged cycles, not profit.
- Testnet only. No mainnet funds, no spending, no secrets in this repo.
