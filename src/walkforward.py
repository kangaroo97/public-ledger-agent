"""Expanding-window walk-forward evaluation. No leakage.

Per fold:
- train window = all rows before the test block
- fit slice = first 75% of train, calibration slice = last 25% of train
- logistic regression on fit slice, Platt scaling on calibration slice
- 80% interval from 40 bootstrap refits on the fit slice
- policy (pre-registered): ACT only when interval lower bound > 0.50
Baseline: constant base-rate probability (up-fraction of the train window).
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as data_mod
import features as feat_mod
from model import LogisticModel, PlattScaler, bootstrap_interval

INITIAL_TRAIN = 300
TEST_BLOCK = 24
CALIB_FRACTION = 0.25
N_BOOT = 40
ACT_THRESHOLD = 0.50  # on interval lower bound; pre-registered, do not tune

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run():
    bars, source = data_mod.load_cached()
    bars = bars[:-1]  # drop in-progress last bar
    X, y, ts = feat_mod.build_dataset(bars)
    n = X.shape[0]

    records = []
    fold = 0
    start = INITIAL_TRAIN
    while start < n:
        end = min(start + TEST_BLOCK, n)
        Xtr, ytr = X[:start], y[:start]
        Xte, yte, tste = X[start:end], y[start:end], ts[start:end]

        n_cal = max(int(len(Xtr) * CALIB_FRACTION), 20)
        Xfit, yfit = Xtr[:-n_cal], ytr[:-n_cal]
        Xcal, ycal = Xtr[-n_cal:], ytr[-n_cal:]

        model = LogisticModel().fit(Xfit, yfit)
        platt = PlattScaler().fit(model.logits(Xcal), ycal)
        p = platt.apply(model.logits(Xte))

        boot = bootstrap_interval(Xfit, yfit, platt, Xte, n_boot=N_BOOT, seed=1000 + fold)
        lo = np.percentile(boot, 10, axis=0)
        hi = np.percentile(boot, 90, axis=0)

        base_rate = float(ytr.mean())
        for i in range(len(Xte)):
            records.append({
                "ts": int(tste[i]),
                "p_up": float(p[i]),
                "interval_lo": float(lo[i]),
                "interval_hi": float(hi[i]),
                "base_rate": base_rate,
                "y": int(yte[i]),
                "verdict": "ACT" if lo[i] > ACT_THRESHOLD else "ABSTAIN",
                "fold": fold,
            })
        fold += 1
        start = end

    p_all = np.array([r["p_up"] for r in records])
    y_all = np.array([r["y"] for r in records], dtype=float)
    base_all = np.array([r["base_rate"] for r in records])

    brier_model = float(np.mean((p_all - y_all) ** 2))
    brier_base = float(np.mean((base_all - y_all) ** 2))

    buckets = []
    for k in range(10):
        lo_b, hi_b = k / 10, (k + 1) / 10
        mask = (p_all >= lo_b) & (p_all < hi_b) if k < 9 else (p_all >= lo_b) & (p_all <= hi_b)
        cnt = int(mask.sum())
        buckets.append({
            "range": f"{lo_b:.1f}-{hi_b:.1f}",
            "n": cnt,
            "mean_predicted": float(p_all[mask].mean()) if cnt else None,
            "observed_freq": float(y_all[mask].mean()) if cnt else None,
        })

    acts = [r for r in records if r["verdict"] == "ACT"]
    act_hit = float(np.mean([r["y"] for r in acts])) if acts else None

    summary = {
        "data_source": source,
        "n_bars": len(bars),
        "n_evaluated": len(records),
        "n_folds": fold,
        "initial_train": INITIAL_TRAIN,
        "test_block": TEST_BLOCK,
        "n_bootstrap": N_BOOT,
        "act_threshold_lower_bound": ACT_THRESHOLD,
        "brier_model": brier_model,
        "brier_baseline_base_rate": brier_base,
        "reliability_buckets": buckets,
        "act_count": len(acts),
        "act_frequency": len(acts) / len(records),
        "act_hit_rate": act_hit,
        "abstain_count": len(records) - len(acts),
        "overall_up_rate": float(y_all.mean()),
    }

    out_dir = os.path.join(REPO_ROOT, "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "walkforward_results.json"), "w") as f:
        json.dump({"summary": summary, "records": records}, f, indent=2)

    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run()
