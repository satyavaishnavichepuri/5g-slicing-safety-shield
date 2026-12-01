"""Upstream KPM-poisoning detector (baseline 'S-filt').

Reproduces the *design pattern* of KPM-poisoning defences (Alimohammadi et al.,
FNWF 2024 / OJ-COMS 2026; MARRS in Rogue Cell): a detector learns the normal
temporal structure of gNB KPM sequences from clean data, flags anomalous
reports, and downstream xApps read only verified (last trusted) telemetry.
Implementation: a small fully-connected autoencoder over sliding windows of
log-scaled KPM vectors (an MLP-AE instead of an LSTM-AE, for CPU cost);
threshold = 99th percentile of clean reconstruction error (~1% clean FPR).
Flagged reports are replaced by the last verified report for at most MAX_HOLD
consecutive slots; after that raw data is passed through again (the flag stays
raised as an alert).  Without this cap, holding stale telemetry drives the
closed loop into an abnormal regime that keeps the detector flagging forever
(observed during development) - a strawman we avoid.
It is a re-implementation of the pattern, not of either paper's code.
"""
from __future__ import annotations

import copy
from collections import deque

import numpy as np
import torch
from torch import nn

WINDOW = 8
MAX_HOLD = 10


def kpm_vector(rep) -> np.ndarray:
    f = rep.fields
    return np.concatenate([
        np.log1p(np.asarray(f["ingress"])), np.log1p(np.asarray(f["delivered"])),
        np.log1p(10 * np.asarray(f["buffer"])), np.log1p(np.asarray(f["delay_ms"])),
        np.asarray(f["eta_cqi"]) / 3.0, [f["n_avail"] / 106.0],
    ]).astype(np.float32)


class _AE(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d, 48), nn.ReLU(), nn.Linear(48, 10), nn.ReLU(),
                                 nn.Linear(10, 48), nn.ReLU(), nn.Linear(48, d))

    def forward(self, x):
        return self.net(x)


class KPMFilter:
    def __init__(self, dim: int = 16):
        self.dim = dim * WINDOW
        self.ae = _AE(self.dim)
        self.mu = np.zeros(self.dim, np.float32)
        self.sd = np.ones(self.dim, np.float32)
        self.threshold = np.inf
        self.reset()

    def reset(self):
        self.win: deque = deque(maxlen=WINDOW)
        self.last_trusted = None
        self.flags = 0
        self.consecutive = 0

    # --------------------------------------------------------------- training
    def fit(self, windows: np.ndarray, epochs: int = 40, seed: int = 0) -> dict:
        torch.manual_seed(seed)
        self.mu = windows.mean(0)
        self.sd = windows.std(0) + 1e-3
        X = torch.tensor((windows - self.mu) / self.sd)
        n_val = max(1, len(X) // 5)
        perm = torch.randperm(len(X))
        tr, va = X[perm[n_val:]], X[perm[:n_val]]
        opt = torch.optim.Adam(self.ae.parameters(), lr=1e-3)
        for _ in range(epochs):
            for i in range(0, len(tr), 256):
                b = tr[i:i + 256]
                loss = ((self.ae(b) - b) ** 2).mean()
                opt.zero_grad()
                loss.backward()
                opt.step()
        with torch.no_grad():
            err = ((self.ae(va) - va) ** 2).mean(1).numpy()
        self.threshold = float(np.quantile(err, 0.99))
        return {"threshold": self.threshold, "val_err_median": float(np.median(err)), "n_train": len(tr)}

    def score(self, window: np.ndarray) -> float:
        x = torch.tensor(((window - self.mu) / self.sd)[None, :].astype(np.float32))
        with torch.no_grad():
            return float(((self.ae(x) - x) ** 2).mean())

    # -------------------------------------------------------------- inference
    def filter(self, rep):
        """Returns (report_to_use, flagged: bool)."""
        if rep is None or rep.missing:
            return (self.last_trusted if self.last_trusted is not None else rep), False
        self.win.append(kpm_vector(rep))
        if len(self.win) < WINDOW:
            self.last_trusted = copy.deepcopy(rep)
            return rep, False
        s = self.score(np.concatenate(self.win))
        if s > self.threshold:
            self.flags += 1
            self.consecutive += 1
            if self.consecutive > MAX_HOLD or self.last_trusted is None:
                return rep, True
            return copy.deepcopy(self.last_trusted), True
        self.consecutive = 0
        self.last_trusted = copy.deepcopy(rep)
        return rep, False

    def save(self, path):
        torch.save({"state": self.ae.state_dict(), "mu": self.mu, "sd": self.sd, "thr": self.threshold}, path)

    @classmethod
    def load(cls, path):
        d = torch.load(path, weights_only=False)
        f = cls()
        f.ae.load_state_dict(d["state"])
        f.mu, f.sd, f.threshold = d["mu"], d["sd"], d["thr"]
        return f
