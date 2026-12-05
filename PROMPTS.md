# Build prompts (summary)

The build was driven by written task briefs from the human participant to the AI agent. Summary of the main briefs, in order:

1. **Design exploration** — evaluate three agent design concepts against the Uniswap and ENS prize criteria; pick a hybrid. Result: "Public Ledger" (an agent that acts only when calibrated evidence clears a threshold, publishing refusals).
2. **Spec before code** — write a specification (problem, decision policy, calibration evidence, Uniswap leg, ENS leg, risks/stop rules) before any implementation. Result: SPEC.md.
3. **Decision engine build (2026-12-05)** — implement, in Python with numpy: hourly ETH OHLCV ingestion from a free no-key public API with cache; features from past bars only; logistic regression with Platt scaling on a validation slice; 80% bootstrap interval (≥40 refits); pre-registered policy "ACT only when interval lower bound > 0.50"; expanding-window walk-forward harness reporting Brier vs base-rate baseline, per-bucket reliability, ACT frequency and hit rate; a live cycle runner that emits one decision record per run.
4. **Uniswap / ENS legs (planned)** — Sepolia quote→swap execution with tx-hash recording; ENSv2 name registration, text-record scorecard, resolver reads.
5. **Demo + submission** — static demo page reading live ENS records and real decision logs; FEEDBACK.md; human-narrated video.

Honesty constraints carried through every brief: real numbers only, no threshold tuning after evaluation, no fake hashes, testnet only, zero spend, secrets never in repo.
