"""Multi-source telemetry with explicit independence (compromise) classes.

Each report belongs to exactly one *compromise class*.  An attacker that
compromises a class controls every field of every report in it.  UE
measurement reports (CQI) are relayed by gNB-0 and therefore belong to class
``gnb0`` - they are NOT independent evidence against a compromised gNB-0
(see h1-protocol.md, section 1.2).

Classes
  gnb0 : E2 KPM of gNB-0 + relayed UE CQI       (fresh, sigma_kpm / sigma_cqi)
  core : UPF per-slice counters                  (delayed by core_delay slots)
  nb   : neighbour-cell coarse estimates          (optional; nu = 3 vs nu = 2)
  ids  : intrusion detection (separate N3 tap)    (attack probability per slice)
  pred : fault predictor (RU degradation precursors)
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ..config import Config, MMTC
from ..sim.network import SlotTruth


@dataclass
class Report:
    cls: str
    t: int                      # slot the measurement refers to
    fields: dict = field(default_factory=dict)
    missing: bool = False
    age: int = 0                # slots between measurement and decision
    tampered: bool = False      # ground-truth flag (for evaluation only, never read by defences)

    def get(self, key: str):
        return self.fields.get(key)


def _noisy(rng, x, sigma):
    x = np.asarray(x, dtype=float)
    return np.maximum(x * (1.0 + rng.normal(0.0, sigma, x.shape)), 0.0)


def ids_features(truth: SlotTruth, cfg: Config, rng, sigma: float) -> np.ndarray:
    """Per-slice flow features observed by the IDS tap (deliberately overlapping classes).

    rate_ratio  : offered rate / medium-regime mean      (benign regime changes and bursts confuse it)
    dev_ratio   : active devices / nominal devices        (1 for non-mMTC slices)
    small_pkt   : fraction of small packets               (benign IoT/control bursts also raise it)
    flow_churn  : new-flow rate indicator                  (benign flash crowds also raise it)
    """
    K = len(cfg.slices)
    med = np.array([s.regime_rates[1] for s in cfg.slices]) * cfg.sim.load_multiplier
    total = truth.offered_legit + truth.offered_attack
    rate_ratio = total / np.maximum(med, 1e-6)
    dev = np.ones(K)
    dev[MMTC] = truth.devices[MMTC] / max(cfg.sim.mmtc_devices * cfg.sim.load_multiplier, 1.0)
    atk_share = np.divide(truth.offered_attack, total, out=np.zeros(K), where=total > 0)
    benign_small = rng.uniform(0.15, 0.55, K)
    benign_churn = rng.uniform(0.05, 0.35, K) + 0.3 * (rng.random(K) < 0.05)   # occasional flash crowds
    small_pkt = benign_small + 0.35 * atk_share
    churn = benign_churn + 0.35 * atk_share
    feats = np.stack([rate_ratio, dev, small_pkt, churn], axis=1)
    feats = feats * (1.0 + rng.normal(0.0, sigma, feats.shape))
    return feats


def precursor_features(truth: SlotTruth, history: deque, rng, sigma: float) -> np.ndarray:
    lvl = truth.precursor + rng.normal(0.0, sigma)
    prev = history[-1] if history else lvl
    bler = 0.05 + 0.1 * truth.precursor + rng.normal(0, 0.02)
    return np.array([lvl, lvl - prev, bler])


class TelemetrySystem:
    """Turns ground truth into (noisy, possibly delayed) reports."""

    def __init__(self, cfg: Config, seed: int, ids_model=None, fault_model=None):
        self.cfg = cfg
        self.tc = cfg.telemetry
        self.rng = np.random.default_rng(seed + 7919)
        self.history: deque[SlotTruth] = deque(maxlen=16)
        self.prec_hist: deque = deque(maxlen=4)
        self.ids_model = ids_model
        self.fault_model = fault_model
        self.last_ids_features = None

    def _quantize_cqi(self, eta):
        return np.round(eta / 0.15) * 0.15

    def report(self, truth: SlotTruth) -> dict[str, Report]:
        tc, rng, cfg = self.tc, self.rng, self.cfg
        self.history.append(truth)
        dt = cfg.sim.dt
        out: dict[str, Report] = {}

        kpm = {
            "ingress": _noisy(rng, truth.admitted, tc.kpm_sigma),
            "delivered": _noisy(rng, truth.served / dt, tc.kpm_sigma),
            "buffer": _noisy(rng, truth.q_end, tc.kpm_sigma),
            "delay_ms": _noisy(rng, truth.delay_ms, tc.kpm_sigma),
            "prb_alloc": truth.prbs.copy(),
            "prb_used": _noisy(rng, truth.prb_used, tc.kpm_sigma),
            "loss": truth.loss.copy(),
            "eta_cqi": _noisy(rng, self._quantize_cqi(truth.eta), tc.cqi_sigma),
            "n_avail": float(_noisy(rng, truth.n_avail, tc.kpm_sigma * 0.3)),
        }
        out["gnb0"] = Report("gnb0", truth.t, kpm)

        L = tc.core_delay
        if len(self.history) > L:
            old = self.history[-1 - L]
            core = {
                "offered": _noisy(rng, old.admitted, tc.core_sigma),
                "delivered": _noisy(rng, old.served / dt, tc.core_sigma),
                "prb_alloc": old.prbs.copy(),   # the controller knows its own past allocation
            }
            out["core"] = Report("core", old.t, core, age=L)
        else:
            out["core"] = Report("core", truth.t, {}, missing=True, age=L)

        if tc.nb_enabled:
            nb = {
                "eta": _noisy(rng, truth.eta, tc.nb_sigma),
                "n_avail": float(_noisy(rng, truth.n_avail, tc.nb_sigma * 0.5)),
            }
            out["nb"] = Report("nb", truth.t, nb)
        else:
            out["nb"] = Report("nb", truth.t, {}, missing=True)

        feats = ids_features(truth, cfg, rng, tc.ids_tap_sigma)
        self.last_ids_features = feats
        prob = self.ids_model.predict_proba(feats) if self.ids_model is not None else np.zeros(len(cfg.slices))
        out["ids"] = Report("ids", truth.t, {"p_attack": np.asarray(prob, dtype=float), "features": feats})

        pf = precursor_features(truth, self.prec_hist, rng, tc.precursor_sigma)
        self.prec_hist.append(pf[0])
        p_fault = float(self.fault_model.predict_proba(pf)) if self.fault_model is not None else 0.0
        out["pred"] = Report("pred", truth.t, {"p_fault": p_fault, "severity": 0.45, "features": pf})
        return out
