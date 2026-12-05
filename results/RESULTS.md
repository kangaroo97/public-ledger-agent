# Walk-forward results — honest report

Generated 2026-12-05 by `src/walkforward.py`. Full per-bar records in `walkforward_results.json`.

## Setup

- Data: ETH/USD hourly OHLCV from Kraken public API (no key). Binance was tried first and returned HTTP 451 (restricted location), so Kraken is the source. 720 closed hourly bars after dropping the in-progress bar.
- Features (past bars only): returns 1h/6h/24h, 24h momentum, 24h volatility, RSI14, volume change vs 24h mean, bar range.
- Model: logistic regression (numpy Newton-Raphson, L2 = 1.0, standardized features). sklearn is not installed in this environment.
- Calibration: Platt scaling fitted on the most recent 25% of each training window.
- Interval: 10th–90th percentile of P(up) over 40 bootstrap refits.
- Walk-forward: expanding window, initial train 300 rows, test blocks of 24, 17 folds, 395 evaluated bars. No leakage.
- Policy (pre-registered in SPEC.md before evaluation, unchanged): **ACT only when interval lower bound > 0.50**, else ABSTAIN.

## Results

| Metric | Value |
|---|---|
| Brier score (model) | **0.2518** |
| Brier score (base-rate baseline) | **0.2470** |
| ACT frequency | 9 / 395 = **2.3%** |
| ACT hit rate | 2 / 9 = **22%** (tiny n) |
| ABSTAIN | 386 / 395 = 97.7% |
| Overall up-rate in test window | 44.1% |

Reliability (predicted bucket → observed frequency):

| Predicted range | n | Mean predicted | Observed freq |
|---|---|---|---|
| 0.3–0.4 | 13 | 0.386 | 0.308 |
| 0.4–0.5 | 304 | 0.450 | 0.457 |
| 0.5–0.6 | 76 | 0.538 | 0.408 |
| 0.6–0.7 | 1 | 0.619 | 0.000 |
| 0.8–0.9 | 1 | 0.802 | 0.000 |

## Honest interpretation

**This model has no demonstrated skill on this window.** Its Brier score (0.2518) is worse than simply predicting the training base rate every time (0.2470). The 0.5–0.6 bucket over-predicts: when the model said ~54% up, the next bar rose only ~41% of the time. The 9 ACTs hit 2 times — worse than a coin flip, though n = 9 is too small to conclude anything firm.

That is exactly why the agent is built the way it is. The pre-registered policy refused 97.7% of cycles because the bootstrap interval almost never cleared 0.50. An always-act agent with this model would have traded on noise. The Public Ledger publishes the refusals, the intervals, and these numbers — including the fact that the underlying signal, on this data, does not beat the base rate.

The threshold was **not** adjusted after seeing these results. Loosening it to manufacture more ACTs would be exactly the failure mode this project exists to refuse.

Limits: ~30 days of hourly data from one venue; testnet pool prices are not market prices; calibration claims cover this harness and logged cycles, not profit.
