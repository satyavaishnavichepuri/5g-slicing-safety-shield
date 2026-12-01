"""Intrusion detection: data generation, centralised and federated training.

The IDS is a logistic-regression detector over per-slice flow features
observed at a separate N3 tap (compromise class ``ids``).  The federated
variant trains across non-IID edge sites (each site sees mostly one slice
type) with optional Byzantine clients, using FedAvg, coordinate-wise median
or trimmed-mean aggregation.  This is a deliberately small model: the
research question is how IDS *reliability* propagates into slicing decisions,
not IDS accuracy itself.
"""
from __future__ import annotations

import numpy as np

from ..config import Config, MMTC, EMBB
from ..sim.network import NetworkSim, TrafficAttack
from ..telemetry.sources import ids_features


class LogReg:
    def __init__(self, dim: int, w=None, b: float = 0.0):
        self.w = np.zeros(dim) if w is None else np.asarray(w, dtype=float)
        self.b = float(b)
        self.mu = np.zeros(dim)
        self.sd = np.ones(dim)

    def _z(self, X):
        return (np.asarray(X, dtype=float) - self.mu) / self.sd

    def predict_proba(self, X):
        X = np.asarray(X, dtype=float)
        single = X.ndim == 1
        Z = self._z(X.reshape(1, -1) if single else X)
        p = 1.0 / (1.0 + np.exp(-np.clip(Z @ self.w + self.b, -30, 30)))
        return float(p[0]) if single else p

    def params(self):
        return np.concatenate([self.w, [self.b]])

    def set_params(self, theta):
        self.w = np.array(theta[:-1], dtype=float)
        self.b = float(theta[-1])

    def fit_standardizer(self, X):
        self.mu = X.mean(axis=0)
        self.sd = X.std(axis=0) + 1e-6

    def grad(self, X, y, l2=1e-3):
        Z = self._z(X)
        p = 1.0 / (1.0 + np.exp(-np.clip(Z @ self.w + self.b, -30, 30)))
        err = p - y
        gw = Z.T @ err / len(y) + l2 * self.w
        gb = err.mean()
        return np.concatenate([gw, [gb]])

    def fit(self, X, y, epochs=300, lr=0.5, pos_weight=None):
        self.fit_standardizer(X)
        if pos_weight is not None:
            idx = np.concatenate([np.arange(len(y))] + [np.where(y == 1)[0]] * int(pos_weight - 1))
            X, y = X[idx], y[idx]
        for _ in range(epochs):
            self.set_params(self.params() - lr * self.grad(X, y))
        return self

    def to_dict(self):
        return {"w": self.w.tolist(), "b": self.b, "mu": self.mu.tolist(), "sd": self.sd.tolist()}

    @classmethod
    def from_dict(cls, d):
        m = cls(len(d["w"]), d["w"], d["b"])
        m.mu = np.array(d["mu"])
        m.sd = np.array(d["sd"])
        return m


def generate_ids_data(cfg: Config, seed: int, n_slots: int = 6000):
    """Simulate traffic with DDoS windows on mMTC/eMBB; return per-slice feature rows."""
    rng = np.random.default_rng(seed)
    cfg = cfg.copy()
    cfg.episode_len = n_slots
    sim = NetworkSim(cfg, seed)
    t = 200
    while t < n_slots - 200:
        t += int(rng.integers(150, 500))
        k = MMTC if rng.random() < 0.7 else EMBB
        rate = float(rng.uniform(1, 12)) if k == MMTC else float(rng.uniform(8, 50))
        dev = int(rng.integers(300, 5000)) if k == MMTC else 0
        dur = int(rng.integers(50, 200))
        sim.add_traffic_attack(TrafficAttack(k, t, t + dur, rate, dev))
        t += dur
    X, y, s = [], [], []
    for _ in range(n_slots):
        tr = sim.step(np.array([0.15, 0.65, 0.2]))
        f = ids_features(tr, cfg, rng, cfg.telemetry.ids_tap_sigma)
        for k in range(len(cfg.slices)):
            X.append(f[k])
            y.append(float(tr.attack_active[k]))
            s.append(k)
    return np.array(X), np.array(y), np.array(s)


def auc_score(y, p):
    y = np.asarray(y)
    p = np.asarray(p)
    pos, neg = p[y == 1], p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]))
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def detection_metrics(y, p, slices, thr=0.5):
    out = {"auc": auc_score(y, p)}
    pred = p >= thr
    out["fpr"] = float(pred[y == 0].mean()) if (y == 0).any() else float("nan")
    out["tpr"] = float(pred[y == 1].mean()) if (y == 1).any() else float("nan")
    for k in np.unique(slices):
        m = (slices == k) & (y == 1)
        out[f"tpr_slice{int(k)}"] = float(pred[m].mean()) if m.any() else float("nan")
        m0 = (slices == k) & (y == 0)
        out[f"fpr_slice{int(k)}"] = float(pred[m0].mean()) if m0.any() else float("nan")
    return out


def train_federated(X, y, s, n_clients=6, byz_frac=0.0, agg="fedavg", rounds=60, lr=0.5,
                    local_steps=5, seed=0, attack="label_flip"):
    """Federated logistic regression over non-IID clients (each mostly one slice)."""
    rng = np.random.default_rng(seed)
    K = int(s.max()) + 1
    client_idx = [[] for _ in range(n_clients)]
    for i, sl in enumerate(s):
        home = [c for c in range(n_clients) if c % K == sl]
        c = int(rng.choice(home)) if rng.random() < 0.8 else int(rng.integers(n_clients))
        client_idx[c].append(i)
    n_byz = int(round(byz_frac * n_clients))
    byz = set(rng.choice(n_clients, n_byz, replace=False).tolist()) if n_byz else set()
    model = LogReg(X.shape[1])
    model.fit_standardizer(X)  # assume shared, public feature normalisation statistics
    theta = model.params()
    for _ in range(rounds):
        updates = []
        for c in range(n_clients):
            idx = np.array(client_idx[c])
            if len(idx) == 0:
                continue
            Xc, yc = X[idx], y[idx].copy()
            if c in byz and attack == "label_flip":
                yc = 1.0 - yc
            local = LogReg(X.shape[1])
            local.mu, local.sd = model.mu, model.sd
            local.set_params(theta.copy())
            for _ in range(local_steps):
                local.set_params(local.params() - lr * local.grad(Xc, yc))
            delta = local.params() - theta
            if c in byz and attack == "scale":
                delta = -10.0 * delta
            updates.append(delta)
        U = np.array(updates)
        if agg == "median":
            step = np.median(U, axis=0)
        elif agg == "trimmed":
            k = max(1, int(0.2 * len(U)))
            Us = np.sort(U, axis=0)
            step = Us[k:len(U) - k].mean(axis=0) if len(U) > 2 * k else Us.mean(axis=0)
        else:
            step = U.mean(axis=0)
        theta = theta + step
    model.set_params(theta)
    return model, sorted(byz)
