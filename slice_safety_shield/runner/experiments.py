"""Experiment grids (H1, scenario suite, ablations, security, trade-off).

Every job is a pure function of (config overrides, run spec, scenario/attack
parameters, seed) and is executed in a process pool. Results are appended to
CSV files under results/<experiment>/episodes.csv - one row per episode.
"""
from __future__ import annotations

import csv
import logging
import os
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from ..config import Config, _merge
from . import artifacts

log = logging.getLogger("slice_safety_shield.experiments")

ALL_SHIELDS = ["U", "S1", "S1iso", "Smean", "Smed", "Sfilt", "SET", "O2"]


def _policies():
    return ["heuristic", "ppo"] if artifacts.ppo_path() else ["heuristic"]


# ------------------------------------------------------------------ worker side
def _init_worker():
    import torch
    torch.set_num_threads(1)


def run_job(job: dict) -> dict:
    from .controller import RunSpec
    from .episode import run_episode
    from .scenarios import build, h1_attack

    cfg = Config()
    if job.get("overrides"):
        _merge(cfg, job["overrides"])
    cfg.episode_len = job.get("episode_len", 2000)
    seed = job["seed"]
    security = job.get("security", "none")
    ids_model = "ids_central.json"
    if job["kind"] == "h1":
        attacks, wins = h1_attack(seed, cfg, job["level"], job["eps"], job.get("cls", "gnb0"), job.get("goal", "hide_congestion"))
    else:
        attacks, ov, security_s, ids_model, wins = build(job["scenario"], seed, cfg)
        if ov:
            _merge(cfg, ov)
        security = job.get("security") or security_s
    spec = RunSpec(shield=job["shield"], policy=job["policy"], seed=seed, security=security, ids_model=ids_model,
                   iso=job.get("iso"), point_mode="median" if job.get("median") else None)
    t0 = time.perf_counter()
    met = run_episode(cfg, spec, attacks, wins)
    row = {k: v for k, v in job.items() if k not in ("overrides",)}
    row["overrides"] = str(job.get("overrides", ""))
    row["wall_s"] = round(time.perf_counter() - t0, 3)
    row.update(met)
    return row


def run_jobs(jobs: list[dict], out_csv: Path, workers: int | None = None) -> list[dict]:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    workers = workers or max(1, (os.cpu_count() or 2) - 2)
    log.info("running %d episodes on %d workers -> %s", len(jobs), workers, out_csv)
    t0 = time.time()
    rows = []
    with get_context("spawn").Pool(workers, initializer=_init_worker) as pool:
        for i, row in enumerate(pool.imap_unordered(run_job, jobs, chunksize=2)):
            rows.append(row)
            if (i + 1) % max(1, len(jobs) // 10) == 0:
                log.info("  %d/%d done (%.0fs)", i + 1, len(jobs), time.time() - t0)
    keys = sorted({k for r in rows for k in r})
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    return rows


def _out(cfg: Config, name: str) -> Path:
    return Path(cfg.results_dir) / name / "episodes.csv"


# ------------------------------------------------------------------------- H1
def run_h1(cfg: Config, seeds=None, workers=None, quick=False):
    from .stats import ratio_ci
    pols = _policies()
    eps_grid = [1.0, 2.0, 4.0, 8.0]
    if quick:
        n = seeds or 4
    else:
        # pilot (protocol section 2.6): 10 seeds at eps=4, K1, nu=3 -> choose N
        pilot = [dict(kind="h1", shield=s, policy="heuristic", level="K1", eps=e, seed=sd, nu=3)
                 for s in ("U", "S1") for e in (0.0, 4.0) for sd in range(10)]
        for j in pilot:
            j["overrides"] = {"telemetry": {"nb_enabled": True}}
        prow = run_jobs(pilot, Path(cfg.results_dir) / "h1" / "pilot.csv", workers)
        get = lambda s, e: np.array([r["viol_URLLC_win"] for r in sorted(prow, key=lambda r: r["seed"])
                                     if r["shield"] == s and r["eps"] == e])
        lo, hi = ratio_ci(get("U", 4.0), get("S1", 4.0), get("U", 0.0), get("S1", 0.0))[1:]
        half = (hi - lo) / 2 if np.isfinite(hi - lo) else 0.3
        n = int(np.clip(np.ceil(10 * (half / 0.10) ** 2), 20, 50)) if seeds is None else seeds
        (Path(cfg.results_dir) / "h1" / "pilot_choice.txt").write_text(
            f"pilot RP_S1 95% CI half-width with 10 seeds = {half:.3f}; chosen N = {n}\n")
        log.info("pilot CI half-width %.3f -> N = %d seeds", half, n)
    jobs = []
    shields = ALL_SHIELDS
    for pol in pols:
        for nu in (3, 2):
            ov = {"telemetry": {"nb_enabled": nu == 3}}
            for sh in shields:
                for sd in range(n):
                    jobs.append(dict(kind="h1", shield=sh, policy=pol, level="none", eps=0.0, seed=sd, nu=nu,
                                     core_delay=1, cls="gnb0", overrides=ov))
                    for lvl in ("K0", "K1", "K2"):
                        for e in eps_grid:
                            jobs.append(dict(kind="h1", shield=sh, policy=pol, level=lvl, eps=e, seed=sd, nu=nu,
                                             core_delay=1, cls="gnb0", overrides=ov))
    # secondary: core-delay sensitivity (L=0, L=3) and compromise of the core class, heuristic only
    for L in (0, 3):
        ov = {"telemetry": {"nb_enabled": True, "core_delay": L}}
        for sh in shields:
            for sd in range(n):
                for lvl, e in (("none", 0.0), ("K1", 8.0)):
                    jobs.append(dict(kind="h1", shield=sh, policy="heuristic", level=lvl, eps=e, seed=sd, nu=3,
                                     core_delay=L, cls="gnb0", overrides=ov))
    for sh in shields:
        for sd in range(n):
            jobs.append(dict(kind="h1", shield=sh, policy="heuristic", level="K1", eps=8.0, seed=sd, nu=3,
                             core_delay=1, cls="core", overrides={"telemetry": {"nb_enabled": True}}))
    if quick:
        jobs = [j for j in jobs if j["eps"] in (0.0, 8.0) and j["level"] in ("none", "K1")]
    return run_jobs(jobs, _out(cfg, "h1"), workers)


# ------------------------------------------------------------------ scenarios
def run_scenarios(cfg: Config, seeds=None, workers=None, quick=False):
    from .scenarios import SCENARIOS
    n = seeds or (3 if quick else 20)
    jobs = [dict(kind="scenario", scenario=sc, shield=sh, policy=pol, seed=sd)
            for sc in SCENARIOS for sh in ALL_SHIELDS for pol in _policies() for sd in range(n)]
    return run_jobs(jobs, _out(cfg, "scenarios"), workers)


def run_ablation(cfg: Config, seeds=None, workers=None, quick=False):
    n = seeds or (3 if quick else 20)
    variants = {
        "SET (full)": ("SET", {}),
        "- trust": ("SET", {"estimator": {"use_trust": False}}),
        "- dynamic consistency": ("SET", {"estimator": {"use_dynamics": False}}),
        "- fault prediction": ("SET", {"estimator": {"use_prediction": False}}),
        "- conformal margin": ("SET", {"shield": {"use_margin": False}}),
        "- fallback": ("SET", {"shield": {"use_fallback": False}}),
        "- trust memory": ("SET", {"estimator": {"trust_forget": 0.2}}),
        "set -> midpoint": ("SETmid", {}),
        "kappa = 2": ("SET", {"estimator": {"kappa": 2.0}}),
        "b = 0 (no robustness)": ("SET", {"estimator": {"budget_b": 0}}),
    }
    scen = ["S0_clean", "S2_falsified_kpi", "S2b_stealthy_kpi", "S4_wrong_prediction", "S5_missing",
            "S7_sensor_faults", "S8_compound", "S10_compromised_nb"]
    jobs = [dict(kind="scenario", scenario=sc, shield=sh, policy="heuristic", seed=sd, variant=v, overrides=ov)
            for v, (sh, ov) in variants.items() for sc in scen for sd in range(n)]
    return run_jobs(jobs, _out(cfg, "ablation"), workers)


def run_security(cfg: Config, seeds=None, workers=None, quick=False):
    n = seeds or (3 if quick else 20)
    jobs = []
    for sc in ("S6_byzantine_fl", "S3_poisoned_ids", "S8_compound"):
        for mode in ("none", "ids_only", "corroborated"):
            for sh in ("S1", "SET"):
                for sd in range(n):
                    jobs.append(dict(kind="scenario", scenario=sc, shield=sh, policy="heuristic", seed=sd,
                                     security=mode))
    return run_jobs(jobs, _out(cfg, "security"), workers)


def run_tradeoff(cfg: Config, seeds=None, workers=None, quick=False):
    """Safety/efficiency frontier: does SET beat simply over-provisioning a point shield?"""
    n = seeds or (3 if quick else 20)
    jobs = []
    for sd in range(n):
        for lvl, e in (("none", 0.0), ("K1", 8.0), ("K2", 8.0)):
            for kap in (1.5, 2.0, 3.0, 4.0):
                for b in (0, 1):
                    jobs.append(dict(kind="h1", shield="SET", policy="heuristic", level=lvl, eps=e, seed=sd,
                                     variant=f"SET k={kap} b={b}",
                                     overrides={"estimator": {"kappa": kap, "budget_b": b}}))
            for iso in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0):
                jobs.append(dict(kind="h1", shield="S1iso", policy="heuristic", level=lvl, eps=e, seed=sd,
                                 variant=f"S1 x{iso}", iso=iso))
                jobs.append(dict(kind="h1", shield="S1iso", policy="heuristic", level=lvl, eps=e, seed=sd,
                                 variant=f"Smed x{iso}", iso=iso, median=True))
    return run_jobs(jobs, _out(cfg, "tradeoff"), workers)
