"""Wires simulator, telemetry, attacks, policy, estimator, shield and security
orchestration into one closed control loop.  Used by batch experiments, the RL
environment and the live dashboard alike, so every number shown anywhere comes
from this single code path."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np

from ..attacks.attacks import AttackSuite
from ..config import Config, URLLC
from ..estimation.state_set import PointEstimator, SetEstimator, StateSet
from ..policies.policies import HeuristicPolicy, PPOPolicy
from ..security.orchestrator import SecurityOrchestrator
from ..shield.shields import NoShield, PointShield, SetShield
from ..sim.network import NetworkSim
from ..telemetry.sources import TelemetrySystem
from . import artifacts

SHIELD_MODES = {
    "U": "Unprotected controller",
    "S1": "Single-estimate shield (gNB-0 KPM)",
    "S1iso": "Single-estimate shield, iso-overhead",
    "Smean": "Redundant-source mean + shield",
    "Smed": "Redundant-source median + shield",
    "Sfilt": "Upstream KPM-poisoning filter + shield",
    "SET": "Trust-conditioned set-valued shield (proposed)",
    "SETmid": "Ablation: set estimator, shield on midpoint",
    "O2": "Oracle-state shield (upper bound)",
}


@dataclass
class RunSpec:
    shield: str = "SET"
    policy: str = "heuristic"
    seed: int = 0
    security: str = "none"
    ids_model: str = "ids_central.json"
    monitor: bool = False          # compute the set estimator for display even if not used
    iso: float | None = None       # override of the S1iso URLLC factor (trade-off sweep)
    point_mode: str | None = None  # override of the point estimator for S1iso (e.g. 'median')


class Controller:
    def __init__(self, cfg: Config, spec: RunSpec, attacks: list | None = None):
        self.cfg = cfg
        self.spec = spec
        self.model = copy.deepcopy(artifacts.nominal())
        if spec.shield == "S1iso":
            self.model.iso_factor = spec.iso if spec.iso is not None else artifacts.iso_factor()
        self.sim = NetworkSim(cfg, spec.seed)
        self.tel = TelemetrySystem(cfg, spec.seed, artifacts.ids_model(spec.ids_model), artifacts.fault_model())
        self.attacks = AttackSuite(attacks or [], cfg, spec.seed)
        self.attacks.setup(self.sim)
        if spec.policy == "ppo":
            path = artifacts.ppo_path()
            if path is None:
                raise FileNotFoundError("PPO checkpoint missing: run `python -m slice_safety_shield train-ppo`")
            self.policy = PPOPolicy(cfg, path)
        else:
            self.policy = HeuristicPolicy(cfg)
        m = spec.shield
        self.set_est = SetEstimator(cfg, self.model) if (m in ("SET", "SETmid") or spec.monitor) else None
        self.point_est = None
        if m in ("S1", "S1iso", "Sfilt"):
            self.point_est = PointEstimator(cfg, self.model, spec.point_mode or "gnb0")
        elif m == "Smean":
            self.point_est = PointEstimator(cfg, self.model, "mean")
        elif m == "Smed":
            self.point_est = PointEstimator(cfg, self.model, "median")
        elif m == "O2":
            self.point_est = PointEstimator(cfg, self.model, "oracle")
        self.filter = artifacts.kpm_filter() if m == "Sfilt" else None
        if m == "Sfilt" and self.filter is None:
            raise FileNotFoundError("KPM filter missing: run `python -m slice_safety_shield calibrate`")
        if m == "U":
            self.shield = NoShield(cfg, self.model)
        elif m == "SET":
            self.shield = SetShield(cfg, self.model)
        else:
            self.shield = PointShield(cfg, self.model)
        self.security = SecurityOrchestrator(cfg, spec.security)
        self.truth = self.sim.warm_start()
        self.t = 0
        self.last_decision = None

    def step(self) -> dict:
        cfg = self.cfg
        truth = self.truth
        reports = self.tel.report(truth)
        active = self.attacks.apply(reports, truth.t, truth)
        compromised = self.attacks.compromised(truth.t)
        tampered = {c: bool(r.tampered) for c, r in reports.items()}
        flagged = False
        view = reports["gnb0"]
        if self.filter is not None:
            view, flagged = self.filter.filter(reports["gnb0"])
            reports = dict(reports)
            reports["gnb0"] = view
        if view is None or view.missing:
            view = getattr(self, "_last_view", None) or reports["gnb0"]
        self._last_view = view
        proposed = self.policy.act(view)

        st_set = self.set_est.update(reports) if self.set_est is not None else None
        if self.spec.shield in ("SET",):
            st = st_set
        elif self.spec.shield == "SETmid":
            p = st_set.point
            box = lambda v: np.stack([v, v], axis=1)
            mid_N = 0.5 * (st_set.N[0] + st_set.N[1])
            st = StateSet(A=box(p["A"]), A_base=box(p["A"]), q=box(p["q"]), r=box(p["r"]), N=(mid_N, mid_N), status=st_set.status,
                          sources_used=st_set.sources_used, excluded=st_set.excluded, labels=st_set.labels,
                          trust=st_set.trust, rel_width=st_set.rel_width, informative=True, b_eff=st_set.b_eff)
        elif self.point_est is not None:
            st = self.point_est.update(reports, truth)
        else:
            st = st_set
        decision = self.shield.decide(proposed, st)
        ids_trusted = st_set is None or "ids" not in st_set.excluded
        rho, sec_why = self.security.decide(reports, st, ids_trusted)
        N_lo_used = max(st.N[0], 1.0) if st is not None else self.cfg.sim.n_prb
        for est in (self.set_est, self.point_est):
            if est is not None:
                est.record_allocation(decision.final, N_lo_used)
        new_truth = self.sim.step(decision.final, rho)
        self.truth = new_truth
        self.last_decision = decision
        self.t += 1
        excluded = st_set.excluded if st_set is not None else []
        rec = {
            "t": new_truth.t,
            "truth": new_truth,
            "proposed": decision.proposed,
            "final": decision.final,
            "status": decision.status,
            "fallback": decision.fallback_active,
            "latency_us": decision.latency_us,
            "excluded": excluded,
            "compromised": sorted(compromised),
            "tampered": tampered,
            "active_attacks": active,
            "filter_flag": flagged,
            "rho": rho,
            "security_reasons": sec_why,
            "ids_p": np.asarray(reports["ids"].fields.get("p_attack", np.zeros(3))) if not reports["ids"].missing else None,
            "pred_p": reports["pred"].fields.get("p_fault") if not reports["pred"].missing else None,
            "state": st_set if st_set is not None else st,
            "decision": decision,
        }
        return rec
