"""Trust-conditioned set-valued state estimation (the core of the contribution)
and the conventional point estimators used by baseline shields.

State quantities per slice k (all intervals [lo, hi]):
  A_k : offered (admitted) load, Mbit/s            sources: gnb0.ingress, core.offered
  q_k : RAN buffer backlog, Mbit                    sources: gnb0.buffer, core-propagated backlog
  r_k : service rate per PRB, Mbit/s/PRB            sources: gnb0.eta_cqi, nb.eta, core lower bound
Cell quantity:
  N   : available PRBs                              sources: gnb0.n_avail, nb.n_avail (+ pred widening)

Plausible set rule (sparse-attack voting, cf. secure state estimation):
  with n' usable (present, non-excluded) independent sources for a quantity and
  b' = max(0, b - #excluded) remaining compromise budget, a value is plausible
  iff it lies in at least m = n' - b' honest-noise intervals.  The set is the
  hull of plausible values intersected with physical prior bounds.
  * m <= 0     -> no information: prior bounds          (status 'prior')
  * no value covered by m intervals -> evidence conflict  (status 'inconsistent';
    hull of all intervals is used and the conflict is reported)
Guarantee (assumptions A1-A5 in docs/FORMULATION.md): if at most b classes are
compromised and honest noise stays inside +/- kappa*sigma, the true value lies
in the set.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ..config import Config, MMTC, URLLC
from .nominal import NominalModel

STATE_CLASSES = ("gnb0", "core", "nb")


# ---------------------------------------------------------------------- voting
def vote(intervals: list[tuple[float, float]], m: int, prior: tuple[float, float]):
    """Hull of points covered by >= m intervals, clipped to prior. Returns (lo, hi, status)."""
    plo, phi = prior
    if m <= 0 or not intervals:
        return plo, phi, "prior"
    ev = []
    for lo, hi in intervals:
        ev.append((lo, 0))   # opening sorts before closing at equal coordinate
        ev.append((hi, 1))
    ev.sort()
    cov, best_lo, best_hi = 0, None, None
    for x, typ in ev:
        if typ == 0:
            cov += 1
            if cov >= m and best_lo is None:
                best_lo = x
        else:
            if cov >= m:
                best_hi = x
            cov -= 1
    if best_lo is None or best_hi is None:
        lo = min(i[0] for i in intervals)
        hi = max(i[1] for i in intervals)
        return max(lo, plo), min(hi, phi), "inconsistent"
    lo, hi = max(best_lo, plo), min(best_hi, phi)
    if lo > hi:  # plausible region lies outside physical prior
        return plo, phi, "inconsistent"
    return lo, hi, "ok"


def _overlap(a, b) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


# ----------------------------------------------------------------------- trust
@dataclass
class TrustManager:
    forget: float = 0.97
    neg_weight: float = 3.0
    exclude_thr: float = 0.35
    readmit_thr: float = 0.6
    alpha: dict = field(default_factory=dict)
    beta: dict = field(default_factory=dict)
    excluded: set = field(default_factory=set)
    last_evidence: dict = field(default_factory=dict)
    signed_dev: dict = field(default_factory=dict)
    history: dict = field(default_factory=dict)

    def __post_init__(self):
        for c in ("gnb0", "core", "nb", "ids", "pred"):
            self.alpha[c], self.beta[c] = 4.0, 1.0
            self.signed_dev[c] = deque(maxlen=20)
            self.history[c] = deque(maxlen=6)

    def trust(self, c: str) -> float:
        return self.alpha[c] / (self.alpha[c] + self.beta[c])

    def observe(self, c: str, evidence: float) -> None:
        """evidence > 0 consistent, < 0 inconsistent, 0 inconclusive (no update)."""
        self.last_evidence[c] = evidence
        if evidence == 0:
            return
        self.alpha[c] *= self.forget
        self.beta[c] *= self.forget
        if evidence > 0:
            self.alpha[c] += evidence
        else:
            self.beta[c] += self.neg_weight * (-evidence)
        tau = self.trust(c)
        if c in self.excluded and tau > self.readmit_thr:
            self.excluded.discard(c)
        elif c not in self.excluded and tau < self.exclude_thr:
            self.excluded.add(c)

    def label(self, c: str, missing: bool) -> str:
        """Heuristic cause label for an unreliable source (documented as heuristic)."""
        if missing:
            return "missing"
        h = self.history[c]
        if len(h) >= 5 and all(np.allclose(h[0], x) for x in h):
            return "sensor fault (stuck-at, benign)"
        d = list(self.signed_dev[c])
        if len(d) >= 8 and abs(np.mean(np.sign(d))) > 0.8:
            return "suspected manipulation (persistent one-sided deviation)"
        return "inconsistent (cause undetermined)"

    def snapshot(self) -> dict:
        return {c: round(self.trust(c), 3) for c in self.alpha}


# ------------------------------------------------------------ backlog tracking
class CoreBacklogTracker:
    """Interval for the RAN backlog derived ONLY from core counters + conservation.

    q_{t+1} = q_t + (A_t - D_t) dt  (fluid conservation)
    Reset (work conservation): if the slice delivered less than its *minimum
    possible* capacity, the scheduler must have emptied its buffer => q = 0.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        K = len(cfg.slices)
        self.lo = np.zeros(K)
        self.hi = np.zeros(K)
        self.buf = np.array([s.buffer_mbit for s in cfg.slices])

    def update(self, core_rep, r_lo, overhead_hi, A_hi_now, sigma, kappa, recent_prbs_lo=None):
        """recent_prbs_lo: lower bounds of the controller's OWN allocations in the
        slots after the core report (most recent last); used to propagate the
        backlog to 'now' instead of assuming zero service."""
        dt = self.cfg.sim.dt
        if core_rep is None or core_rep.missing or "offered" not in core_rep.fields:
            self.lo = np.zeros_like(self.lo)
            self.hi = self._advance(self.hi, A_hi_now, r_lo, overhead_hi, recent_prbs_lo, 1)
            return self.lo.copy(), self.hi.copy()
        s = kappa * sigma
        off = np.asarray(core_rep.fields["offered"])
        dl = np.asarray(core_rep.fields["delivered"])
        prb = np.asarray(core_rep.fields["prb_alloc"])
        Alo, Ahi = off * (1 - s), off * (1 + s)
        Dlo, Dhi = dl * (1 - s), dl * (1 + s)
        lo = np.maximum(0.0, self.lo + (Alo - Dhi) * dt)
        hi = np.minimum(self.buf, self.hi + (Ahi - Dlo) * dt)
        cap_lo = r_lo * np.maximum(prb - overhead_hi, 0.0)
        empty = Dhi < 0.99 * cap_lo
        lo[empty] = 0.0
        hi[empty] = 0.0
        self.lo, self.hi = lo, np.maximum(hi, lo)
        L = core_rep.age
        now_lo = self.lo if L == 0 else np.zeros_like(self.lo)
        now_hi = self._advance(self.hi, A_hi_now, r_lo, overhead_hi, recent_prbs_lo, L)
        return now_lo.copy(), now_hi.copy()

    def _advance(self, hi, A_hi, r_lo, overhead_hi, recent_prbs_lo, L):
        dt = self.cfg.sim.dt
        hi = hi.copy()
        for j in range(L):
            if recent_prbs_lo is not None and len(recent_prbs_lo) >= L - j:
                prb = recent_prbs_lo[-(L - j)]
                serve = r_lo * np.maximum(prb - overhead_hi, 0.0) * dt
            else:
                serve = 0.0
            hi = np.minimum(self.buf, np.maximum(hi + A_hi * dt - serve, 0.0))
        return hi


# -------------------------------------------------------------------- state set
@dataclass
class StateSet:
    A: np.ndarray            # shape (K, 2)
    q: np.ndarray
    r: np.ndarray
    N: tuple
    status: dict
    sources_used: dict
    excluded: list
    labels: dict
    trust: dict
    rel_width: dict
    informative: bool
    b_eff: int
    point: dict = field(default_factory=dict)   # midpoint (for display)
    A_base: np.ndarray | None = None            # (K,2) arrival base max(A_t, EWMA level) used for prediction

    def as_dict(self, slice_names) -> dict:
        out = {"N": [round(self.N[0], 2), round(self.N[1], 2)], "slices": {}}
        for k, nm in enumerate(slice_names):
            out["slices"][nm] = {
                "A_mbps": [round(self.A[k, 0], 3), round(self.A[k, 1], 3)],
                "q_mbit": [round(self.q[k, 0], 4), round(self.q[k, 1], 4)],
                "r_mbps_per_prb": [round(self.r[k, 0], 4), round(self.r[k, 1], 4)],
            }
        return out


def _interval(x, rel, abs_floor=0.0):
    x = float(x)
    w = abs(x) * rel + abs_floor
    return (max(x - w, 0.0), x + w)


class SetEstimator:
    """Trust-conditioned set-valued estimator."""

    def __init__(self, cfg: Config, model: NominalModel):
        self.cfg = cfg
        self.ec = cfg.estimator
        self.tc = cfg.telemetry
        self.model = model
        self.K = len(cfg.slices)
        ec = self.ec
        self.trust = TrustManager(ec.trust_forget, ec.trust_neg_weight, ec.trust_exclude, ec.trust_readmit)
        self.tracker = CoreBacklogTracker(cfg)
        bw = cfg.sim.prb_bw_mhz
        self.eta_prior = np.array([[0.3 * s.eta_mean, 1.7 * s.eta_mean] for s in cfg.slices])
        self.r_prior = np.array([[0.3 * s.eta_mean * bw * cfg.sim.eff_range[0],
                                  1.7 * s.eta_mean * bw * cfg.sim.eff_range[1]] for s in cfg.slices])
        self.prev_eta = None   # previous eta set, for set-membership (temporal) filtering
        self.A_prior = np.array([[0.0, s.contract_peak_mbps * 3.0] for s in cfg.slices])
        self.q_prior = np.array([[0.0, s.buffer_mbit] for s in cfg.slices])
        n = cfg.sim.n_prb
        self.N_prior = (n * (1 - cfg.sim.max_fault_severity), float(n))
        self.prev_r_lo = self.r_prior[:, 0].copy()
        self.prev_A_hi = np.array([s.contract_peak_mbps for s in cfg.slices])
        self.pred_alarms: deque = deque()
        self.N_hist: deque = deque(maxlen=64)
        self.N_nominal = float(n)
        self.recent_prbs_lo: deque = deque(maxlen=8)
        self.A_level = None

    def record_allocation(self, shares, N_lo: float) -> None:
        """Called by the controller with its applied allocation (PRB lower bound)."""
        self.recent_prbs_lo.append(np.asarray(shares) * N_lo)

    # ---------------------------------------------------------- source intervals
    def _source_intervals(self, reports):
        ec, tc, cfg = self.ec, self.tc, self.cfg
        kap = ec.kappa
        bw = cfg.sim.prb_bw_mhz
        K = self.K
        A_src = [dict() for _ in range(K)]
        q_src = [dict() for _ in range(K)]
        r_src = [dict() for _ in range(K)]
        N_src = {}
        g = reports.get("gnb0")
        if g is not None and not g.missing:
            for k in range(K):
                A_src[k]["gnb0"] = _interval(g.fields["ingress"][k], kap * tc.kpm_sigma, 0.02)
                q_src[k]["gnb0"] = _interval(g.fields["buffer"][k], kap * tc.kpm_sigma, 0.002)
                # r_src holds SPECTRAL-EFFICIENCY intervals (eta); converted to rate after filtering
                e = g.fields["eta_cqi"][k]
                r_src[k]["gnb0"] = _interval(e, kap * tc.cqi_sigma, 0.075)   # noise + CQI quantisation
            N_src["gnb0"] = _interval(g.fields["n_avail"], kap * tc.kpm_sigma * 0.3, 0.5)
        c = reports.get("core")
        if c is not None and not c.missing and "offered" in c.fields:
            growth_age = np.array(self.model.growth) ** c.age
            for k in range(K):
                lo, hi = _interval(c.fields["offered"][k], kap * tc.core_sigma, 0.02)
                # stale by `age` slots: widen by one-step arrival growth bound (both directions)
                A_src[k]["core"] = (lo / growth_age[k], hi * growth_age[k])
                prb = c.fields["prb_alloc"][k] - (self.model.overhead_prb[k] * 1.5)
                if prb > 0.5:
                    # delivered <= capacity  =>  eta >= delivered / (prb * bw * eff_max)
                    eff_max = self.model.eff_nom[k] * (1 + self.model.eff_tol)
                    lb = c.fields["delivered"][k] * (1 - kap * tc.core_sigma) / (prb * bw * eff_max)
                    r_src[k]["core"] = (lb, np.inf)
        n = reports.get("nb")
        if n is not None and not n.missing and "eta" in n.fields:
            for k in range(K):
                r_src[k]["nb"] = _interval(n.fields["eta"][k], kap * tc.nb_sigma)
            N_src["nb"] = _interval(n.fields["n_avail"], kap * tc.nb_sigma * 0.5, 0.5)
        return A_src, q_src, r_src, N_src

    # --------------------------------------------------------- trust evidence
    def _evidence(self, per_quantity: list[dict], prior_list: list):
        """Leave-one-out majority consistency. Returns evidence per class."""
        ev = {c: [] for c in STATE_CLASSES}
        excl = self.trust.excluded
        for srcs in per_quantity:
            usable = {c: iv for c, iv in srcs.items() if c not in excl}
            for c, iv in srcs.items():
                others = {o: v for o, v in usable.items() if o != c}
                if len(others) >= 2:
                    lo, hi, st = vote(list(others.values()), len(others), (-np.inf, np.inf))
                    if st == "ok":
                        ok = _overlap(iv, (lo, hi))
                        ev[c].append(1.0 if ok else -1.0)
                        if not ok:
                            mid_o = 0.5 * (lo + hi) if np.isfinite(hi) else lo
                            mid_c = 0.5 * (iv[0] + iv[1]) if np.isfinite(iv[1]) else iv[0]
                            self.trust.signed_dev[c].append(np.sign(mid_c - mid_o))
                elif len(others) == 1:
                    (_, ov), = others.items()
                    if _overlap(iv, ov):
                        ev[c].append(0.3)   # weak positive: agreement with the one other source
        return ev

    def _ids_pred_evidence(self, reports, A, N):
        """Hindsight / corroboration evidence for IDS and fault predictor."""
        ids = reports.get("ids")
        if ids is not None and not ids.missing:
            p = np.asarray(ids.fields["p_attack"])
            peaks = np.array([s.contract_peak_mbps for s in self.cfg.slices])
            e = 0.0
            for k in range(self.K):
                alarm = p[k] > 0.8
                if alarm and A[k, 1] < 0.6 * peaks[k]:
                    e -= 1.0                       # alarm while traffic is certainly low
                elif alarm and A[k, 0] > peaks[k]:
                    e += 1.0                       # alarm corroborated by above-contract load
                elif (not alarm) and A[k, 0] > 1.2 * peaks[k]:
                    e -= 1.0                       # certain anomaly missed
            self.trust.observe("ids", float(np.clip(e, -1, 1)) if e != 0 else 0.2)
        pred = reports.get("pred")
        self.N_hist.append(N[0])
        t = len(self.N_hist)
        if pred is not None and not pred.missing:
            self.pred_alarms.append((t, pred.fields["p_fault"] > 0.5))
        H = 10
        while self.pred_alarms and self.pred_alarms[0][0] <= t - H:
            t0, alarm = self.pred_alarms.popleft()
            window = list(self.N_hist)[-H:]
            dropped = min(window) < 0.85 * self.N_nominal
            if alarm and dropped:
                self.trust.observe("pred", 1.0)
            elif alarm and not dropped:
                self.trust.observe("pred", -1.0)
            elif (not alarm) and dropped and window[0] >= 0.95 * self.N_nominal:
                self.trust.observe("pred", -1.0)
            else:
                self.trust.observe("pred", 0.1)

    # ------------------------------------------------------------------ update
    def update(self, reports: dict) -> StateSet:
        ec = self.ec
        A_src, q_src, r_src, N_src = self._source_intervals(reports)
        for c in STATE_CLASSES:
            rep = reports.get(c)
            if rep is not None and not rep.missing:
                vec = np.concatenate([np.atleast_1d(np.asarray(v, dtype=float)).ravel()
                                      for k2, v in sorted(rep.fields.items()) if k2 not in ("features", "prb_alloc")])
                self.trust.history[c].append(vec)

        # trust evidence (computed before excluding, against currently trusted others)
        if ec.use_trust:
            qlist = list(r_src) + [N_src] + list(A_src)
            ev = self._evidence(qlist, None)
            for c in STATE_CLASSES:
                rep = reports.get(c)
                if rep is None or rep.missing:
                    continue
                e = ev[c]
                self.trust.observe(c, float(np.mean(e)) if e else 0.0)
        excluded = set(self.trust.excluded) if ec.use_trust else set()
        n_excl_state = len(excluded & set(STATE_CLASSES))
        b_eff = max(0, ec.budget_b - n_excl_state)

        status, used = {}, {}
        K = self.K
        A = np.zeros((K, 2))
        r = np.zeros((K, 2))
        q = np.zeros((K, 2))

        def do_vote(name, srcs, prior):
            usable = {c: iv for c, iv in srcs.items() if c not in excluded}
            m = len(usable) - b_eff
            lo, hi, st = vote(list(usable.values()), m, prior)
            status[name] = st
            used[name] = sorted(usable)
            return lo, hi

        bw = self.cfg.sim.prb_bw_mhz
        eta = np.zeros((K, 2))
        for k in range(K):
            nm = self.cfg.slices[k].name
            A[k] = do_vote(f"A_{nm}", A_src[k], tuple(self.A_prior[k]))
            eta[k] = do_vote(f"r_{nm}", r_src[k], tuple(self.eta_prior[k]))
            # set-membership filtering (assumption A5: |d eta / eta| <= eta_drift per slot)
            if ec.use_dynamics and self.prev_eta is not None:
                d = self.model.eta_drift
                plo, phi = self.prev_eta[k, 0] * (1 - d), self.prev_eta[k, 1] * (1 + d)
                if eta[k, 0] <= phi and plo <= eta[k, 1]:
                    eta[k] = (max(eta[k, 0], plo), min(eta[k, 1], phi))
                else:
                    status[f"r_{nm}_temporal"] = "reset"
            tol = self.model.eff_tol
            r[k] = (eta[k, 0] * bw * self.model.eff_nom[k] * (1 - tol),
                    eta[k, 1] * bw * self.model.eff_nom[k] * (1 + tol))
        self.prev_eta = eta.copy()
        N_lo, N_hi = do_vote("N", N_src, self.N_prior)

        # fault prediction: anticipatory widening of the capacity set (if trusted)
        pred = reports.get("pred")
        if ec.use_prediction and pred is not None and not pred.missing and "pred" not in excluded:
            if pred.fields["p_fault"] > 0.5:
                N_lo = min(N_lo, self.N_prior[0] + 0.25 * (N_hi - self.N_prior[0]))
                status["pred_alarm"] = "used"

        # backlog: core-propagated interval is the second (independent) source
        overhead_hi = np.array(self.model.overhead_prb) * 1.5
        if ec.use_dynamics:
            core_rep = reports.get("core") if "core" not in excluded else None
            c_lo, c_hi = self.tracker.update(core_rep, self.prev_r_lo, overhead_hi, A[:, 1],
                                             self.tc.core_sigma, ec.kappa, self.recent_prbs_lo)
            if core_rep is not None and not core_rep.missing:
                for k in range(K):
                    q_src[k]["core"] = (float(c_lo[k]), float(c_hi[k]))
        for k in range(K):
            q[k] = do_vote(f"q_{self.cfg.slices[k].name}", q_src[k], tuple(self.q_prior[k]))

        self.prev_r_lo = r[:, 0].copy()
        self.prev_A_hi = A[:, 1].copy()
        lam = self.model.level_lambda
        self.A_level = A.copy() if self.A_level is None else lam * self.A_level + (1 - lam) * A
        A_base = np.maximum(A, self.A_level)
        if ec.use_trust:
            self._ids_pred_evidence(reports, A, (N_lo, N_hi))

        rel = {}
        for nm, arr in (("A", A), ("q", q), ("r", r)):
            mid = np.maximum(0.5 * (arr[:, 0] + arr[:, 1]), 1e-3)
            rel[nm] = ((arr[:, 1] - arr[:, 0]) / mid).round(3).tolist()
        u = URLLC
        informative = (rel["A"][u] <= ec.max_rel_width and status.get("A_URLLC") != "prior"
                       and status.get("r_URLLC") != "prior")
        labels = {}
        for c in ("gnb0", "core", "nb", "ids", "pred"):
            rep = reports.get(c)
            missing = rep is None or rep.missing
            if c in self.trust.excluded or missing:
                labels[c] = self.trust.label(c, missing)
        return StateSet(A=A, q=q, r=r, N=(N_lo, N_hi), status=status, sources_used=used,
                        excluded=sorted(excluded), labels=labels, trust=self.trust.snapshot(),
                        rel_width=rel, informative=bool(informative), b_eff=b_eff,
                        point={"A": A_base.mean(1), "q": q.mean(1), "r": r.mean(1)}, A_base=A_base)


# ------------------------------------------------------------ point estimators
class PointEstimator:
    """Conventional single-estimate state for baseline shields.

    mode 'gnb0'   : gNB-0 KPM only (SafeSlice-style deployment)
    mode 'mean'   : mean over redundant sources
    mode 'median' : median over redundant sources (trivial robust fusion, H1b)
    mode 'oracle' : true state (upper bound; uses the SlotTruth, never reports)
    """

    def __init__(self, cfg: Config, model: NominalModel, mode: str):
        self.cfg, self.model, self.mode = cfg, model, mode
        self.K = len(cfg.slices)
        self.tracker = CoreBacklogTracker(cfg)
        self.last = None
        self.recent_prbs_lo: deque = deque(maxlen=8)
        self.A_level = None

    def record_allocation(self, shares, N_lo: float) -> None:
        self.recent_prbs_lo.append(np.asarray(shares) * N_lo)

    def update(self, reports: dict, truth=None) -> StateSet:
        cfg, K = self.cfg, self.K
        bw = cfg.sim.prb_bw_mhz
        if self.mode == "oracle":
            A = truth.admitted.copy()
            q = truth.q_end.copy()
            r = truth.rate_per_prb.copy()
            N = truth.n_avail
        else:
            g = reports.get("gnb0")
            if g is None or g.missing:
                g = self.last
            gA = np.asarray(g.fields["ingress"])
            gq = np.asarray(g.fields["buffer"])
            gr = np.asarray(g.fields["eta_cqi"]) * bw * np.array(self.model.eff_nom)
            gN = float(g.fields["n_avail"])
            self.last = g
            if self.mode == "gnb0":
                A, q, r, N = gA, gq, gr, gN
            else:
                agg = np.median if self.mode == "median" else np.mean
                c = reports.get("core")
                nb = reports.get("nb")
                A_s, q_s, r_s, N_s = [gA], [gq], [gr], [gN]
                if c is not None and not c.missing and "offered" in c.fields:
                    A_s.append(np.asarray(c.fields["offered"]))
                    prb = np.maximum(np.asarray(c.fields["prb_alloc"]) - np.array(self.model.overhead_prb), 0.5)
                    r_s.append(np.asarray(c.fields["delivered"]) / prb)
                    lo, hi = self.tracker.update(c, 0.8 * gr, np.array(self.model.overhead_prb) * 1.5, gA,
                                                 cfg.telemetry.core_sigma, cfg.estimator.kappa, self.recent_prbs_lo)
                    q_s.append(0.5 * (lo + hi))
                if nb is not None and not nb.missing and "eta" in nb.fields:
                    r_s.append(np.asarray(nb.fields["eta"]) * bw * np.array(self.model.eff_nom))
                    N_s.append(float(nb.fields["n_avail"]))
                A = agg(np.array(A_s), axis=0)
                q = agg(np.array(q_s), axis=0)
                # core-derived rate is only a lower bound when not backlogged; use max(lb, others) for fusion
                r = agg(np.array(r_s), axis=0)
                N = float(agg(np.array(N_s)))
        lam = self.model.level_lambda
        self.A_level = np.array(A, float) if self.A_level is None else lam * self.A_level + (1 - lam) * A
        base = np.maximum(A, self.A_level)
        box = lambda v: np.stack([v, v], axis=1)
        return StateSet(A=box(A), q=box(q), r=box(r), N=(N, N), status={}, sources_used={},
                        excluded=[], labels={}, trust={}, rel_width={"A": [0] * K, "q": [0] * K, "r": [0] * K},
                        informative=True, b_eff=0, point={"A": base, "q": q, "r": r}, A_base=box(base))
