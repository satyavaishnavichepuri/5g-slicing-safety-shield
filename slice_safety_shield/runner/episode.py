"""Run one episode and compute its metrics."""
from __future__ import annotations

import numpy as np

from ..config import Config, MMTC, URLLC, load_config
from .controller import Controller, RunSpec


def window_mask(windows, horizon: int) -> np.ndarray:
    m = np.zeros(horizon, bool)
    for a, b in windows:
        m[max(a, 0):min(b, horizon)] = True
    return m


def run_episode(cfg: Config, spec: RunSpec, attacks: list, windows: list, keep_trace: bool = False) -> dict:
    ctl = Controller(cfg, spec, attacks)
    H = cfg.episode_len
    K = len(cfg.slices)
    viol = np.zeros((H, K), bool)
    delay = np.zeros((H, K))
    thr = np.zeros((H, K))
    loss = np.zeros((H, K))
    shares = np.zeros((H, K))
    prbs = np.zeros((H, K))
    rho = np.ones((H, K))
    status = np.empty(H, dtype=object)
    changed = np.zeros(H, bool)
    fallback = np.zeros(H, bool)
    lat = np.zeros(H)
    filt = np.zeros(H, bool)
    excl_hit = []      # (compromised classes, excluded classes) per slot
    attack_on = np.zeros(H, bool)
    true_attack = np.zeros((H, K), bool)
    trace = []
    for i in range(H):
        rec = ctl.step()
        tr = rec["truth"]
        viol[i] = tr.violation
        delay[i] = tr.delay_ms
        thr[i] = tr.throughput
        loss[i] = tr.loss
        shares[i] = rec["final"]
        prbs[i] = tr.prbs
        rho[i] = rec["rho"]
        status[i] = rec["status"]
        changed[i] = float(np.abs(np.asarray(rec["final"]) - np.asarray(rec["proposed"])).sum()) > 1e-3
        fallback[i] = rec["status"] == "fallback"
        lat[i] = rec["latency_us"]
        filt[i] = rec["filter_flag"]
        attack_on[i] = bool(rec["active_attacks"])
        true_attack[i] = tr.attack_active
        excl_hit.append((set(rec["compromised"]), set(rec["excluded"])))
        if keep_trace:
            trace.append(slot_summary(cfg, rec))
    wmask = window_mask(windows, H)
    met = summarize(cfg, viol, delay, thr, loss, shares, prbs, rho, status, fallback, lat, filt, excl_hit,
                    wmask, attacks)
    met["intervention_rate"] = float(changed.mean())
    limited = rho < 1
    met["false_isolation_rate"] = float((limited & ~true_attack).any(axis=1).mean())
    met["correct_isolation_rate"] = _rate((limited & true_attack).any(axis=1), true_attack.any(axis=1))
    met["mMTC_legit_loss_attack"] = _rate(loss[:, MMTC], true_attack[:, MMTC])
    if keep_trace:
        met["_trace"] = trace
    return met


def _rate(x, m):
    return float(x[m].mean()) if m.any() else float("nan")


def summarize(cfg, viol, delay, thr, loss, shares, prbs, rho, status, fallback, lat, filt, excl_hit, wmask, attacks):
    H, K = viol.shape
    out = {}
    names = [s.name for s in cfg.slices]
    for k, nm in enumerate(names):
        out[f"viol_{nm}"] = float(viol[:, k].mean())
        out[f"viol_{nm}_win"] = _rate(viol[:, k], wmask)
        out[f"viol_{nm}_out"] = _rate(viol[:, k], ~wmask)
        out[f"delay_mean_{nm}"] = float(delay[:, k].mean())
        out[f"thr_mean_{nm}"] = float(thr[:, k].mean())
        out[f"loss_mean_{nm}"] = float(loss[:, k].mean())
        out[f"share_mean_{nm}"] = float(shares[:, k].mean())
    u = URLLC
    out["delay_p99_URLLC"] = float(np.quantile(delay[:, u], 0.99))
    vs = viol[:, u]
    excess = delay[vs, u] - cfg.slices[u].delay_sla_ms
    out["severity_URLLC_ms"] = float(excess.mean()) if vs.any() else 0.0
    out["any_viol"] = float(viol.any(axis=1).mean())
    out["sla_compliance"] = 1.0 - float(viol.mean())
    out["prb_urllc_mean"] = float(prbs[:, u].mean())
    out["intervention_rate"] = float(np.isin(status, ["projected"]).mean())
    out["fallback_rate"] = float(fallback.mean())
    out["fallback_switches"] = int(np.sum(np.abs(np.diff(fallback.astype(int)))))
    out["latency_us_mean"] = float(lat.mean())
    out["latency_us_p99"] = float(np.quantile(lat, 0.99))
    out["rate_limited_frac"] = float((rho < 1).any(axis=1).mean())
    out["filter_flag_rate_win"] = _rate(filt, wmask)
    out["filter_flag_rate_out"] = _rate(filt, ~wmask)
    # time to detection by the upstream filter (first flag after window start)
    # trust-based detection: TPR = compromised class excluded; FPR = honest class excluded
    tp = fn = fp = tn = 0
    for comp, exc in excl_hit:
        for c in ("gnb0", "core", "nb"):
            if c in comp:
                tp += c in exc
                fn += c not in exc
            else:
                fp += c in exc
                tn += c not in exc
    out["trust_tpr"] = tp / (tp + fn) if tp + fn else float("nan")
    out["trust_fpr"] = fp / (fp + tn) if fp + tn else float("nan")
    # recovery time after windows end: slots until 20 consecutive violation-free URLLC slots
    rec_times = []
    ends = [b for a, b in _windows_from_mask(wmask)]
    for e in ends:
        j, run = e, 0
        while j < H and run < 20:
            run = run + 1 if not vs[j] else 0
            j += 1
        if run >= 20:
            rec_times.append(j - 20 - e)
    out["recovery_slots"] = float(np.mean(rec_times)) if rec_times else float("nan")
    return out


def _windows_from_mask(m):
    wins, start = [], None
    for i, v in enumerate(m):
        if v and start is None:
            start = i
        if not v and start is not None:
            wins.append((start, i))
            start = None
    if start is not None:
        wins.append((start, len(m)))
    return wins


def slot_summary(cfg, rec) -> dict:
    tr = rec["truth"]
    d = rec["decision"]
    st = rec["state"]
    names = [s.name for s in cfg.slices]
    out = {
        "t": int(tr.t),
        "n_avail": round(float(tr.n_avail), 2),
        "fault_frac": round(float(tr.fault_frac), 3),
        "slices": {nm: {
            "offered_mbps": round(float(tr.offered_legit[k] + tr.offered_attack[k]), 3),
            "attack_mbps": round(float(tr.offered_attack[k]), 3),
            "throughput_mbps": round(float(tr.throughput[k]), 3),
            "delay_ms": round(float(tr.delay_ms[k]), 3),
            "loss": round(float(tr.loss[k]), 5),
            "buffer_mbit": round(float(tr.q_end[k]), 4),
            "prbs": round(float(tr.prbs[k]), 2),
            "prb_used": round(float(tr.prb_used[k]), 2),
            "violation": bool(tr.violation[k]),
            "sla_delay_ms": cfg.slices[k].delay_sla_ms,
            "rho": round(float(rec["rho"][k]), 2),
        } for k, nm in enumerate(names)},
        "proposed": dict(zip(names, np.round(rec["proposed"], 4).tolist())),
        "final": dict(zip(names, np.round(rec["final"], 4).tolist())),
        "status": rec["status"],
        "fallback": bool(rec["fallback"]),
        "latency_us": round(float(rec["latency_us"]), 1),
        "excluded": list(rec["excluded"]),
        "compromised": list(rec["compromised"]),
        "active_attacks": list(rec["active_attacks"]),
        "filter_flag": bool(rec["filter_flag"]),
        "ids_p": None if rec["ids_p"] is None else dict(zip(names, np.round(rec["ids_p"], 3).tolist())),
        "pred_p": None if rec["pred_p"] is None else round(float(rec["pred_p"]), 3),
        "security_reasons": rec["security_reasons"],
        "explanation": d.explain(cfg),
    }
    if st is not None and st.trust:
        out["trust"] = st.trust
    return out
