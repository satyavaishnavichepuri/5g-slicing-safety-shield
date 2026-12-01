"""FastAPI backend: live simulation control + persisted experiment results.

Endpoints (all JSON unless noted)
  GET  /api/health
  GET  /api/meta                       slices, shield modes, policies, attack types, scenarios
  POST /api/live/reset                 {primary, compare[], policy, seed, security, load, nb_enabled}
  POST /api/live/play                  {speed}
  POST /api/live/pause
  POST /api/live/step                  {n}
  POST /api/live/load                  {load}
  POST /api/live/attack                {kind, duration?, eps?}  -> {id}
  POST /api/live/attack/{id}/stop
  POST /api/live/attacks/stop_all
  POST /api/live/failure               {severity, duration, announced}
  GET  /api/live/state?last=120
  GET  /api/results/summary            results/summary.json (computed by `python -m slice_safety_shield report`)
  GET  /api/results/figure/{name}      SVG figure
  GET  /api/results/csv/{experiment}   raw episode CSV (download)
  GET  /api/results/memo               docs/H1_DECISION.md (markdown text)
Static dashboard served at /.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..config import Config
from ..runner import artifacts
from ..runner.controller import SHIELD_MODES
from ..runner.scenarios import SCENARIOS
from .live import ATTACK_TYPES, LiveSession

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
log = logging.getLogger("slice_safety_shield.api")

app = FastAPI(title="Trust-conditioned set-valued shield", version="0.1.0")
live = LiveSession()


class ResetReq(BaseModel):
    primary: str = "SET"
    compare: list[str] = Field(default_factory=lambda: ["U", "S1", "Smed", "O2"])
    policy: str = "heuristic"
    seed: int = 1
    security: str = "corroborated"
    load: float = 1.0
    nb_enabled: bool = True


class PlayReq(BaseModel):
    speed: float | None = None


class StepReq(BaseModel):
    n: int = 1


class LoadReq(BaseModel):
    load: float


class AttackReq(BaseModel):
    kind: str
    duration: int | None = None
    eps: float = 8.0


class FailureReq(BaseModel):
    severity: float = 0.5
    duration: int = 80
    announced: bool = True


@app.get("/api/health")
def health():
    return {"ok": True, "ppo_available": artifacts.ppo_path() is not None,
            "models": sorted(p.name for p in Path(artifacts.MODEL_DIR).glob("*"))}


@app.get("/api/meta")
def meta():
    cfg = Config()
    return {"slices": [s.__dict__ for s in cfg.slices], "shield_modes": SHIELD_MODES,
            "policies": ["heuristic"] + (["ppo"] if artifacts.ppo_path() else []),
            "attack_types": ATTACK_TYPES, "scenarios": SCENARIOS,
            "security_modes": ["none", "ids_only", "corroborated"]}


@app.post("/api/live/reset")
def live_reset(req: ResetReq):
    if req.primary not in SHIELD_MODES or any(m not in SHIELD_MODES for m in req.compare):
        raise HTTPException(400, "unknown shield mode")
    if req.policy == "ppo" and artifacts.ppo_path() is None:
        raise HTTPException(400, "PPO checkpoint not trained yet")
    was = live.running
    live.pause()
    try:
        live.reset(req.primary, req.compare, req.policy, req.seed, req.security, req.load, req.nb_enabled)
    except FileNotFoundError as e:
        raise HTTPException(400, str(e))
    if was:
        live.play()
    return {"ok": True}


@app.post("/api/live/play")
def live_play(req: PlayReq):
    live.play(req.speed)
    return {"ok": True, "speed": live.speed}


@app.post("/api/live/pause")
def live_pause():
    live.pause()
    return {"ok": True}


@app.post("/api/live/step")
def live_step(req: StepReq):
    live.step(max(1, min(req.n, 500)))
    return {"ok": True, "t": live.t}


@app.post("/api/live/load")
def live_load(req: LoadReq):
    if not 0.2 <= req.load <= 2.0:
        raise HTTPException(400, "load must be in [0.2, 2.0]")
    live.set_load(req.load)
    return {"ok": True}


@app.post("/api/live/attack")
def live_attack(req: AttackReq):
    if req.kind not in ATTACK_TYPES:
        raise HTTPException(400, f"unknown attack kind {req.kind}")
    return {"id": live.start_attack(req.kind, req.duration, req.eps)}


@app.post("/api/live/attack/{aid}/stop")
def live_attack_stop(aid: int):
    live.stop_attack(aid)
    return {"ok": True}


@app.post("/api/live/attacks/stop_all")
def live_stop_all():
    live.stop_all()
    return {"ok": True}


@app.post("/api/live/failure")
def live_failure(req: FailureReq):
    if not 0.05 <= req.severity <= 0.9:
        raise HTTPException(400, "severity must be in [0.05, 0.9]")
    live.trigger_failure(req.severity, req.duration, req.announced)
    return {"ok": True}


@app.get("/api/live/state")
def live_state(last: int = 120):
    return JSONResponse(live.state(max(1, min(last, 600))))


@app.get("/api/results/summary")
def results_summary():
    p = RESULTS / "summary.json"
    if not p.exists():
        raise HTTPException(404, "no results yet: run `python -m slice_safety_shield all`")
    return Response(p.read_text(encoding="utf-8"), media_type="application/json")


@app.get("/api/results/figure/{name}")
def results_figure(name: str):
    p = (RESULTS / "figures" / name).resolve()
    if p.parent != (RESULTS / "figures").resolve() or not p.exists() or p.suffix != ".svg":
        raise HTTPException(404, "figure not found")
    return FileResponse(p, media_type="image/svg+xml")


@app.get("/api/results/csv/{experiment}")
def results_csv(experiment: str):
    if experiment not in ("h1", "scenarios", "ablation", "security", "tradeoff"):
        raise HTTPException(404, "unknown experiment")
    p = RESULTS / experiment / "episodes.csv"
    if not p.exists():
        raise HTTPException(404, "not run yet")
    return FileResponse(p, media_type="text/csv", filename=f"{experiment}_episodes.csv")


@app.get("/api/results/memo")
def results_memo():
    p = ROOT / "docs" / "H1_DECISION.md"
    if not p.exists():
        raise HTTPException(404, "memo not generated yet")
    return PlainTextResponse(p.read_text(encoding="utf-8"))


app.mount("/", StaticFiles(directory=str(ROOT / "dashboard"), html=True), name="dashboard")
