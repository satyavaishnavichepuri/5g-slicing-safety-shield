"""Statistical evaluation, figures and the pre-registered H1 decision memo.

Reads results/*/episodes.csv (produced by experiments.py) and writes
  results/<exp>/summary.csv, results/figures/*.svg, results/summary.json,
  docs/H1_DECISION.md
All numbers are computed from the episode CSVs; nothing is hard-coded.
"""
from __future__ import annotations

import csv
import json
import logging
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from ..config import Config
from . import svgplot
from .stats import bootstrap_mean_ci, holm, ks_2samp, ratio_ci, wilcoxon

log = logging.getLogger("slice_safety_shield.report")
ROOT = Path(__file__).resolve().parents[2]
SHIELD_LABEL = {"U": "Unprotected", "S1": "S-1 single", "S1iso": "S-1 iso-overhead", "Smean": "S-mean",
                "Smed": "S-median", "Sfilt": "S-filter", "SET": "SET (proposed)", "SETmid": "SET midpoint",
                "O2": "Oracle"}
V = "viol_URLLC_win"


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            out = {}
            for k, v in r.items():
                try:
                    out[k] = float(v) if v not in ("", "None") else float("nan")
                    if k in ("seed",):
                        out[k] = int(out[k])
                except ValueError:
                    out[k] = v
            rows.append(out)
    return rows


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _r(x, n=3):
    return None if x is None or not math.isfinite(x) else round(float(x), n)


def _by_seed(rows, **cond):
    sel = [r for r in rows if all((r.get(k) == v) for k, v in cond.items())]
    return {r["seed"]: r for r in sel}


# ===================================================================== H1
def analyse_h1(cfg: Config, figdir: Path) -> dict:
    rows = load(Path(cfg.results_dir) / "h1" / "episodes.csv")
    if not rows:
        return {}
    for r in rows:
        r["nu"] = int(r["nu"])
        r["core_delay"] = int(r.get("core_delay", 1) if math.isfinite(r.get("core_delay", 1)) else 1)
    pols = sorted({r["policy"] for r in rows})
    shields = [s for s in ["S1", "S1iso", "Smean", "Smed", "Sfilt", "SET", "O2"] if any(r["shield"] == s for r in rows)]
    out_rows = []
    res = {"policies": pols, "pre": {}, "rp": {}, "decision": {}}

    def rp(policy, nu, L, cls, shield, level, eps):
        cU = _by_seed(rows, policy=policy, nu=nu, core_delay=L, cls="gnb0", shield="U", level="none", eps=0.0)
        cS = _by_seed(rows, policy=policy, nu=nu, core_delay=L, cls="gnb0", shield=shield, level="none", eps=0.0)
        aU = _by_seed(rows, policy=policy, nu=nu, core_delay=L, cls=cls, shield="U", level=level, eps=eps)
        aS = _by_seed(rows, policy=policy, nu=nu, core_delay=L, cls=cls, shield=shield, level=level, eps=eps)
        seeds = sorted(set(cU) & set(cS) & set(aU) & set(aS))
        if len(seeds) < 3:
            return None
        A = np.array([aU[s][V] for s in seeds]); Bv = np.array([aS[s][V] for s in seeds])
        C = np.array([cU[s][V] for s in seeds]); D = np.array([cS[s][V] for s in seeds])
        est, lo, hi = ratio_ci(A, Bv, C, D)
        dS = bootstrap_mean_ci(Bv - D)
        return {"policy": policy, "nu": nu, "core_delay": L, "cls": cls, "shield": shield, "level": level,
                "eps": eps, "n": len(seeds), "RP": _r(est), "RP_lo": _r(lo), "RP_hi": _r(hi),
                "V_U_att": _r(A.mean()), "V_S_att": _r(Bv.mean()), "V_U_clean": _r(C.mean()), "V_S_clean": _r(D.mean()),
                "delta_S": _r(dS[0]), "delta_S_lo": _r(dS[1]), "delta_S_hi": _r(dS[2])}

    for pol in pols:
        for nu in (3, 2):
            # PC1 / PC2
            cU = np.array([r[V] for r in rows if r["policy"] == pol and r["nu"] == nu and r["core_delay"] == 1
                           and r["shield"] == "U" and r["level"] == "none"])
            cS1 = np.array([r[V] for r in rows if r["policy"] == pol and r["nu"] == nu and r["core_delay"] == 1
                            and r["shield"] == "S1" and r["level"] == "none"])
            if len(cU) == 0:
                continue
            pc1 = bool(cU.mean() >= 0.02 and cS1.mean() <= 0.5 * cU.mean())
            eps_star = None
            for e in (1.0, 2.0, 4.0, 8.0):
                aU = np.array([r[V] for r in rows if r["policy"] == pol and r["nu"] == nu and r["core_delay"] == 1
                               and r["cls"] == "gnb0" and r["shield"] == "U" and r["level"] == "K1" and r["eps"] == e])
                if len(aU) and aU.mean() - cU.mean() >= 0.02:
                    eps_star = e
                    break
            res["pre"][f"{pol}|nu{nu}"] = {"PC1": pc1, "V_U_clean": _r(cU.mean()), "V_S1_clean": _r(cS1.mean()),
                                            "PC2": eps_star is not None, "eps_star": eps_star}
            for sh in shields:
                for lvl in ("K0", "K1", "K2"):
                    for e in (1.0, 2.0, 4.0, 8.0):
                        x = rp(pol, nu, 1, "gnb0", sh, lvl, e)
                        if x:
                            out_rows.append(x)
    # secondary: L sensitivity and core compromise (heuristic)
    for L in (0, 3):
        for sh in shields:
            x = rp("heuristic", 3, L, "gnb0", sh, "K1", 8.0)
            if x:
                out_rows.append(x)
    for sh in shields:
        x = rp("heuristic", 3, 1, "core", sh, "K1", 8.0)
        if x:
            out_rows.append(x)
    write_csv(Path(cfg.results_dir) / "h1" / "summary.csv", out_rows)
    res["rp_rows"] = out_rows

    # ---- decisions (pre-registered rules, section 4 of h1-protocol.md)
    def find(pol, sh, lvl, e, nu=3, L=1, cls="gnb0"):
        for x in out_rows:
            if (x["policy"], x["shield"], x["level"], x["eps"], x["nu"], x["core_delay"], x["cls"]) == (pol, sh, lvl, e, nu, L, cls):
                return x
        return None

    for pol in pols:
        pre = res["pre"].get(f"{pol}|nu3", {})
        e = pre.get("eps_star")
        d = {"preconditions": pre}
        if not pre.get("PC1") or e is None:
            d["status"] = "INVALID (precondition failed)"
            res["decision"][pol] = d
            continue
        s1 = find(pol, "S1", "K1", e)
        d["eps_star"] = e
        d["H1a_RP_S1"] = s1
        if s1["RP_hi"] is not None and s1["RP_hi"] <= 0.30:
            d["H1a"] = "SUPPORTED"
        elif s1["RP_lo"] is not None and s1["RP_lo"] >= 0.70:
            d["H1a"] = "FALSIFIED"
        else:
            d["H1a"] = "AMBIGUOUS"
        med_ref, med_k2, med_nu2 = find(pol, "Smed", "K1", e), find(pol, "Smed", "K2", e), find(pol, "Smed", "K1", e, nu=2)
        med_L3 = find(pol, "Smed", "K1", 8.0, L=3) if pol == "heuristic" else None
        d["H1b_rows"] = {"ref": med_ref, "K2": med_k2, "nu2": med_nu2, "L3": med_L3}
        holds = lambda x: x is not None and x["RP_lo"] is not None and x["RP_lo"] >= 0.70
        fails = lambda x: x is not None and x["RP_hi"] is not None and x["RP_hi"] <= 0.50
        if holds(med_ref) and holds(med_k2) and holds(med_nu2):
            d["H1b"] = "KILL (median fusion suffices)"
        elif holds(med_ref) and (fails(med_k2) or fails(med_nu2) or fails(med_L3)):
            d["H1b"] = "NARROWED (median holds at reference, fails under " + ", ".join(
                n for n, x in (("K2", med_k2), ("nu=2", med_nu2), ("L=3", med_L3)) if fails(x)) + ")"
        elif fails(med_ref):
            d["H1b"] = "PROCEED (median fails at reference)"
        else:
            d["H1b"] = "UNDETERMINED (CI overlaps decision thresholds)"
        fk = {lv: find(pol, "Sfilt", lv, e) for lv in ("K0", "K1", "K2")}
        d["Sfilt_rows"] = fk
        if all(holds(x) for x in fk.values()):
            d["Sfilt"] = "FILTER SUFFICES"
        elif holds(fk["K0"]) and holds(fk["K1"]) and fails(fk["K2"]):
            d["Sfilt"] = "FILTER FAILS UNDER STEALTH"
        elif any(fails(x) for x in fk.values()):
            d["Sfilt"] = "FILTER FAILS (" + ", ".join(k for k, x in fk.items() if fails(x)) + ")"
        else:
            d["Sfilt"] = "UNDETERMINED"
        d["SET_rows"] = {"ref": find(pol, "SET", "K1", e), "K2": find(pol, "SET", "K2", e),
                         "nu2": find(pol, "SET", "K1", e, nu=2)}
        res["decision"][pol] = d

    # ---- figures
    for pol in pols:
        for lvl in ("K0", "K1", "K2"):
            series = {}
            for sh in shields:
                pts = [(x["eps"], x["RP"], x["RP_lo"], x["RP_hi"]) for x in out_rows
                       if x["policy"] == pol and x["nu"] == 3 and x["core_delay"] == 1 and x["cls"] == "gnb0"
                       and x["shield"] == sh and x["level"] == lvl and x["RP"] is not None]
                if pts:
                    series[SHIELD_LABEL[sh]] = pts
            svg = svgplot.line_chart(series, f"Retained protection under {lvl} KPM falsification ({pol}, nu=3)",
                                     "attack magnitude eps (x honest noise sigma)", "RP (1 = full protection)",
                                     ylim=(-0.5, 1.5), hline=[(1.0, "full"), (0.7, "0.7"), (0.3, "0.3")])
            (figdir / f"h1_rp_{pol}_{lvl}.svg").write_text(svg, encoding="utf-8")
        groups = ["K1 nu=3", "K2 nu=3", "K1 nu=2"]
        e = (res["pre"].get(f"{pol}|nu3") or {}).get("eps_star") or 8.0
        series = {}
        for sh in shields:
            vals = []
            for lvl, nu in (("K1", 3), ("K2", 3), ("K1", 2)):
                x = next((x for x in out_rows if x["policy"] == pol and x["shield"] == sh and x["level"] == lvl
                          and x["eps"] == e and x["nu"] == nu and x["core_delay"] == 1 and x["cls"] == "gnb0"), None)
                vals.append((x["V_S_att"], None, None) if x else (None, None, None))
            series[SHIELD_LABEL[sh]] = vals
        U = []
        for lvl, nu in (("K1", 3), ("K2", 3), ("K1", 2)):
            x = next((x for x in out_rows if x["policy"] == pol and x["level"] == lvl and x["eps"] == e and x["nu"] == nu
                      and x["core_delay"] == 1 and x["cls"] == "gnb0"), None)
            U.append((x["V_U_att"], None, None) if x else (None, None, None))
        series = {"Unprotected": U, **series}
        svg = svgplot.bar_chart(groups, series, f"URLLC violation rate in attack windows (eps={e}, {pol})",
                                "URLLC SLA violation rate")
        (figdir / f"h1_violation_{pol}.svg").write_text(svg, encoding="utf-8")
    return res


def pc3_plausibility(cfg: Config) -> dict:
    """KS test of honest vs falsified (K0) URLLC report marginals, same underlying states."""
    from ..attacks.attacks import KPMFalsification
    from ..sim.network import NetworkSim
    from ..telemetry.sources import TelemetrySystem
    from ..policies.policies import HeuristicPolicy
    import copy
    out = {}
    c = cfg.copy()
    c.episode_len = 1100
    sim, tel, pol = NetworkSim(c, 77), TelemetrySystem(c, 77), HeuristicPolicy(c)
    tr = sim.warm_start()
    reps = []
    for _ in range(1000):
        r = tel.report(tr)
        reps.append(r)
        tr = sim.step(pol.act(r["gnb0"]))
    for e in (1.0, 2.0, 4.0):
        atk = KPMFalsification(windows=[(0, 10 ** 6)], level="K0", eps=e)
        res = {}
        for f in ("ingress", "buffer", "delay_ms", "eta_cqi"):
            honest, fals = [], []
            for r in reps:
                h = copy.deepcopy(r)
                honest.append(h["gnb0"].fields[f][0])
                atk.apply(h, 0, tr, {"cfg": c, "rng": None})
                fals.append(h["gnb0"].fields[f][0])
            D, p = ks_2samp(honest, fals)
            res[f] = {"D": _r(D, 4), "p": _r(p, 4), "valid_range": bool(np.min(fals) >= 0)}
        out[f"eps={e}"] = res
    return out


# ============================================================== scenarios
def _agg(rows, keys, metrics):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r.get(k) for k in keys)].append(r)
    out = []
    for g, rs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        row = dict(zip(keys, g))
        row["n"] = len(rs)
        for m in metrics:
            vals = np.array([r.get(m, float("nan")) for r in rs], float)
            mu, lo, hi = bootstrap_mean_ci(vals)
            row[m] = _r(mu, 4)
            row[m + "_lo"] = _r(lo, 4)
            row[m + "_hi"] = _r(hi, 4)
        out.append(row)
    return out


SCEN_METRICS = ["viol_URLLC", "viol_eMBB", "viol_mMTC", "any_viol", "sla_compliance", "thr_mean_eMBB",
                "thr_mean_mMTC", "delay_p99_URLLC", "prb_urllc_mean", "fallback_rate", "intervention_rate",
                "latency_us_mean", "latency_us_p99", "trust_tpr", "trust_fpr", "false_isolation_rate",
                "loss_mean_mMTC", "recovery_slots", "filter_flag_rate_win", "filter_flag_rate_out"]


def analyse_scenarios(cfg: Config, figdir: Path) -> dict:
    rows = load(Path(cfg.results_dir) / "scenarios" / "episodes.csv")
    if not rows:
        return {}
    summ = _agg(rows, ["scenario", "policy", "shield"], SCEN_METRICS)
    # paired Wilcoxon: SET vs each baseline on URLLC violation, Holm-corrected per (policy)
    tests = []
    for pol in sorted({r["policy"] for r in rows}):
        pv, meta = [], []
        for sc in sorted({r["scenario"] for r in rows}):
            a = _by_seed(rows, scenario=sc, policy=pol, shield="SET")
            for base in ("U", "S1", "S1iso", "Smean", "Smed", "Sfilt"):
                b = _by_seed(rows, scenario=sc, policy=pol, shield=base)
                seeds = sorted(set(a) & set(b))
                if len(seeds) < 5:
                    continue
                for metric in ("viol_URLLC", "any_viol"):
                    x = np.array([a[s][metric] for s in seeds])
                    y = np.array([b[s][metric] for s in seeds])
                    _, p = wilcoxon(x, y)
                    pv.append(p)
                    meta.append({"policy": pol, "scenario": sc, "baseline": base, "metric": metric,
                                 "SET_mean": _r(x.mean(), 4), "baseline_mean": _r(y.mean(), 4),
                                 "diff": _r((x - y).mean(), 4), "p": _r(p, 5), "n": len(seeds)})
        if pv:
            for m, ph in zip(meta, holm(pv)):
                m["p_holm"] = _r(ph, 5)
                m["significant_0.05"] = bool(ph < 0.05)
            tests.extend(meta)
    write_csv(Path(cfg.results_dir) / "scenarios" / "summary.csv", summ)
    write_csv(Path(cfg.results_dir) / "scenarios" / "tests.csv", tests)
    order = ["U", "S1", "S1iso", "Smed", "Sfilt", "SET", "O2"]
    scen = sorted({r["scenario"] for r in rows})
    for pol in sorted({r["policy"] for r in rows}):
        for metric, lab in (("viol_URLLC", "URLLC SLA violation rate"), ("any_viol", "fraction of slots with any SLA violation"),
                            ("thr_mean_eMBB", "eMBB throughput (Mbit/s)")):
            series = {}
            for sh in order:
                vals = []
                for sc in scen:
                    x = next((s for s in summ if s["scenario"] == sc and s["policy"] == pol and s["shield"] == sh), None)
                    vals.append((x[metric], x[metric + "_lo"], x[metric + "_hi"]) if x else (None, None, None))
                series[SHIELD_LABEL[sh]] = vals
            svg = svgplot.bar_chart([s.split("_")[0] for s in scen], series, f"{lab} by scenario ({pol})", lab, "scenario")
            (figdir / f"scen_{metric}_{pol}.svg").write_text(svg, encoding="utf-8")
    return {"summary": summ, "tests": tests}


def analyse_simple(cfg: Config, name: str, keys: list, metrics: list) -> list:
    rows = load(Path(cfg.results_dir) / name / "episodes.csv")
    if not rows:
        return []
    summ = _agg(rows, keys, metrics)
    write_csv(Path(cfg.results_dir) / name / "summary.csv", summ)
    return summ


def analyse_tradeoff(cfg: Config, figdir: Path) -> list:
    summ = analyse_simple(cfg, "tradeoff", ["variant", "level"], ["prb_urllc_mean", "thr_mean_eMBB", "viol_URLLC_win",
                                                                    "viol_eMBB", "any_viol"])
    if not summ:
        return []
    for atk in ("K1", "K2"):
        pts = defaultdict(list)
        for v in sorted({s["variant"] for s in summ}):
            clean = next((s for s in summ if s["variant"] == v and s["level"] == "none"), None)
            att = next((s for s in summ if s["variant"] == v and s["level"] == atk), None)
            if not clean or not att:
                continue
            fam = "SET" + (" (b=1)" if v.endswith("b=1") else " (b=0)") if v.startswith("SET") else v.split(" x")[0]
            lab = v.replace("SET ", "") if v.startswith("SET") else "x" + v.split(" x")[1]
            pts[fam].append((clean["thr_mean_eMBB"], att["viol_URLLC_win"], lab))
        svg = svgplot.scatter(dict(pts), f"Safety/efficiency frontier: clean eMBB throughput vs URLLC violations under {atk}",
                              "clean eMBB throughput (Mbit/s)  - higher is more efficient", f"URLLC violation rate in {atk} attack windows")
        (figdir / f"tradeoff_{atk}.svg").write_text(svg, encoding="utf-8")
    return summ


def misc_figures(cfg: Config, figdir: Path) -> dict:
    out = {}
    fl = load(Path(cfg.results_dir) / "fl_ids" / "fl_ids.csv")
    if fl:
        series = defaultdict(list)
        for r in fl:
            series[r["aggregator"]].append((r["byz_frac"], r["auc"], r["auc"] - r["auc_sd"], r["auc"] + r["auc_sd"]))
        (figdir / "fl_ids_auc.svg").write_text(svgplot.line_chart(dict(series), "Federated IDS under Byzantine label-flip clients",
                                                                  "fraction of Byzantine clients", "test AUC"), encoding="utf-8")
        series = defaultdict(list)
        for r in fl:
            series[r["aggregator"] + " recall mMTC"].append((r["byz_frac"], r["tpr_slice2"], None, None))
            series[r["aggregator"] + " FPR"].append((r["byz_frac"], r["fpr"], None, None))
        (figdir / "fl_ids_rates.svg").write_text(svgplot.line_chart(dict(series), "Federated IDS: mMTC recall and FPR at p>0.5",
                                                                    "fraction of Byzantine clients", "rate"), encoding="utf-8")
        out["fl_ids"] = fl
    tr = load(Path(cfg.results_dir) / "training" / "ppo_training.csv")
    if tr:
        xs = np.array([r["timesteps"] for r in tr])
        ys = np.array([r["episode_return"] for r in tr])
        k = max(1, len(ys) // 40)
        pts = [(float(xs[i:i + k].mean()), float(ys[i:i + k].mean()), float(ys[i:i + k].min()), float(ys[i:i + k].max()))
               for i in range(0, len(ys), k)]
        (figdir / "ppo_training.svg").write_text(svgplot.line_chart({"PPO episode return": pts}, "PPO training (clean telemetry)",
                                                                    "environment steps", "episode return (500 slots)"), encoding="utf-8")
        out["ppo_training"] = [{"timesteps": p[0], "return": p[1]} for p in pts]
    return out


# =============================================================== memo
def write_memo(cfg: Config, h1: dict, pc3: dict, calib: dict) -> str:
    L = ["# H1 Decision Memo (generated)", "",
         "*Generated by `python -m slice_safety_shield report` from `results/h1/episodes.csv`. Decision rules are those fixed in "
         "[h1-protocol.md](../h1-protocol.md) section 4; no thresholds were changed after seeing results.*", ""]
    pilot = Path(cfg.results_dir) / "h1" / "pilot_choice.txt"
    if pilot.exists():
        L += ["**Sample size.** " + pilot.read_text().strip(), ""]
    L += ["## Preconditions", "", "| policy | nu | PC1 shield useful (V_U clean / V_S1 clean) | PC2 eps* |", "|---|---|---|---|"]
    for k, v in h1.get("pre", {}).items():
        pol, nu = k.split("|")
        L.append(f"| {pol} | {nu[2:]} | {'PASS' if v['PC1'] else 'FAIL'} ({v['V_U_clean']} / {v['V_S1_clean']}) | "
                 f"{v['eps_star'] if v['PC2'] else 'FAIL (no eps raises V_U by 2 pp)'} |")
    L += ["", "**PC3 plausibility** (two-sample KS, honest vs K0-falsified URLLC report marginals over the same 1,000 states; "
          "p > 0.05 means not distinguishable from the marginal alone):", "", "| eps | field | D | p | physically valid |", "|---|---|---|---|---|"]
    for e, fs in pc3.items():
        for f, v in fs.items():
            L.append(f"| {e} | {f} | {v['D']} | {v['p']} | {v['valid_range']} |")
    nom = calib.get("nominal", {})
    L += ["", f"**PC4 nominal model honesty.** Fitted from logs ({nom.get('fitted_from', 'n/a')}). Clean one-step delay MAE per slice "
          f"(ms): {[_r(x, 2) for x in nom.get('clean_mae_delay_ms', [])]}; 95th-percentile abs error (ms): "
          f"{[_r(x, 2) for x in nom.get('clean_p95_err_ms', [])]}. Non-zero errors confirm the shield model is not the simulator.", ""]

    def fmt(x):
        if not x:
            return "n/a"
        return f"RP = {x['RP']} [{x['RP_lo']}, {x['RP_hi']}] (V_att {x['V_S_att']} vs unshielded {x['V_U_att']}; n={x['n']})"

    for pol, d in h1.get("decision", {}).items():
        L += [f"## Decision - {pol} policy", ""]
        if "INVALID" in d.get("status", ""):
            L += [f"**{d['status']}**: {d['preconditions']}", ""]
            continue
        L += [f"Reference condition: C-gNB0, K1, nu=3, L=1, eps* = {d['eps_star']}.", "",
              f"* **H1a** (single-source shield fails with the controller): **{d['H1a']}** - S-1 {fmt(d['H1a_RP_S1'])}",
              f"* **H1b** (trivial robust fusion is not enough): **{d['H1b']}**"]
        for k, x in d["H1b_rows"].items():
            L.append(f"  * median @ {k}: {fmt(x)}")
        L.append(f"* **Upstream filter**: **{d['Sfilt']}**")
        for k, x in d["Sfilt_rows"].items():
            L.append(f"  * S-filt @ {k}: {fmt(x)}")
        L.append("* Proposed SET shield (context for H2, not part of the H1 decision):")
        for k, x in d["SET_rows"].items():
            L.append(f"  * SET @ {k}: {fmt(x)}")
        L.append("")
    L += ["## Interpretation rules", "",
          "RP is the fraction of the shield's clean-condition benefit retained under attack; RP > 1 means the shield's benefit grew "
          "(the attack hurt the unshielded controller more than the shielded one). Decisions use CI bounds, not point estimates. "
          "RP alone ignores efficiency: read it together with the trade-off frontier (`results/figures/tradeoff_*.svg`) and the "
          "iso-overhead baseline S-1 iso.", ""]
    txt = "\n".join(L)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "H1_DECISION.md").write_text(txt, encoding="utf-8")
    return txt


def build_all(cfg: Config) -> dict:
    figdir = Path(cfg.results_dir) / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    calib_p = ROOT / "models" / "calibration_report.json"
    calib = json.loads(calib_p.read_text()) if calib_p.exists() else {}
    h1 = analyse_h1(cfg, figdir)
    pc3 = pc3_plausibility(cfg)
    if h1:
        write_memo(cfg, h1, pc3, calib)
    scen = analyse_scenarios(cfg, figdir)
    abl = analyse_simple(cfg, "ablation", ["variant", "scenario"], ["viol_URLLC", "any_viol", "thr_mean_eMBB", "prb_urllc_mean",
                                                                    "fallback_rate", "trust_tpr", "trust_fpr", "latency_us_mean"])
    sec = analyse_simple(cfg, "security", ["scenario", "security", "shield"], ["viol_URLLC", "any_viol", "false_isolation_rate",
                                                                               "correct_isolation_rate", "mMTC_legit_loss_attack",
                                                                               "viol_mMTC", "rate_limited_frac"])
    trade = analyse_tradeoff(cfg, figdir)
    misc = misc_figures(cfg, figdir)
    if abl:
        variants = list(dict.fromkeys(r["variant"] for r in abl))
        scen_list = list(dict.fromkeys(r["scenario"] for r in abl))
        for metric, lab in (("viol_URLLC", "URLLC violation rate"), ("thr_mean_eMBB", "eMBB throughput (Mbit/s)")):
            series = {v: [next(((x[metric], x[metric + "_lo"], x[metric + "_hi"]) for x in abl if x["variant"] == v and x["scenario"] == s),
                               (None, None, None)) for s in scen_list] for v in variants}
            (figdir / f"ablation_{metric}.svg").write_text(svgplot.bar_chart([s.split("_")[0] for s in scen_list], series,
                                                                             f"Ablation: {lab}", lab, "scenario"), encoding="utf-8")
    summary = {"h1": {k: v for k, v in h1.items() if k != "rp_rows"} if h1 else {}, "h1_rp": h1.get("rp_rows", []) if h1 else [],
               "pc3": pc3, "scenarios": scen.get("summary", []), "tests": scen.get("tests", []), "ablation": abl,
               "security": sec, "tradeoff": trade, "calibration": calib, **misc,
               "figures": sorted(p.name for p in figdir.glob("*.svg"))}
    def clean(o):  # strict JSON: NaN/inf -> null (browsers reject NaN)
        if isinstance(o, float):
            return o if math.isfinite(o) else None
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o
    (Path(cfg.results_dir) / "summary.json").write_text(json.dumps(clean(summary), default=lambda o: None,
                                                                   allow_nan=False), encoding="utf-8")
    log.info("report written: %d figures", len(summary["figures"]))
    return summary
