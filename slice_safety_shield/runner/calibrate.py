"""Offline calibration and training of every learned component except PPO.

Produces in models/:
  nominal.json            shield nominal model fitted from clean logs (PC4)
  iso.json                S-1 iso-overhead factor (matches SET clean URLLC PRBs)
  kpm_filter.pt           upstream KPM-poisoning detector (autoencoder)
  ids_central.json        centrally trained IDS
  ids_fed_b{beta}_{agg}.json  federated IDS variants (Byzantine fractions x aggregators)
  fault_predictor.json    fault predictor
  calibration_report.json all fit diagnostics
and results/fl_ids/fl_ids.csv (federated IDS detection metrics).
"""
from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

import numpy as np

from ..config import Config, save_json
from ..estimation.kpm_filter import WINDOW, KPMFilter, kpm_vector
from ..estimation.nominal import NominalModel
from ..prediction.fault_predictor import train_fault_predictor
from ..security.ids import LogReg, detection_metrics, generate_ids_data, train_federated
from ..sim.network import NetworkSim
from ..telemetry.sources import TelemetrySystem
from ..policies.policies import HeuristicPolicy
from . import artifacts

log = logging.getLogger("slice_safety_shield.calibrate")
CAL_SEEDS = [900 + i for i in range(6)]      # calibration seeds are disjoint from evaluation seeds


def collect_clean_logs(cfg: Config, seeds, slots: int, explore: bool = True, policy=None):
    rows = []
    for sd in seeds:
        c = cfg.copy()
        c.episode_len = slots
        sim = NetworkSim(c, sd)
        tel = TelemetrySystem(c, sd)
        pol = policy if policy is not None else HeuristicPolicy(c)
        if hasattr(pol, "reset"):
            pol.reset()
        rng = np.random.default_rng(sd + 5)
        truth = sim.warm_start()
        for _ in range(slots):
            reps = tel.report(truth)
            shares = pol.act(reps["gnb0"])
            if explore and rng.random() < 0.3:   # exploration so that the logs cover diverse allocations
                shares = 0.6 * shares + 0.4 * rng.dirichlet(np.ones(3))
            nxt = sim.step(shares)
            rows.append((reps, truth, shares, nxt))
            truth = nxt
    return rows


def fit_nominal(cfg: Config, rows) -> NominalModel:
    """Fit the shield's nominal model from clean logged telemetry only (never from simulator internals)."""
    K = len(cfg.slices)
    bw = cfg.sim.prb_bw_mhz
    tc = cfg.telemetry
    m = NominalModel()
    m.overhead_prb = [0.0, 0.0, cfg.sim.mmtc_devices * cfg.sim.prb_per_device]
    effs = [[] for _ in range(K)]
    d0 = [[] for _ in range(K)]
    growth = [[] for _ in range(K)]
    level = None
    prev_off = None
    lam = m.level_lambda
    for reps, truth, shares, nxt in rows:
        g = reps["gnb0"].fields
        for k in range(K):
            if g["buffer"][k] > 0.01:
                used = g["prb_used"][k] - m.overhead_prb[k]
                if used > 0.5 and g["eta_cqi"][k] > 0.1:
                    effs[k].append(g["delivered"][k] / (used * g["eta_cqi"][k] * bw))
            if g["buffer"][k] < 1e-3:
                d0[k].append(g["delay_ms"][k])
        c = reps.get("core")
        if c is not None and not c.missing:
            off = np.asarray(c.fields["offered"], float)
            if prev_off is not None:
                level = prev_off.copy() if level is None else lam * level + (1 - lam) * prev_off
                base = np.maximum(prev_off, level)
                for k in range(K):
                    if base[k] > 0.05:
                        growth[k].append(off[k] / base[k])
            prev_off = off
    m.eff_nom = [float(np.median(e)) if e else 0.9 for e in effs]
    # efficiency tolerance: observed spread minus known measurement noise (CQI, KPM x2, quantisation)
    tols = []
    for k in range(K):
        if len(effs[k]) > 50:
            rel = np.array(effs[k]) / m.eff_nom[k] - 1
            rel = rel[np.abs(rel) < 0.5]
            noise_var = tc.cqi_sigma ** 2 + 2 * tc.kpm_sigma ** 2 + (0.075 / cfg.slices[k].eta_mean) ** 2 / 3
            sd = np.sqrt(max(rel.var() - noise_var, 0.0))
            tols.append(2.58 * sd)
    m.eff_tol = float(np.clip(np.median(tols) if tols else 0.06, 0.03, 0.15))
    m.d0_ms = [float(np.quantile(d, 0.5)) if d else s.base_delay_ms for d, s in zip(d0, cfg.slices)]
    m.growth = [float(np.quantile(gr, cfg.shield.growth_quantile)) if gr else 1.2 for gr in growth]
    # split-conformal margin: residual delay error restricted to the region the shield would ACCEPT
    errs = [[] for _ in range(K)]
    lvl = None
    for reps, truth, shares, nxt in rows:
        g = reps["gnb0"].fields
        A_now = np.asarray(g["ingress"], float)
        lvl = A_now.copy() if lvl is None else lam * lvl + (1 - lam) * A_now
        for k in range(K):
            r = g["eta_cqi"][k] * bw * m.eff_nom[k]
            n = shares[k] * g["n_avail"]
            if n - m.overhead_prb[k] < 1.0:
                continue
            pred = m.predict_delay_ms(cfg, k, max(A_now[k], lvl[k]), g["buffer"][k], r, n)
            if pred <= cfg.slices[k].delay_sla_ms:
                errs[k].append(nxt.delay_ms[k] - pred)
    q = cfg.shield.margin_quantile
    m.margin_s = [float(max(np.quantile(e, q), 0.0)) / 1000.0 if e else 0.0 for e in errs]
    m.clean_mae_delay_ms = [float(np.mean(np.abs(e))) if e else float("nan") for e in errs]
    m.clean_p95_err_ms = [float(np.quantile(np.abs(e), 0.95)) if e else float("nan") for e in errs]
    m.fitted_from = f"{len(rows)} clean logged slots, seeds {CAL_SEEDS}; margin from accepted-region residuals"
    return m


def fit_kpm_filter(cfg: Config) -> tuple[KPMFilter, dict]:
    """Train the upstream detector on clean logs of the DEPLOYED policies (no exploration),
    so that its 1% clean false-positive threshold matches the evaluation distribution."""
    from ..policies.policies import PPOPolicy
    seeds = [920 + i for i in range(4)]
    rows = collect_clean_logs(cfg, seeds, 2000, explore=False)
    pols = ["heuristic"]
    if artifacts.ppo_path():
        rows += collect_clean_logs(cfg, seeds, 2000, explore=False, policy=PPOPolicy(cfg, artifacts.ppo_path()))
        pols.append("ppo")
    W = []
    for start in range(0, len(rows), 2000):          # windows never cross episode boundaries
        vecs = [kpm_vector(r[0]["gnb0"]) for r in rows[start:start + 2000]]
        W += [np.concatenate(vecs[i - WINDOW + 1:i + 1]) for i in range(WINDOW - 1, len(vecs))]
    f = KPMFilter()
    info = f.fit(np.array(W, np.float32))
    info["policies"] = pols
    f.save(Path(artifacts.MODEL_DIR) / "kpm_filter.pt")
    return f, info


def calibrate_iso(cfg: Config, seeds) -> dict:
    """Find the S-1 URLLC factor whose clean mean URLLC PRBs match the SET shield's."""
    from .controller import RunSpec
    from .episode import run_episode
    c = cfg.copy()
    c.episode_len = 1000
    target = np.mean([run_episode(c, RunSpec(shield="SET", seed=s), [], [])["prb_urllc_mean"] for s in seeds])
    lo, hi = 1.0, 6.0
    p = Path(artifacts.MODEL_DIR) / "iso.json"
    for _ in range(9):
        mid = 0.5 * (lo + hi)
        save_json({"iso_factor": mid}, p)
        artifacts.iso_factor.cache_clear()
        got = np.mean([run_episode(c, RunSpec(shield="S1iso", seed=s), [], [])["prb_urllc_mean"] for s in seeds])
        if got < target:
            lo = mid
        else:
            hi = mid
    fac = 0.5 * (lo + hi)
    save_json({"iso_factor": fac, "target_set_prb_urllc": float(target)}, p)
    artifacts.iso_factor.cache_clear()
    return {"iso_factor": fac, "target_set_prb_urllc": float(target)}


def train_ids(cfg: Config, model_dir: Path, results_dir: Path) -> dict:
    X, y, s = generate_ids_data(cfg, 21, 8000)
    Xt, yt, st = generate_ids_data(cfg, 22, 4000)
    central = LogReg(X.shape[1]).fit(X, y, epochs=400, lr=0.5)
    (model_dir / "ids_central.json").write_text(json.dumps(central.to_dict()))
    out = {"central": detection_metrics(yt, central.predict_proba(Xt), st)}
    rows = []
    for beta in (0.0, 0.1, 0.2, 0.3, 0.4):
        for agg in ("fedavg", "median", "trimmed"):
            ms = []
            for rep in range(3):
                mdl, byz = train_federated(X, y, s, n_clients=10, byz_frac=beta, agg=agg, seed=rep)
                met = detection_metrics(yt, mdl.predict_proba(Xt), st)
                ms.append(met)
                if rep == 0:
                    (model_dir / f"ids_fed_b{beta}_{agg}.json").write_text(json.dumps(mdl.to_dict()))
            row = {"byz_frac": beta, "aggregator": agg}
            for key in ms[0]:
                vals = np.array([m[key] for m in ms], float)
                row[key] = float(np.nanmean(vals))
                row[key + "_sd"] = float(np.nanstd(vals))
            rows.append(row)
    results_dir.mkdir(parents=True, exist_ok=True)
    with open(results_dir / "fl_ids.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    out["federated_rows"] = len(rows)
    return out


def run_calibration(cfg: Config) -> dict:
    model_dir = Path(artifacts.MODEL_DIR)
    model_dir.mkdir(parents=True, exist_ok=True)
    results_dir = Path(cfg.results_dir)
    report = {}
    log.info("collecting clean logs")
    rows = collect_clean_logs(cfg, CAL_SEEDS, 2000)
    m = fit_nominal(cfg, rows)
    m.save(model_dir / "nominal.json")
    artifacts.nominal.cache_clear()
    report["nominal"] = m.__dict__
    log.info("nominal model: %s", m)
    log.info("training KPM filter")
    f, info = fit_kpm_filter(cfg)
    report["kpm_filter"] = info
    log.info("training IDS (central + federated)")
    report["ids"] = train_ids(cfg, model_dir, results_dir / "fl_ids")
    artifacts.ids_model.cache_clear()
    log.info("training fault predictor")
    fm, fmet = train_fault_predictor(cfg)
    (model_dir / "fault_predictor.json").write_text(json.dumps(fm.to_dict()))
    artifacts.fault_model.cache_clear()
    report["fault_predictor"] = fmet
    log.info("calibrating iso-overhead factor")
    report["iso"] = calibrate_iso(cfg, [950, 951, 952])
    save_json(report, model_dir / "calibration_report.json")
    return report
