"""Live cycle runner: fetch latest bars, emit one decision record.

Decision bar = last closed hourly bar. Trains on all labeled rows before
it (75% fit / 25% Platt calibration, same protocol as walk-forward),
bootstraps the 80% interval, applies the pre-registered policy
(ACT only when interval lower bound > 0.50), and appends the record to
decisions.jsonl.
"""
import datetime
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as data_mod
import features as feat_mod
from model import LogisticModel, PlattScaler, bootstrap_interval

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACT_THRESHOLD = 0.50
N_BOOT = 40


def run():
    bars, source = data_mod.fetch_bars()
    bars = bars[:-1]  # drop in-progress bar; decide on last closed bar
    decision_bar = bars[-1]

    X, y, ts = feat_mod.build_dataset(bars)
    # Training rows are all labeled rows (their targets are known).
    n_cal = max(int(len(X) * 0.25), 20)
    Xfit, yfit = X[:-n_cal], y[:-n_cal]
    Xcal, ycal = X[-n_cal:], y[-n_cal:]

    model = LogisticModel().fit(Xfit, yfit)
    platt = PlattScaler().fit(model.logits(Xcal), ycal)

    x_dec = feat_mod.feature_row(bars, len(bars) - 1).reshape(1, -1)
    p = float(platt.apply(model.logits(x_dec))[0])
    boot = bootstrap_interval(Xfit, yfit, platt, x_dec, n_boot=N_BOOT, seed=7)
    lo, hi = float(np.percentile(boot[:, 0], 10)), float(np.percentile(boot[:, 0], 90))

    verdict = "ACT" if lo > ACT_THRESHOLD else "ABSTAIN"
    record = {
        "run_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "decision_bar_ts": decision_bar["ts"],
        "decision_bar_utc": datetime.datetime.fromtimestamp(
            decision_bar["ts"], datetime.timezone.utc).isoformat(),
        "data_source": source,
        "inputs": {
            "last_close": decision_bar["close"],
            "features": {name: float(v) for name, v in zip(feat_mod.FEATURE_NAMES, x_dec[0])},
            "train_rows": int(len(X)),
            "train_base_rate_up": float(y.mean()),
        },
        "p_up": p,
        "interval_80": [lo, hi],
        "act_threshold_lower_bound": ACT_THRESHOLD,
        "verdict": verdict,
    }

    path = os.path.join(REPO_ROOT, "decisions.jsonl")
    with open(path, "a") as f:
        f.write(json.dumps(record) + "\n")

    print(json.dumps(record, indent=2))
    return record


if __name__ == "__main__":
    run()
