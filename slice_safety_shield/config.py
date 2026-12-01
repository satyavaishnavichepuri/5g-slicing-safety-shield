"""Configuration objects for the whole system.

All physical constants of the abstract simulator live here, so that every
assumption is visible in one place and can be overridden from YAML files in
``configs/``.  Units: time in seconds (slot length ``dt``), rates in Mbit/s,
volumes in Mbit, delays in milliseconds when they are reported to humans.
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

SLICES = ("URLLC", "eMBB", "mMTC")
URLLC, EMBB, MMTC = 0, 1, 2
SOURCE_CLASSES = ("gnb0", "core", "nb", "ids", "pred")


@dataclass
class SliceSpec:
    name: str
    delay_sla_ms: float          # SLA bound on queueing+processing delay
    loss_sla: float              # SLA bound on fraction of legitimate traffic lost
    buffer_mbit: float           # RAN buffer size; overflow = packet loss
    eta_mean: float              # mean spectral efficiency (bit/s/Hz) of the slice's UEs
    regime_rates: tuple          # mean offered load (Mbit/s) in low/medium/high regime
    contract_peak_mbps: float    # contractual peak rate (policed at the UPF, assumption A4)
    min_share: float             # minimum PRB share guaranteed by any controller
    pkt_mbit: float              # typical packet size (for intra-slot queueing term)
    base_delay_ms: float         # processing + HARQ baseline delay
    hard: bool                   # hard (shield must enforce) or soft constraint
    reward_weight: float         # weight of violations in the RL reward


def default_slices() -> list[SliceSpec]:
    return [
        SliceSpec("URLLC", 10.0, 0.001, 2.0, 2.0, (2.0, 4.0, 7.0), 12.0, 0.04, 0.004, 1.0, True, 10.0),
        SliceSpec("eMBB", 150.0, 0.02, 40.0, 4.5, (40.0, 80.0, 120.0), 160.0, 0.05, 0.012, 2.0, False, 2.0),
        SliceSpec("mMTC", 1000.0, 0.01, 10.0, 1.2, (1.5, 3.0, 5.0), 10.0, 0.06, 0.002, 5.0, False, 1.0),
    ]


@dataclass
class SimConfig:
    dt: float = 0.1                    # control period (s) - Near-RT RIC loop granularity
    n_prb: int = 106                   # PRBs of the target cell (abstract 40 MHz / 30 kHz numerology)
    prb_bw_mhz: float = 0.36           # 12 subcarriers x 30 kHz
    eff_range: tuple = (0.85, 0.95)    # hidden BLER/HARQ efficiency factor (not known to the shield)
    eta_ar: float = 0.98               # AR(1) coefficient of spectral efficiency
    eta_sigma: float = 0.015           # relative innovation std of slice-aggregate spectral efficiency
    regime_switch_p: float = 0.01      # per-slot probability of a traffic regime change
    traffic_sigma: float = 0.15        # lognormal per-slot traffic variation
    urllc_burst_p: float = 0.03        # probability of a URLLC burst starting in a slot
    urllc_burst_mult: float = 2.5
    load_multiplier: float = 1.0
    mmtc_devices: int = 2000           # active mMTC devices (normal)
    prb_per_device: float = 0.002      # signalling overhead per active mMTC device (PRB)
    fault_rate: float = 1.0 / 1500     # random capacity faults per slot
    fault_severity: tuple = (0.3, 0.6) # fraction of PRBs lost
    fault_duration: tuple = (40, 150)  # slots
    precursor_p: float = 0.85          # probability that a fault has an observable precursor
    precursor_lead: tuple = (5, 20)    # slots of precursor before the fault
    false_precursor_rate: float = 1.0 / 800
    max_fault_severity: float = 0.6    # physical prior used by estimators
    max_delay_ms: float = 5000.0


@dataclass
class TelemetryConfig:
    kpm_sigma: float = 0.03            # gNB KPM relative noise
    cqi_sigma: float = 0.05            # UE CQI-derived spectral efficiency noise
    core_sigma: float = 0.02           # UPF counter noise
    core_delay: int = 1                # slots of delay of core counters (assumption A1)
    nb_sigma: float = 0.12             # neighbour-cell coarse estimate noise
    nb_enabled: bool = True            # nu = 3 (True) or nu = 2 (False)
    ids_tap_sigma: float = 0.2
    precursor_sigma: float = 0.15


@dataclass
class EstimatorConfig:
    kappa: float = 3.0                 # half-width of honest intervals in noise std units
    budget_b: int = 1                  # assumed max number of compromised independent state sources
    trust_forget: float = 0.97
    trust_neg_weight: float = 3.0
    trust_exclude: float = 0.35
    trust_readmit: float = 0.6
    use_trust: bool = True
    use_dynamics: bool = True          # dynamic (conservation) consistency for the buffer
    use_prediction: bool = True        # use fault predictions to widen capacity set
    max_rel_width: float = 4.0         # beyond this URLLC uncertainty the set is 'uninformative'


@dataclass
class ShieldConfig:
    margin_quantile: float = 0.95      # conformal quantile of one-step delay error
    growth_quantile: float = 0.95      # quantile of one-step arrival growth
    fallback_enter: int = 2
    fallback_exit: int = 5
    use_fallback: bool = True
    use_margin: bool = True
    iso_factor: float = 1.0            # extra multiplicative URLLC factor (S-1 iso-overhead variant)


@dataclass
class Config:
    slices: list = field(default_factory=default_slices)
    sim: SimConfig = field(default_factory=SimConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)
    estimator: EstimatorConfig = field(default_factory=EstimatorConfig)
    shield: ShieldConfig = field(default_factory=ShieldConfig)
    episode_len: int = 2000
    model_dir: str = "models"
    results_dir: str = "results"

    def copy(self) -> "Config":
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def _merge(obj: Any, overrides: dict) -> None:
    for key, val in overrides.items():
        if not hasattr(obj, key):
            raise KeyError(f"unknown config key: {key}")
        cur = getattr(obj, key)
        if isinstance(val, dict) and not isinstance(cur, dict):
            _merge(cur, val)
        else:
            if isinstance(cur, tuple) and isinstance(val, list):
                val = tuple(val)
            setattr(obj, key, val)


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> Config:
    cfg = Config()
    if path is not None:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        _merge(cfg, data)
    if overrides:
        _merge(cfg, overrides)
    return cfg


def save_json(obj: Any, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=float)
