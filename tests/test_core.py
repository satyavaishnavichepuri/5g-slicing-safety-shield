"""Unit tests: voting, simulator conservation, attacks, shield projection, statistics."""
import numpy as np
import pytest

from slice_safety_shield.attacks.attacks import KPMFalsification, poisson_windows
from slice_safety_shield.config import Config, URLLC, load_config
from slice_safety_shield.estimation.nominal import NominalModel
from slice_safety_shield.estimation.state_set import vote
from slice_safety_shield.runner.stats import bootstrap_mean_ci, holm, ks_2samp, ratio_ci, wilcoxon
from slice_safety_shield.shield.shields import project
from slice_safety_shield.sim.network import NetworkSim
from slice_safety_shield.telemetry.sources import TelemetrySystem


# ------------------------------------------------------------------ voting
def test_vote_majority_excludes_single_liar():
    honest = [(9.0, 11.0), (9.5, 10.5)]
    liar = (2.0, 3.0)
    lo, hi, st = vote(honest + [liar], m=2, prior=(0, 100))
    assert st == "ok" and 9.0 <= lo <= 10.5 and 9.5 <= hi <= 11.0


def test_vote_two_sources_one_budget_is_union_hull():
    lo, hi, st = vote([(1, 2), (5, 6)], m=1, prior=(0, 100))
    assert (lo, hi, st) == (1, 6, "ok")


def test_vote_no_information_returns_prior():
    assert vote([(1, 2)], m=0, prior=(0, 9)) == (0, 9, "prior")


def test_vote_conflict_reported():
    lo, hi, st = vote([(1, 2), (5, 6), (9, 10)], m=2, prior=(0, 100))
    assert st == "inconsistent" and lo == 1 and hi == 10


def test_vote_one_sided_interval():
    lo, hi, st = vote([(0.3, 0.5), (0.1, 0.2), (0.25, np.inf)], m=2, prior=(0, 10))
    assert st == "ok" and lo == pytest.approx(0.3) and hi == pytest.approx(0.5)


# --------------------------------------------------------------- simulator
def test_simulator_conserves_volume():
    cfg = Config()
    sim = NetworkSim(cfg, 3)
    q_prev = np.zeros(3)
    for _ in range(300):
        tr = sim.step(np.array([0.1, 0.8, 0.1]))
        overflow_and_drop = q_prev + tr.admitted * cfg.sim.dt - tr.served - tr.q_end
        assert np.all(overflow_and_drop >= -1e-9)
        assert np.all(tr.q_end <= np.array([s.buffer_mbit for s in cfg.slices]) + 1e-9)
        q_prev = tr.q_end


def test_simulator_reproducible():
    a, b = NetworkSim(Config(), 5), NetworkSim(Config(), 5)
    for _ in range(50):
        ta, tb = a.step(np.array([0.2, 0.6, 0.2])), b.step(np.array([0.2, 0.6, 0.2]))
    assert np.allclose(ta.delay_ms, tb.delay_ms) and np.allclose(ta.q_end, tb.q_end)


def test_fault_reduces_capacity():
    cfg = Config()
    cfg.sim.fault_rate = 0.0
    sim = NetworkSim(cfg, 1)
    sim.inject_fault(10, 20, 0.5)
    for t in range(15):
        tr = sim.step(np.array([0.2, 0.6, 0.2]))
    assert tr.n_avail == pytest.approx(cfg.sim.n_prb * 0.5)


# ----------------------------------------------------------------- attacks
def test_kpm_falsification_only_in_window_and_flagged():
    cfg = Config()
    sim, tel = NetworkSim(cfg, 2), TelemetrySystem(cfg, 2)
    atk = KPMFalsification(windows=[(5, 10)], level="K0", eps=8.0)
    tr = sim.step(np.array([0.2, 0.6, 0.2]))
    for t in range(15):
        reps = tel.report(tr)
        before = reps["gnb0"].fields["buffer"].copy()
        atk.apply(reps, tr.t, tr, {"cfg": cfg, "rng": np.random.default_rng(0)})
        if 5 <= tr.t < 10:
            assert reps["gnb0"].tampered
            assert reps["gnb0"].fields["ingress"][URLLC] <= tr.admitted[URLLC] * 2
        else:
            assert not reps["gnb0"].tampered and np.allclose(before, reps["gnb0"].fields["buffer"])
        tr = sim.step(np.array([0.2, 0.6, 0.2]))


def test_poisson_windows_disjoint():
    w = poisson_windows(np.random.default_rng(0), 2000, 200, 0.3)
    assert len(w) >= 2
    for (a, b), (c, d) in zip(w, w[1:]):
        assert b <= c


def test_ue_reports_share_gnb_class():
    rep = TelemetrySystem(Config(), 0).report(NetworkSim(Config(), 0).step(np.array([0.2, 0.6, 0.2])))
    assert "eta_cqi" in rep["gnb0"].fields and "eta_cqi" not in rep.get("nb").fields


# ------------------------------------------------------------------ shield
def test_projection_satisfies_hard_constraint_and_sums_to_one():
    cfg = Config()
    req = np.array([40.0, 30.0, 10.0])
    prbs, soft = project(cfg, np.array([0.1, 0.8, 0.1]), req, 100.0)
    assert prbs[URLLC] >= 40.0 - 1e-6
    assert prbs.sum() == pytest.approx(100.0)


def test_projection_infeasible():
    prbs, why = project(Config(), np.array([0.3, 0.4, 0.3]), np.array([150.0, 1.0, 1.0]), 100.0)
    assert prbs is None and "infeasible" in why


def test_required_prbs_monotone():
    cfg, m = Config(), NominalModel()
    base = m.required_prbs(cfg, URLLC, 5.0, 0.1, 0.5)
    assert m.required_prbs(cfg, URLLC, 6.0, 0.1, 0.5) >= base
    assert m.required_prbs(cfg, URLLC, 5.0, 0.2, 0.5) >= base
    assert m.required_prbs(cfg, URLLC, 5.0, 0.1, 0.4) >= base


# ------------------------------------------------------------------- stats
def test_wilcoxon_detects_shift_and_null():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1, 40)
    assert wilcoxon(x + 1.0, x)[1] < 1e-6
    assert wilcoxon(x, x)[1] == 1.0


def test_bootstrap_and_ratio_ci():
    x = np.arange(20, dtype=float)
    mu, lo, hi = bootstrap_mean_ci(x)
    assert lo < mu < hi
    est, lo, hi = ratio_ci(np.full(10, 0.5), np.full(10, 0.25), np.full(10, 0.5), np.zeros(10))
    assert est == pytest.approx(0.5) and lo == pytest.approx(0.5)


def test_holm_and_ks():
    adj = holm([0.01, 0.04, 0.03])
    assert adj[0] == pytest.approx(0.03) and all(adj <= 1)
    D, p = ks_2samp(np.arange(500), np.arange(500) + 250)
    assert D == pytest.approx(0.5) and p < 1e-6


def test_config_override(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("estimator:\n  kappa: 2.5\nsim:\n  n_prb: 52\n")
    cfg = load_config(p)
    assert cfg.estimator.kappa == 2.5 and cfg.sim.n_prb == 52
    with pytest.raises(KeyError):
        load_config(None, {"nonsense": 1})
