"""Feature engineering from past bars only.

For decision bar t, features use bars up to and including t.
Target: close[t+1] > close[t] (next-bar direction).
"""
import numpy as np

FEATURE_NAMES = [
    "ret_1h", "ret_6h", "ret_24h", "momentum_24h",
    "volatility_24h", "rsi14", "vol_change_24h", "range_pct",
]
MIN_HISTORY = 25  # bars needed before the first usable feature row


def _rsi(closes: np.ndarray, period: int = 14) -> float:
    deltas = np.diff(closes[-(period + 1):])
    gains = np.clip(deltas, 0, None).mean()
    losses = np.clip(-deltas, 0, None).mean()
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    rs = gains / losses
    return 100.0 - 100.0 / (1.0 + rs)


def feature_row(bars, t: int) -> np.ndarray:
    """Features at bar index t using bars[0..t] only."""
    closes = np.array([b["close"] for b in bars[: t + 1]])
    volumes = np.array([b["volume"] for b in bars[: t + 1]])
    logret = np.diff(np.log(closes))
    c = closes[t]
    return np.array([
        np.log(c / closes[t - 1]),
        np.log(c / closes[t - 6]),
        np.log(c / closes[t - 24]),
        c / closes[t - 23: t + 1].mean() - 1.0,
        logret[t - 24: t].std(),
        (_rsi(closes) - 50.0) / 50.0,
        np.log(max(volumes[t], 1e-9) / max(volumes[t - 23: t + 1].mean(), 1e-9)),
        (bars[t]["high"] - bars[t]["low"]) / c,
    ], dtype=float)


def build_dataset(bars):
    """Return X, y, ts arrays. y[i] = 1 if close after bar ts[i] is up."""
    X, y, ts = [], [], []
    for t in range(MIN_HISTORY - 1, len(bars) - 1):
        X.append(feature_row(bars, t))
        y.append(1 if bars[t + 1]["close"] > bars[t]["close"] else 0)
        ts.append(bars[t]["ts"])
    return np.array(X), np.array(y, dtype=float), np.array(ts)
