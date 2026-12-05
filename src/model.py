"""Logistic regression (numpy, Newton-Raphson) + Platt scaling + bootstrap.

sklearn is not installed in this environment, so the model is implemented
directly with numpy. Features are standardized on the training window.
Calibration: Platt scaling (a, b) fitted on a validation slice.
Interval: 10th-90th percentile of P(up) across bootstrap refits of the
logistic regression (Platt parameters held at the fold's fitted values).
"""
import numpy as np


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


class LogisticModel:
    def __init__(self, l2: float = 1.0):
        self.l2 = l2

    def fit(self, X, y):
        self.mu_ = X.mean(axis=0)
        self.sd_ = X.std(axis=0)
        self.sd_[self.sd_ == 0] = 1.0
        Xs = (X - self.mu_) / self.sd_
        n, d = Xs.shape
        Xb = np.hstack([np.ones((n, 1)), Xs])
        w = np.zeros(d + 1)
        reg = np.eye(d + 1) * self.l2
        reg[0, 0] = 0.0  # do not penalize intercept
        for _ in range(100):
            p = _sigmoid(Xb @ w)
            g = Xb.T @ (p - y) + reg @ w
            W = p * (1 - p)
            H = Xb.T @ (Xb * W[:, None]) + reg + 1e-8 * np.eye(d + 1)
            step = np.linalg.solve(H, g)
            w = w - step
            if np.max(np.abs(step)) < 1e-8:
                break
        self.w_ = w
        return self

    def logits(self, X):
        Xs = (X - self.mu_) / self.sd_
        Xb = np.hstack([np.ones((X.shape[0], 1)), Xs])
        return Xb @ self.w_

    def predict_proba_raw(self, X):
        return _sigmoid(self.logits(X))


class PlattScaler:
    """Fits p = sigmoid(a * logit + b) on a validation slice."""

    def fit(self, logits, y):
        ab = np.array([1.0, 0.0])
        Z = np.column_stack([logits, np.ones_like(logits)])
        for _ in range(100):
            p = _sigmoid(Z @ ab)
            g = Z.T @ (p - y)
            W = p * (1 - p)
            H = Z.T @ (Z * W[:, None]) + 1e-8 * np.eye(2)
            step = np.linalg.solve(H, g)
            ab = ab - step
            if np.max(np.abs(step)) < 1e-10:
                break
        self.a_, self.b_ = ab
        return self

    def apply(self, logits):
        return _sigmoid(self.a_ * logits + self.b_)


def bootstrap_interval(X_train, y_train, platt: PlattScaler, X_eval,
                       n_boot: int = 40, seed: int = 42):
    """Refit LR on bootstrap resamples; return (p_point_models matrix).

    Returns an array of shape (n_boot, n_eval) of calibrated probabilities.
    """
    rng = np.random.default_rng(seed)
    n = X_train.shape[0]
    out = np.empty((n_boot, X_eval.shape[0]))
    for i in range(n_boot):
        idx = rng.integers(0, n, size=n)
        m = LogisticModel().fit(X_train[idx], y_train[idx])
        out[i] = platt.apply(m.logits(X_eval))
    return out
