# Mathematical Formulation (as implemented)

This file describes exactly what the code computes. Every symbol points to the module that implements it. The research motivation is in [research-gap-validation.md](../research-gap-validation.md) §7; this document records where the implementation narrows or departs from that plan.

## 1. Simulated system ([slice_safety_shield/sim/network.py](../slice_safety_shield/sim/network.py))

The model is one target cell (gNB-0) serving slices $k \in \{\text{URLLC}, \text{eMBB}, \text{mMTC}\}$ in slots of $\Delta = 0.1$ s, which is one Near-RT RIC control period.

| Quantity | Model |
|---|---|
| Available PRBs | $N_t = N\,(1 - f_t)$, with $N = 106$. Faults $f_t \in [0.3, 0.6]$ arrive at a rate of 1/1500 per slot and last 40–150 slots; an injected failure can set any $f_t$. 85% of faults emit a degradation precursor 5–20 slots in advance, and benign false precursors also occur. |
| Spectral efficiency | $\eta_{k,t}$ follows an AR(1) process around the slice mean (2.0 / 4.5 / 1.2 bit/s/Hz) with 1.5% innovation per slot. |
| Hidden link efficiency | $e_{k,t} \sim U(0.85, 0.95)$, i.i.d. per slot (BLER/HARQ). **The shield does not know this value.** |
| Service rate per PRB | $r_{k,t} = \eta_{k,t} \cdot 0.36\,\text{MHz} \cdot e_{k,t}$ (Mbit/s per PRB) |
| Legitimate load | A Markov-modulated regime (low / medium / high) multiplied by lognormal noise ($\sigma = 0.15$). URLLC additionally has 2.5× bursts. Load is policed to the contract peak (assumption A4). |
| Attack traffic | $M_{k,t}$ (DDoS) adds traffic and devices to a slice. |
| mMTC signalling overhead | $0.002 \times$ active devices PRBs, using the **true** device count. |
| Capacity | $c_{k,t} = \max(x_{k,t} N_t - o_{k,t},\,0)\cdot r_{k,t}$ |
| Queue | $q_{k,t+1} = \min\big([q_{k,t} + \rho_{k,t}(A_{k,t}+M_{k,t})\Delta - c_{k,t}\Delta]^+,\ B_k\big)$; buffer overflow counts as packet loss. |
| Delay | $d_{k,t} = 1000\,\big(q_{k,t+1}/c_{k,t} + \tfrac{u}{2(1-u)}\,\tfrac{\text{pkt}_k}{c_{k,t}}\big) + d^{\text{base}}_k + \text{Exp}(0.5)$ ms, where $u$ is utilisation (an M/D/1-like intra-slot term **not present in the shield's model**). |
| SLA violation | $v_{k,t} = \mathbb{1}[d_{k,t} > D_k \lor \text{loss}_{k,t} > L_k]$, with $D = (10, 150, 1000)$ ms and $L = (0.1\%, 2\%, 1\%)$. |

**Action.** PRB shares $x_t \in \Delta^3$, with per-slice minimum shares of (4%, 5%, 6%). The security orchestrator separately sets an admission factor $\rho_{k,t} \in \{0.5, 1\}$ for non-URLLC slices.

## 2. Evidence sources and compromise classes ([slice_safety_shield/telemetry/sources.py](../slice_safety_shield/telemetry/sources.py))

| Class | Reports | Noise | Freshness |
|---|---|---|---|
| `gnb0` | E2 KPM (ingress, delivered, buffer, delay, PRB use, $N_t$) **plus UE CQI → $\eta$** | 3% (KPM), 5% + 0.15 quantisation (CQI) | slot $t$ |
| `core` | UPF offered load and delivered volume (ACK-derived, assumption A3), own allocation | 2% | slot $t-L$, with $L = 1$ by default |
| `nb` | Neighbour-cell coarse $\eta$ and outage detection ($N_t$) | 12% (η), 6% (N) | slot $t$ |
| `ids` | $P(\text{attack})$ per slice from a logistic detector on a separate N3 tap | learned | slot $t$ |
| `pred` | $P(\text{fault within 10 slots})$ from a logistic precursor model | learned | slot $t$ |

UE CQI is relayed by gNB-0, so it sits **in the `gnb0` class**. It is never counted as independent evidence against a compromised gNB-0.

## 3. Four kinds of unreliability (kept separate in code)

| Kind | Where it lives | Treatment |
|---|---|---|
| Benign measurement noise | `TelemetrySystem` (Gaussian, multiplicative) | Honest intervals $\pm\kappa\sigma$ |
| Aleatoric uncertainty (traffic, channel) | simulator | Arrival growth bound $g_k$ (95% quantile) plus a split-conformal delay margin $\mu_k$ |
| Epistemic / model error (hidden $e$, intra-slot queueing, jitter) | nominal model vs simulator | Tolerance `eff_tol` and conformal margin, both fitted from logs |
| Benign sensor faults | `SensorFault`, `MissingSource`, `TelemetryDelay` | Consistency checks and reputation; labelled "stuck-at", "missing" or "inconsistent" |
| Malicious manipulation | `KPMFalsification` (K0/K1/K2), `CompromisedSource`, `IDSPoison`, `PredictionAttack`, DDoS | Set-valued voting under a compromise budget $b$; never averaged away |

## 4. Trust-conditioned plausible set ([slice_safety_shield/estimation/state_set.py](../slice_safety_shield/estimation/state_set.py))

For each quantity $z \in \{A_k, q_k, \eta_k, N\}$, every usable source $j$ provides an honest-noise interval $I_j$. The core report is widened by $g_k^{L}$ for staleness; the core rate bound is one-sided, $[\text{delivered}/(\text{PRB}\cdot \text{bw}\cdot e_{\max}),\ \infty)$.

**Voting.** Let $n'$ be the number of sources that are present and not excluded, and let $b' = \max(0, b - \#\text{excluded})$. Then

$$\mathcal{S}(z) = \operatorname{hull}\{\,v : |\{j: v\in I_j\}| \ge n'-b'\,\} \cap \text{prior}(z).$$

If $n' - b' \le 0$, the set is the prior (status `prior`). If no value reaches the required coverage, the hull of all intervals is used (status `inconsistent`) and the controller is told.

**Backlog.** The second source for $q_k$ is a core-only interval propagated by conservation, $q' = q + (A - D)\Delta$, using interval arithmetic. It is reset to 0 when the delivered volume falls below the *minimum possible* capacity (work conservation). It is then advanced to "now" using the controller's own recent allocations.

**Set-membership filtering** (assumption A5): $\mathcal{S}_t(\eta) \leftarrow \mathcal{S}_t(\eta)\cap \mathcal{S}_{t-1}(\eta)\cdot[1-\delta, 1+\delta]$ with $\delta = 5\%$. If the intersection is empty the filter resets.

**Rate.** $r \in [\eta_{lo}\,\text{bw}\,\hat e(1-\tau_e),\ \eta_{hi}\,\text{bw}\,\hat e(1+\tau_e)]$, with $\hat e$ and $\tau_e$ fitted from logs.

**Arrival base.** $A^{\text{base}} = \max(A_t, \bar A_t)$, where $\bar A$ is an exponentially weighted average ($\lambda = 0.6$). This is applied to both interval ends.

**Trust.** Each class keeps a Beta reputation with forgetting $\omega = 0.97$:
- Evidence of $+1$ or $-1$ comes from a leave-one-out majority check on every quantity where at least two other usable sources agree. Agreement with a single other source counts as $+0.3$.
- IDS evidence comes from corroboration with the plausible load set.
- Predictor evidence comes from hindsight: did $N$ drop within 10 slots?
- A class is excluded when trust $< 0.35$ and readmitted when trust $> 0.6$. **Excluded classes consume the compromise budget**, so exclusion never weakens the guarantee. It only lets the remaining honest sources tighten the set.

**Soundness claim** (tested empirically in `tests/test_integration.py`). The true value lies in $\mathcal{S}(z)$ if all of the following hold:
1. at most $b$ of the state classes `gnb0`, `core`, `nb` are compromised;
2. honest noise stays within $\pm\kappa\sigma$;
3. A1–A5 hold.

Measured coverage is above 95% under ε = 16 falsification. It is not 100%, because Gaussian tails, CQI quantisation and model error exceed the bands occasionally.

## 5. Safety constraint and shield ([slice_safety_shield/estimation/nominal.py](../slice_safety_shield/estimation/nominal.py), [slice_safety_shield/shield/shields.py](../slice_safety_shield/shield/shields.py))

The nominal requirement for slice $k$ is

$$n^{\text{req}}_k(A, q, r) = \max\left(\frac{q + g_k A\Delta}{r\,(D_k - d^0_k - \mu_k + \Delta)},\ \frac{q + g_kA\Delta - B_k}{r\Delta}\right) + o_k .$$

This is monotone: increasing in $A$ and $q$, decreasing in $r$. The worst case over the box is therefore attained at the vertex $(A^{\text{base}}_{hi}, q_{hi}, r_{lo})$, and the proposal is evaluated at $N_{lo}$.

**Shield rule.** URLLC is a *hard* constraint; eMBB and mMTC are *soft*.
1. Approve $x$ if $x_k N_{lo} \ge n^{\text{req}}_k$ for every $k$.
2. Otherwise project to the closest allocation. Deficient slices are raised by taking PRBs from other slices' surplus above their own requirement. For the hard constraint only, PRBs may additionally be taken from soft slices down to their minimum share.
3. If the URLLC requirement alone exceeds $N_{lo}$, or (for SET) the URLLC evidence is `inconsistent` or has no usable source, enter **fallback**.

**Fallback.** URLLC gets enough PRBs for its contract peak at the worst prior efficiency (capped at 50%), mMTC gets overhead plus its medium-regime load at prior efficiency, and eMBB gets the rest. Hysteresis: enter after 2 consecutive triggers, exit after 5 clean slots.

**Every baseline uses the same model, margin, growth bound and projection.** They differ *only* in the state given to the shield:
- **S1**: gNB-0 point estimate
- **S1iso**: S1 with the URLLC requirement scaled so that clean URLLC PRBs match SET
- **Smean / Smed**: mean / median over redundant sources
- **Sfilt**: S1 behind an autoencoder KPM-poisoning filter
- **O2**: true state
- **SETmid**: the midpoint of the set (an ablation)

## 6. Guarantees, and where they stop

- **Holds:** URLLC is protected whenever the true state is inside the set *and* the nominal model plus margin upper-bounds the real delay. With $\le b$ compromised classes, honest noise within the bands, and the fitted conformal margin, the residual violation rate in clean conditions is the conformal miss rate (about 5% of accepted decisions) times the probability that the margin is actually needed.
- **Does not hold:**
  - when more than $b$ classes collude;
  - when $\kappa$-band assumptions are violated by heavy-tailed noise;
  - for packet-level timing that the fluid model does not represent;
  - when A3 (an ACK-based delivered counter at the core) is unavailable in a real deployment.
- **Identifiability:** with $n'$ sources and $b' \ge n'/2$, voting degenerates to the union hull. The set stays *sound* but becomes conservative. This is the ν = 2 regime, and the trade-off is measured in the experiments.
