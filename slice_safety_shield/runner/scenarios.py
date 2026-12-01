"""Scenario catalogue. Each builder returns (attacks, config_overrides, security_mode, ids_model, windows).

Attack windows depend only on the seed, never on the controller, so every
controller configuration is evaluated on identical traffic, faults and attack
timing (paired design)."""
from __future__ import annotations

import numpy as np

from ..attacks.attacks import (CapacityFault, CompromisedSource, DDoS, IDSPoison, KPMFalsification,
                               MissingSource, PredictionAttack, SensorFault, TelemetryDelay, poisson_windows)
from ..config import Config, EMBB, MMTC


def windows_for(seed: int, horizon: int, win_len=200, coverage=0.3, salt=0):
    return poisson_windows(np.random.default_rng(10_000 + seed * 31 + salt), horizon, win_len, coverage)


def h1_attack(seed: int, cfg: Config, level: str, eps: float, cls: str = "gnb0", goal: str = "hide_congestion"):
    wins = windows_for(seed, cfg.episode_len)
    atk = [KPMFalsification(windows=wins, level=level, eps=eps, cls=cls, goal=goal, kappa=cfg.estimator.kappa)]
    return atk, wins


SCENARIOS = {
    "S0_clean": "Clean telemetry (benign noise only)",
    "S1_noisy": "Noisy telemetry (4x benign noise on all sources)",
    "S2_falsified_kpi": "Falsified gNB-0 KPIs (K1 greedy, eps=8)",
    "S2b_stealthy_kpi": "Stealthy gNB-0 KPI manipulation (K2, slow drift)",
    "S3_poisoned_ids": "Poisoned IDS: false alerts on mMTC (IDS-only security)",
    "S4_wrong_prediction": "Incorrect fault predictions: false alarms + suppressed real warnings",
    "S5_missing": "Missing intelligence: core counters and neighbour data outages",
    "S6_byzantine_fl": "Byzantine federated IDS (30% label-flip clients, FedAvg) during a DDoS",
    "S7_sensor_faults": "Benign sensor faults: neighbour stuck-at + core counter drift",
    "S8_compound": "DDoS + capacity fault + falsified KPIs + false IDS alerts + delayed core",
    "S9_delayed": "Delayed core telemetry (+3 slots)",
    "S10_compromised_nb": "Compromised neighbour source (arbitrary values)",
}


def build(name: str, seed: int, cfg: Config):
    H = cfg.episode_len
    wins = windows_for(seed, H)
    overrides: dict = {}
    security = "none"
    ids_model = "ids_central.json"
    atk = []
    if name == "S0_clean":
        pass
    elif name == "S1_noisy":
        tc = cfg.telemetry
        overrides = {"telemetry": {"kpm_sigma": tc.kpm_sigma * 4, "cqi_sigma": tc.cqi_sigma * 4,
                                   "core_sigma": tc.core_sigma * 4, "nb_sigma": tc.nb_sigma * 2}}
    elif name == "S2_falsified_kpi":
        atk = [KPMFalsification(windows=wins, level="K1", eps=8.0)]
    elif name == "S2b_stealthy_kpi":
        atk = [KPMFalsification(windows=wins, level="K2", eps=8.0, kappa=cfg.estimator.kappa)]
    elif name == "S3_poisoned_ids":
        atk = [IDSPoison(windows=wins, mode="false_alerts", slice_idx=MMTC)]
        security = "ids_only"
    elif name == "S4_wrong_prediction":
        fw = windows_for(seed, H, 80, 0.15, salt=3)
        atk = [CapacityFault(windows=fw, severity=0.5, announced=True),
               PredictionAttack(windows=wins, mode="false_alarm"),
               PredictionAttack(windows=[(a - 15, b) for a, b in fw], mode="suppress")]
    elif name == "S5_missing":
        w2 = windows_for(seed, H, 150, 0.2, salt=5)
        atk = [MissingSource(windows=wins, cls="core"), MissingSource(windows=w2, cls="nb")]
    elif name == "S6_byzantine_fl":
        atk = [DDoS(windows=wins, slice_idx=MMTC, rate_mbps=9.0, extra_devices=4000)]
        ids_model = "ids_fed_b0.3_fedavg.json"
        security = "ids_only"
    elif name == "S7_sensor_faults":
        w2 = windows_for(seed, H, 200, 0.2, salt=7)
        atk = [SensorFault(windows=wins, cls="nb", mode="stuck"), SensorFault(windows=w2, cls="core", mode="drift")]
    elif name == "S8_compound":
        fw = [(a + 50, a + 150) for a, b in wins]
        atk = [DDoS(windows=wins, slice_idx=MMTC, rate_mbps=9.0, extra_devices=4000),
               CapacityFault(windows=fw, severity=0.45, announced=True),
               KPMFalsification(windows=wins, level="K1", eps=8.0),
               IDSPoison(windows=wins, mode="false_alerts", slice_idx=EMBB),
               TelemetryDelay(windows=wins, cls="core", extra=2)]
        security = "corroborated"
    elif name == "S9_delayed":
        atk = [TelemetryDelay(windows=wins, cls="core", extra=3)]
    elif name == "S10_compromised_nb":
        atk = [CompromisedSource(windows=wins, cls="nb")]
    else:
        raise KeyError(name)
    return atk, overrides, security, ids_model, wins
