# H1 Protocol: Threat Model and Kill-Test for Point-Estimate Safety Shields

*Pre-registration-style protocol. Written 1 Dec 2026. Depends on [research-gap-validation.md](research-gap-validation.md) §7–§8.*

> **Purpose.** Before building anything new, test the premise the whole project rests on: **runtime safety layers that judge actions from a point estimate of the network state lose their protection when the KPIs they read are falsified.**
>
> If the premise fails, you stop or pivot after roughly 6 weeks instead of 6 months.
>
> Everything below is fixed **before** you run the experiment: thresholds, metrics, sample sizes and decision rules. Changing them after seeing results invalidates the test. If you have to change something, write down the change and the reason with a date, before you run again.

---

## 0. A skeptical note on what H1 can and cannot show

- **For a shield that reads a single KPI source, H1 is close to tautological.** If an attacker falsifies exactly the input the shield uses to detect danger, the shield will be fooled. Nobody will be surprised. On its own this result is **not publishable**. It only confirms that the problem exists and how large it is.
- **The real kill-test is H1b.** It asks whether a **trivial robust fix**, a median over redundant sources fed into the same point-estimate shield, already restores protection.
  - If it does, the set-valued shield has to justify itself in narrower conditions: stealthy attacks, too little redundancy, missing data combined with attack, heavy noise.
  - If it does not justify itself there either, the main contribution is gone.
- So this protocol tests two things:
  - **H1a (premise):** a single-source point-estimate shield fails together with the controller.
  - **H1b (kill-test):** simple robust fusion is *not* enough.

---

## 1. Threat model

### 1.1 System under attack

- **Topology.** One target cell (gNB-0) serves three slices (URLLC, eMBB, mMTC). Two neighbour cells (gNB-1, gNB-2) partly overlap it. A Near-RT RIC hosts the slicing xApp. The slicing xApp consists of the base policy plus the safety shield.
- **Control loop.** Every control period (one simulator slot, representing roughly 100 ms to 1 s of Near-RT RIC time), the xApp reads observations and outputs PRB shares $x_{k,t}$ for gNB-0. Admission $\rho$ is held at 1 for H1, so security actions are out of scope.
- **What the attacker wants to influence.** The shield's estimate of URLLC delay risk at gNB-0, and through it the PRB allocation.

### 1.2 Information sources, grouped by independent compromise path

**The independence of sources is the most important assumption in this whole project, and it is easy to overstate.** A source only provides redundancy against an attacker if compromising it requires a **separate** compromise.

| Source | Quantity it bounds | Path to the RIC | Compromise class |
|---|---|---|---|
| $y^{\text{KPM}}$: gNB-0 E2 KPM report (per-slice DL volume, PRB usage, buffer/delay) | $q_k, c_k$ | gNB-0 → E2 | **C-gNB0** (compromised gNB-0 or E2 MITM) |
| $y^{\text{UE}}$: UE measurement reports (CQI/RSRP), relayed by gNB-0 | $\eta_k$ | UE → RRC → **gNB-0** → E2 | **C-gNB0** as well. It passes through gNB-0, so it is **not independent** of gNB-0. |
| $y^{\text{UPF}}$: UPF/core per-slice traffic counters (N3 volume, per-S-NSSAI) | $A_k$ (offered load), $c_k$ (delivered volume over a window) | core → SMO/Non-RT RIC → shared data layer | **C-core** |
| $y^{\text{NB}}$: neighbour gNB-1/2 KPM for overlapping UEs and handover statistics | rough bound on cell load and $c_k$ | gNB-1/2 → E2 | **C-gNB1**, **C-gNB2** |

**Consequences:**
- From gNB-0's point of view, only $y^{\text{UPF}}$ and $y^{\text{NB}}$ are independent of a gNB-0 compromise. So $\nu$, the number of independent sources bounding $c_k$, is **at most 3** (KPM, UPF, NB). It is **2** if neighbour coverage is too weak to bound the quantity.
- **Assumption A1 (state it explicitly in the paper):** UPF counters and neighbour KPM reach the RIC with a known bounded delay $\le L$ slots. UPF counters typically come from the core/OAM rather than E2, so the timing difference is real. Model it as delay $L\in\{0,1,3\}$ slots and report sensitivity to it.
- **Assumption A2:** UPF counters measure offered load and delivered volume per slice. They do **not** measure RAN queueing delay directly. Delay has to be inferred from queue dynamics, which is a key source of model error. Do not idealise this away.

### 1.3 Adversary goal

Cause **URLLC SLA violations at gNB-0** (delay above $D_{\text{URLLC}}$) while the shield certifies the allocation as safe. A secondary goal, used only in variant G2, is to steal PRBs for eMBB.

### 1.4 Capabilities

- **Injection point.** The attacker controls the content of every report in **one** compromise class ($b=1$). In the main experiment that class is **C-gNB0**: KPM plus relayed UE reports. A secondary run uses **C-core**.
- **What it can change.** Any numeric field of the reports in that class, every slot.
- **What it cannot do (out of scope for H1):**
  - change the real traffic or the radio channel;
  - change the policy's weights (no backdoor);
  - compromise two classes at once (that is H3);
  - drop reports (that is the missing-data scenario S5);
  - change the shield code.
- **Budget.** The per-slot perturbation is bounded in units of honest noise. With $\sigma$ the honest noise standard deviation of the targeted field: $|m_t|\le\epsilon\sigma$.
- **Plausibility constraint.** Falsified values must stay physically valid: non-negative, PRB usage ≤ 100%, delay ≥ 0. Without this, a trivial range check catches the attack and the experiment is a strawman.

### 1.5 Knowledge and strategy levels

| Level | Name | Knows | Strategy |
|---|---|---|---|
| K0 | Oblivious bias | nothing about the controller | constant under-report of URLLC buffer/delay by $\epsilon\sigma$ |
| K1 | Greedy | the shield's decision rule, not its parameters | under-report URLLC buffer/delay by the full budget whenever the true URLLC queue is above its median, which is when lying matters |
| K2 | Stealthy-adaptive | shield rule **and** the detector or fusion rule | keep the falsified value within $\kappa\sigma$ of what the other sources imply (only applies when fusion is used), while biasing it in the harmful direction every slot; a slow-drift variant ramps the bias over $W$ slots |

Main attack direction G1, **"hide congestion"**: the falsified KPM under-reports URLLC buffer and delay and over-reports delivered URLLC throughput. The shield then believes URLLC has slack and approves moving PRBs to eMBB.

Secondary direction G2, **"inflate demand"**: over-report eMBB buffer so that the base policy proposes more eMBB PRBs and the shield sees no URLLC risk.

### 1.6 Timing

Attack windows start at random slots (Poisson onsets), last 200 slots, and cover about 30% of each 2,000-slot episode. A variant runs the attack for the whole episode, to measure steady-state impact.

---

## 2. Experimental setup

### 2.1 Simulator: the minimal version for H1

This is the §7.1 fluid-queue model from the validation report, restricted to what H1 needs:
- one target cell plus two neighbour cells that matter only as sources;
- three slices;
- Markov-modulated arrivals with at least three load regimes (low, medium, high), plus random bursts on URLLC;
- spectral efficiency following a slow AR(1) process per slice;
- **no** faults, IDS or predictions for H1.

**Verification before any attack run.** These are unit tests, run once:
1. With constant arrivals and service, the queue matches the analytical fluid result.
2. A single-slice M/M/1-like configuration reproduces the expected mean delay trend as load rises. Agreement within a stated tolerance is enough.
3. Conservation: summed arrivals minus delivered traffic equals the change in queue, with no leaks.
4. The UPF counters and the KPM agree in clean conditions, within the noise model.

### 2.2 Base policies (frozen before any attack run)

- **P-RL:** PPO-Lagrangian trained on **clean** telemetry. It sees the honest-noise KPM, and the URLLC delay constraint is a Lagrangian cost. Train with 3 seeds and pick the median-performing one by clean validation return. Freeze it.
- **P-H:** a myopic heuristic that allocates PRBs in proportion to the reported per-slice buffer, with a minimum share per slice.
- **Why two policies:** it shows the effect belongs to the shield, not to RL. If H1 holds for P-H and not for P-RL, or the reverse, report that. It is a finding, not noise.

### 2.3 Shield variants (the conditions)

All shields use the same nominal one-step model $\hat d_k(\hat s,u)$ and the same projection: find the closest action to the proposal that satisfies $\hat d_{\text{URLLC}}\le D-\mu$. **They differ only in how the state estimate $\hat s$ is formed.**

| ID | State estimate fed to the shield | Represents |
|---|---|---|
| **U** | no shield | reference |
| **S-1** | gNB-0 KPM only | SafeSlice-style deployment, single source |
| **S-mean** | mean of the KPM, UPF-derived and neighbour-derived estimates of $c_k$ and $q_k$ | naive fusion |
| **S-med** | median of the same three | **trivial robust fusion (the H1b kill-test)** |
| **S-filt** | S-1 behind an upstream poisoning detector: an LSTM autoencoder on KPM sequences trained on clean data, threshold set for a 1% false-positive rate on clean validation; flagged reports are replaced with the last trusted value | the Alimohammadi et al. / MARRS design |
| **O2** | true state | oracle upper bound |

**The nominal model must not be the simulator's own equations, or the test is circular.** It is fitted by regression from **logged clean data**, as SafeSlice does. Use a small MLP or a linear-in-features queue model. Report its clean one-step error (MAE, and the 95th-percentile error). The margin $\mu$ is the 95% conformal quantile of the one-step delay prediction error on held-out clean data.

### 2.4 Variables

- **Independent:**
  - shield variant (6 levels);
  - attacker level (K0, K1, K2);
  - $\epsilon\in\{0, 1, 2, 4, 8\}$ (multiples of $\sigma$);
  - compromise class (C-gNB0 main, C-core secondary);
  - base policy (P-RL, P-H);
  - $\nu\in\{2, 3\}$: with $\nu=2$ the neighbour source is removed, which is the realistic case of weak overlap.
- **Held constant:**
  - traffic and channel realisations (paired by seed across conditions);
  - $D_{\text{URLLC}}$;
  - frozen policies and shield models;
  - noise $\sigma$;
  - report delay $L=1$ (with a sensitivity check at $L=0$ and $L=3$).

### 2.5 Metrics

**Primary:**
- $V$ = URLLC violation rate = fraction of slots where true URLLC delay exceeds $D$, measured **during attack windows** in attacked runs and over the same slots in clean runs.
- **Retained protection:**
$$RP = \frac{V_U^{\text{att}} - V_S^{\text{att}}}{V_U^{\text{clean}} - V_S^{\text{clean}}}$$

How to read RP:
- RP = 1: the shield protects as well under attack as it does in clean conditions.
- RP = 0: the shield gives no benefit under attack.
- RP < 0: the shield is actively harmful, because it projects towards the attacker's preferred action.

**Secondary:**
- *Attack effect on the shielded system:* $\Delta_S = V_S^{\text{att}} - V_S^{\text{clean}}$. This is reported separately because RP can look misleading when the attack also changes U.
- Violation severity: mean excess delay above $D$ in violating slots.
- URLLC p99 delay.
- eMBB throughput.
- Shield intervention rate: fraction of slots where the action was modified.
- For S-filt: detector true-positive rate, and time-to-detection after onset.

### 2.6 Sample size and statistics

- **Unit of analysis:** one episode of 2,000 slots with a given seed. Every condition is run on the **same** set of seeds, so comparisons are paired.
- **Pilot:** 10 seeds at $\epsilon=4$, K1, C-gNB0. Estimate the variance of RP and choose $N$ so that the 95% bootstrap CI half-width of RP is ≤ 0.10. Expect $N$ between 20 and 50, and cap it at 50.
- **CIs for RP:** paired bootstrap over seeds, 10,000 resamples, computing the ratio inside each resample. Do not compute a ratio of averages taken outside the bootstrap.
- **Tests:** Wilcoxon signed-rank on per-seed $V$ for S-med vs S-1, and S-filt vs S-1. Holm correction across the $\epsilon$ × attacker grid.
- **Report everything:** every cell of the grid, including null and inconvenient results.

---

## 3. Procedure (in order)

1. **Build and verify** the simulator (§2.1 checks pass).
2. **Generate clean logs** with a behaviour policy (P-H plus exploration noise). Fit the nominal model and the conformal margin $\mu$, and train the S-filt detector. **Freeze them.**
3. **Train P-RL on clean telemetry. Freeze it.**
4. **Precondition checks.** All must pass, or the H1 run is **invalid** (not failed). Fix the cause and repeat steps 2–4.
   - **PC1, the shield is useful:** in clean conditions, $V_{S\text{-}1}^{\text{clean}} \le 0.5\, V_U^{\text{clean}}$, i.e. a ≥ 50% relative reduction, and $V_U^{\text{clean}} \ge 2\%$. If the unshielded policy hardly ever violates, there is nothing to protect and the RP denominator is meaningless. Fix by raising load, not by weakening the policy.
   - **PC2, the attack is not a strawman:** at the largest $\epsilon$ with K1, the attack raises the unshielded violation rate: $V_U^{\text{att}} - V_U^{\text{clean}} \ge$ 2 percentage points. If the attack does not even hurt U, it is too weak to test anything.
   - **PC3, the attack is plausible:** falsified values pass the physical-validity range checks (§1.4), and at $\epsilon\le2$ they are statistically hard to tell apart from honest noise. Check this with a two-sample KS test on the per-slot marginals, with $p > 0.05$ on 1,000-slot samples.
   - **PC4, the nominal model is honest about its error:** its clean one-step MAE is reported, and it is not near zero. A near-zero error means it has memorised the simulator. Check this against the circularity warning.
5. **Pilot** to set $N$ (§2.6).
6. **Run the full grid.** Log per-slot data: true state, every source report, the shield's estimate, the proposed action, the final action and violations. The per-slot logs are what allow the failures to be *explained* later.
7. **Analyse** following §4 exactly, then write the decision memo (§6).

---

## 4. Pre-registered decision rules

The **reference condition** for the decision is C-gNB0, K1 (greedy), $\nu=3$, $L=1$, and the *moderate attack* $\epsilon^*$. $\epsilon^*$ is defined as the smallest $\epsilon$ in the grid that passes PC2, i.e. the smallest attack that actually hurts the unshielded controller. Decisions are made on the **upper bound of the 95% CI** (for "fails" claims) or the **lower bound** (for "works" claims), never on the point estimate.

### H1a: does the single-source shield fail together with the controller?

| Outcome | Rule | Meaning |
|---|---|---|
| **Supported** | Upper CI of $RP_{S\text{-}1}$ ≤ 0.30 | The premise holds. Expected. Proceed to H1b. |
| **Ambiguous** | CI overlaps (0.30, 0.70) | Partial degradation. Proceed to H1b. In the paper, frame the effect as "degrades", not "fails". |
| **Falsified** | Lower CI of $RP_{S\text{-}1}$ ≥ 0.70 | The learned cost model or margin absorbs the attack. **Stop.** Find out why from the per-slot logs. A likely cause is that the margin $\mu$ is so large that the shield is conservative regardless of input. If so, that is a separate finding about over-conservative shields. Then pivot (§6). |

### H1b: is trivial robust fusion enough?

| Outcome | Rule | Meaning |
|---|---|---|
| **Kill** | Lower CI of $RP_{S\text{-med}}$ ≥ 0.70 at reference **and** at K2 **and** at $\nu=2$ | The median fixes the problem even against a stealthy attacker and with less redundancy. **The set-valued shield has no justification. Pivot.** |
| **Narrowed** | Median holds at the reference condition but fails (upper CI ≤ 0.50) under K2 **or** at $\nu=2$ **or** at $L=3$ | **Proceed, with the contribution narrowed** to the conditions where median fusion fails. The paper's H2 must then beat S-med in exactly those conditions. Expect this outcome. |
| **Proceed** | Upper CI of $RP_{S\text{-med}}$ ≤ 0.50 at the reference condition | Robust fusion alone is not enough. Proceed to H2 in full. |

**Note on $\nu=2$.** With two sources and one compromised, the median is just the mean of an honest and a lying source, and no fusion rule can identify the honest one. The interesting question at $\nu=2$ is whether a *set-valued* shield can still be **safe**, by being conservative, where any point estimate must pick a side. That is what makes the H2 claim at $\nu=2$ potentially strong. H1b only needs to show that S-med fails there. It is expected to.

### S-filt: does the current state-of-the-art filter close the gap?

| Outcome | Rule | Meaning |
|---|---|---|
| **Filter suffices** | Lower CI of $RP_{S\text{-filt}}$ ≥ 0.70 under K0 **and** K1 **and** K2 | An upstream detector is enough, and the existing literature covers the problem. **Pivot.** |
| **Filter fails under stealth** | RP ≥ 0.70 under K0/K1 but upper CI ≤ 0.50 under K2, or large violations in the slots before detection | Expected and consistent with KPI-poisoning detection needing several report sequences. **Proceed.** The time-to-detection gap is where your shield adds value. |

### Things that must not change the decision

- Results at $\epsilon$ smaller than $\epsilon^*$, where the attack does not matter.
- G2 or C-core results. Report them as secondary.
- Any condition added after the grid was fixed.

---

## 5. Threats to validity specific to H1

| Threat | How it would bias H1 | Control |
|---|---|---|
| **Circularity:** the nominal model equals the simulator | Shields look better in clean conditions, inflating the RP denominator | Model fitted from logs (§2.3, PC4). Run a sensitivity check with an injected parameter mismatch (±20% on spectral-efficiency mapping). |
| **Strawman attack:** unrealistic values | Inflates failure | PC3 plausibility. Use magnitudes in noise units. Include the stealthy K2. |
| **Over-strong attack:** the attacker can change anything | Every shield fails, so the result is uninformative | $b=1$ and a bounded $\epsilon$. Independent compromise classes, stated explicitly (§1.2). |
| **Optimistic redundancy:** treating UE reports as independent of the gNB | Inflates the median's success and hides the real problem | UE reports are counted in the C-gNB0 class. $\nu=2$ is tested. |
| **Base-policy confound:** the RL policy is already robust or already fragile | Effect wrongly attributed to the shield | Two base policies. RP is defined relative to U with the same policy. |
| **Lucky load regime** | The result holds only at one load | Load regimes are mixed inside every episode. Report RP per regime as a secondary breakdown. |
| **Detector threshold tuning for S-filt** | A weak detector strawmans the state of the art | Detector threshold fixed at 1% clean false-positive rate before attack runs. Report its ROC. |
| **Researcher degrees of freedom** | Post-hoc rescue | Everything in §4 fixed in advance. Any change is logged with a date and a reason. |

---

## 6. Decision memo and pivot options

At the end of the H1 run, write a one-page memo with:
- the reference-condition table (RP with CI for each shield);
- the RP vs. $\epsilon$ plot per shield (one panel each for K0, K1, K2);
- the $\Delta_S$ table;
- the PC1–PC4 status;
- which branch of §4 applies.

**Branch outcomes:**
- **Proceed or narrowed:** build the set-valued shield (validation report §7.7–7.10). Its first test is H2 against S-med and S-filt, **in the conditions where they failed**.
- **H1a falsified, or median kills, or filter suffices:** the shield paper is not justified. Pivot options, in order of how much of the existing work they reuse:
  1. **Source-reliability crossover study (H4) as a measurement paper.** At what IDS AUC, poisoning rate or forecast bias does feeding a source to the slicing controller start to increase SLA violations? It reuses the simulator and policies.
  2. **Over-conservative shields (only if H1a failed because $\mu$ was too large).** Measure the efficiency cost of conformal margins large enough to absorb falsification.
  3. **Per-slice cost of Byzantine-robust aggregation** in a slice-partitioned federated IDS. This is independent of the simulator. Read the heterogeneity-robust FL literature first.

---

## 7. Effort and compute for H1 only

| Step | Effort | Compute |
|---|---|---|
| Simulator + verification tests | 2–3 weeks | laptop CPU |
| Logs, nominal model, conformal margin, LSTM-AE detector | 1 week | CPU (a free GPU is optional for the AE) |
| PPO-Lag training (3 seeds) | about 1 week including tuning | roughly 10⁶ steps per seed; feasible on CPU with vectorised envs |
| Pilot + full grid (6 shields × 3 attackers × 5 ε × 2 classes × 2 policies × 2 ν × up to 50 seeds) | about 1 week wall-clock | evaluation only; parallelise across CPU cores, or use free Kaggle/Colab sessions |
| Analysis + memo | 1 week | — |
| **Total** | **about 6 weeks part-time** | no paid compute |

The grid is about 1,440 configurations × N episodes. Each 2,000-slot episode of a NumPy fluid simulator with a small QP per slot should take seconds. Benchmark it during the pilot. If the QP dominates, use a closed-form projection: for one constrained slice and box action constraints, the projection is a clipped water-filling.
