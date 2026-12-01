"""Allocation policies. Both read ONLY the gNB-0 KPM view (what a deployed xApp
reads over E2) and output PRB shares; both go through the same safety interface."""
from __future__ import annotations

import numpy as np

from ..config import Config


def kpm_observation(cfg: Config, rep, last_shares: np.ndarray) -> np.ndarray:
    """19-dim normalised observation used by the RL policy."""
    f = rep.fields
    peaks = np.array([s.contract_peak_mbps for s in cfg.slices])
    bufs = np.array([s.buffer_mbit for s in cfg.slices])
    slas = np.array([s.delay_sla_ms for s in cfg.slices])
    etas = np.array([s.eta_mean for s in cfg.slices])
    obs = np.concatenate([
        np.asarray(f["ingress"]) / peaks,
        np.asarray(f["delivered"]) / peaks,
        np.asarray(f["buffer"]) / bufs,
        np.log1p(np.asarray(f["delay_ms"])) / np.log1p(slas),
        np.asarray(f["eta_cqi"]) / etas,
        [f["n_avail"] / cfg.sim.n_prb],
        last_shares,
    ])
    return np.clip(obs, -5, 5).astype(np.float32)


def shares_from_logits(cfg: Config, logits: np.ndarray) -> np.ndarray:
    z = np.asarray(logits, dtype=float)
    e = np.exp(z - z.max())
    p = e / e.sum()
    mins = np.array([s.min_share for s in cfg.slices])
    return mins + (1.0 - mins.sum()) * p


class HeuristicPolicy:
    """Transparent demand-proportional allocator.

    demand_k = PRBs needed to serve buffer + one slot of reported ingress at the
    reported channel quality.  If total demand fits, every slice gets its demand
    and the remainder is split in proportion to demand; otherwise shares are
    proportional to demand (no URLLC priority - a deliberately plain baseline).
    """
    name = "heuristic"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def reset(self):
        pass

    def act(self, rep) -> np.ndarray:
        cfg = self.cfg
        f = rep.fields
        dt = cfg.sim.dt
        r = np.maximum(np.asarray(f["eta_cqi"]) * cfg.sim.prb_bw_mhz * 0.9, 1e-3)
        demand = (np.asarray(f["buffer"]) + np.asarray(f["ingress"]) * dt) / (r * dt)
        demand[2] += cfg.sim.mmtc_devices * cfg.sim.prb_per_device
        N = max(float(f["n_avail"]), 1.0)
        demand = np.maximum(demand, 1e-3)
        if demand.sum() <= N:
            shares = demand / N + (1 - demand.sum() / N) * demand / demand.sum()
        else:
            shares = demand / demand.sum()
        mins = np.array([s.min_share for s in cfg.slices])
        shares = np.maximum(shares, mins)
        return shares / shares.sum()


class PPOPolicy:
    name = "ppo"

    def __init__(self, cfg: Config, model_path: str):
        from stable_baselines3 import PPO
        self.cfg = cfg
        self.model = PPO.load(model_path, device="cpu")
        self.last = np.array([0.15, 0.65, 0.2])

    def reset(self):
        self.last = np.array([0.15, 0.65, 0.2])

    def act(self, rep) -> np.ndarray:
        obs = kpm_observation(self.cfg, rep, self.last)
        a, _ = self.model.predict(obs, deterministic=True)
        s = shares_from_logits(self.cfg, a)
        self.last = s
        return s
