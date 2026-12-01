# 5G Slicing Safety Shield

*A trust-conditioned, set-valued safety shield for AI-driven 5G network slicing (research prototype).*

A research prototype. An AI slicing controller (a heuristic or PPO policy) proposes PRB allocations for URLLC, eMBB and mMTC slices. A **runtime safety shield** checks each proposal against slice SLAs, and approves or corrects it, *before* it reaches the network.

What is studied here is the shield's own input. Conventional shields judge safety from **one estimated network state**, and a compromised gNB can falsify exactly that estimate. The proposed shield instead does the following:
- keeps a **set of plausible states** consistent with several independent evidence sources (gNB KPM, core/UPF counters, neighbour cells, IDS, fault predictor), assuming at most `b` of them are compromised;
- approves an action only if it is safe for **every** state in that set;
- falls back to a conservative allocation when the evidence conflicts or runs out.

> **Honesty notes.**
> - The network is an **abstract fluid simulator, not a validated 5G NR implementation.** See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the 5G-LENA integration path.
> - The approach adapts secure state estimation (sparse-attack voting) and runtime shielding to slicing. It is **not claimed to be the first** of its kind; [research-gap-validation.md](research-gap-validation.md) explains how it differs from KPM-poisoning detectors, robust estimation and safe RL.
> - All reported numbers come from the code in this repository. The final results, including the negative ones, are in [docs/REPORT.md](docs/REPORT.md).

## Quick start (Windows / Linux / macOS, CPU only)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
```

The trained and fitted artefacts are already in `models/`, and the experiment results are in `results/`. To open the dashboard:

```powershell
.venv\Scripts\python -m slice_safety_shield serve --port 8000
```

Then browse to <http://127.0.0.1:8000>. On Linux/macOS use `.venv/bin/python`.

## Reproducing everything from scratch

| Step | Command | Time on the build machine (16 logical CPUs) |
|---|---|---|
| 1. Calibrate (nominal model, IDS central + federated, fault predictor, KPM filter, iso factor) | `python -m slice_safety_shield calibrate` | about 4 min |
| 2. Train PPO (400k steps, CPU) | `python -m slice_safety_shield train-ppo --timesteps 400000` | about 6 min |
| 3. Refit the upstream filter on deployed-policy logs (needs PPO) | `python -m slice_safety_shield fit-filter` | about 1 min |
| 4. All experiments + statistics + figures + H1 memo | `python -m slice_safety_shield all --workers 13` | see [docs/REPORT.md](docs/REPORT.md) |
| 5. Tests | `python -m pytest` | about 3 min |

Add `--quick` to step 4 for a small smoke grid. Each experiment can also be run on its own: `h1`, `scenarios`, `ablation`, `security`, `tradeoff`, `report`. Configuration overrides go through `--config configs/<file>.yaml`.

All randomness is seeded:
- calibration: seeds 900–952
- evaluation: seeds 0–19
- PPO: seed 0

## Repository map

| Path | Contents |
|---|---|
| `slice_safety_shield/sim` | fluid multi-slice cell simulator with faults and attack traffic |
| `slice_safety_shield/telemetry` | evidence sources grouped into compromise classes |
| `slice_safety_shield/attacks` | KPM falsification (oblivious / greedy / stealthy), IDS poisoning, wrong predictions, sensor faults, delays, outages, compromised sources, DDoS, capacity failures |
| `slice_safety_shield/estimation` | trust-conditioned set estimator (the core contribution), point estimators, KPM-poisoning filter, nominal model |
| `slice_safety_shield/shield` | shared safety interface: no shield, point shields, set shield, projection, fallback, explanations |
| `slice_safety_shield/policies` | heuristic and PPO policies, Gymnasium environment |
| `slice_safety_shield/security` | IDS (central and federated with Byzantine clients), security orchestrator |
| `slice_safety_shield/prediction` | fault predictor |
| `slice_safety_shield/runner` | controller loop, scenarios, experiments, calibration, statistics, SVG plots, report |
| `slice_safety_shield/api` | FastAPI backend and live comparison session |
| `dashboard/` | web dashboard (vanilla JS + Chart.js) |
| `models/` | checkpoints and fitted parameters |
| `results/` | episode CSVs, summaries, `figures/*.svg`, `summary.json` |
| `docs/` | [FORMULATION](docs/FORMULATION.md), [ARCHITECTURE](docs/ARCHITECTURE.md), [METHODOLOGY](docs/METHODOLOGY.md), [H1_DECISION](docs/H1_DECISION.md), [REPORT](docs/REPORT.md) |

## API

All endpoints are documented in `slice_safety_shield/api/server.py`, and interactive OpenAPI docs are at `/docs`:
- `POST /api/live/reset`, `play`, `pause`, `step`, `load`, `attack`, `attack/{id}/stop`, `attacks/stop_all`, `failure`
- `GET /api/live/state`
- `GET /api/results/summary`, `figure/{name}`, `csv/{experiment}`, `memo`

## Build-machine note

On the build machine, Windows Application Control blocked the native DLLs of scipy, pandas and matplotlib. The project therefore implements its own statistics (bootstrap, Wilcoxon, Holm, KS) and SVG plotting on numpy, and does not need those packages.
