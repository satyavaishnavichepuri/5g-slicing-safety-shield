"""Integration tests: full closed loop, soundness of the plausible set, API."""
import numpy as np
import pytest

from slice_safety_shield.attacks.attacks import KPMFalsification
from slice_safety_shield.config import Config, URLLC
from slice_safety_shield.runner.controller import Controller, RunSpec, SHIELD_MODES
from slice_safety_shield.runner.episode import run_episode
from slice_safety_shield.runner.scenarios import SCENARIOS, build


def _cfg(n=300):
    c = Config()
    c.episode_len = n
    return c


@pytest.mark.parametrize("mode", [m for m in SHIELD_MODES if m != "Sfilt"])
def test_every_shield_runs_and_reports(mode):
    met = run_episode(_cfg(), RunSpec(shield=mode, seed=1), [], [])
    for k in ("viol_URLLC", "any_viol", "thr_mean_eMBB", "latency_us_mean", "fallback_rate"):
        assert k in met and np.isfinite(met[k])
    assert 0.0 <= met["viol_URLLC"] <= 1.0


def test_episode_is_reproducible():
    a = run_episode(_cfg(), RunSpec(shield="SET", seed=4), [], [])
    b = run_episode(_cfg(), RunSpec(shield="SET", seed=4), [], [])
    assert a["viol_URLLC"] == b["viol_URLLC"] and a["thr_mean_eMBB"] == b["thr_mean_eMBB"]


def _coverage(attacks):
    """Fraction of slots in which the TRUE state lies inside the plausible set."""
    cfg = _cfg(600)
    ctl = Controller(cfg, RunSpec(shield="SET", seed=7), attacks)
    hits = {"A": 0, "r": 0, "N": 0}
    n = 0
    prev = ctl.truth
    for _ in range(600):
        truth_before = ctl.truth          # the slot the reports describe
        rec = ctl.step()
        st = rec["state"]
        if truth_before.t < 20:
            continue
        n += 1
        hits["A"] += st.A[URLLC, 0] - 1e-9 <= truth_before.admitted[URLLC] <= st.A[URLLC, 1] + 1e-9
        hits["r"] += st.r[URLLC, 0] - 1e-9 <= truth_before.rate_per_prb[URLLC] <= st.r[URLLC, 1] + 1e-9
        hits["N"] += st.N[0] - 1e-9 <= truth_before.n_avail <= st.N[1] + 1e-9
    return {k: v / n for k, v in hits.items()}


def test_plausible_set_contains_truth_clean():
    cov = _coverage([])
    assert cov["A"] > 0.97 and cov["r"] > 0.95 and cov["N"] > 0.99, cov


def test_plausible_set_contains_truth_under_kpm_falsification():
    cov = _coverage([KPMFalsification(windows=[(0, 10 ** 6)], level="K1", eps=16.0)])
    assert cov["A"] > 0.95 and cov["r"] > 0.95 and cov["N"] > 0.99, cov


def test_set_shield_beats_single_estimate_under_attack():
    cfg = _cfg(1500)
    atk = lambda: [KPMFalsification(windows=[(100, 1500)], level="K1", eps=8.0)]
    s1 = run_episode(cfg, RunSpec(shield="S1", seed=1), atk(), [(100, 1500)])
    st = run_episode(cfg, RunSpec(shield="SET", seed=1), atk(), [(100, 1500)])
    assert st["viol_URLLC_win"] <= s1["viol_URLLC_win"]


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_scenarios_build(name):
    attacks, ov, sec, ids, wins = build(name, 0, _cfg(2000))
    assert isinstance(attacks, list) and sec in ("none", "ids_only", "corroborated")


def test_api_endpoints():
    from fastapi.testclient import TestClient
    from slice_safety_shield.api.server import app
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    meta = c.get("/api/meta").json()
    assert "SET" in meta["shield_modes"] and "kpm_falsification" in meta["attack_types"]
    assert c.post("/api/live/reset", json={"primary": "SET", "compare": ["U", "S1"], "seed": 2}).status_code == 200
    c.post("/api/live/step", json={"n": 20})
    aid = c.post("/api/live/attack", json={"kind": "kpm_falsification", "eps": 8}).json()["id"]
    c.post("/api/live/step", json={"n": 20})
    s = c.get("/api/live/state").json()
    assert s["t"] == 40 and len(s["history"]) == 40 and set(s["compare"]) == {"SET", "U", "S1"}
    assert any(a["id"] == aid for a in s["active_attacks"])
    assert "gnb0" in s["history"][-1]["compromised"]
    assert "constraints" in s["history"][-1]["explanation"]
    c.post(f"/api/live/attack/{aid}/stop")
    c.post("/api/live/step", json={"n": 2})
    assert c.get("/api/live/state").json()["active_attacks"] == []
    assert c.post("/api/live/reset", json={"primary": "nope"}).status_code == 400
    assert c.post("/api/live/attack", json={"kind": "nope"}).status_code == 400
