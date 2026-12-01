"""Command-line entry point.

  python -m slice_safety_shield calibrate            fit nominal model, KPM filter, IDS (central+federated), fault predictor, iso factor
  python -m slice_safety_shield train-ppo            train the PPO slicing policy (CPU)
  python -m slice_safety_shield fit-filter           refit the upstream KPM filter on deployed-policy logs (after train-ppo)
  python -m slice_safety_shield h1 [--seeds N]       H1 kill-test grid (h1-protocol.md)
  python -m slice_safety_shield scenarios            scenario suite S0-S10 x all controllers
  python -m slice_safety_shield ablation             component ablations of the set-valued shield
  python -m slice_safety_shield security             security-orchestration comparison (IDS-only vs corroborated)
  python -m slice_safety_shield tradeoff             safety/efficiency trade-off sweep over kappa and b
  python -m slice_safety_shield report               regenerate statistics, figures and the H1 decision memo
  python -m slice_safety_shield all                  everything above, in order
  python -m slice_safety_shield serve [--port 8000]  dashboard + API
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import load_config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="slice_safety_shield")
    ap.add_argument("command")
    ap.add_argument("--config", default=None)
    ap.add_argument("--seeds", type=int, default=None)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--timesteps", type=int, default=300_000)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--quick", action="store_true", help="small grid for smoke testing")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cfg = load_config(a.config)
    cmd = a.command
    if cmd == "calibrate":
        from .runner.calibrate import run_calibration
        run_calibration(cfg)
    elif cmd == "fit-filter":
        import json
        from .runner import artifacts
        from .runner.calibrate import fit_kpm_filter
        _, info = fit_kpm_filter(cfg)
        p = Path(artifacts.MODEL_DIR) / "calibration_report.json"
        rep = json.loads(p.read_text()) if p.exists() else {}
        rep["kpm_filter"] = info
        p.write_text(json.dumps(rep, indent=2, default=float))
        logging.info("KPM filter refit: %s", info)
    elif cmd == "train-ppo":
        from .policies.rl_env import train_ppo
        from .runner import artifacts
        Path(artifacts.MODEL_DIR).mkdir(exist_ok=True)
        Path(cfg.results_dir, "training").mkdir(parents=True, exist_ok=True)
        train_ppo(cfg, str(Path(artifacts.MODEL_DIR) / "ppo_slicing"), a.timesteps, 0,
                  str(Path(cfg.results_dir, "training", "ppo_training.csv")))
    elif cmd in ("h1", "scenarios", "ablation", "security", "tradeoff", "report", "all"):
        from .runner import experiments as ex
        kw = {"seeds": a.seeds, "workers": a.workers, "quick": a.quick}
        if cmd in ("h1", "all"):
            ex.run_h1(cfg, **kw)
        if cmd in ("scenarios", "all"):
            ex.run_scenarios(cfg, **kw)
        if cmd in ("ablation", "all"):
            ex.run_ablation(cfg, **kw)
        if cmd in ("security", "all"):
            ex.run_security(cfg, **kw)
        if cmd in ("tradeoff", "all"):
            ex.run_tradeoff(cfg, **kw)
        from .runner import report
        report.build_all(cfg)
    elif cmd == "serve":
        import uvicorn
        uvicorn.run("slice_safety_shield.api.server:app", host="127.0.0.1", port=a.port, log_level="info")
    else:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
