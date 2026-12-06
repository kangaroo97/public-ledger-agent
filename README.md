# The Public Ledger — an agent that publishes its refusals

Live demo: https://kangaroo97.github.io/public-ledger-agent/

An autonomous market agent that acts only when calibrated evidence clears a pre-registered threshold — and publishes its refusals with the same care as its acts.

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
- `src/uniswap_swap.py` — Uniswap Trading API quote → sign → broadcast (Sepolia)
- `src/ens/` — ENSv2 registration + resolution verification scripts, ABIs, run record
- `results/` — walk-forward results JSON + honest RESULTS.md
- `decisions.jsonl` — append-only log of live decision records

## Uniswap integration (Sepolia)

The swap below is a manual proof run (2026-12-05) of the execution path — quote → sign → broadcast on Sepolia through the Uniswap Trading API. The decision engine issues ACT/ABSTAIN verdicts; it does not trigger swaps automatically.

- Quote: 0.001 ETH → 46.862489 USDC (CLASSIC routing, requestId `b52f215032e9f651f73a1ecdafdcd264`, minimumAmount 46.628176)
- Executed: 46.862489 USDC — exactly the quoted amount
- Tx: [`0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10`](https://sepolia.etherscan.io/tx/0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10) (block 12274121, gasUsed 363,071)

Integration code: `src/uniswap_swap.py` — quote → sign → broadcast via the Trading API; the API key is read from the `UNISWAP_API_KEY` environment variable and the wallet from `SEPOLIA_WALLET_FILE`, never committed.
Developer feedback: [`FEEDBACK.md`](FEEDBACK.md)

## ENS integration (Sepolia ENSv2)

The agent's identity and reputation live on ENS: name **`publicledger.eth`** registered on Sepolia ENSv2 (1 year, expiry 2027-12-05), resolver proxy `0x37003E62D58F1eBb1c8f92f7D8c37ad3256bf387`. Text records, readable by anyone through the Universal Resolver:

- `agent-context` — project identity and demo link
- `agent-endpoint[web]` — live demo URL
- `agent-scorecard` — JSON with the real walk-forward numbers (Brier 0.2518 vs baseline 0.2470, ACT 9/395, ABSTAIN 386/395, last decision, last swap tx)

Resolve it yourself: https://sepolia.app.ens.domains/publicledger.eth
Registration and verification code: `src/ens/register_ens.py`, `src/ens/verify_ens.py` — sanitized copies of the scripts that ran on 2026-12-05 (wallet file path from `SEPOLIA_WALLET_FILE`, never committed); the run record is `src/ens/ens-run-result.json`.

## AI Disclosure

This project was built with substantial assistance from an AI coding agent (Muse, operating as "AETHER"), under the direction of the human participant. AI generated implementation code from written specs, ran tests, and drafted docs; the human made all design and product decisions, reviewed every result, and narrated the demo video in his own voice. Full disclosure in `AI-DISCLOSURE.md`; build prompts summarized in `PROMPTS.md`; incremental git history in this repo. No pre-existing project code; work began after hackathon kick-off.

## Honest limits

- ~30 days of hourly data from one venue; the model shows no skill over the base rate on this window (see `results/RESULTS.md`).
- Testnet pool prices are not market prices; calibration claims cover the evaluation harness and logged cycles, not profit.
- Testnet only. No mainnet funds, no spending, no secrets in this repo.
