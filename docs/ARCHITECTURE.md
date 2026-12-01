# Architecture

```
                         ┌──────────────────────────── slice_safety_shield (Python package) ─────────────────────────────┐
                         │                                                                                     │
  configs/*.yaml ──────► │ config.py  (all physical constants and assumptions)                                 │
                         │                                                                                     │
                         │ sim/network.py         NetworkSim: fluid multi-slice cell, faults, DDoS traffic     │
                         │        │ SlotTruth (ground truth, never read by defences)                           │
                         │        ▼                                                                            │
                         │ telemetry/sources.py   TelemetrySystem: reports per compromise class                │
                         │        │ {gnb0, core, nb, ids, pred}                                                │
                         │        ▼                                                                            │
                         │ attacks/attacks.py     AttackSuite: K0/K1/K2 falsification, IDS poison, prediction, │
                         │        │               sensor faults, delay, missing, compromised source, DDoS,     │
                         │        │               capacity faults                                              │
                         │        ▼                                                                            │
                         │ policies/policies.py   HeuristicPolicy | PPOPolicy (SB3)  ──► proposed shares       │
                         │ estimation/                                                                         │
                         │   state_set.py         SetEstimator (trust + voting + dynamics) | PointEstimator    │
                         │   kpm_filter.py        upstream KPM-poisoning autoencoder (baseline)                │
                         │   nominal.py           shield-side nominal model (fitted from logs)                 │
                         │ shield/shields.py      NoShield | PointShield | SetShield  ──► verified shares +    │
                         │        │               Decision (explanation)                                      │
                         │ security/orchestrator.py  rate limiting: none | ids_only | corroborated             │
                         │ security/ids.py        logistic IDS, federated training with Byzantine clients      │
                         │ prediction/fault_predictor.py                                                       │
                         │        ▼                                                                            │
                         │ runner/controller.py   Controller.step(): the single closed-loop code path          │
                         │ runner/episode.py      metrics per episode                                          │
                         │ runner/scenarios.py    S0..S10 scenario catalogue                                   │
                         │ runner/experiments.py  process-pool grids → results/<exp>/episodes.csv              │
                         │ runner/calibrate.py    fits nominal model, IDS, predictor, filter, iso factor      │
                         │ runner/stats.py        bootstrap, Wilcoxon, Holm, KS (numpy only)                   │
                         │ runner/report.py       summaries, SVG figures, H1 decision memo, summary.json       │
                         │ api/live.py            LiveSession: lock-step comparison controllers               │
                         │ api/server.py          FastAPI REST API + static dashboard                          │
                         └─────────────────────────────────────────────────────────────────────────────────────┘
  dashboard/  index.html + app.js + styles.css (vanilla JS, Chart.js 4.4.1 vendored)  ◄── /api/live/*, /api/results/*
  models/     fitted and trained artefacts (nominal.json, ppo_slicing.zip, kpm_filter.pt, ids_*.json, ...)
  results/    episode CSVs, summary CSVs, figures/*.svg, summary.json
  tests/      unit + integration tests (pytest)
```

## Design decisions

- **One closed-loop code path.** Batch experiments, the RL environment's telemetry and the live dashboard all go through `Controller.step()`. A number on the dashboard and a number in a CSV therefore come from the same code.
- **Separation of truth and evidence.** `SlotTruth` is used only by the simulator, the metrics and the oracle baseline. Defences receive only `Report`s. The `tampered` flag on reports exists for evaluation and is never read by any defence.
- **Fair baselines by construction.** Every shield shares the nominal model, conformal margin, growth bound, projection routine and fallback code (`BaseShield._decide`). They differ only in the `StateSet` they receive.
- **Paired design.** Attack windows, faults and traffic depend only on the seed. In the live dashboard, all compared controllers run in lock-step on the same seed and receive the same injected attacks.
- **Process-pool experiments.** Each job is a pure function of (config overrides, spec, scenario, seed), so the experiments are reproducible and can run in parallel.
- **No compiled scientific stack beyond numpy/torch.** On the build machine, Windows Application Control blocks the native DLLs of scipy, pandas and matplotlib. Statistics (`stats.py`) and plotting (`svgplot.py`) are therefore implemented on numpy and plain SVG. This also keeps the dependency list short.

## Pathway to ns-3 / 5G-LENA

The simulator is an **abstract fluid model, not a validated 5G NR implementation.** To swap it out:

1. Implement a `NetworkSim`-compatible adapter: `step(shares, rho) -> SlotTruth`, driven by ns3-gym / ns-3 AI (`ns3-ai` shared memory) with 5G-LENA's `NrHelper`. Each control period, read per-slice RLC buffer, PDCP throughput and delay from the 5G-LENA traces. Apply the shares through a slice-aware MAC scheduler (for example `NrMacSchedulerTdmaRR` with per-slice PRB quotas).
2. Keep `TelemetrySystem` unchanged, or produce `gnb0` reports from E2SM-KPM-like traces and `core` reports from the ns-3 EPC/5GC UPF application counters.
3. The estimator, shield, attacks and experiment runner need no changes.

Expected effort: ns-3 / 5G-LENA builds on Linux or WSL2, not natively on Windows. That is why the adapter was not built here.
