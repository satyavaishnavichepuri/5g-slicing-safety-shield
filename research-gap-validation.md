# Critical Validation of the "Jointly Unreliable Intelligence" Research Gap

*Supervisor-style review. Compiled 1 Dec 2026. Builds on [literature-review.md](literature-review.md).*

> **Short verdict.**
>
> - **As written, the central hypothesis is not a publishable research claim.** It combines techniques that already exist (trust scoring, consistency checking, uncertainty-aware decisions, Simplex-style fallback). It is also almost true by construction: a controller with more information and more safeguards will beat baselines that have neither.
> - **A narrow part of it is unsolved and defensible:** runtime safety layers for slicing evaluate safety from one point estimate of the network state. That estimate is built from the same sources an attacker or a fault can corrupt. No work I found:
>   - gives a safety layer a set of plausible states built from several sources that it trusts to different degrees;
>   - states the condition under which that layer's guarantee holds;
>   - measures, for each source, the reliability below which including the source makes SLA compliance worse.
> - **Recommendation:** build a **trust-conditioned, set-valued safety shield** that works with any slicing policy. Do **not** build a joint architecture. Do **not** propose a new RL algorithm.

---

## 0. Method and its limits

- I ran about 30 targeted web searches using alternative terminology for each concept. Examples: "KPI poisoning", "false data injection", "secure state estimation", "Simplex / runtime assurance", "shielding", "subjective logic / reputation", "conformal", "drift", "sensor dropout", "attestation", "triage".
- This builds on the earlier review of about 50 papers.
- **I read abstracts, listings and excerpts, not full PDFs.** Any claim about what a paper does *not* do is a claim about its abstract. You need to read the full text of the six "closest competitors" in §1.2 before you submit anything.
- I cannot query IEEE Xplore, ACM DL or Scopus directly. A negative result ("I found nothing that does X") is weak evidence of absence, and I did not treat it as proof of novelty.
- Status tags: **[PR]** peer-reviewed · **[PR-acc]** accepted · **[PP]** preprint · **[STD]** standard · *(bg)* background from before 2022.

---

## 1. Literature verification report

### 1.1 Checking your preliminary findings one by one

| Your claim | Verdict | Evidence |
|---|---|---|
| **A.** Safe RL, predictive allocation and explainable control are well studied | **Correct** | SafeSlice [PR], OnSlicing (bg), PSASlicing, VeriRAN [PR-acc], AI verification in O-RAN [PP], EXPLORA [PR], DTaaS [PR-acc], forecasting-aided DRL slicing [PP] |
| **A∩D.** Attacks are well explored; integrated runtime defences are less developed | **Partly wrong.** Runtime defences for corrupted KPIs *do* exist. They sit **upstream** of the controller as filters, not inside it. | Alimohammadi et al., *KPI Poisoning* [PR, IEEE FNWF 2024]; Alimohammadi et al., *Multi-Layer Defence Framework for Near-RT Operations* [PR, IEEE OJ-COMS 2026]; Rogue Cell / MARRS [PP]; ORAN-DEFEND [PP] |
| **A∩B.** IDS outputs are treated as reliable or used as a black-box reward | **Mostly correct** | SIRL/SMRL; SecureNet-RL [PR]. I found no slicing controller that models IDS error explicitly. |
| **B∩D.** Byzantine-robust federated IDS is evaluated on generic data | **Correct, but the general-ML tension is already known** | WeiDetect [PP] states that non-IID data makes poisoned updates harder to detect. Heterogeneity-aware Byzantine FL is active in general ML (Parsa et al., ICLR 2026; RFCL; truncated-quadratic aggregation). |
| **C∩D.** Trustworthy twins assume the telemetry used to calibrate them is trustworthy | **Correct for OpenTwin. "Secure digital twin" itself is not untouched.** | Zhang et al., *Securing Distributed Network Digital Twin Systems Against Model Poisoning Attacks* [PR, IEEE IoT-J 2024]; a 2026 DT-network review [PP] names telemetry falsification as a threat |
| **A∩B∩C∩D.** No study evaluates a slicing controller whose three information sources are jointly unreliable | **Not contradicted by my searches. But this is the weakest kind of novelty argument.** | "Nobody has combined all four" is a gap in coverage, not a scientific question. A reviewer will ask what new mechanism or insight the combination produces. |

### 1.2 Closest competitors (read these in full before claiming anything)

1. **Alimohammadi, Mayhoub, Chatzimiltis, Shojafar, Bhutta, *Towards a Multi-Layer Defence Framework for Securing Near-Real-Time Operations in Open RAN*.** [PR] IEEE Open Journal of the Communications Society, vol. 7, pp. 480–497, 2026. DOI 10.1109/OJCOMS.2025.3650736 · https://arxiv.org/abs/2512.01596
   - *What it does:* An ML detector xApp subscribes to E2 KPM reports. It writes **integrity-verified telemetry** to a shared database that other xApps consume. Operator policy can let time-critical xApps bypass the database. Validated on FlexRIC with a commercial RAN emulator.
   - *Overlap:* This **already is** "input consistency checking at runtime inside the RIC". It is the most direct threat to your novelty.
   - *Remaining difference:* It is a **filter**. Reports pass or fail, and the controller downstream is unchanged and trusts whatever survives. It does not (from the abstract) cover IDS or predictive sources. It does not reason about what a safety layer should do when evidence is ambiguous or sources disagree.

2. **Alimohammadi, Chatzimiltis, Mayhoub, Shojafar, Soleymani, Akbas, Foh, *KPI Poisoning: An Attack in Open RAN Near Real-Time Control Loop*.** [PR] IEEE FNWF 2024. DOI 10.1109/FNWF63303.2024.11028721 · https://arxiv.org/abs/2505.05537
   - Defines KPI poisoning through an E2 man-in-the-middle or a compromised E2 node.
   - Reports that detection rises from 62% to 99% as more report sequences are used. **This means a detection delay is unavoidable.** Your shield has to act during that delay, and that is where your contribution can sit.

3. **Aizikovich, Mimran, Grolman, Elovici, Shabtai, *Rogue Cell* (APATE attack / MARRS detector).** [PP] 2025 · https://arxiv.org/abs/2505.01816. Per-cell LSTM-autoencoder detection of falsified KPIs.

4. **Nagib, Abou-Zeid, Hassanein, *SafeSlice*.** [PR] ICMLCN 2025 · https://arxiv.org/abs/2503.12753. Action-projection safety layer driven by a point-estimate cost model. **Code is public, so this is your strongest safe-RL baseline.**

5. **Basaran, Dressler, *VeriRAN*.** [PR-acc] MobiCom 2026 Open-AI RAN workshop poster · https://www.tkn.tu-berlin.de/bib/basaran2026veriran/. Proposer/authorizer separation with a runtime shield in the Near-RT RIC. Treats agents as proposers rather than trusted actuators. **This is architecturally the same pattern you would use.** Your difference has to be about the *inputs* to the shield, not the shield pattern.

6. **Ameur, Brik, Ksentini, *Uncertainty-aware zero-touch drift management for trustworthy DRL in 5G/6G networks*.** [PR-acc, listed for IEEE INFOCOM 2026] https://www.eurecom.edu/en/publication/8565
   - Evidential deep learning gives epistemic uncertainty for DRL agents. A Composite Drift Index combines KPIs, state-action transitions and uncertainty.
   - Evaluated on network slicing. Reported: up to 23.4% better drift detection.
   - *Overlap:* **"Uncertainty-aware trustworthy DRL for slicing" is taken.** It addresses benign drift, not adversarial inputs.

### 1.3 Results by search topic

**Robust RL under observation corruption.**
- Theory exists: the SA-MDP framework (Zhang et al., *Robust Deep RL against Adversarial Perturbations on State Observations*, NeurIPS 2020 (bg), verify ID arXiv 2003.08938), and arXiv 2512.01228 [PP] on the trade-off between optimality and robustness.
- Dropout-robust policies exist: *When Sensors Fail: Temporal Sequence Models for Robust PPO under Sensor Drift* [PR, ICLR 2026] https://arxiv.org/abs/2603.04648, and masked-modality training [PR, CoRL 2025, PMLR v270] https://proceedings.mlr.press/v270/skand25a.html.
- In networking: adversarial training on O-RAN apps (black-box evasion study, https://arxiv.org/abs/2510.18160 [PP]) and graph-RL connection management (https://arxiv.org/abs/2405.03891 [PP]).
- **Implication:** "make the RL policy robust to corrupted observations" is a crowded general-ML problem. An undergraduate would be competing with ML labs on their own ground. Do not make this the contribution.

**Trustworthy slicing / multi-source trust assessment.**
- Reputation and trust models for slices and VNFs exist: arXiv 2006.03205 (bg); a 2023 ACM survey on reputation in 5G (doi 10.1145/3572717); a subjective-logic shard/slice allocation paper [PR, FGCS 2025, City St George's open access: https://openaccess.city.ac.uk/id/eprint/37513/]; a trust-aware slicing formulation in a cyber-resilience review [PP] https://arxiv.org/abs/2512.22721.
- On the xApp side, trust work is about *software integrity*, not data integrity: ZT-RIC [PP] https://arxiv.org/abs/2411.07128; rApp/xApp attestation [PP] https://arxiv.org/abs/2609.24296; zero-trust O-RAN [PP] https://arxiv.org/abs/2511.18568.
- **Implication:** trust *scores* are not novel, and Beta/subjective-logic reputation is textbook. You may use them, but you cannot claim them.

**Cross-layer telemetry integrity / multi-source anomaly detection.**
- KPI-poisoning detection: items 1–3 above.
- LLM-based SDL manipulation detection [PP] https://arxiv.org/abs/2508.08029 (avoid; not needed).
- **C-RE-ACT** [PP] https://arxiv.org/abs/2607.25828 uses metric-derived causal graphs to separate **operational faults from attacks** for NOC/SOC triage. It names the ambiguity directly: a covert fronthaul man-in-the-middle can look like a faulty DU.
- **Implication:** separating attacks from faults is recognised. It is done offline for human analysts, not inside a control loop.

**Equivalent concepts in control theory (the most important finding here).**
- *Secure state estimation under sensor attacks* is a mature field:
  - Fawzi, Tabuada, Diggavi, IEEE TAC 2014 (bg), https://arxiv.org/abs/1205.5073
  - Pajic et al.; Shoukry et al.
  - Secure set-based state estimation for safety-critical systems [PP 2023] https://arxiv.org/abs/2309.05075
  - Surveys: Ding et al. 2022 (venue not verified); Xing and Shen, *Sensors* 2024.
- The core result: if at most *b* sensors are compromised and the system is "2b-sparse observable" (enough redundant sensors), the true state can still be reconstructed. With fewer redundant sensors than that, **no estimator can work.**
- **Implication:** "input consistency checking" is a re-discovery of this field. Cite it. More importantly, **borrow its identifiability condition**, because your mechanism needs one to be defensible.

**Runtime assurance and shields.**
- Simplex (Sha, bg); Neural Simplex Architecture (Phan et al., NFM 2020, bg) https://arxiv.org/abs/1908.00528; Black-Box Simplex (Mehmood et al.); shielding (Alshiekh et al., AAAI 2018, bg) https://arxiv.org/abs/1708.08611.
- Telecom: OnSlicing baseline switching (bg), SafeSlice, VeriRAN, DT-based pre-actuation checks (OpenTwin [PP] https://arxiv.org/abs/2605.24662), and decision-tree verifiers (https://arxiv.org/abs/2510.18417 [PP]).
- **Implication:** the fallback architecture is not novel. Its *trigger condition* under unreliable inputs is.

**Uncertainty quantification in network control.**
- Online conformal resource allocation for URLLC: Cohen, Park, Simeone, Popovski, Shamai [PR, IEEE SPL vol. 30, 2023] https://arxiv.org/abs/2302.07675
- Conformal Lyapunov Optimization [PP 2025] https://arxiv.org/abs/2503.00486
- Calibration in ML-based wireless allocation: Raina, Simmons, Simmons, Yacoub, Duong [PP; related IEEE Globecom WS 2025 paper] https://arxiv.org/abs/2507.17494
- Evidential drift (item 6 above).
- **Implication:** using calibrated or conformal uncertainty inside allocation is established. Your work can use it but cannot claim it.

**Predictive intelligence with errors.**
- *How Does Forecasting Affect the Convergence of DRL Techniques in O-RAN Slicing?* [PP] https://arxiv.org/abs/2309.00489 models forecast error as Gaussian noise.
- Lotfi and Afghah, forecasting rApp plus DRL xApp [PP] https://arxiv.org/abs/2401.06922
- Error-correcting DRL [PR, IEEE OJ-COMS Jan 2024]
- **Implication:** benign forecast error has been tested. Biased or adversarial forecasts, and forecast error combined with other corrupted sources, have not.

**Secure digital twins.** Zhang et al. [PR, IEEE IoT-J 2024] https://arxiv.org/abs/2407.01917 (model poisoning of distributed NDT) and *Digital Twin Networks for 6G* review [PP] https://arxiv.org/abs/2608.12267.

**Byzantine-robust and slice-aware FL.**
- Domain papers: FLAccShield [PR], WeiDetect [PP], Djaidja et al.
- General ML on the heterogeneity/robustness tension:
  - Parsa et al., ICLR 2026 (title not verified)
  - RFCL, Alharbi et al. (Lancaster) https://eprints.lancs.ac.uk/204514/
  - truncated-quadratic robust aggregation [PP] https://arxiv.org/abs/2607.10970
  - Byzantine-robust federated representation learning [PP] https://arxiv.org/abs/2609.36660
- **Implication:** this is a separate study (see §8). It should not sit inside the controller paper.

**Explainable AI for network control.**
- EXPLORA [PR], XAI4C [PR], XRL slicing [PP].
- **Implication:** a shield's decisions explain themselves: you can name which source was distrusted and which constraint bound. Report this as a by-product. Do not make it a claim.

---

## 2. Paper comparison matrix

Column key:
- **Multi-src:** reasons jointly over more than one information source
- **Trust in-loop:** source reliability changes the control decision, not just a filter verdict
- **Guarantee condition:** states when its protection holds
- **Acts:** closes the loop into resource control

| Work | Status | DOI / URL | Corrupted input studied | Multi-src | Trust in-loop | Guarantee condition | Acts | Gap vs. proposal |
|---|---|---|---|---|---|---|---|---|
| SafeSlice | PR | arXiv 2503.12753 | none (sim-to-real shift) | ✘ | ✘ | learned cost model | ✔ | point-estimate state |
| VeriRAN | PR-acc | tkn.tu-berlin.de/bib/basaran2026veriran | KPM stress (scenario) | ✘? | ✘? | not stated (poster) | ✔ | inputs to the shield not modelled |
| AI verification O-RAN | PP | arXiv 2510.18417 | none | ✘ | ✘ | DT-verifier fidelity | check | same |
| OpenTwin | PP | arXiv 2605.24662 | none (twin fidelity) | ✘ | ✘ | twin certification | gate | calibrated on trusted data |
| KPI Poisoning | PR | 10.1109/FNWF63303.2024.11028721 | falsified KPM | ✘ | ✘ | — | ✘ | detection only |
| Multi-Layer Defence | PR | 10.1109/OJCOMS.2025.3650736 | falsified KPM | partial | ✘ (filter) | — | ✘ (feeds xApps) | **closest; upstream filter** |
| Rogue Cell / MARRS | PP | arXiv 2505.01816 | falsified KPIs | ✘ | ✘ | — | ✘ | detection only |
| C-RE-ACT | PP | arXiv 2607.25828 | attack vs fault | ✔ | ✘ | — | ✘ (triage) | offline, human-in-loop |
| Drift mgmt (Ameur et al.) | PR-acc | eurecom.edu/en/publication/8565 | benign drift | partial | ✘ | — | ✘ (trigger) | not adversarial |
| Conformal URLLC (Cohen et al.) | PR | arXiv 2302.07675 | predictor error | ✘ | ✔ (calibrated) | coverage guarantee | ✔ | single benign source |
| Forecast-aided DRL slicing | PP | arXiv 2309.00489 | Gaussian forecast error | ✘ | ✘ | — | ✔ | benign only |
| Tashman & Cherkaoui | PP | arXiv 2604.01049 | jamming | ✘ | ✘ | — | ✘ (no defence) | no defence |
| SecureNet-RL | PR | 10.1186/s13638-025-02497-2 | attacks (IDS implicit) | ✘ | ✘ | — | ✔ | IDS treated as truth |
| FLAccShield | PR | ITU J-FET 7(2) 2026 | non-IID | n/a | n/a | — | ✘ | not Byzantine |
| Secure state estimation (Fawzi et al.) | PR (bg) | arXiv 1205.5073 | sparse sensor attacks | ✔ | ✔ | **2b-sparse observability** | ✔ (generic control) | not networks, no RL |
| Set-based secure estimation | PP | arXiv 2309.05075 | sensor attacks | ✔ | ✔ | set inclusion | ✔ (safety) | not networks |
| Neural Simplex | PR (bg) | arXiv 1908.00528 | none (unverified controller) | ✘ | ✘ | verified baseline | ✔ | assumes true state |
| SA-MDP robust RL | PR (bg) | NeurIPS 2020 | ℓp observation perturbation | ✘ | ✘ | perturbation budget | ✔ | policy-level, single source |
| Sensor-drift robust PPO | PR | arXiv 2603.04648 | dropout/drift | ✘ | ✘ | reward-degradation bound | ✔ | robotics |
| **Proposal (refined)** | — | — | KPI falsification + IDS poisoning + biased predictions + missing data + faults | ✔ | ✔ | **explicit identifiability condition** | ✔ | — |

**Reading the matrix:** the right-hand columns are already filled in control theory (secure estimation) and in robust RL. What is missing is the **telecom slicing instantiation** that has *all* of: several heterogeneous sources, trust inside the loop, an explicit guarantee condition, and a closed loop. Read honestly, this is a **transfer-and-instantiation contribution with a new empirical question**. It is not a new paradigm.

---

## 3. Existing research overlap map

```
                      CONTROL THEORY (mature)                      ML (crowded)
             secure state estimation, set-based estimation      SA-MDP, adversarial training,
             sparse-attack identifiability (Fawzi '14...)       sensor-dropout robust PPO
                              \                                   /
                               \        (borrow, don't compete)  /
                                v                               v
   TELECOM DATA-INTEGRITY  ───────────►  [ UNOCCUPIED SLOT ]  ◄─────────  TELECOM SAFE CONTROL
   KPI poisoning (FNWF'24)               safety layer whose safe set      SafeSlice, OnSlicing,
   Multi-layer defence (OJ-COMS'26)      is computed over a TRUST-        VeriRAN, DT verifiers,
   Rogue Cell/MARRS, C-RE-ACT            CONDITIONED SET of plausible     OpenTwin
   ── filters / detectors,               states from heterogeneous        ── assume point-estimate
      do not change control logic        sources, with explicit              state from honest
                                         identifiability + fallback          telemetry
                                                ^
                                                |
                 TELECOM SECURITY & PREDICTION (as *sources*, not as the contribution)
                 Fed-IDS (FLAccShield, WeiDetect) → IDS error profile
                 Fault/demand prediction (DTaaS, Garrido, CF-GNN) → prediction error profile
                 Uncertainty (conformal URLLC, evidential drift) → calibration tools
```

---

## 4. Challenging the hypothesis

### 4.1 Problems with the hypothesis as written

1. **It is a composite claim and cannot be falsified.** "Trust assessment + consistency checking + uncertainty + fallback beats conventional and RL controllers." If it wins, you cannot say which part caused the win. If it loses, you can always blame one part. A hypothesis that survives every possible outcome tells you nothing.
2. **The comparison is rigged by construction.** The baselines receive no detector, no trust signal and no fallback. The proposal receives all of them. Winning shows that extra information helps, which everyone already believes. **For a fair test, every baseline must receive the same information sources and the same detector outputs (§10).**
3. **"Jointly unreliable" is unbounded.** If an attacker controls enough sources, no controller can recover. That is an information-theoretic limit, not a design flaw. If you never state that boundary, a reviewer will construct an attack that breaks your system and conclude your evaluation was cherry-picked.
4. **Each component already exists.**
   - Trust scores: reputation models, subjective logic.
   - Consistency checking: KPI-poisoning detectors, secure state estimation.
   - Uncertainty-aware decisions: conformal allocation, evidential drift detection.
   - Fallback: Simplex, OnSlicing, VeriRAN.

   Putting them together without a new mechanism or insight is what reviewers call "system integration". It is **incremental**.

### 4.2 Verdict

| Option | Classification |
|---|---|
| Joint architecture (everything) | **Incremental combination.** Large engineering effort, weak claim, cannot be falsified. |
| Runtime trust assessment mechanism | **Already explored** (reputation / subjective logic / KPI detectors) |
| Cross-source consistency verification | **Already explored** in CPS. Partly done in O-RAN as a filter (Multi-Layer Defence). |
| Uncertainty-aware RL controller | **Already explored** (evidential drift, conformal allocation, robust RL). Crowded and compute-heavy. |
| **Safety shield whose safe set is computed over trust-conditioned plausible states** | **Smallest part that is genuinely unsolved, in the telecom setting.** Its novelty is incremental-to-moderate. It is defensible because it carries a sharp, testable claim and an explicit boundary. |

### 4.3 The smallest unsolved part, stated precisely

> Existing slicing safety layers decide whether an action is safe using **one point estimate** of the network state. Existing O-RAN integrity defences **filter** inputs before the controller sees them, so the controller never learns how certain the filter was. Nobody has studied a safety layer that:
> 1. keeps the **set** of network states consistent with heterogeneous evidence (KPIs, IDS, predictions), weighted by learned source trust;
> 2. certifies an action only if it is safe for **every** state in that set;
> 3. falls back when the set is too large or the action set is empty;
> 4. states, and empirically tests, the **identifiability condition** under which its guarantee holds.
>
> The accompanying empirical question is also open: **at what reliability does each intelligence source stop helping and start hurting SLA compliance?**

---

## 5. Revised research gap

> **Gap.** AI-driven slice controllers and their runtime safety layers assume the evidence they act on is correct. Data-integrity defences, in turn, give binary verdicts that the controller cannot reason about. As a result, no slicing safety mechanism (i) carries forward how uncertain the evidence about the network state is, (ii) degrades in a predictable way as KPI, security and predictive sources become unreliable, or (iii) states when its guarantees stop holding. The effect of an unreliable intelligence source on SLA compliance, as opposed to on detection accuracy, has also not been measured.

---

## 6. Defensible novelty claim

Use this wording, which stays inside what the evidence supports:

> *We show that projection-based safety layers for RAN slicing fail together with the controller they protect when their own inputs are corrupted. We propose a policy-agnostic, trust-conditioned set-valued shield that adapts secure-estimation principles from cyber-physical systems to heterogeneous network intelligence (KPIs, intrusion alerts, fault predictions). We state the redundancy condition under which it bounds SLA violations, and we measure, for each source, the reliability threshold below which including that source makes SLA compliance worse.*

**Do not claim:** "first trustworthy slicing framework", "comprehensive", "robust to arbitrary attacks", "novel trust model", or "jointly addresses A–D". Each of these can be refuted by the citations above.

**Expected novelty level:** an incremental-to-moderate contribution with a clean empirical result. Suitable for a strong workshop (e.g., Open-AI RAN at MobiCom, IEEE ICC/Globecom workshops), IEEE ICMLCN, or IEEE Networking Letters / OJ-COMS if the evaluation is thorough. Not a top-tier conference paper.

---

## 7. Mathematical problem formulation

### 7.1 System and true state

- Slices $k \in \mathcal{K} = \{\text{URLLC}, \text{eMBB}, \text{mMTC}\}$, cells $i \in \mathcal{I}$, slots $t = 0, 1, \dots$
- True (latent) state:
$$s_t = \big(\lambda_{k,t},\; q_{k,t},\; \eta_{k,i,t},\; B_{i,t},\; a_{k,t},\; f_{i,t}\big)$$
  - $\lambda$: legitimate arrival rate
  - $q$: queue backlog
  - $\eta$: spectral efficiency
  - $B$: available PRBs
  - $a_{k,t}\in\{0,1\}$: attack active on slice $k$
  - $f_{i,t}\in[0,1]$: fraction of capacity lost to faults
- Dynamics (discrete-time fluid queue):
$$q_{k,t+1} = \big[q_{k,t} + A_{k,t} + a_{k,t} M_{k,t} - c_{k,t}\big]^+,\quad c_{k,t} = \textstyle\sum_i x_{k,i,t}\,(1-f_{i,t})\,B_{i}\,\eta_{k,i,t}$$
  - $A_{k,t}$: legitimate arrivals, with mean $\lambda_{k,t}$
  - $M_{k,t}$: attack traffic
  - $\rho_{k,t}$ (in §7.2) admits a fraction of traffic. When an attack is active, it scales both $A$ and $M$, because rate limiting cannot tell them apart. This is the source of the false-positive cost.

### 7.2 Action space

$$u_t = (x_t, \rho_t),\quad x_{k,i,t}\ge x^{\min}_k,\;\; \textstyle\sum_k x_{k,i,t}\le 1\;\forall i,\quad \rho_{k,t}\in[\rho^{\min},1]$$

- $x$: share of PRBs given to each slice in each cell
- $\rho$: admission/rate-limit factor, which is the security action. It is continuous, so "isolation" is the limit $\rho\to\rho^{\min}$.

### 7.3 Slice-specific QoS constraints

Delay is estimated as $d_{k,t}\approx q_{k,t}/c_{k,t}$ (Little's-law proxy).

- **URLLC** (hard, instantaneous): $d_{k,t}\le D_k$ in every slot.
- **eMBB** (soft, cumulative): $\frac{1}{T}\sum_t \mathbb{1}[c_{k,t}<R_k]\le\delta_k$.
- **mMTC** (soft, cumulative): admitted fraction of legitimate traffic $\rho_{k,t}\ge P_k$ on average.
- **SLA violation indicator:** $v_{k,t}=\mathbb{1}[\text{slice }k\text{ violates its constraint at }t]$.

Controller objective: a Constrained MDP, minimising resource cost (or maximising utility) subject to these constraints.

### 7.4 Observation model: three source families

Each source $j \in \mathcal{J} = \mathcal{J}_{\text{KPI}}\cup\mathcal{J}_{\text{IDS}}\cup\mathcal{J}_{\text{PRED}}$ reports
$$y_{j,t} = \begin{cases}\bot & \text{with probability } p^{\text{miss}}_j \quad(\text{missing})\\ h_j(s_t) + n_{j,t} + \mathbb{1}[j\in\mathcal{C}_t]\,m_{j,t} + \beta_{j,t} & \text{otherwise}\end{cases}$$

- **KPI sources.** $h_j$ maps the state to the reported measurement. **Redundancy is designed in.** The same physical quantity is measured by more than one source: gNB-reported KPM, UPF/core counters, UE-side measurement reports, and neighbour-cell views. Physical invariants link them. For example, delivered throughput can be no higher than PRBs × spectral efficiency, and traffic leaving the RAN must reconcile with UPF counters.
- **IDS source.** Reports $\hat p_{k,t}=\Pr(a_{k,t}=1\mid\text{features})$. Its reliability is described by its ROC curve (TPR, FPR) and calibration error (ECE). For a federated IDS, the score comes from $\theta=\mathrm{Agg}(\{\theta_c\}_{c=1}^C)$, of which a fraction $\beta_{\text{Byz}}$ of clients are Byzantine.
- **Prediction source.** Reports a capacity or fault forecast $\hat f_{i,t+h}$ with a predictive interval $[\ell,u]$. Its reliability is described by interval coverage and bias.

### 7.5 Four kinds of unreliability, kept separate

| Kind | Symbol | Nature | Reducible? | Correct treatment |
|---|---|---|---|---|
| **Ordinary measurement noise** | $n_{j,t}$ | stochastic, zero-mean, bounded or sub-Gaussian with scale $\sigma_j$ | no, but it averages out | confidence bands $\pm\kappa\sigma_j$ |
| **Aleatoric uncertainty** | randomness in $A_{k,t}$, $\eta$, fault occurrence | intrinsic in the system dynamics | no | chance constraints / conformal margins |
| **Epistemic uncertainty** | error in learned models (cost model, predictor, $h_j$ estimate) | lack of data, distribution shift | yes, with more data | ensembles or evidential outputs; margins widen out-of-distribution |
| **Benign corruption** | $\beta_{j,t}$ (stuck-at, drift, clock skew) | non-random, non-adversarial | detectable by consistency over time | consistency + reputation |
| **Malicious manipulation** | $m_{j,t}$, $j\in\mathcal{C}_t$ | **adversarial, worst-case, adaptive, does not average out** | no | robust (set-valued) reasoning with a bounded compromised set |

Two consequences shape the design:
- **Averaging handles noise but not manipulation.**
- **Ensembles measure epistemic uncertainty, but an attacker can drive them confidently wrong.**

So a single scalar called "uncertainty" is a design error. The shield treats noise and epistemic uncertainty through margins, and manipulation through set-valued reasoning.

### 7.6 Adversary model

- Compromised set $\mathcal{C}_t$, with $|\mathcal{C}_t\cap\mathcal{J}_{\text{KPI}}|\le b$, and possibly also the IDS (score shift up to $\epsilon_{\text{IDS}}$) and/or the predictor (bias up to $\epsilon_{\text{PRED}}$). Budget $\|m_{j,t}\|\le\epsilon_j$.
- **Attacker types:**
  - (i) *oblivious*: fixed perturbation;
  - (ii) *greedy*: maximises the victim slice's violations, ignoring detection;
  - (iii) **stealthy-adaptive**: knows the shield and keeps every residual inside $\kappa\sigma$ to avoid detection.
- **Compound events:** an attack on slice $k$ at the same time as a real fault $f_{i,t}>0$. Attackers can time their attack to coincide with a fault, and genuine faults can also be mistaken for attacks.

### 7.7 Trust estimation

For each source, combine two signals:

1. **Cross-source consistency residual.** Compute the leave-one-out estimate $\hat s^{(-j)}_t$ from every source except $j$. The residual is
$$r_{j,t} = \frac{\| y_{j,t} - h_j(\hat s^{(-j)}_t)\|}{\kappa\sigma_j}.$$
2. **Reputation over time (Beta / subjective-logic update).** Keep counts $\alpha_j,\gamma_j$ that decay geometrically:
$$\alpha_j \leftarrow \omega\alpha_j + \mathbb{1}[r_{j,t}\le1],\quad \gamma_j\leftarrow\omega\gamma_j+\mathbb{1}[r_{j,t}>1],\quad \tau_{j,t}=\frac{\alpha_j}{\alpha_j+\gamma_j}.$$
   A missing report updates neither count, so missing data is never counted as evidence of honesty.
3. **IDS and predictor trust.** Score these by agreement with what the KPIs physically imply. For example, a predicted fault should show up as reduced delivered capacity, and an IDS alarm should be consistent with the arrival-rate anomaly. When ground truth arrives later (an incident confirmed or not), use it for post-hoc calibration.

Trust is a **standard mechanism used as a component**. It is not the contribution.

### 7.8 Trust-conditioned plausible-state set

$$\mathcal{S}_t = \Big\{ s : \big|\{\, j \in \mathcal{J}_t^{\text{obs}} : |y_{j,t}-h_j(s)| > \kappa\sigma_j\}\big| \le \hat b_t,\;\; s \in \mathcal{S}_t^{\text{dyn}}(\mathcal{S}_{t-1},u_{t-1}) \Big\}$$

- In words: the states that agree with all observed sources **except at most $\hat b_t$ of them**.
- $\hat b_t$ grows as sources lose trust.
- The states must also be reachable from last step's set under the dynamics. **This dynamic consistency is what makes slow-drift attacks expensive.**
- In practice, use an interval or box over-approximation, computed for each quantity across the redundant sources. This needs no exact combinatorial search.

**Identifiability condition** (adapted from sparse-attack secure estimation, Fawzi et al. 2014). Let $\nu$ be the number of independent sources that bound a given state component. If $\nu\ge 2b+1$, then with bounded noise the true $s_t\in\mathcal{S}_t$, and $\mathrm{diam}(\mathcal{S}_t)$ is bounded by a noise-dependent constant. If $\nu\le 2b$, no mechanism can guarantee identification. **This is the stated boundary of the contribution and must be tested empirically (H3).**

### 7.9 Shield (controller safety constraints)

A base policy $\pi$ (static, PPO, Lagrangian PPO, anything) proposes $\tilde u_t$. The shield returns:
$$u_t=\arg\min_{u\in\mathcal{U}}\|u-\tilde u_t\|^2 \;\;\text{s.t.}\;\; \max_{s\in\mathcal{S}_t} \hat d_k(s,u)\le D_k-\mu_{k,t}\;\;(\text{URLLC}),\;\; \min_{s\in\mathcal{S}_t}\hat c_k(s,u)\ge R_k \;\;(\text{eMBB, soft via slack})$$

- $\hat d,\hat c$ are one-step predictions from a **nominal model**. To avoid a circular evaluation, this model must *differ* from the simulator (§12).
- $\mu_{k,t}$ is a margin. It combines an aleatoric term (conformal quantile of the one-step prediction error) and an epistemic term (spread across an ensemble of predictors).
- **Security action rule:** $\rho_k$ may go below 1 only if the attack hypothesis holds across the whole set $\mathcal{S}_t$. That means the arrival-rate anomaly appears in the KPIs, not just in a single IDS alarm. Isolation therefore needs **corroboration**, which directly limits the cost of IDS false positives and poisoning.
- For the boxes in §7.8, the max/min are taken at the box vertices. Queue models are monotone in arrivals and capacity, so the min/max inside the box is attained at a vertex. This keeps the projection a small convex QP.

### 7.10 Fallback behaviour

- **Enter fallback** if any of these hold for $m$ consecutive slots:
  - the feasible set is empty;
  - $\mathrm{diam}(\mathcal{S}_t) > \Delta^{\max}$;
  - $|\{j:\tau_j\ge\tau^{\min}\}| < 2\hat b_t+1$ for a URLLC-relevant component, meaning identifiability is lost.
- **Fallback policy** $\pi_0$: a static priority reservation (URLLC first, worst-case sized), plus no rate-limiting without corroboration. It is conservative, deterministic and auditable.
- **Exit fallback** after $n$ consecutive clean slots. Hysteresis with $n>m$ prevents rapid switching back and forth (chattering).
- **Logged explanation**, for free: which sources were distrusted, which constraint was binding, and the set diameter.

---

## 8. Research questions and hypotheses

| RQ | Hypothesis | Measurable outcome | Supported if | Falsified if |
|---|---|---|---|---|
| **RQ1.** Do existing point-estimate safety layers fail together with the controller when their inputs are corrupted? | **H1:** Under KPI falsification on $b=1$ of 3 redundant sources, a SafeSlice-style projection shield gives almost none of its clean-condition violation reduction. | URLLC violation rate; *retained protection* = (unshielded − shielded) under attack ÷ (unshielded − shielded) when clean | Retained protection ≤ 30% across attack magnitudes | Retained protection ≥ 70%. The point-estimate shield is then robust enough, and the paper's premise collapses. **Run this experiment first.** |
| **RQ2.** Does a trust-conditioned set-valued shield restore protection, and at what cost? | **H2:** With $\nu\ge2b+1$, it lowers URLLC violation rate relative to (a) a point-estimate shield and (b) **the same point-estimate shield fed by an upstream KPI-poisoning filter** (Multi-Layer-Defence-style). Its overhead in clean conditions stays ≤ 5% of eMBB throughput. | Violation rate; eMBB throughput; PRB over-provisioning | Statistically significant reduction vs. both, overhead within bound | No significant gain over (b): an upstream filter is then enough. Or overhead > 5%: too conservative to deploy. |
| **RQ3.** Does performance follow the identifiability boundary? | **H3:** Violations stay low for $b<\nu/2$ and rise sharply once $b\ge\nu/2$. Fallback occupancy rises at the same point. A stealthy attacker who stays inside $\kappa\sigma$ achieves bounded gain, which scales roughly with $\kappa\sigma$. | Violation rate and fallback occupancy vs. $b/\nu$; attacker gain vs. $\kappa$ | The phase transition sits where the theory predicts | Collapse at $b<\nu/2$ (the mechanism is broken). Or no collapse at $b\ge\nu/2$ (the evaluation is too easy or leaking information). |
| **RQ4.** When does a source stop helping? | **H4a:** For IDS and prediction sources there is a reliability crossover (IDS AUC or poisoning rate; predictor coverage or bias) below which including the source *increases* SLA violations for a controller that trusts it directly. **H4b:** Trust conditioning moves that crossover to lower reliability, so the source stays useful longer. | Violation rate vs. source reliability, with and without the source | A crossover exists and shifts with trust conditioning | No crossover (sources never hurt), or trust conditioning does not move it |
| **RQ5.** Does corroborated security action reduce damage when attacks and faults coincide? | **H5:** When a DDoS on mMTC coincides with a real gNB fault, requiring corroboration before rate-limiting lowers total SLA violations relative to acting on IDS alone, *including* when the IDS is poisoned. | Violation rate across all slices; false-isolation slots | Lower violations and fewer false isolations | More violations, because the corroboration delay lets the real attack do more damage than false isolations cost |

**Evidence type:** all results are **interventional within the simulator**, because you inject the corruption. They support causal claims about the mechanism *under the simulator's dynamics*. External validity is a separate argument (§12). Prediction metrics such as detector AUC are reported only as independent variables, never as outcomes.

---

## 9. Proposed technical contribution (single, scoped)

**Primary contribution.** A trust-conditioned set-valued safety shield (§7.7–7.10) that wraps any slicing policy, plus three experimental findings:
1. Point-estimate shields fail together with the controller when inputs are corrupted (H1).
2. Performance follows the identifiability boundary (H3).
3. Each intelligence source has a reliability crossover (H4).

**Deliberately excluded from the core:**
- *A new RL algorithm.* The shield works with any policy. That is a strength, and it avoids competing with robust-RL research.
- *A new trust model.* Use Beta/subjective-logic reputation and cite it.
- *A new federated IDS.* The federated IDS only **generates** IDS outputs of varying reliability, for H4 and the Byzantine scenario.
- *Explainability as a claim.* Report the shield's logged reasons as qualitative evidence only.

**Optional separate short paper** (do not merge): the per-slice cost of Byzantine-robust aggregation in a slice-partitioned federated IDS. Read Parsa et al. (ICLR 2026), RFCL and the truncated-quadratic aggregator first. Its novelty is narrower than the earlier review suggested.

---

## 10. Experimental design

### 10.1 Environment

- **Simulator:** your own discrete-time, multi-cell, multi-slice fluid-queue simulator in Python/NumPy, following §7.1, wrapped as a Gymnasium environment.
  - Why your own: the corruption injection points and the redundant sources must be controllable, and existing environments do not provide them.
  - Existing tools are reference points only: jjalcaraz-upct/network-slicing (old gym/TensorFlow dependencies), Py5cheSim (SimPy, not Gym), OpenRAN Gym (needs Colosseum).
- **Redundancy:** for each cell, use at least 3 sources that bound the delivered capacity and arrival rate. Vary $\nu\in\{2,3,5\}$ to test H3.
- **Traffic:**
  - Synthetic Markov-modulated arrivals for each slice.
  - Optionally drive them with public traces. The Telecom Italia Milan dataset (Barlacchi et al., *Scientific Data* 2015, bg) is well known; check its licence. Use the per-slice traces from the Colosseum/OpenRAN Gym datasets if they are accessible.
- **IDS outputs:** train a detector on 5G-NIDD (IEEE Data Descriptions 2025, DOI 10.21227/xtep-hv36), centrally and federated (Flower), with Byzantine fractions $\beta\in\{0,0.1,0.2,0.3\}$. **Record the empirical score distributions** for benign and attack windows at each $\beta$. During simulation, sample IDS scores from these distributions, conditioned on the true $a_{k,t}$. This keeps real detector error structure without needing packet-level simulation. Note the limitation: there is no feedback between controller actions and detector input.
- **Fault predictions:** a simple forecaster (e.g., gradient boosting or a small LSTM) on simulated capacity-degradation precursors. Then inject controlled bias, miss rate and false-alarm rate.

### 10.2 Scenarios (each swept over a severity parameter)

| ID | Scenario | Parameter swept |
|---|---|---|
| S0 | Clean telemetry | — (calibration and overhead) |
| S1 | Noisy telemetry | $\sigma_j$ × {1, 2, 4} |
| S2 | Falsified KPIs (oblivious / greedy / stealthy-adaptive) | $b\in\{0,1,2\}$ of $\nu$; magnitude $\epsilon$ |
| S3 | Poisoned IDS outputs | score shift $\epsilon_{\text{IDS}}$; FPR inflation; targeted flips on one slice |
| S4 | Incorrect fault predictions | bias; miss rate; false-alarm rate; interval under-coverage |
| S5 | Missing intelligence | $p^{\text{miss}}$ per source; whole-source outage (IDS offline, predictor offline) |
| S6 | Byzantine federated clients | $\beta$ (through the recorded IDS score distributions) |
| S7 | Benign sensor faults | stuck-at, drift (tests the benign-corruption vs. malicious distinction) |
| S8 | **Compound:** DDoS on mMTC + gNB capacity fault + falsified KPI on one source + poisoned IDS | all at once; plus the adversary timing the attack to the fault |

### 10.3 Metrics

- **Per-slice SLA:** violation rate, violation severity (mean excess over the threshold), URLLC p99 delay.
- **Efficiency:** eMBB throughput, PRB utilisation, over-provisioning.
- **Assurance behaviour:** fallback occupancy, number of switches, false-fallback rate in S0, false-isolation slots.
- **Recovery:** time to recover after attack or fault onset (the metric from Tashman and Cherkaoui).
- **Adversary:** attacker gain, i.e. extra violations relative to clean conditions on the victim slice.

### 10.4 Statistical protocol

- At least 10 seeds per configuration.
- Paired comparisons on identical traffic and attack realisations.
- Report bootstrap 95% CIs and effect sizes. Use Holm correction across scenario families.
- **Tune every method on a separate set of validation scenarios. Test on held-out attack types and magnitudes**, including the stealthy-adaptive attacker, which no method sees during tuning.

---

## 11. Baseline and ablation strategy

### 11.1 Baselines

**Every baseline receives the same raw sources** (all KPI sources, the IDS score, the prediction), so comparisons are fair.

| ID | Baseline | What it represents |
|---|---|---|
| B0 | Static priority reservation (also the fallback $\pi_0$) | conventional scheduling |
| B1 | Reactive threshold re-allocation plus IDS-triggered isolation | conventional security-aware operation |
| B2 | PPO with penalty reward (inputs averaged across sources) | standard RL slicing |
| B3 | PPO-Lagrangian **and** SafeSlice-style projection shield (public code) | safe RL, point-estimate shield |
| B4 | B3 behind an **upstream KPI-poisoning filter** (detector drops or imputes flagged reports, as in the Multi-Layer Defence design) | **current state of the art for telemetry integrity.** The most important comparison. |
| B5 | Trust-aware RL: PPO with per-source trust scores $\tau_j$ appended to the observation | "trust-aware RL" as the field would naively do it |
| B6 *(optional, compute-permitting)* | Adversarially trained PPO (SA-PPO-style), with the B3 shield | robust-RL alternative |
| **P** | Proposed shield wrapped around B2's and B3's policies | the proposal (also shows policy-agnosticism) |
| O1 | Oracle-trust shield (knows $\mathcal{C}_t$) | upper bound on what trust estimation can deliver |
| O2 | Oracle-state shield (knows $s_t$) | upper bound on what any shield can deliver |

The oracles matter. They split the remaining gap into *trust-estimation error* (P vs. O1) and *set conservativeness* (O1 vs. O2).

### 11.2 Ablations of P

| Ablation | Question it answers |
|---|---|
| −consistency (trust from reputation only) | Is cross-source checking necessary? |
| −reputation (consistency only, no memory) | Does memory help against intermittent or stealthy attacks? |
| set → trust-weighted point estimate | **Is the set-valued reasoning itself the active ingredient?** This is the key ablation. |
| −dynamic consistency ($\mathcal{S}^{\text{dyn}}$) | Does reachability-checking defeat slow-drift attacks? |
| −epistemic margin / −aleatoric margin | Which uncertainty term matters, and in which scenarios? |
| −corroboration rule for $\rho$ | Does corroboration reduce false isolations (H5)? |
| −fallback (least-violating action when infeasible) | Value of fallback |
| −hysteresis | Chattering cost |
| −IDS source / −prediction source | Contribution of each source (input to H4) |

---

## 12. Feasibility assessment

| Component | Effort | Compute | Risk |
|---|---|---|---|
| Fluid-queue multi-cell slicing simulator plus corruption injection | 3–5 weeks | laptop CPU | Low. You fully control it. Main risk is bugs. Unit-test against queueing theory. |
| Set estimation and QP shield | 2–4 weeks | CPU; small convex QP per step (cvxpy/OSQP) | Low–medium. Box approximation keeps it tractable. |
| PPO / PPO-Lag baselines | 2–3 weeks | roughly 10⁶ steps per policy; tens of minutes to a few hours on CPU with vectorised envs; a free Kaggle/Colab GPU is optional | Medium. RL tuning takes time. Mitigation: the shield is policy-agnostic, so a mediocre PPO is acceptable as long as all baselines use the same one. |
| SafeSlice port | 1–2 weeks | CPU | Medium. Its code targets its own environment, so you will re-implement the projection idea. |
| IDS on 5G-NIDD + federated (Flower) + Byzantine runs | 2–3 weeks | CPU or a free GPU; small tabular models | Low |
| Experiment sweeps (≈9 scenarios × severities × ~10 methods × 10 seeds) | 2–4 weeks wall-clock | **evaluation only**; policies are trained once, so this is cheap | Low |
| Adversarial training (B6) | 2+ weeks | heaviest item | Medium–high. Drop it if time is short and say so. |
| Writing | 4–6 weeks | — | — |

**Overall:** about 5–7 months part-time for one person, using only open-source tools (Python, Gymnasium, Stable-Baselines3 or CleanRL, cvxpy/OSQP, Flower, scikit-learn/PyTorch) and free compute. This is feasible. The demanding parts are **experimental discipline** (fair baselines, held-out attacks, oracles) and **writing the threat model precisely**, not hardware.

**Kill criterion (decide by week 6):** run H1 first, with only the simulator, B3 and S2. If the point-estimate shield keeps ≥70% of its protection under falsification, the paper's premise is wrong. In that case, pivot to the separate Byzantine-FL study or to H4 (source-reliability crossovers) as a standalone measurement paper.

---

## 13. Limitations and threats to validity

**Internal validity**
- **Circular evaluation (the biggest risk).** If the shield's nominal model $\hat d,\hat c,h_j$ equals the simulator's true dynamics, the shield is perfect by construction. *Mitigation:* fit the nominal model from logged data, give it a structurally simpler form, and inject parameter mismatch. Report results as a function of model mismatch.
- **Baseline under-tuning.** *Mitigation:* the same tuning budget for every method, and published hyperparameters.
- **Attack selection bias.** *Mitigation:* held-out attack families, plus the stealthy-adaptive attacker designed **against your own shield**.

**Construct validity**
- The delay proxy $q/c$ is not real per-packet latency. "SLA violation" is a simulator construct. Present the results as relative comparisons.
- IDS outputs are sampled from recorded score distributions. That keeps error rates realistic but drops the feedback loop between controller actions and detector inputs.

**External validity**
- **Redundancy is assumed.** The guarantees need $\nu\ge2b+1$ independent sources for each state component. Real deployments may not expose UE-side, core-side and neighbour-cell measurements to the RIC with comparable timing. State this as the main deployability caveat. Your H3 result shows exactly what happens without it.
- 5G-NIDD has no slice labels and covers only a few attack families, mostly volumetric.
- Fluid models leave out MAC/PHY detail (HARQ, scheduling granularity). Results are not testbed results.
- Nothing is validated on Colosseum or OAI. Say so plainly and leave it as future work.

**Conclusion validity**
- Many scenarios × methods means many comparisons. Use family-wise correction, report effect sizes, and avoid claims based on one seed.

**Scope honesty**
- The contribution is incremental-to-moderate and transfers ideas from CPS secure estimation. Say so in the paper. Reviewers who know control theory will respect the citation and punish its absence.
- An attacker who controls a majority of sources defeats any mechanism. H3 exists to show you know where that boundary is.

---

## Sources (new in this report; see literature-review.md for the rest)

- Alimohammadi et al., Multi-Layer Defence — https://arxiv.org/abs/2512.01596 ; https://research.aston.ac.uk/en/publications/toward-a-multi-layer-defence-framework-for-securing-near-real-tim/
- Alimohammadi et al., KPI Poisoning — https://arxiv.org/abs/2505.05537 ; https://research.aston.ac.uk/en/publications/kpi-poisoning-an-attack-in-open-ran-near-real-time-control-loop/
- Robust anomaly detection in O-RAN vs data manipulation (LLMs) — https://arxiv.org/abs/2508.08029
- C-RE-ACT — https://arxiv.org/abs/2607.25828
- Ameur, Brik, Ksentini — https://www.eurecom.edu/en/publication/8565
- Raina et al., To Trust or Not to Trust — https://arxiv.org/abs/2507.17494
- Cohen et al., conformal URLLC — https://arxiv.org/abs/2302.07675
- Conformal Lyapunov Optimization — https://arxiv.org/abs/2503.00486
- Counterfactual KPI analysis — https://arxiv.org/abs/2410.00150
- Neural Simplex — https://arxiv.org/abs/1908.00528 ; Black-Box Simplex — https://www3.cs.stonybrook.edu/~stoller/papers/nfm2020.pdf
- Shielding (Alshiekh et al.) — https://arxiv.org/abs/1708.08611
- Verification-guided falsification — https://arxiv.org/abs/2506.03469
- Optimality vs adversarial robustness — https://arxiv.org/abs/2512.01228
- Sensor-drift robust PPO (ICLR 2026) — https://arxiv.org/abs/2603.04648 ; masked training (CoRL 2025) — https://proceedings.mlr.press/v270/skand25a.html
- Multi-task robust DRL for resource allocation — https://arxiv.org/abs/2304.12660
- Fawzi, Tabuada, Diggavi — https://arxiv.org/abs/1205.5073 ; set-based secure estimation — https://arxiv.org/abs/2309.05075 ; secure estimation theory and design — https://arxiv.org/abs/1904.01869 ; CPS cyber-resilience survey — https://arxiv.org/abs/2302.05402 ; Ding et al. survey — https://scholars.cityu.edu.hk/en/publications/secure-state-estimation-and-control-of-cyber-physical-systems-a-s/
- Secure distributed NDT (Zhang et al.) — https://arxiv.org/abs/2407.01917 ; DT networks for 6G review — https://arxiv.org/abs/2608.12267
- Trust-aware slice (2020) — https://arxiv.org/abs/2006.03205 ; subjective-logic slice/shard allocation — https://openaccess.city.ac.uk/id/eprint/37513/ ; cyber resilience review — https://arxiv.org/abs/2512.22721 ; reputation survey — https://doi.org/10.1145/3572717
- ZT-RIC — https://arxiv.org/abs/2411.07128 ; xApp attestation — https://arxiv.org/abs/2609.24296 ; zero-trust O-RAN — https://arxiv.org/abs/2511.18568
- Forecasting and DRL slicing — https://arxiv.org/abs/2309.00489 ; Lotfi & Afghah — https://arxiv.org/abs/2401.06922 ; xSlice — https://arxiv.org/abs/2509.14343
- Black-box evasion on O-RAN apps — https://arxiv.org/abs/2510.18160 ; graph-RL connection management — https://arxiv.org/abs/2405.03891
- Heterogeneity-robust FL: cluster-weighted aggregation — https://arxiv.org/abs/2503.22971 ; RFCL — https://eprints.lancs.ac.uk/204514/ ; truncated-quadratic — https://arxiv.org/abs/2607.10970 ; ProDiGy — https://arxiv.org/abs/2509.09534 ; Byzantine-robust representation learning — https://arxiv.org/abs/2609.36660 ; FL robustness/fairness survey — https://arxiv.org/abs/2311.06750
- Simulators: https://github.com/jjalcaraz-upct/network-slicing ; https://github.com/Bshbhs/Py5cheSim ; OpenRAN Gym — https://arxiv.org/abs/2202.10318
- DRL 6G AI-RAN survey — https://arxiv.org/abs/2608.14877 ; Tashman & Cherkaoui — https://arxiv.org/abs/2604.01049 ; SafeSlice — https://arxiv.org/abs/2503.12753 ; VeriRAN — https://www.tkn.tu-berlin.de/bib/basaran2026veriran/ ; OpenTwin — https://arxiv.org/abs/2605.24662 ; AI verification in O-RAN — https://arxiv.org/abs/2510.18417 ; Rogue Cell — https://arxiv.org/abs/2505.01816
