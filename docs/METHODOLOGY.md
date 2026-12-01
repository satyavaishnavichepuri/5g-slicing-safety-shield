# Research Methodology

## Question

Does a slicing safety layer that reasons over a **set of plausible states**, built from evidence sources trusted to different degrees under an explicit compromise budget $b$, keep URLLC SLAs when telemetry is corrupted? And at what efficiency cost, compared with:
- (a) the same safety layer fed a single estimate;
- (b) trivially robust fusion (median);
- (c) an upstream KPM-poisoning detector;
- (d) simply over-provisioning a single-estimate shield to the same URLLC budget?

Comparison (d) is the skeptic's key control. If the set shield is no better than an equally conservative point shield, its value is just over-provisioning.

## Experiments (all in [slice_safety_shield/runner/experiments.py](../slice_safety_shield/runner/experiments.py))

| Experiment | Design | Primary outcome |
|---|---|---|
| **H1** (kill test, [h1-protocol.md](../h1-protocol.md)) | 8 shields × 2 policies × ν ∈ {3, 2} × attacker ∈ {K0, K1, K2} × ε ∈ {0, 1, 2, 4, 8}. Secondary runs: core delay L ∈ {0, 3} and core-class compromise. N fixed by the pilot. | Retained protection RP with paired bootstrap CI; Δ_S; preconditions PC1–PC4; pre-registered decisions |
| **Scenario suite** S0–S10 | 8 shields × 2 policies × 20 seeds | URLLC violation, any-SLA violation, eMBB throughput, URLLC PRBs, fallback, latency, trust TPR/FPR. Paired Wilcoxon tests of SET vs each baseline, Holm-corrected. |
| **Ablation** | 10 SET variants × 8 scenarios × 20 seeds (heuristic) | Contribution of each component |
| **Security orchestration** | 3 scenarios × {none, ids_only, corroborated} × {S1, SET} × 20 seeds | False isolation, mMTC legitimate loss, URLLC violation |
| **Trade-off frontier** | SET at κ ∈ {1.5, 2, 3, 4} × b ∈ {0, 1}; S1 and S-median scaled ×{1 … 4}; clean / K1 / K2 at ε = 8; 20 seeds | Clean eMBB throughput vs URLLC violation under attack |
| **Federated IDS** | β ∈ {0 … 0.4} Byzantine label-flip clients × {FedAvg, median, trimmed mean} × 3 repetitions; 10 non-IID clients | AUC, recall, FPR |

## Controls against self-deception

- **Shared nominal model** for every shield. It is fitted from logs (PC4), and the clean one-step error is reported and is non-zero. The simulator contains effects the model lacks: hidden efficiency, intra-slot queueing, jitter, and the true device count.
- **Disjoint seeds.** Calibration uses seeds 900–905 and 920–923, the iso factor uses 950–952, PPO training uses its own seed stream, and evaluation uses 0–19.
- **The attacker adapts to the defender.** K2 caps its bias at 0.9κσ of the defender's own κ, and κ sweeps re-parameterise the attacker as well.
- **Strawman checks.**
  - The upstream filter is trained on deployed-policy logs, with a 1% clean false-positive threshold and a capped hold. The development history that led to this is in [REPORT.md](REPORT.md).
  - PC2 requires that the attack actually hurts the unshielded controller.
  - PC3 reports whether falsified values are distinguishable from honest ones.
- **Decision rules were fixed before the runs.** All rules come from h1-protocol.md §4 and use confidence-interval bounds, not point estimates.
- **Paired statistics.** Attack windows depend only on the seed. All comparisons are paired by seed; we use Wilcoxon signed-rank with Holm correction and 10,000-resample bootstrap CIs.

## Correlation, prediction, causation

- All experimental effects are **interventional within the simulator**: we inject the corruption and compare controllers on identical exogenous randomness. They support causal claims about mechanisms *in this simulator*.
- They are **not** evidence about real RAN behaviour. External validity would require replaying real traces (for example Colosseum/OpenRAN Gym datasets) or running on a 5G-LENA or OAI testbed.
- Detector metrics (IDS AUC, predictor AUC, filter flag rates) are *predictive* properties of models trained on simulated data. They are inputs to the control experiments, not outcomes.
