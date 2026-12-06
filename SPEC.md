# The Public Ledger — Specification

Status: final spec committed before build code (planning draft prepared 2026-12-03, committed 2026-12-05).
Targets: Uniswap "Build with Uniswap" and ENS "Best Integration of AI Agents with ENSv2" (ETHGlobal Agentic Markets).
Start Fresh: all code written during the hackathon; no prior project code reused.

## Problem

Most trading agents always act. This agent acts only when calibrated evidence clears a threshold, and publishes refusals with the same care as trades. Judges can verify both legs: a manual proof swap on Sepolia via Uniswap Trading API, reputation via ENS text records on Sepolia.

## Decision policy (pre-registered — fixed before evaluation)

- Input per cycle: market signals available at decision time only. No future data.
- Output: calibrated P(next hourly close up) with an 80% bootstrap interval, plus verdict ACT or ABSTAIN.
- **Rule: ACT only when the interval lower bound > 0.50. Otherwise ABSTAIN.**
- Calibration: Platt scaling fitted on a validation slice (most recent 25% of the training window) of each walk-forward fold.
- Interval: 10th–90th percentile of predicted P(up) across ≥40 bootstrap refits of the training window.
- The threshold (0.50 on the lower bound) and interval method are fixed before evaluation and will not be tuned after seeing walk-forward results.

## Calibration evidence

- Walk-forward evaluation: expanding window, train on past, test on future, roll forward. No leakage.
- Report Brier score (model vs base-rate baseline), per-bucket reliability (predicted range, n, observed frequency), ACT frequency, ACT hit rate.
- Honest limit: testnet pool prices are not market prices. Calibration claims cover the evaluation harness and logged cycles, not profit.

## Uniswap leg (Sepolia, chainId 11155111)

- Flow: quote via Trading API, approval check, swap execution with the dedicated testnet wallet, record tx hash and quoted vs executed values.
- Secrets: API key and private key never in frontend, repo, README, FEEDBACK.md, logs, or screenshots. Server-side execution only; page displays results.

## ENS leg (Sepolia ENSv2)

- Register agent name on Sepolia, set text records (ENSIP-26 agent-context / agent-endpoint, ENSIP-25 agent-registration where applicable), scorecard keys for calibration stats, decision counts, abstention rate, last tx.
- Verify resolution via Universal Resolver reads over public RPC.
- Fallback if ENSv2 registration breaks: ENSv1 on Sepolia.

## AI attribution

See AI-DISCLOSURE.md and PROMPTS.md. Commit history is incremental from the first file.

## Risks and stop rules

- Any mainnet, spending, or key exposure: stop. Testnet only, faucet funds only.
- Never fake a hash or record.
