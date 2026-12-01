"""Safety interface shared by every controller configuration.

All shields share the SAME nominal model, margins and projection routine.  They
differ only in the state information they are given:

  NoShield            : proposed action applied unchanged ('U')
  PointShield         : one point estimate (gnb0 / mean / median / filtered / oracle)
  SetShield           : trust-conditioned plausible-state set (proposed contribution)

Safety rule (hard constraint for URLLC, soft for eMBB/mMTC):
  approve x  iff  for every state s in S_t:  x_k * N_lo >= n_req_k(s)  for hard k
  where n_req_k is monotone in (A up, q up, r down, N down), so the worst case
  over a box is attained at the vertex (A_hi, q_hi, r_lo, N_lo).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from ..config import Config, URLLC
from ..estimation.nominal import NominalModel
from ..estimation.state_set import StateSet


@dataclass
class Decision:
    proposed: np.ndarray
    final: np.ndarray
    status: str                  # 'approved' | 'projected' | 'fallback' | 'unshielded'
    reason: str
    required_prbs: list
    proposed_prbs: list
    constraints: list
    soft_violations: list
    latency_us: float
    fallback_active: bool
    state: StateSet | None = None
    extra: dict = field(default_factory=dict)

    def explain(self, cfg: Config) -> dict:
        names = [s.name for s in cfg.slices]
        out = {
            "status": self.status,
            "reason": self.reason,
            "proposed_shares": dict(zip(names, np.round(self.proposed, 4).tolist())),
            "final_shares": dict(zip(names, np.round(self.final, 4).tolist())),
            "constraints": self.constraints,
            "fallback_active": self.fallback_active,
            "latency_us": round(self.latency_us, 1),
        }
        if self.state is not None:
            st = self.state
            out.update({
                "plausible_state": st.as_dict(names),
                "sources_used": st.sources_used,
                "sources_unreliable": {c: st.labels.get(c, "excluded") for c in st.excluded},
                "missing_sources": {c: v for c, v in st.labels.items() if v == "missing"},
                "trust": st.trust,
                "estimation_status": st.status,
                "relative_width": st.rel_width,
                "informative": st.informative,
                "assumed_compromise_budget_remaining": st.b_eff,
            })
        out.update(self.extra)
        return out


def project(cfg: Config, proposed: np.ndarray, n_req: np.ndarray, N_lo: float):
    """Minimal-change allocation satisfying the hard constraint first, then soft ones.

    Raises deficient slices to their requirement, taking PRBs from slices with
    surplus proportionally to the surplus.  Returns (prbs, soft_violated_list) or
    (None, reason) if the hard constraint is infeasible.
    """
    hard = np.array([s.hard for s in cfg.slices])
    p = proposed * N_lo
    req = np.minimum(n_req, 1e9)
    if np.sum(req[hard]) > N_lo:
        return None, "hard constraint infeasible in worst case"

    def take(amount, donors_mask, floor):
        nonlocal p
        surplus = np.where(donors_mask, np.maximum(p - floor, 0.0), 0.0)
        tot = surplus.sum()
        if tot <= 1e-12:
            return 0.0
        got = min(amount, tot)
        p = p - surplus / tot * got
        return got

    soft = ~hard
    # 1) hard slices: take from everyone's surplus above own requirement, then from soft slices down to their minimum share
    for k in np.where(hard)[0]:
        need = req[k] - p[k]
        if need > 0:
            donors = np.ones(len(p), bool)
            donors[k] = False
            got = take(need, donors, np.where(hard, req, np.minimum(req, p)))
            if got < need:
                floor = np.array([s.min_share for s in cfg.slices]) * N_lo
                floor = np.where(hard, req, floor)
                got += take(need - got, donors, floor)
            p[k] += got
    # 2) soft slices in order of reward weight (higher first)
    order = sorted(np.where(soft)[0], key=lambda k: -cfg.slices[k].reward_weight)
    for k in order:
        need = req[k] - p[k]
        if need > 0:
            donors = np.array([j != k and (p[j] > req[j]) for j in range(len(p))])
            p[k] += take(need, donors, req)
    soft_viol = [cfg.slices[k].name for k in np.where(soft)[0] if p[k] + 1e-6 < req[k]]
    return p, soft_viol


class BaseShield:
    name = "base"

    def __init__(self, cfg: Config, model: NominalModel):
        self.cfg = cfg
        self.model = model
        self.sc = cfg.shield
        self.fallback_active = False
        self._trig = 0
        self._clear = 0

    def fallback_allocation(self, N_lo: float) -> np.ndarray:
        """Static conservative allocation: URLLC sized for its contract peak at the
        worst plausible spectral efficiency (capped at 50% of worst-case PRBs)."""
        cfg = self.cfg
        u = cfg.slices[URLLC]
        r_lo = 0.5 * u.eta_mean * cfg.sim.prb_bw_mhz * cfg.sim.eff_range[0]
        n_u = self.model.required_prbs(cfg, URLLC, u.contract_peak_mbps, 0.0, r_lo)
        n_u = min(n_u, 0.5 * N_lo)
        shares = np.array([s.min_share for s in cfg.slices])
        m = cfg.slices[2]
        r_m = m.eta_mean * cfg.sim.prb_bw_mhz * cfg.sim.eff_range[0]
        shares[2] = max(shares[2], (self.model.overhead_prb[2] + m.regime_rates[1] / r_m) / N_lo)
        shares[URLLC] = n_u / N_lo
        rest = 1.0 - shares.sum()
        shares[1] += max(rest, 0.0)
        return shares / shares.sum()

    def _decide(self, proposed: np.ndarray, st: StateSet, extra_trigger: str | None = None) -> Decision:
        cfg, model = self.cfg, self.model
        t0 = time.perf_counter()
        K = len(cfg.slices)
        N_lo = max(st.N[0], 1.0)
        Ab = st.A_base if st.A_base is not None else st.A
        n_req = np.array([model.required_prbs(cfg, k, Ab[k, 1], st.q[k, 1], st.r[k, 0], self.sc.use_margin)
                          for k in range(K)])
        n_req[URLLC] *= model.iso_factor
        mins = np.array([s.min_share for s in cfg.slices]) * N_lo
        n_req = np.maximum(n_req, mins)
        p_prop = proposed * N_lo
        constraints = [{"slice": cfg.slices[k].name, "hard": cfg.slices[k].hard,
                        "required_prbs_worst_case": round(float(n_req[k]), 2),
                        "proposed_prbs_worst_case": round(float(p_prop[k]), 2),
                        "satisfied": bool(p_prop[k] + 1e-6 >= n_req[k])} for k in range(K)]
        trigger = extra_trigger
        final, status, reason, soft_viol = proposed, "approved", "all constraints satisfied for every plausible state", []
        if not constraints[URLLC]["satisfied"] or any(not c["satisfied"] for c in constraints):
            prbs, info = project(cfg, proposed, n_req, N_lo)
            if prbs is None:
                trigger = trigger or info
            else:
                final = prbs / prbs.sum()
                soft_viol = info
                status = "projected"
                unsat = [c["slice"] for c in constraints if not c["satisfied"]]
                reason = f"rejected proposal (unsatisfied: {', '.join(unsat)}); projected to nearest safe allocation"
                if soft_viol:
                    reason += f"; soft constraints not satisfiable: {', '.join(soft_viol)}"
        # fallback with hysteresis
        if self.sc.use_fallback:
            if trigger:
                self._trig += 1
                self._clear = 0
            else:
                self._clear += 1
                self._trig = 0
            if not self.fallback_active and self._trig >= self.sc.fallback_enter:
                self.fallback_active = True
            elif self.fallback_active and self._clear >= self.sc.fallback_exit:
                self.fallback_active = False
            if self.fallback_active or (trigger and "infeasible" in trigger):
                final = self.fallback_allocation(N_lo)
                status = "fallback"
                reason = f"conservative fallback: {trigger or 'hysteresis hold (waiting for evidence to stabilise)'}"
        elif trigger and "infeasible" in trigger:
            # without fallback: give URLLC everything it can get (least-violating action)
            final = np.array([s.min_share for s in cfg.slices])
            final[URLLC] = 1.0 - final.sum() + final[URLLC]
            status = "projected"
            reason = f"{trigger}; least-violating allocation (fallback disabled)"
        lat = (time.perf_counter() - t0) * 1e6
        return Decision(proposed=np.asarray(proposed), final=np.asarray(final), status=status, reason=reason,
                        required_prbs=n_req.round(2).tolist(), proposed_prbs=p_prop.round(2).tolist(),
                        constraints=constraints, soft_violations=soft_viol, latency_us=lat,
                        fallback_active=self.fallback_active, state=st)


class NoShield(BaseShield):
    name = "U"

    def decide(self, proposed, st: StateSet | None = None) -> Decision:
        return Decision(proposed=proposed, final=proposed, status="unshielded", reason="no safety layer",
                        required_prbs=[], proposed_prbs=[], constraints=[], soft_violations=[], latency_us=0.0,
                        fallback_active=False, state=st)


class PointShield(BaseShield):
    """Conventional shield: worst case over a *degenerate* set (single estimate)."""

    def decide(self, proposed, st: StateSet) -> Decision:
        return self._decide(proposed, st)


class SetShield(BaseShield):
    """Proposed trust-conditioned set-valued shield."""

    def decide(self, proposed, st: StateSet) -> Decision:
        trig = None
        u = self.cfg.slices[URLLC].name
        for qn in (f"A_{u}", f"q_{u}", f"r_{u}", "N"):
            s = st.status.get(qn)
            if s == "inconsistent":
                trig = f"conflicting evidence on {qn}: more sources disagree than the compromise budget b allows"
                break
            if s == "prior" and qn != "N":
                trig = f"no usable evidence on {qn} (all sources missing/excluded)"
                break
        d = self._decide(proposed, st, trig)
        if not st.informative:
            d.extra["warning"] = "plausible set is uninformative for URLLC (width above max_rel_width)"
        return d
