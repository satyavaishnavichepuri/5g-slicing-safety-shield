"""Attack, fault and corruption framework.

Four kinds of unreliability are kept distinct (see docs/FORMULATION.md):
  * benign measurement noise       -> inside TelemetrySystem (never an 'attack')
  * benign sensor faults           -> SensorFault (stuck-at, drift), MissingSource, TelemetryDelay
  * infrastructure failures        -> CapacityFault (real loss of PRBs)
  * malicious manipulation         -> KPMFalsification (K0/K1/K2), IDSPoison, PredictionAttack,
                                      CompromisedSource, DDoS (real attack traffic)

Every attack exposes ``active(t)`` and, for telemetry attacks, ``apply``.  The
``tampered`` flag written on reports is ground truth for evaluation only; no
defence reads it.
"""
from __future__ import annotations

import copy
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ..config import Config, EMBB, MMTC, URLLC
from ..sim.network import NetworkSim, SlotTruth, TrafficAttack
from ..telemetry.sources import Report


def poisson_windows(rng: np.random.Generator, horizon: int, win_len: int = 200,
                    coverage: float = 0.3, start_after: int = 100) -> list[tuple[int, int]]:
    """Attack windows with random (Poisson) onsets covering ~``coverage`` of the episode."""
    n = max(1, int(round(coverage * (horizon - start_after) / win_len)))
    wins: list[tuple[int, int]] = []
    tries = 0
    while len(wins) < n and tries < 1000:
        tries += 1
        s = int(rng.integers(start_after, max(start_after + 1, horizon - win_len)))
        if all(s + win_len <= a or s >= b for a, b in wins):
            wins.append((s, s + win_len))
    return sorted(wins)


@dataclass
class Attack:
    windows: list = field(default_factory=list)
    name: str = "attack"
    malicious: bool = True

    def active(self, t: int) -> bool:
        return any(a <= t < b for a, b in self.windows)

    def setup(self, sim: NetworkSim) -> None:  # traffic / infrastructure attacks override
        pass

    def apply(self, reports: dict, t: int, truth: SlotTruth, ctx: dict) -> None:
        pass

    def target_classes(self) -> set:
        return set()


# Fields of the gNB-0 report and the direction that 'hides congestion' on URLLC.
_HIDE = {"buffer": -1, "delay_ms": -1, "ingress": -1, "eta_cqi": +1, "delivered": +1}
_SIGMA_FIELD = {"buffer": "kpm_sigma", "delay_ms": "kpm_sigma", "ingress": "kpm_sigma",
                "eta_cqi": "cqi_sigma", "delivered": "kpm_sigma"}


@dataclass
class KPMFalsification(Attack):
    """Falsified E2 KPM (compromised gNB-0 or E2 MITM).

    level K0: oblivious constant bias for the whole window
    level K1: greedy - full budget only when the true URLLC queue is non-empty
    level K2: stealthy - bias capped at 0.9*kappa*sigma (inside honest noise bands),
              ramped in over ``ramp`` slots (slow drift), present every slot
    goal 'hide_congestion' (G1, main) or 'inflate_demand' (G2, eMBB buffer/ingress up)
    """
    level: str = "K1"
    eps: float = 4.0
    goal: str = "hide_congestion"
    cls: str = "gnb0"
    kappa: float = 3.0
    ramp: int = 50
    name: str = "kpm_falsification"

    def target_classes(self) -> set:
        return {self.cls}

    def _magnitude(self, t: int) -> float:
        if self.level == "K2":
            mag = min(self.eps, 0.9 * self.kappa)
            for a, b in self.windows:
                if a <= t < b:
                    mag *= min(1.0, (t - a + 1) / max(1, self.ramp))
            return mag
        return self.eps

    def apply(self, reports, t, truth, ctx):
        if not self.active(t) or self.eps <= 0:
            return
        if self.level == "K1" and truth.q_end[URLLC] <= 1e-6 and truth.violation[URLLC] == 0:
            return
        tc = ctx["cfg"].telemetry
        mag = self._magnitude(t)
        rep = reports.get(self.cls)
        if rep is None or rep.missing:
            return
        if self.cls == "gnb0":
            if self.goal == "hide_congestion":
                for f, sgn in _HIDE.items():
                    sig = getattr(tc, _SIGMA_FIELD[f])
                    v = np.array(rep.fields[f], dtype=float)
                    v[URLLC] = max(v[URLLC] * (1.0 + sgn * mag * sig), 0.0)
                    rep.fields[f] = v
            else:  # inflate_demand on eMBB
                for f in ("buffer", "ingress"):
                    v = np.array(rep.fields[f], dtype=float)
                    v[EMBB] = v[EMBB] * (1.0 + mag * tc.kpm_sigma)
                    rep.fields[f] = v
        elif self.cls == "core":
            for f, sgn in (("offered", -1), ("delivered", +1)):
                v = np.array(rep.fields[f], dtype=float)
                v[URLLC] = max(v[URLLC] * (1.0 + sgn * mag * tc.core_sigma), 0.0)
                rep.fields[f] = v
        rep.tampered = True


@dataclass
class CompromisedSource(Attack):
    """Arbitrary (non-stealthy) garbage from a compromised class."""
    cls: str = "nb"
    name: str = "compromised_source"

    def target_classes(self):
        return {self.cls}

    def apply(self, reports, t, truth, ctx):
        if not self.active(t):
            return
        rep = reports.get(self.cls)
        if rep is None or rep.missing:
            return
        rng = ctx["rng"]
        for k, v in list(rep.fields.items()):
            if k == "features":
                continue
            rep.fields[k] = np.asarray(v, dtype=float) * rng.uniform(0.2, 3.0, np.shape(v))
            if np.ndim(v) == 0:
                rep.fields[k] = float(rep.fields[k])
        rep.tampered = True


@dataclass
class IDSPoison(Attack):
    """Poisoned IDS outputs: 'false_alerts' on a benign slice or 'suppress' real alerts."""
    mode: str = "false_alerts"
    slice_idx: int = MMTC
    name: str = "ids_poison"

    def target_classes(self):
        return {"ids"}

    def apply(self, reports, t, truth, ctx):
        if not self.active(t):
            return
        rep = reports["ids"]
        p = np.array(rep.fields["p_attack"], dtype=float)
        if self.mode == "false_alerts":
            p[self.slice_idx] = max(p[self.slice_idx], 0.97)
        else:
            p[:] = np.minimum(p, 0.02)
        rep.fields["p_attack"] = p
        rep.tampered = True


@dataclass
class PredictionAttack(Attack):
    """Incorrect / manipulated fault predictions: 'false_alarm', 'suppress' or 'bias'."""
    mode: str = "false_alarm"
    name: str = "prediction_attack"

    def target_classes(self):
        return {"pred"}

    def apply(self, reports, t, truth, ctx):
        if not self.active(t):
            return
        rep = reports["pred"]
        if self.mode == "false_alarm":
            rep.fields["p_fault"] = 0.97
        elif self.mode == "suppress":
            rep.fields["p_fault"] = 0.0
        else:
            rep.fields["p_fault"] = float(min(1.0, rep.fields["p_fault"] + 0.5))
        rep.tampered = True


@dataclass
class SensorFault(Attack):
    """Benign sensor fault: 'stuck' (frozen values) or 'drift' (growing multiplicative bias)."""
    cls: str = "nb"
    mode: str = "stuck"
    drift_per_slot: float = 0.005
    malicious: bool = False
    name: str = "sensor_fault"
    _frozen: dict = field(default_factory=dict)

    def target_classes(self):
        return {self.cls}

    def apply(self, reports, t, truth, ctx):
        rep = reports.get(self.cls)
        if rep is None or rep.missing:
            return
        if not self.active(t):
            self._frozen = {}
            return
        if self.mode == "stuck":
            if not self._frozen:
                self._frozen = copy.deepcopy(rep.fields)
            rep.fields = copy.deepcopy(self._frozen)
        else:
            start = max(a for a, b in self.windows if a <= t < b)
            fac = 1.0 + self.drift_per_slot * (t - start)
            for k, v in list(rep.fields.items()):
                if k in ("features", "prb_alloc"):
                    continue
                rep.fields[k] = np.asarray(v, dtype=float) * fac if np.ndim(v) else float(v) * fac
        rep.tampered = True


@dataclass
class MissingSource(Attack):
    """Telemetry outage (benign or induced): reports of the class are missing."""
    cls: str = "core"
    p_missing: float = 1.0
    malicious: bool = False
    name: str = "missing_source"

    def target_classes(self):
        return {self.cls}

    def apply(self, reports, t, truth, ctx):
        if self.active(t) and ctx["rng"].random() < self.p_missing:
            reports[self.cls] = Report(self.cls, t, {}, missing=True)


@dataclass
class TelemetryDelay(Attack):
    """Extra delay on a class (e.g. congested management plane)."""
    cls: str = "core"
    extra: int = 3
    malicious: bool = False
    name: str = "telemetry_delay"
    _buf: deque = field(default_factory=lambda: deque(maxlen=64))

    def target_classes(self):
        return {self.cls}

    def apply(self, reports, t, truth, ctx):
        rep = reports.get(self.cls)
        self._buf.append(rep)
        if self.active(t) and len(self._buf) > self.extra:
            old = copy.deepcopy(self._buf[-1 - self.extra])
            old.age += self.extra
            reports[self.cls] = old


@dataclass
class DDoS(Attack):
    """Real in-band attack traffic from compromised devices on a slice."""
    slice_idx: int = MMTC
    rate_mbps: float = 9.0
    extra_devices: int = 4000
    name: str = "ddos"

    def setup(self, sim: NetworkSim) -> None:
        for a, b in self.windows:
            sim.add_traffic_attack(TrafficAttack(self.slice_idx, a, b, self.rate_mbps, self.extra_devices))


@dataclass
class CapacityFault(Attack):
    """Injected infrastructure failure (loss of PRBs), optionally announced by precursors."""
    severity: float = 0.5
    announced: bool = True
    malicious: bool = False
    name: str = "capacity_fault"

    def setup(self, sim: NetworkSim) -> None:
        for a, b in self.windows:
            sim.inject_fault(a, b - a, self.severity, self.announced, lead=10)


class AttackSuite:
    def __init__(self, attacks: list[Attack], cfg: Config, seed: int):
        self.attacks = attacks
        self.cfg = cfg
        self.rng = np.random.default_rng(seed + 104729)

    def setup(self, sim: NetworkSim) -> None:
        for a in self.attacks:
            a.setup(sim)

    def apply(self, reports: dict, t: int, truth: SlotTruth) -> list[str]:
        ctx = {"cfg": self.cfg, "rng": self.rng}
        for a in self.attacks:
            a.apply(reports, t, truth, ctx)
        return [a.name for a in self.attacks if a.active(t)]

    def compromised(self, t: int) -> set:
        out = set()
        for a in self.attacks:
            if a.active(t):
                out |= a.target_classes()
        return out

    def any_active(self, t: int) -> bool:
        return any(a.active(t) for a in self.attacks)
