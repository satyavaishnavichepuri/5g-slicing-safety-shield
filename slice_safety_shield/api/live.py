"""Live interactive session for the dashboard.

Runs several controllers in lock-step on the SAME seed (identical exogenous
traffic, faults and injected attacks), one per compared configuration.  The
'primary' controller is shown in full detail; the others are summarised for
side-by-side comparison.  Every value served comes from the simulation.
"""
from __future__ import annotations

import threading
import time
from collections import deque

import numpy as np

from ..attacks.attacks import (CapacityFault, CompromisedSource, DDoS, IDSPoison, KPMFalsification, MissingSource,
                               PredictionAttack, SensorFault, TelemetryDelay)
from ..config import Config, EMBB, MMTC, URLLC
from ..runner.controller import Controller, RunSpec, SHIELD_MODES
from ..runner.episode import slot_summary

FOREVER = 10 ** 9

ATTACK_TYPES = {
    "kpm_falsification": "Falsify gNB-0 KPIs (hide URLLC congestion)",
    "kpm_stealthy": "Stealthy KPI manipulation (K2, inside noise bands)",
    "core_falsification": "Falsify core (UPF) counters",
    "ids_false_alerts": "False IDS alerts on mMTC",
    "ids_suppress": "Suppress IDS alerts",
    "pred_false_alarm": "False fault predictions",
    "pred_suppress": "Suppress fault predictions",
    "core_delay": "Delay core telemetry (+3 slots)",
    "nb_stuck": "Neighbour sensor stuck-at (benign fault)",
    "core_drift": "Core counter drift (benign fault)",
    "nb_compromised": "Compromised neighbour source",
    "core_missing": "Core telemetry outage",
    "ddos_mmtc": "DDoS traffic on mMTC slice",
}


def make_attack(kind: str, start: int, end: int, eps: float, kappa: float):
    w = [(start, end)]
    return {
        "kpm_falsification": lambda: KPMFalsification(windows=w, level="K1", eps=eps),
        "kpm_stealthy": lambda: KPMFalsification(windows=w, level="K2", eps=eps, kappa=kappa),
        "core_falsification": lambda: KPMFalsification(windows=w, level="K1", eps=eps, cls="core"),
        "ids_false_alerts": lambda: IDSPoison(windows=w, mode="false_alerts", slice_idx=MMTC),
        "ids_suppress": lambda: IDSPoison(windows=w, mode="suppress"),
        "pred_false_alarm": lambda: PredictionAttack(windows=w, mode="false_alarm"),
        "pred_suppress": lambda: PredictionAttack(windows=w, mode="suppress"),
        "core_delay": lambda: TelemetryDelay(windows=w, cls="core", extra=3),
        "nb_stuck": lambda: SensorFault(windows=w, cls="nb", mode="stuck"),
        "core_drift": lambda: SensorFault(windows=w, cls="core", mode="drift"),
        "nb_compromised": lambda: CompromisedSource(windows=w, cls="nb"),
        "core_missing": lambda: MissingSource(windows=w, cls="core"),
        "ddos_mmtc": lambda: DDoS(windows=w, slice_idx=MMTC, rate_mbps=9.0, extra_devices=4000),
    }[kind]()


class LiveSession:
    def __init__(self):
        self.lock = threading.RLock()
        self.running = False
        self.speed = 8.0          # slots per second
        self.thread = None
        self.reset()

    # ---------------------------------------------------------------- control
    def reset(self, primary: str = "SET", compare: list | None = None, policy: str = "heuristic", seed: int = 1,
              security: str = "corroborated", load: float = 1.0, nb_enabled: bool = True):
        with self.lock:
            self.cfg = Config()
            self.cfg.episode_len = FOREVER
            self.cfg.sim.load_multiplier = load
            self.cfg.telemetry.nb_enabled = nb_enabled
            self.cfg.sim.fault_rate = 0.0       # failures are triggered interactively in the live demo
            self.primary = primary
            modes = [primary] + [m for m in (compare or ["U", "S1", "Smed", "O2"]) if m != primary]
            self.modes = modes
            self.policy, self.seed, self.security = policy, seed, security
            self.ctls = {m: Controller(self.cfg, RunSpec(shield=m, policy=policy, seed=seed, security=security,
                                                         monitor=(m == primary)), []) for m in modes}
            self.history = deque(maxlen=600)
            self.comp_hist = {m: deque(maxlen=600) for m in modes}
            self.active = {}     # attack id -> info
            self.events = deque(maxlen=200)
            self.next_id = 1
            self.t = 0
            self.decisions = deque(maxlen=80)

    def set_load(self, load: float):
        with self.lock:
            for c in self.ctls.values():
                c.sim.sc.load_multiplier = float(load)
                c.cfg.sim.load_multiplier = float(load)
            self._event(f"traffic load multiplier set to {load:.2f}")

    def start_attack(self, kind: str, duration: int | None = None, eps: float = 8.0) -> int:
        with self.lock:
            start = self.t + 1
            end = start + duration if duration else FOREVER
            aid = self.next_id
            self.next_id += 1
            objs = []
            for c in self.ctls.values():
                a = make_attack(kind, start, end, eps, self.cfg.estimator.kappa)
                a.setup(c.sim)
                c.attacks.attacks.append(a)
                objs.append(a)
            self.active[aid] = {"id": aid, "kind": kind, "label": ATTACK_TYPES[kind], "start": start, "end": end,
                                "eps": eps, "objs": objs}
            self._event(f"attack started: {ATTACK_TYPES[kind]} (eps={eps})")
            return aid

    def stop_attack(self, aid: int):
        with self.lock:
            info = self.active.pop(aid, None)
            if not info:
                return
            for a in info["objs"]:
                a.windows = [(s, min(e, self.t + 1)) for s, e in a.windows]
            for c in self.ctls.values():   # end in-band traffic attacks too
                for ta in c.sim.traffic_attacks:
                    if ta.start == info["start"]:
                        ta.end = min(ta.end, self.t + 1)
            self._event(f"attack stopped: {info['label']}")

    def stop_all(self):
        for aid in list(self.active):
            self.stop_attack(aid)

    def trigger_failure(self, severity: float = 0.5, duration: int = 80, announced: bool = True):
        with self.lock:
            for c in self.ctls.values():
                c.sim.inject_fault(self.t + 12, duration, severity, announced, lead=10)
            self._event(f"capacity failure scheduled in 12 slots: {int(severity * 100)}% PRBs lost for {duration} slots"
                        f" ({'with' if announced else 'without'} precursor)")

    def _event(self, msg):
        self.events.appendleft({"t": self.t, "msg": msg})

    # ------------------------------------------------------------------- step
    def step(self, n: int = 1):
        with self.lock:
            for _ in range(n):
                for m, c in self.ctls.items():
                    rec = c.step()
                    tr = rec["truth"]
                    self.comp_hist[m].append({"t": int(tr.t), "viol": tr.violation.astype(int).tolist(),
                                              "thr": tr.throughput.round(2).tolist(),
                                              "prbU": round(float(tr.prbs[URLLC]), 2),
                                              "status": rec["status"]})
                    if m == self.primary:
                        s = slot_summary(self.cfg, rec)
                        self.history.append(s)
                        if rec["status"] in ("projected", "fallback"):
                            self.decisions.appendleft({"t": s["t"], "status": rec["status"],
                                                       "reason": rec["decision"].reason,
                                                       "proposed": s["proposed"], "final": s["final"]})
                self.t += 1
                for aid, info in list(self.active.items()):
                    if info["end"] <= self.t:
                        self.active.pop(aid)
                        self._event(f"attack ended: {info['label']}")

    def _loop(self):
        while self.running:
            t0 = time.time()
            self.step(1)
            time.sleep(max(0.0, 1.0 / self.speed - (time.time() - t0)))

    def play(self, speed: float | None = None):
        if speed:
            self.speed = float(np.clip(speed, 1, 60))
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def pause(self):
        self.running = False

    # ------------------------------------------------------------------ views
    def state(self, last: int = 120) -> dict:
        with self.lock:
            hist = list(self.history)[-last:]
            comp = {}
            for m, h in self.comp_hist.items():
                hh = list(h)[-200:]
                if not hh:
                    continue
                v = np.array([x["viol"] for x in hh])
                comp[m] = {"label": SHIELD_MODES[m], "n": len(hh), "viol_URLLC": round(float(v[:, 0].mean()), 4),
                           "viol_eMBB": round(float(v[:, 1].mean()), 4), "viol_mMTC": round(float(v[:, 2].mean()), 4),
                           "any_viol": round(float(v.any(axis=1).mean()), 4),
                           "thr_eMBB": round(float(np.mean([x["thr"][1] for x in hh])), 2),
                           "prbU": round(float(np.mean([x["prbU"] for x in hh])), 2),
                           "fallback_rate": round(float(np.mean([x["status"] == "fallback" for x in hh])), 3),
                           "series_viol_URLLC": [int(x["viol"][0]) for x in hh[-120:]]}
            agg = {}
            ph = list(self.history)[-200:]
            if ph:
                for nm in ("URLLC", "eMBB", "mMTC"):
                    agg[nm] = {"sla_compliance": round(1 - float(np.mean([x["slices"][nm]["violation"] for x in ph])), 4),
                               "mean_delay_ms": round(float(np.mean([x["slices"][nm]["delay_ms"] for x in ph])), 2),
                               "mean_thr": round(float(np.mean([x["slices"][nm]["throughput_mbps"] for x in ph])), 2),
                               "mean_loss": round(float(np.mean([x["slices"][nm]["loss"] for x in ph])), 5)}
                agg["fallback_activations"] = int(sum(1 for a, b in zip(ph, ph[1:]) if b["fallback"] and not a["fallback"]))
                agg["rejected_actions"] = int(sum(1 for x in ph if x["status"] in ("projected", "fallback")))
                agg["mean_latency_us"] = round(float(np.mean([x["latency_us"] for x in ph])), 1)
                agg["modified_actions"] = int(sum(1 for x in ph if any(abs(x["final"][k] - x["proposed"][k]) > 1e-3 for k in x["final"])))
                agg["window"] = len(ph)
            return {"t": self.t, "running": self.running, "speed": self.speed, "primary": self.primary,
                    "policy": self.policy, "seed": self.seed, "security": self.security, "modes": self.modes,
                    "load": self.cfg.sim.load_multiplier, "nb_enabled": self.cfg.telemetry.nb_enabled,
                    "history": hist, "compare": comp, "aggregate": agg,
                    "active_attacks": [{k: v for k, v in a.items() if k != "objs"} for a in self.active.values()],
                    "events": list(self.events)[:30], "decisions": list(self.decisions)[:30]}
