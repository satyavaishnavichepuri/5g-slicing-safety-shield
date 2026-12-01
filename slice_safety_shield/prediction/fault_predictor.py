"""Predictive fault intelligence: P(capacity fault within the next H slots).

Trained offline (logistic regression) on simulated RU degradation precursors.
Its errors (misses on unannounced faults, false alarms on benign precursor
spikes) are real properties of the trained model, not injected numbers.
"""
from __future__ import annotations

from collections import deque

import numpy as np

from ..config import Config
from ..security.ids import LogReg, auc_score
from ..sim.network import NetworkSim
from ..telemetry.sources import precursor_features

HORIZON = 10


def generate_fault_data(cfg: Config, seed: int, n_slots: int = 20000):
    cfg = cfg.copy()
    cfg.episode_len = n_slots
    cfg.sim.fault_rate = 1.0 / 400
    sim = NetworkSim(cfg, seed)
    rng = np.random.default_rng(seed + 1)
    hist: deque = deque(maxlen=4)
    X, ff = [], []
    for _ in range(n_slots):
        tr = sim.step(np.array([0.15, 0.65, 0.2]))
        f = precursor_features(tr, hist, rng, cfg.telemetry.precursor_sigma)
        hist.append(f[0])
        X.append(f)
        ff.append(tr.fault_frac)
    ff = np.array(ff)
    y = np.zeros(n_slots)
    for t in range(n_slots):
        y[t] = float((ff[t + 1:t + 1 + HORIZON] > 0).any() or ff[t] > 0)
    return np.array(X), y


def train_fault_predictor(cfg: Config, seed: int = 11):
    X, y = generate_fault_data(cfg, seed)
    model = LogReg(X.shape[1]).fit(X, y, epochs=400, lr=0.5)
    Xt, yt = generate_fault_data(cfg, seed + 100, 8000)
    p = model.predict_proba(Xt)
    metrics = {"auc": auc_score(yt, p), "tpr@0.5": float((p[yt == 1] >= 0.5).mean()),
               "fpr@0.5": float((p[yt == 0] >= 0.5).mean()), "horizon": HORIZON}
    return model, metrics
