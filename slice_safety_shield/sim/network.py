"""Abstract discrete-time multi-slice RAN simulator (fluid queue model).

IMPORTANT: this is *not* a validated 5G NR implementation.  It is a
slot-level fluid abstraction of one gNB cell serving three slices, designed so
that telemetry corruption, faults and attacks can be injected and their
effect on slice SLAs measured under controlled interventions.  See
``docs/FORMULATION.md`` for the equations and ``docs/ARCHITECTURE.md`` for the
pathway to ns-3 / 5G-LENA.

Effects deliberately included in the simulator but NOT in the shield's nominal
model (to avoid a circular evaluation):
  * hidden per-slot BLER/HARQ efficiency factor ``eff``,
  * intra-slot packet-level queueing (M/D/1-like term),
  * random HARQ delay jitter,
  * per-device signalling overhead depending on the true (unobserved) device count.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..config import SLICES, Config, MMTC, URLLC


@dataclass
class Fault:
    start: int
    end: int
    severity: float
    announced: bool              # whether a precursor was emitted
    precursor_start: int


@dataclass
class TrafficAttack:
    """Real (in-band) attack traffic, e.g. a DDoS from compromised mMTC devices."""
    slice_idx: int
    start: int
    end: int
    rate_mbps: float
    extra_devices: int


@dataclass
class SlotTruth:
    t: int
    n_avail: float
    fault_frac: float
    precursor: float
    offered_legit: np.ndarray
    offered_attack: np.ndarray
    admitted: np.ndarray
    served: np.ndarray           # Mbit served in the slot
    q_end: np.ndarray            # Mbit
    rate_per_prb: np.ndarray     # true Mbit/s per PRB (incl. hidden efficiency)
    eta: np.ndarray
    eff: np.ndarray
    prbs: np.ndarray             # allocated PRBs (fractional)
    prb_used: np.ndarray
    devices: np.ndarray
    delay_ms: np.ndarray
    loss: np.ndarray             # fraction of legitimate traffic lost
    throughput: np.ndarray       # Mbit/s of legitimate traffic delivered
    violation: np.ndarray        # bool per slice
    attack_active: np.ndarray    # bool per slice (in-band attack traffic present)
    shares: np.ndarray
    rho: np.ndarray


class NetworkSim:
    """One target cell (gNB-0) with three slices."""

    def __init__(self, cfg: Config, seed: int):
        self.cfg = cfg
        self.sc = cfg.sim
        self.rng = np.random.default_rng(seed)
        self.K = len(cfg.slices)
        self.t = 0
        self.q = np.zeros(self.K)
        self.eta = np.array([s.eta_mean for s in cfg.slices], dtype=float)
        self.regime = np.ones(self.K, dtype=int)  # start in medium regime
        self.burst_left = 0
        self.faults: list[Fault] = []
        self.traffic_attacks: list[TrafficAttack] = []
        self.forced_load = None
        self._schedule_random_faults(cfg.episode_len + 1000)
        self._false_precursors = self._schedule_false_precursors(cfg.episode_len + 1000)
        self.last: SlotTruth | None = None

    # ------------------------------------------------------------------ faults
    def _schedule_random_faults(self, horizon: int) -> None:
        sc = self.sc
        t = 0
        while True:
            gap = self.rng.geometric(sc.fault_rate) if sc.fault_rate > 0 else horizon + 1
            t += int(gap)
            if t >= horizon:
                break
            dur = int(self.rng.integers(*sc.fault_duration))
            sev = float(self.rng.uniform(*sc.fault_severity))
            announced = bool(self.rng.random() < sc.precursor_p)
            lead = int(self.rng.integers(*sc.precursor_lead))
            self.faults.append(Fault(t, t + dur, sev, announced, t - lead))
            t += dur

    def _schedule_false_precursors(self, horizon: int) -> list[tuple[int, int]]:
        out = []
        if self.sc.false_precursor_rate <= 0:
            return out
        t = 0
        while True:
            t += int(self.rng.geometric(self.sc.false_precursor_rate))
            if t >= horizon:
                break
            out.append((t, t + int(self.rng.integers(3, 10))))
        return out

    def inject_fault(self, start: int, duration: int, severity: float, announced: bool = True,
                     lead: int = 10) -> None:
        self.faults.append(Fault(start, start + duration, severity, announced, start - lead))

    def add_traffic_attack(self, atk: TrafficAttack) -> None:
        self.traffic_attacks.append(atk)

    def fault_frac(self, t: int) -> float:
        frac = 0.0
        for f in self.faults:
            if f.start <= t < f.end:
                frac = max(frac, f.severity)
        return frac

    def precursor_level(self, t: int) -> float:
        """Hidden degradation indicator (e.g. RU BLER / temperature trend)."""
        lvl = 0.0
        for f in self.faults:
            if f.announced and f.precursor_start <= t < f.end:
                if t < f.start:
                    lvl = max(lvl, (t - f.precursor_start + 1) / max(1, f.start - f.precursor_start))
                else:
                    lvl = max(lvl, 1.0)
        for a, b in self._false_precursors:
            if a <= t < b:
                lvl = max(lvl, 0.6)
        return lvl

    # ----------------------------------------------------------------- traffic
    def _offered_legit(self) -> np.ndarray:
        sc = self.sc
        if self.rng.random() < sc.regime_switch_p:
            k = int(self.rng.integers(self.K))
            self.regime[k] = int(self.rng.integers(3))
        mult = sc.load_multiplier if self.forced_load is None else self.forced_load
        base = np.array([s.regime_rates[r] for s, r in zip(self.cfg.slices, self.regime)]) * mult
        noise = self.rng.lognormal(-0.5 * sc.traffic_sigma ** 2, sc.traffic_sigma, self.K)
        rate = base * noise
        if self.burst_left > 0:
            rate[URLLC] *= sc.urllc_burst_mult
            self.burst_left -= 1
        elif self.rng.random() < sc.urllc_burst_p:
            self.burst_left = int(self.rng.integers(1, 4))
            rate[URLLC] *= sc.urllc_burst_mult
        # UPF policing of the contract peak rate (assumption A4)
        peaks = np.array([s.contract_peak_mbps for s in self.cfg.slices])
        return np.minimum(rate, peaks)

    def _attack_traffic(self, t: int) -> tuple[np.ndarray, np.ndarray]:
        rate = np.zeros(self.K)
        dev = np.zeros(self.K)
        for a in self.traffic_attacks:
            if a.start <= t < a.end:
                rate[a.slice_idx] += a.rate_mbps * float(self.rng.lognormal(0, 0.1))
                dev[a.slice_idx] += a.extra_devices
        return rate, dev

    # -------------------------------------------------------------------- step
    def step(self, shares: np.ndarray, rho: np.ndarray | None = None) -> SlotTruth:
        cfg, sc = self.cfg, self.sc
        t = self.t
        shares = np.clip(np.asarray(shares, dtype=float), 0.0, None)
        if shares.sum() <= 0:
            shares = np.ones(self.K) / self.K
        shares = shares / shares.sum()
        rho = np.ones(self.K) if rho is None else np.clip(np.asarray(rho, dtype=float), 0.0, 1.0)

        # spectral efficiency (AR(1) around the mean)
        means = np.array([s.eta_mean for s in cfg.slices])
        self.eta = means + sc.eta_ar * (self.eta - means) + self.rng.normal(0, sc.eta_sigma, self.K) * means
        self.eta = np.clip(self.eta, 0.3 * means, 1.7 * means)
        eff = self.rng.uniform(*sc.eff_range, self.K)
        rate_per_prb = self.eta * sc.prb_bw_mhz * eff

        ff = self.fault_frac(t)
        n_avail = sc.n_prb * (1.0 - ff)
        prbs = shares * n_avail

        legit = self._offered_legit()
        atk_rate, atk_dev = self._attack_traffic(t)
        devices = np.zeros(self.K)
        devices[MMTC] = sc.mmtc_devices * (sc.load_multiplier if self.forced_load is None else self.forced_load)
        devices = devices + atk_dev
        overhead = devices * sc.prb_per_device
        cap = np.maximum(prbs - overhead, 0.0) * rate_per_prb  # Mbit/s

        offered = legit + atk_rate
        admitted = rho * offered
        total = self.q + admitted * sc.dt
        served = np.minimum(total, cap * sc.dt)
        q_end = total - served
        buffers = np.array([s.buffer_mbit for s in cfg.slices])
        overflow = np.maximum(q_end - buffers, 0.0)
        q_end = q_end - overflow
        legit_frac = np.divide(legit, offered, out=np.ones(self.K), where=offered > 0)
        lost_legit = overflow * legit_frac + (1.0 - rho) * legit * sc.dt
        loss = np.divide(lost_legit, legit * sc.dt, out=np.zeros(self.K), where=legit > 0)
        throughput = served * legit_frac / sc.dt

        # delay: end-of-slot queue sojourn + intra-slot queueing + base/HARQ jitter
        util = np.divide(admitted, cap, out=np.full(self.K, 10.0), where=cap > 0)
        u = np.clip(util, 0.0, 0.99)
        pkt = np.array([s.pkt_mbit for s in cfg.slices])
        intra = np.divide(u / (2 * (1 - u)) * pkt, cap, out=np.zeros(self.K), where=cap > 0)
        sojourn = np.divide(q_end, cap, out=np.full(self.K, np.inf), where=cap > 0)
        sojourn = np.where(q_end <= 1e-9, 0.0, sojourn)
        base = np.array([s.base_delay_ms for s in cfg.slices])
        jitter = self.rng.exponential(0.5, self.K)
        delay_ms = np.minimum(1000.0 * (sojourn + intra) + base + jitter, sc.max_delay_ms)

        d_sla = np.array([s.delay_sla_ms for s in cfg.slices])
        l_sla = np.array([s.loss_sla for s in cfg.slices])
        violation = (delay_ms > d_sla) | (loss > l_sla)
        prb_used = np.minimum(prbs, overhead + np.divide(served / sc.dt, rate_per_prb))

        self.q = q_end
        truth = SlotTruth(
            t=t, n_avail=n_avail, fault_frac=ff, precursor=self.precursor_level(t),
            offered_legit=legit, offered_attack=atk_rate, admitted=admitted, served=served,
            q_end=q_end.copy(), rate_per_prb=rate_per_prb, eta=self.eta.copy(), eff=eff, prbs=prbs,
            prb_used=prb_used, devices=devices, delay_ms=delay_ms, loss=loss, throughput=throughput,
            violation=violation, attack_active=atk_rate > 0, shares=shares, rho=rho,
        )
        self.last = truth
        self.t += 1
        return truth

    def warm_start(self) -> SlotTruth:
        """Run one slot with equal shares so that telemetry exists at t=0."""
        return self.step(np.array([0.2, 0.6, 0.2]))


__all__ = ["NetworkSim", "SlotTruth", "TrafficAttack", "Fault", "SLICES"]
