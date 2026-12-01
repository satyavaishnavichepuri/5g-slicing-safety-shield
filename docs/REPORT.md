# Final Technical Report: Trust-Conditioned Set-Valued Shields for 5G Slicing

*1 Dec 2026. Every number below is computed from `results/*/episodes.csv` by `python -m slice_safety_shield report`. Confidence intervals are 95% paired bootstrap intervals (10,000 resamples) over 20 seeds. Seeds 0–19 are used for evaluation and are disjoint from the calibration and training seeds.*

## 1. Bottom line

**The experiments do not support the central research claim.** The trust-conditioned set-valued shield works as designed: across every attack scenario it keeps URLLC violations at 0.0–0.4%, against 6–20% for a conventional single-estimate shield. However, three controls show that this protection comes from **over-provisioning, not from the set-valued reasoning**:

1. **Iso-overhead control.** A conventional single-estimate shield scaled to reserve the same URLLC PRBs as the set shield (S1iso, about 31 PRBs against 13) is just as safe in 9 of 12 scenarios. The paired Wilcoxon test with Holm correction finds no significant difference. In 2 scenarios S1iso is significantly *safer* (S7 sensor faults, S10 compromised neighbour); in 1 the set shield is (S1 noisy telemetry).
2. **Trade-off frontier.** At equal clean eMBB throughput, the set shield sits on the same frontier as a scaled *median* shield; it does not dominate it.

   | Operating point | Clean eMBB (Mbit/s) | URLLC violation, K1 | URLLC violation, K2 |
   |---|---|---|---|
   | SET κ=1.5, b=1 | 74.75 | 0.59% | 0.69% |
   | median ×2.0 | 74.76 | 0.61% | 0.92% |
   | single ×2.0 | 75.15 | 0.82% | 1.52% |

   The only edge left is a small one over the *single-source* scaled shield against the stealthy attacker. It is not significant in a way that would support a paper.
3. **Pre-registered H1 kill test** (heuristic policy, [H1_DECISION.md](H1_DECISION.md)): **H1a falsified; H1b = KILL.** A median over redundant sources kept its protection at the reference attack, under the stealthy attacker, with only two sources, and with slow core telemetry. By the protocol's own rule, the set-valued shield is therefore not justified as the main contribution.

The protection also has a real **efficiency cost**. On clean data, the set shield lowers eMBB throughput from 78 to 70 Mbit/s and raises the fraction of slots with *any* SLA violation from 20% to 43%, mostly eMBB delay violations. Read on its own, its 0% URLLC figure is misleading.

## 2. What was built (all working and tested)

| Component | Status |
|---|---|
| Abstract multi-slice fluid simulator: URLLC, eMBB, mMTC; traffic regimes and bursts; latency, throughput, loss, congestion, SLAs; capacity faults with precursors; DDoS | done. **Not a validated 5G NR model**; a 5G-LENA adapter path is documented |
| Five evidence classes with independence handling; UE CQI is placed in the gNB class | done |
| Attacks: KPM falsification K0/K1/K2, core falsification, compromised source, false and suppressed IDS alerts, false and suppressed fault predictions, telemetry delay, outages, stuck-at and drift sensor faults, DDoS, capacity failures, compound scenarios | done |
| Trust-conditioned set estimator: sparse-attack voting with compromise budget b, Beta-reputation trust, budget-consuming exclusion, conservation-based backlog tracking, set-membership filtering, cause labels | done |
| Shared safety interface: approve / project / fallback with hysteresis; per-decision explanation; about 100–180 µs per decision | done |
| Baselines: unprotected, single-estimate, iso-overhead, mean, median, upstream autoencoder KPM filter, oracle | done |
| Policies: transparent heuristic; PPO (SB3, 400k steps, CPU, about 6 min) with saved checkpoint | done |
| IDS: central (AUC 0.97) and federated over 10 non-IID clients with Byzantine label-flip, FedAvg / median / trimmed mean | done |
| Fault predictor: AUC 0.92, TPR 0.82, FPR 0.01 | done |
| Statistics: bootstrap, ratio CIs, Wilcoxon, Holm, KS, on numpy only | done |
| Dashboard: live lock-step comparison, attack and failure injection, trust, plausible sets, explanations, research results | done |
| 43 automated tests, unit and integration (including empirical soundness and the API) | all pass |

## 3. Results in detail

### 3.1 H1 kill test (9,120 episodes)

**Preconditions**
- **Heuristic policy:** passes PC1 (clean URLLC violation 22.1% unshielded vs 6.2% with the single-estimate shield) and PC2 (ε* = 4).
- **PPO policy:** fails PC1. PPO learned to over-provision URLLC (0.1% violations without any shield), so no shield has anything to protect. **H1 is invalid for PPO.** This is itself a finding: in this simulator, a reward-shaped RL policy avoids the problem by being conservative.

**PC3 plausibility (honest finding).** With access to the honest counterfactual, falsification of the ingress and CQI fields is already detectable at ε = 1 (KS p < 0.001). Buffer falsification stays undetectable even at ε = 4. The ε grid is therefore milder than intended for some fields and harsher for others.

**The pre-registered RP metric was a flawed choice.** RP divides the shield's benefit under attack by its clean benefit, and the attack also hurts the *unprotected* controller. That inflates the numerator, so RP exceeds 1 even when the shield itself degrades. The shield's own absolute change Δ_S shows the degradation:

| Shield | Clean | K1 ε=8 | K2 ε≥4 |
|---|---|---|---|
| single-estimate | 6.2% | 24.7% | 15.9% |
| upstream filter | 8.1% | 25.9% | 17.5% |
| median | 5.1% | 8.0% | 9.2% |
| SET / S1iso | 0.0% | 0.0% | ≤0.2% |

The pre-registered decision stands, and the metric flaw is reported here as a lesson. A future protocol should use Δ_S together with an iso-overhead comparison.

### 3.2 Scenario suite (3,840 episodes; heuristic policy shown)

URLLC violation rate / any-SLA violation rate:

| Scenario | Unprotected | Single (S1) | S1 iso-overhead | Median | Upstream filter | **SET** | Oracle |
|---|---|---|---|---|---|---|---|
| S0 clean | 24.0 / 25 | 6.0 / 20 | 0.0 / 43 | 4.9 / 19 | 7.3 / 21 | **0.0 / 43** | 5.8 / 19 |
| S2 falsified KPI | 28.7 / 30 | 11.6 / 23 | 0.0 / 43 | 5.8 / 20 | 12.7 / 25 | **0.0 / 43** | 5.9 / 19 |
| S2b stealthy KPI | 26.3 / 27 | 8.9 / 21 | 0.1 / 41 | 6.1 / 20 | 10.1 / 23 | **0.0 / 43** | 6.2 / 20 |
| S5 missing sources | 24.0 / 25 | 6.0 / 20 | 0.0 / 43 | 4.9 / 20 | 7.3 / 21 | **0.1 / 65** | 5.8 / 19 |
| S8 compound | 46.1 / 48 | 19.9 / 42 | 0.0 / 64 | 6.1 / 43 | 21.6 / 44 | **0.0 / 65** | 6.9 / 42 |
| S10 compromised neighbour | 24.0 / 25 | 6.0 / 20 | 0.0 / 43 | 7.0 / 20 | 7.3 / 21 | **0.4 / 39** | 5.8 / 19 |

All values are percentages. The full table, covering all 12 scenarios and both policies with CIs, is in `results/scenarios/summary.csv`. The tests are in `results/scenarios/tests.csv`.

- The **oracle** shield still shows about 6% URLLC violations. That is the residual error of the shared nominal model (bursts, intra-slot queueing), not estimation error.
- **The median shield is never worse than about 7% URLLC violations**, even in the compound scenario, at no efficiency cost.
- **The set shield is costly when evidence degrades.** In S5 (core outages) it spends 42% of slots in fallback, and the any-SLA violation rate rises to 65%. In S1 (4× noise) eMBB throughput falls to 46 Mbit/s.

### 3.3 Ablation (heuristic, 1,600 episodes)

| Change to SET | Effect |
|---|---|
| Set → midpoint (same evidence, point decision) | URLLC 2.4–3.4%, eMBB +7 Mbit/s. The set's protection is its conservatism. |
| b = 0 (no compromise budget) | URLLC 1.4–1.8%, eMBB +5 Mbit/s |
| − dynamic consistency (backlog tracking and η filtering) | **fallback 99.95%**, eMBB 46–50 Mbit/s. Essential for efficiency. |
| − fallback | S5 missing sources: URLLC rises from 0.07% to 7.3%. Fallback matters exactly when evidence disappears. |
| − trust | **no measurable effect** in gNB attacks. In S10 it *lowers* URLLC violations from 0.41% to 0.13%: excluding a source tightens the set |
| − conformal margin / − fault prediction | negligible effect |

**Trust detection.** Trust never excluded a falsifying gNB-0 (TPR = 0). The K1/K2 falsification moves URLLC fields only, and the interval checks across sources (η, N) still overlap. Trust does detect an arbitrarily compromised neighbour (TPR 0.76, FPR 0.016). In this design, then, trust affects efficiency rather than safety, and its safety value is unproven.

### 3.4 Security orchestration (360 episodes)

- **IDS poisoning (false alerts on mMTC):** IDS-only rate limiting falsely isolates in 30% of slots. Corroborating against the plausible load set brings this to 0.0%, with both the set and the point estimate.
- **Real DDoS with a Byzantine-trained IDS:** corroboration is too strict. Correct isolation falls from 85% (IDS-only) to 27% with the set estimate and 47% with the point estimate. The set shield also starves mMTC (21% legitimate loss under attack, against 6% for S1 with no rate limiting).
- Net: corroboration fixes false positives at the cost of missed detections. Neither variant dominates.

### 3.5 Federated IDS

Byzantine label-flip clients barely move AUC (0.97 → 0.965 at 40% with FedAvg). They lower recall at the 0.5 threshold: 0.81 → 0.65 at 30% with FedAvg, with high variance across runs. Coordinate-median aggregation is more stable (0.75). The IDS never detects eMBB-slice DDoS (recall 0), because that attack traffic hides inside heavy eMBB load.

## 4. What survives as a contribution

1. **A reusable evaluation harness.** The paired, lock-step framework covers multi-source telemetry with explicit compromise classes, graded attackers and five baseline families. It produces the negative results above reproducibly.
2. **Empirical findings worth reporting:**
   - (a) In this setting, single-estimate shields degrade under KPM falsification (+18 pp URLLC violations at ε = 8), but **trivial median fusion recovers most of the protection at no cost**.
   - (b) Set-valued conservatism is indistinguishable from iso-overhead provisioning.
   - (c) Pre-registered ratio metrics such as RP can hide degradation; absolute Δ plus an iso-overhead control should be standard.
   - (d) Corroborating IDS alerts against plausible load sets removes false isolations but misses real attacks.
3. **Design lessons:**
   - Conservation-based backlog tracking and set-membership filtering are what keep a set shield usable at all.
   - Fallback is what protects URLLC during telemetry outages.

## 5. Limitations and threats to validity

- **Abstract simulator.** A fluid model with hand-chosen parameters. The near-capacity load makes any URLLC over-provisioning visible as eMBB violations. Under other load levels the efficiency cost would differ.
- **The shield model is close to the simulator's structure.** It is fitted from logs and has non-zero error, but it is still structurally similar to the simulator (PC4). Real RAN dynamics (HARQ, scheduler granularity, mobility) would widen the model error.
- **Assumption A3** (an ACK-derived delivered counter at the core that is independent of the gNB) may not hold in deployments, and the backlog tracker depends on it.
- **Parameter changes made during development.** These were made before the final runs and are disclosed here:
  - aggregate η innovation 4% → 1.5%;
  - IDS features made harder (the first version had AUC = 1.0);
  - conformal margin restricted to the accepted region (the first version exceeded the URLLC SLA);
  - KPM filter refitted on deployed-policy logs with a 10-slot hold cap (the first version flagged 60% of clean slots).

  Each change fixed a defect discovered in smoke tests. None was tuned on the final evaluation seeds.
- **The upstream filter still over-flags.** Under the heuristic policy it flags about 7% of clean slots against a 1% target, because of feedback through stale telemetry.
- **PPO was trained on clean telemetry only, with one seed.** Its conservatism may be an artefact of the reward weights.
- **One cell, three slices, b = 1.** Multi-cell coupling and collusion between classes are untested.

## 6. Recommended next step

Per the protocol's pivot rule, do not continue the set-shield paper. The best-supported options are:

- **(a)** A measurement paper on how source-error profiles (IDS AUC, forecast bias, KPM falsification) turn into slice SLA outcomes under fair, iso-overhead comparison. The harness already supports this.
- **(b)** The separate per-slice-fairness study of Byzantine-robust federated IDS, which these results also motivate: eMBB attacks are invisible to the IDS, and recall varies across slices.

## 7. Reproduction

See [README.md](../README.md). The final run on the build machine (16 logical CPUs, 13 workers) took about 78 minutes wall-clock: H1 49 min, scenarios 17 min, ablation, security and trade-off about 12 min.
