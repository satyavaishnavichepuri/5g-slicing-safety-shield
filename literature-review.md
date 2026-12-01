# Trustworthy, Resilient AI Orchestration for 5G/6G Network Slicing — Literature Review and Gap Analysis

*Scope: 2022 – November 2026, weighted to 2025–2026. Compiled 30 Nov 2026.*

---

## 0. Read this first: how far to trust this review

- **Every paper listed was found through a live web search during this review.** Titles, authors, venues and identifiers come from arXiv listings, publisher pages, institutional repositories or DOAJ. Nothing here is invented. However, **for most papers I read the abstract, listing or search excerpt, not the full PDF.** Numbers marked *"reported"* are the authors' own claims. I did not reproduce them.
- **Peer-review status** appears in every entry, using these labels:
  - **[PR]**: peer-reviewed (journal or conference)
  - **[PR-acc]**: accepted but not yet in proceedings
  - **[PP]**: preprint (arXiv / Research Square)
  - **[STD]**: standards or industry body
- Some fields are blank or marked "not verified" because I could not confirm them. **Before you cite anything, open the paper and check the bibliographic data**, especially author order and DOI.
- A few foundational papers from before 2022 appear as background, marked *(background)*. They are needed to explain the 2022–2026 work but are not the focus.
- This review is broad but not exhaustive. IEEE Xplore and ACM DL full-text search, which I cannot run, would turn up more conference papers. Section 9 says where you should search further before claiming novelty.

---

## 1. Structured literature review

### A. AI-driven slicing, DRL for RAN, and safe/constrained RL (topics 1–3)

**A1. SafeSlice: Enabling SLA-Compliant O-RAN Slicing via Safe Deep Reinforcement Learning** [PR]
- *Authors:* Ahmad M. Nagib, Hatem Abou-Zeid, Hossam S. Hassanein. *Year/venue:* 2025, IEEE ICMLCN 2025. *URL:* https://arxiv.org/abs/2503.12753 (code: github.com/ahmadnagib/safe-slice)
- *Problem:* DRL slicing policies that work in simulation violate latency SLAs once deployed in conditions they have not seen.
- *Method:* Separates cumulative (trajectory-wise) from instantaneous (state-wise) latency constraints. A safety layer uses a supervised cost model to project each proposed action onto the nearest safe action.
- *Environment:* O-RAN slicing simulation that includes real VR-gaming traffic.
- *Metrics:* Cumulative latency, rate of instantaneous violations, resource consumption.
- *Findings (reported):* Up to 83.23% lower cumulative latency, 93.24% fewer instantaneous violations and 22.13% lower resource use than the baselines. Stays robust when SLA thresholds change.
- *Limitations:* The cost model and the policy both read the **same KPI observations**, so the safety layer assumes the telemetry is honest. There is no adversary and no infrastructure failure. The safety guarantee is only as good as the learned cost model.
- *Unsolved:* What happens to the safety layer when its inputs are corrupted, falsified or missing.

**A2. RSLAQ – A Robust SLA-driven 6G O-RAN QoS xApp using deep reinforcement learning** [PP; a related "SLAQ" item is listed as published Nov 2025 on the QUB portal, and I have not confirmed whether it is the same work]
- *Authors:* Noe M. Yungaicela-Naula, Vishal Sharma, Sandra Scott-Hayward. *Year:* 2025. *URL:* https://arxiv.org/abs/2504.09187
- *Problem:* Keeping SLAs in O-RAN under changing conditions while avoiding conflicts between controllers.
- *Method:* A DRL xApp that monitors RAN KPIs and embeds SLA constraints in its decisions.
- *Findings (reported):* Operational reliability above 95% in challenging scenarios.
- *Limitations:* In the abstract, "robust" means robust to scenario variability. **I found no evaluation against adversarial or corrupted telemetry.**

**A3. OnSlicing: Online End-to-End Network Slicing with Reinforcement Learning** *(background, CoNEXT 2021)*. Uses Lagrangian primal-dual constraint handling and a **baseline-switching** fallback to a safe rule-based policy when violations are predicted. https://arxiv.org/abs/2111.01616
- *Why it matters here:* It is an early example of a safe fallback, and the fallback is triggered by the agent's **own** predictions. Gap 2 below builds on this.

**A4. Safe and Accelerated DRL-based O-RAN Slicing: A Hybrid Transfer Learning Approach** [PP; peer-review status not verified]. Nagib et al. https://arxiv.org/abs/2309.07265. Uses transfer learning to make early, exploratory deployment safer.

**A5. Deep Reinforcement Learning for 6G AI-RAN: A Comprehensive Survey** [PP]
- *Authors:* Jie Lu, Peihao Yan, Qijun Wang, Ruxin Lin, Huacheng Zeng (Michigan State). *Year:* Aug 2026. *URL:* https://arxiv.org/abs/2608.14877
- *Relevant content:* Separates adversarial robustness from non-adversarial distribution shift. Notes that O-RAN telemetry passes through E2 nodes, the shared RIC data layer and xApps before it affects a decision, which widens the attack surface. Says direct formal verification of neural xApp policies is still underdeveloped, mainly because it does not scale. Lists runtime-assurance designs that switch to a verified baseline. **Use this as your up-to-date map of the field.**

**A6. Federated DRL for O-RAN slicing.** Abouaomar et al., *Federated Deep Reinforcement Learning for Open RAN Slicing in 6G Networks* [PP/PR, venue not verified], https://arxiv.org/abs/2206.11328. *Federated DRL for Resource Allocation in O-RAN Slicing*, https://arxiv.org/abs/2208.01736. *SliceFed*, https://arxiv.org/abs/2603.11390 [PP, 2026].
- *Gap they share:* All three assume **honest** participants. None evaluates malicious gNB or MVNO agents.

**A7. Survey context.** *Deep Reinforcement Learning for End-to-End Network Slicing: Challenges and Solutions*, https://arxiv.org/abs/2207.14766. Polese et al., *Understanding O-RAN: Architecture, Interfaces, Algorithms, Security, and Research Challenges*, IEEE Communications Surveys & Tutorials, 2023 [PR]. I cited the second from memory, so verify its DOI.

### B. Federated intrusion detection, Byzantine robustness, non-IID data, and DDoS slice isolation (topics 4–7)

**B1. FLAccShield (federated DDoS detection across 5G slices)** [PR]
- *Authors:* Md Mahibul Hasan, Aymen Ben Said, Karamveer Singh Sidhu, Nashid Shahriar, Sajal Saha. *Year/venue:* 2026, *ITU Journal on Future and Evolving Technologies*, Vol. 7, Issue 2, pp. 233–255. *URL:* https://www.itu.int/pub/S-JNL-VOL7.ISSUE2-2026-A15
- *Problem:* Detecting DDoS across several slices without sharing raw traffic.
- *Method:* Federated IDS with **accuracy-weighted aggregation**. Evaluated in both supervised and unsupervised (anomaly-detection) modes.
- *Findings (reported):* About 3% higher F1 than FedAvg and FedProx on non-IID data (supervised). Within about 0.4–1% of the baselines in the unsupervised mode.
- *Limitations:* From the material I saw, the aggregation is **not designed or evaluated as Byzantine-robust**. It weights clients by accuracy, and a malicious client can inflate its own accuracy. Detection is not connected to any resource-control action.
- *Note:* An earlier preprint, *Distributed Detection of DDoS Attack on 5G Network Slices* (Research Square, doi:10.21203/rs.3.rs-6449209/v1), reports different numbers. Cite the journal version.

**B2. An Intelligent Native Network Slicing Security Architecture Empowered by Federated Learning** [PP]. Moreira et al., Oct 2024. https://arxiv.org/abs/2410.05312
- Federated agents inside each slice detect DDoS and intrusions from generic, non-intrusive telemetry.
- Reported accuracy: about 95.6% on average across the architecture, 99.99% on the deployed slice.
- No Byzantine threat model.

**B3. Benchmark of FedAvg, FedProx, FedPer and SCAFFOLD for 5G slice IDS under non-IID data** [status/venue not verified; Djaidja et al., University of Luxembourg repository]. https://orbilu.uni.lu/handle/10993/60424
- *Key finding (reported):* No FL model matched the centralized model under non-IID conditions.
- *Why it matters:* It is direct evidence that **slice heterogeneity is a structural problem**, not noise.

**B4. Decentralized FL for intrusion detection on 5G-NIDD** [PR, MaLeNe workshop @ NetSys 2025; authors not verified]. https://opus.bibliothek.uni-augsburg.de/opus4/files/125247/125247.pdf
- Peer-to-peer averaging with no central server. Reported F1 ≥ 0.99 on IID data and ≥ 0.93 under severe skew.
- Byzantine clients are not addressed.

**B5. PROTEAN: Federated Intrusion Detection in Non-IID Environments through Prototype-Based Knowledge Sharing** [PR]
- *Authors:* Sara Chennoufi, Yufei Han, Gregory Blanc, Emiliano De Cristofaro, Christophe Kiennert. *Venue:* ESORICS 2025, LNCS, DOI 10.1007/978-3-032-07884-1_6 (from Scopus; verify). https://arxiv.org/abs/2507.05524
- Shares class prototypes instead of full models to cope with non-IID data. I could not confirm its threat model.

**B6. WeiDetect: Weibull Distribution-Based Defense against Poisoning Attacks in Federated Learning for Network Intrusion Detection Systems** [PP]. Sameera K. M., Vinod P., Anderson Rocha, Rafidha Rehiman K. A., Mauro Conti. 2025. https://arxiv.org/abs/2504.04367
- Server-side detection of malicious participants.
- **States explicitly that non-IID data makes benign updates diverge, so poisoned updates are harder to separate.** This tension underpins Gap 3.

**B7. Poisoning studies of federated NIDS**
- Thein, Shiraishi, Morii, *Future Generation Computer Systems*, 2024 [PR]: label-flipping and model poisoning against personalized FL-IDS with heterogeneous data. I verified this through a search snippet only.
- Nowroozi et al., *Federated Learning Under Attack: Exposing Vulnerabilities Through Data Poisoning Attacks in Computer Networks*, 2025 [venue not verified]: https://gala.gre.ac.uk/id/eprint/49321/
- SecureDyn-FL [PP, 2026]: https://arxiv.org/abs/2601.06466
- PenTiDef (decentralized FL-IDS) [PP]: https://arxiv.org/abs/2602.17973

**B8. Provably Robust Federated Reinforcement Learning** [PR]. Fang, Wang, Gong, ACM WWW 2025.
- Shows that existing Byzantine-robust aggregation rules for federated RL can be broken by a "Normalized attack", and proposes an ensemble defense.
- *Relevance:* This is the closest Byzantine-robust FRL work. **I found no paper that applies it to RAN slicing with malicious gNB agents.**

**B9. Background on robust aggregation** *(background)*: Krum (Blanchard et al., NeurIPS 2017), coordinate-wise median and trimmed mean (Yin et al., ICML 2018), FLTrust (Cao et al., NDSS 2021). These are the standard baselines.

**B10. DDoS and slice isolation, non-federated**
- *Slice Isolation-based RL (SIRL)* (2023, actor-critic, reports DDoS damage) and *5G Slice Mutation to Overcome DDoS (SMRL)* (2024, HIT). I found both through search snippets only, so authors and venues are not verified. https://scholar.hit.edu.cn/en/publications/5g-slice-mutation-to-overcome-distributed-denial-of-service-attac/
- Sheikhi and Kostakos (University of Oulu, 2024): unsupervised federated detection of GTP-U DDoS in the 5G core on Open5GS and UERANSIM. https://oulurepo.oulu.fi/handle/10024/49020
- Boualouache et al., *Multi-process Federated Learning with Stacking for Securing 6G-V2X Network Slicing at Cross Borders* [PR, venue not verified]: keeps slices isolated during federated training. https://orbilu.uni.lu/bitstream/10993/60278/

**B11. AI-powered cyber resilience: a reinforcement learning approach for automated threat hunting in 5G networks ("SecureNet-RL")** [PR]. Mrim M. Alnfiai (DOAJ lists one author; verify), *EURASIP J. Wireless Comm. & Networking*, 2025. DOI 10.1186/s13638-025-02497-2
- DQN and PPO with federated multi-agent learning across slices, in NS-3.
- Reported false-positive rate: 4.3%.
- *Caveat:* The authors themselves note that generic datasets such as CIC-IDS2017 lack 5G-specific granularity. Treat the numbers with caution.

**B12. Dataset: 5G-NIDD** [PR]. Samarakoon et al., *Descriptor: 5G Wireless Network Intrusion Detection Dataset (5G-NIDD)*, IEEE Data Descriptions, Vol. 2, 2025. Dataset DOI 10.21227/xtep-hv36. https://arxiv.org/abs/2212.01298
- Collected on the real Oulu 5G test network: two base stations, benign UEs and attackers.
- Covers ICMP, UDP, SYN and HTTP floods, slow-rate DoS, and SYN, TCP-connect and UDP scans.
- **This is the most credible public 5G IDS dataset.** Its limitations: only a few attack families, and **no per-slice labels**, so you must construct slice partitions yourself.

### C. Predictive fault management, digital twins, and GNNs (topics 8–10, 14)

**C1. Graph Neural Network-based Spectral Filtering Mechanism for Imbalance Classification in Network Digital Twin (CF-GNN)** [PP]. Abubakar Isah, Ibrahim Aliyu, Sulaiman Muhammad Rashid, Jaehyung Park, Minsoo Hahn, Jinsul Kim. 2025. https://arxiv.org/abs/2502.11505
- Uses class-specific spectral filters to classify failures in a 5G-core digital twin despite class imbalance.
- arXiv flags substantial text overlap with C2.

**C2. Beyond 5G Network Failure Classification for Network Digital Twin Using Graph Neural Network** [PP]. Isah, Aliyu, Shim, Ryu, Kim. 2024. https://arxiv.org/abs/2406.06595
- Combines a graph Fourier transform with a message-passing neural network.
- *Shared limitation of C1 and C2:* Both **classify** failures. Neither **acts** on them, and neither measures what a classification error costs downstream.

**C3. A Modular DTaaS Architecture for Predictive Slice Management in 6G Systems** [PR-acc, ComManTel 2025]. https://arxiv.org/abs/2511.01989
- Puts a digital twin per slice inside the orchestration loop and defines SLA risk as the predicted probability of violation over a horizon *h*.
- Reported: better SLA compliance, less over-provisioning.
- *Limitation:* Assumes the twin is accurate and the telemetry is honest.

**C4. Network-aware demand prediction for slicing (Garrido et al., EURECOM)** [venue not verified]. https://www.eurecom.fr/publication/7647
- Uses a loss function that encodes provisioning costs instead of plain accuracy. Reported: 73.3% better than accuracy-based predictors and 41.0% better than other predictors on their objective.
- **This is the key methodological precedent for decision-focused evaluation.** It covers *demand* forecasting, not fault or attack prediction.

**C5. OpenTwin: Closed-Loop Digital Twins for Trustworthy Policy Deployment in Open RAN** [PP]. Zifan Zhang, Md Sharif Hossen, Dara Ron, Vijay K. Shah, Yuchen Liu. May 2026. https://arxiv.org/abs/2605.24662
- Learns a simulator configuration that matches live measurements, certifies the twin by re-simulation, calibrates it online, and **checks each xApp action in the twin before it reaches the live network.**
- *Implicit assumption:* The streamed measurements that calibrate the twin are themselves trustworthy.

**C6. Colosseum: The Open RAN Digital Twin** [PR, IEEE OJ-COMS 2024; verify]. Polese et al. https://arxiv.org/abs/2404.17317. The main large-scale emulation platform behind many of the papers here.

**C7. Industry precedent:** Google Cloud (with MasOrange) describes GNNs on a network digital twin that propagate fault signals to predict which services will be affected. This is a blog post [non-academic], not evidence. https://cloud.google.com/blog/topics/telecommunications/graphml-and-digital-twins-enable-autonomous-networks

**C8. GNNs for intrusion detection.** E-GraphSAGE (Lo et al., IEEE/IFIP NOMS 2022) [PR], https://arxiv.org/abs/2103.16329: edge-feature GraphSAGE that classifies flows. *Defending GNN-based NIDS against Structural Adversarial Attacks* [PP, 2026], https://arxiv.org/abs/2608.24454: reports that E-GraphSAGE degrades only when more than about 100 injected nodes are added, and that adversarial training helps. (I saw only a fragment, so verify.)

**C9. Gap that repeats across C1–C7:** Prediction is evaluated by prediction metrics (F1, MAE). I found almost no work on the **prediction → recovery action → SLA outcome** loop, or on how false alarms trigger preemptive reconfigurations that **themselves cause SLA violations.**

### D. Adversarial ML against network control, explainability, verification, and autonomous orchestration (topics 11–13, 15)

**D1. How to Poison an xApp: Dissecting Backdoor Attacks to Deep Reinforcement Learning in Open Radio Access Networks** [PR]. Andrea Lacava et al. (with Maxenti, Bonati, D'Oro, Oprea, Melodia, Restuccia per the author list snippet; verify order), *Computer Networks*, 2025. https://par.nsf.gov/servlets/purl/10638569
- The MalO-RAN framework poisons KPI data during training and delivers a trigger over E2.
- Tests TrojDRL and SleeperNets on the Colosseum dataset and on a live Near-RT RIC.
- Reported attack success rate: up to 0.9.

**D2. ORAN-DEFEND: Subspace Detection and Sanitization of Backdoor DRL xApps in Open RAN** [PP, Jul 2026, Clemson]. https://arxiv.org/abs/2607.06647
- Reported: ≥ 99.5% defense success against four backdoor attacks, **under a subspace assumption**. That assumption is the obvious thing to stress-test.

**D3. Rogue Cell: Adversarial Attack and Defense in Untrusted O-RAN Setup Exploiting the Traffic Steering xApp** [PP]. Eran Aizikovich, Dudu Mimran, Edita Grolman, Yuval Elovici, Asaf Shabtai. May 2025. https://arxiv.org/abs/2505.01816
- *Attack (APATE):* A malicious cell in a multi-operator RAN **falsifies its reported KPIs** and wins 248.5% more UE allocations (reported).
- *Defense (MARRS):* A per-cell LSTM autoencoder trained only on benign data. Reported accuracy 99.2%, F1 0.978.
- *Relevance:* **This is the clearest evidence that telemetry integrity is a real attack surface for AI controllers.** The defense is a separate detector. It is not built into the controller's safety logic.

**D4. Adversarial Attacks in AI-Driven RAN Slicing: SLA Violations and Recovery** [PP]. Deemah H. Tashman, Soumaya Cherkaoui (Polytechnique Montréal). Apr 2026. https://arxiv.org/abs/2604.01049
- A budget-constrained jammer biases DRL slicing decisions.
- Reported: severe SLA violations that depend on the slice, and **a long recovery period** before reward returns to baseline.
- *Relevance:* It quantifies **recovery time** as a metric. It proposes no runtime fallback.

**D5. Ergu, Nguyen, Hwang, Lin et al.: adversarial attacks on DRL-based resource allocation in O-RAN** [PR, includes IEEE TVT, Jan 2025, V2X/7-2x version; verify exact titles]. https://speed.cs.nycu.edu.tw/~ydlin/papers/ Manipulated uplink signals perturb what the DRL agent observes.

**D6. Robust Network Slicing: Multi-Agent Policies, Adversarial Attacks, and Defensive Strategies** [PR, IEEE TMLCN 2024 per my recollection; verify]. Feng Wang, M. Cenk Gursoy, Senem Velipasalar. https://arxiv.org/abs/2311.11206. Jamming against multi-agent DRL slicing, with a Nash-equilibrium policy-ensemble defense.

**D7. Smart Jamming Attack and Mitigation on Deep Transfer RL Enabled Resource Allocation for Network Slicing** [PP/PR, venue not verified]. https://arxiv.org/abs/2410.05153. Reported: eMBB throughput falls 50% and URLLC latency rises 60% under a DRL attacker.

**D8. Habler et al., Adversarial Machine Learning Threat Analysis and Remediation in O-RAN** [PR, *J. Network and Computer Applications*, 2025]. https://arxiv.org/abs/2201.06093. A systematic AML threat analysis, including a demonstrated attack on traffic steering.

**D9. Enhancing O-RAN Security: Evasion Attacks and Robust Defenses for Graph RL-based Connection Management** [PP, 2024]. https://arxiv.org/abs/2405.03891

**D10. EXPLORA: AI/ML EXPLainability for the Open RAN** [PR, ACM CoNEXT 2023 per my recollection; verify]. Fiandrino, Bonati, D'Oro, Polese, Melodia, Widmer. https://arxiv.org/abs/2310.13667 (code: github.com/wineslab/explora)
- Builds an attributed graph from DRL actions to state features, producing post-hoc explanations. It also uses those explanations to **detect and replace performance-degrading actions**, which makes explanation part of the control loop.
- Implemented on Colosseum with OpenRAN Gym slicing and scheduling xApps.

**D11. Enhancing AI Transparency: XRL-Based Resource Management and RAN Slicing for 6G ORAN Architecture** [PP, 2025]. https://arxiv.org/abs/2501.10292. Extends EXPLORA to multiple slices.

**D12. XAI-on-RAN: Explainable, AI-native, and GPU-Accelerated RAN Towards 6G** [PP, Nov 2025]. https://arxiv.org/abs/2511.17514. A GPU explainability xApp that explains the predictions of other xApps.

**D13. On AI Verification in Open RAN** [PP, Oct 2025]. Rahul Soundrarajan, Claudio Fiandrino, Michele Polese, Salvatore D'Oro, Leonardo Bonati, Tommaso Melodia. https://arxiv.org/abs/2510.18417. Decision-tree verifiers run near-real-time consistency checks on DRL slicing and scheduling agents.

**D14. VeriRAN: Explainable and Runtime-Verified Multi-Agent Control for Trustworthy AI-RAN** [PR-acc, poster, Open-AI RAN workshop @ MobiCom 2026]. Osman Tugay Basaran, Falko Dressler (TU Berlin). https://www.tkn.tu-berlin.de/bib/basaran2026veriran/
- AI agents propose actions. A verification shield approves, trims or replaces them.
- Reported: eliminates URLLC SLA violations at a small throughput cost.
- Poster only: no full evaluation is available.

**D15. Verification-Guided Falsification for Safe RL via Explainable Abstraction and Risk-Aware Exploration** [PP, 2025, not telecom-specific]. https://arxiv.org/abs/2506.03469. A shield switches to a fallback policy in high-risk states.

**D16. xApp conflict management**
- Detection and mitigation of indirect conflicts between xApps: https://arxiv.org/abs/2305.13464
- Wadud et al., xApp-level conflict mitigation, energy-saving case, INFOCOM workshop [PR; verify]: https://arxiv.org/abs/2411.03326
- GNN-based conflict reconstruction: https://arxiv.org/abs/2412.14119
- Scheduler-based mitigation: https://arxiv.org/abs/2504.06867
- XAI4C (SHAP-based conflict detection), IEEE Vehicular Technology Magazine 2025 [PR; verify]
- Twin-Fidelity-Aware Resolution of Direct xApp Conflicts [PP, 2026]: https://arxiv.org/abs/2607.22857
- *Relevance:* Interactions between a security xApp and a QoS xApp are a kind of indirect conflict, and none of this work studies them.

**D17. Standards** [STD]
- **O-RAN Alliance WG11 (Security):** threat-modeling report with a dedicated AI/ML threats section and more than 160 threats. Assumes zero trust. Has an AI/ML security work item covering SMO, Non-RT RIC, Near-RT RIC, rApps and xApps. https://www.o-ran.org/blog/o-ran-alliance-security-update-2025
- **3GPP management specifications:** TS 28.530/28.531/28.541 (slice management and network resource model) and TS 28.105 (AI/ML management). I did not check these during this review. Before citing any clause, download the current release from 3GPP.
- *Related review:* Zero-Trust Strategies for O-RAN [PP]: https://arxiv.org/abs/2511.18568

---

## 2. Comparison matrix

Column key:
- **A:** slicing/QoS control
- **B:** intrusion detection
- **C:** fault/prediction
- **D:** adversarial or trust
- **Telemetry assumed honest?**: whether the work assumes the controller's input data is truthful
- **Acts?**: whether the work closes the loop into resource control

| # | Work | Status | A | B | C | D | Telemetry assumed honest? | Acts? | Env. |
|---|---|---|---|---|---|---|---|---|---|
| A1 | SafeSlice | PR | ✔ | | | safety | **Yes** | ✔ | sim + real VR traces |
| A2 | RSLAQ | PP | ✔ | | | | Yes | ✔ | sim |
| A6 | Fed-DRL slicing (×3) | PP/PR | ✔ | | | | Yes; honest agents | ✔ | sim |
| B1 | FLAccShield | PR | | ✔ | | weak | n/a | ✘ | dataset |
| B2 | Moreira et al. | PP | | ✔ | | | n/a | ✘ | testbed |
| B3 | Djaidja et al. | ? | | ✔ | | | n/a | ✘ | dataset |
| B5 | PROTEAN | PR | | ✔ | | ? | n/a | ✘ | dataset |
| B6 | WeiDetect | PP | | ✔ | | ✔ (poisoning) | n/a | ✘ | dataset |
| B8 | Robust FRL | PR | | | | ✔ (Byzantine) | n/a | ✔ (generic RL) | RL benchmarks |
| B10 | SIRL / SMRL | ? | ✔ | ✔ (implicit) | | | Yes; perfect attack knowledge | ✔ | sim |
| B11 | SecureNet-RL | PR | ✔ | ✔ | | | Yes | ✔ | NS-3 |
| C1/C2 | CF-GNN / GFT-MPNN | PP | | | ✔ | | Yes | ✘ | DT data |
| C3 | DTaaS predictive slicing | PR-acc | ✔ | | ✔ | | Yes | ✔ | sim |
| C4 | Garrido et al. | ? | ✔ | | ✔ (demand) | | Yes | ✔ | traces |
| C5 | OpenTwin | PP | ✔ | | ✔ | safety | **Yes; calibrates on live data** | gate | ns-O-RAN |
| D1 | MalO-RAN | PR | ✔ | | | ✔ (backdoor) | — | attack | Colosseum + RIC |
| D3 | Rogue Cell | PP | ✔ (TS) | ✔ (KPI anomaly) | | ✔ (KPI falsification) | **Shows it is not** | detect only | sim + OSC RIC |
| D4 | Tashman & Cherkaoui | PP | ✔ | | | ✔ (jamming) | — | ✘ (no fallback) | sim |
| D6 | Wang et al. | PR? | ✔ | | | ✔ | — | ✔ | sim |
| D10 | EXPLORA | PR | ✔ | | | XAI | Yes | action replacement | Colosseum |
| D13 | AI Verification in O-RAN | PP | ✔ | | | verification | Yes | check | Colosseum data |
| D14 | VeriRAN | PR-acc (poster) | ✔ | | | shield + XAI | Yes (as far as I can tell) | ✔ | sim |

**Read across the "Telemetry assumed honest?" column.** Every safety mechanism in the A, C and D-safety rows trusts the same data plane that D1 and D3 show an attacker can corrupt. This is the most important structural observation in this review.

---

## 3. Map of research intersections

```
                 A: Slicing / QoS control
                 /        |          \
   safe RL (A1-A4)   predictive (C3,C4)   XAI/verify (D10-D15)
          |               |                   |
   A∩D: attacks on DRL slicing (D1,D4,D5,D6,D7) — attack side is well covered;
        integrated runtime defense inside the controller is thin
          |
   A∩B: security-aware slicing (B10 SIRL/SMRL, B11 SecureNet-RL)
        — detection treated as perfect or as a black box inside the reward
          |
   B∩D: Byzantine/poisoning-robust FL-IDS (B6,B7,B8) — mostly generic IoT/NIDS datasets,
        rarely slice-structured; non-IID treated as nuisance, not as slice semantics
          |
   C∩D: trustworthy twins (C5 OpenTwin) — twin trusted to validate the controller,
        but twin itself calibrated on possibly falsified telemetry
          |
   A∩B∩C∩D: no paper found that evaluates a slicing controller whose
            inputs (KPIs, IDS alerts, failure predictions) are jointly unreliable
```

**Solved or mature:**
- DRL and constrained-DRL slicing in simulation.
- Showing that DRL xApps can be attacked, through evasion, poisoning, backdoors and jamming.
- Federated IDS on standard datasets, including some handling of non-IID data.
- Post-hoc explanation of DRL xApps (EXPLORA).

**Partly addressed:**
- Runtime shields and verifiers for xApps (D13, D14, OpenTwin). These are recent and mostly preprints.
- Recovery-time measurement under attack (D4).
- Telemetry-falsification detection (D3), which works as a stand-alone detector.

**Not addressed in what I found:**
1. Safety layers that stay valid when their **own inputs** are untrustworthy.
2. How detector or predictor **error rates** turn into SLA outcomes once a controller acts on them.
3. Byzantine-robust FL where clients are **non-IID by slice type by design**, so robust aggregation may suppress honest minority slices.
4. Interactions between security actions (isolation, rate-limiting) and QoS actions, treated as xApp conflicts.

---

## 4. Assumptions that break under realistic conditions

| Assumption | Where it appears | Why it breaks |
|---|---|---|
| KPI telemetry is truthful and complete | A1, A2, C3, C5, D10, D14 | D3 shows that cells in a multi-operator RAN can falsify KPIs. E2 reports can be delayed or dropped. |
| The safety cost model or twin is accurate | A1, C5 | It is learned from the same distribution. Under attack or failure, the system is in exactly the states the model saw least. |
| Attack state is known to the controller | B10 SIRL/SMRL | Real detectors have false positives and negatives plus latency. A false positive that isolates a slice is itself an SLA violation. |
| FL clients are honest | A6, B1–B4 | O-RAN WG11 assumes zero trust, which rules this out. |
| Outlier ⇒ malicious | B9 (Krum, trimmed mean) | When clients are slices, a URLLC or mMTC client is a legitimate statistical outlier. |
| Prediction accuracy ⇒ good decisions | C1, C2 | C4 shows that accuracy-optimal predictors are not decision-optimal. |
| Fallback is free | A3, D14 | Switching policies causes transients. A conservative fallback over-provisions and starves other slices. |
| Simulation traffic and attacks are representative | nearly all | Few public datasets have slice labels. 5G-NIDD has none. Attacks are mostly volumetric floods. |

---

## 5. Where objectives conflict, and where AI adds new failure modes

**Conflicts between objectives:**
- **Security vs. QoS.** Isolating or rate-limiting a slice suspected of carrying DDoS protects the other slices but violates the suspected slice's SLA whenever the alert is a false positive. The cost is asymmetric: a false positive on URLLC is far more expensive than one on eMBB.
- **Robustness vs. fairness in FL.** Robust aggregation trades statistical efficiency for protection against Byzantine clients, and minority slices pay most of that cost.
- **Safety vs. efficiency.** Conservative shields over-provision. D14 reports a small throughput cost, and SafeSlice reports resource savings only in a benign setting.
- **Explainability vs. latency.** Heavy explanation methods do not fit inside the Near-RT RIC's control budget. A5 makes this point.

**New failure modes introduced by AI controllers:**
1. Backdoored policies (D1).
2. Observation-space evasion (D3, D5).
3. Slow recovery after attack, leaving SLAs exposed over long windows (D4).
4. **Common-mode failure:** the policy and its safety layer share inputs, so a single corruption defeats both. I infer this from the designs listed above; I did not find a paper that names or measures it.
5. Indirect conflicts between independently trained xApps (D16).
6. Feedback loops: a controller's actions change the traffic its IDS sees, which changes the alerts, which changes the actions.

---

## 6. Candidate research gaps

### Gap 1: Common-mode failure of safety layers under untrustworthy telemetry

1. **Why it matters.** Every published xApp safety mechanism I found (SafeSlice's cost model, decision-tree verifiers, VeriRAN's shield, OpenTwin's twin) judges safety from the same KPI stream the policy consumes. If that stream is falsified (D3), stale or missing, the policy and the guard fail together. Most real-world reliability engineering is about exactly this kind of common-mode failure.
2. **What is missing.** Safety work assumes honest inputs (A1, C5, D13, D14). Telemetry-attack work (D3) builds stand-alone detectors and does not ask what the safety layer should do when telemetry is suspect.
3. **Why current solutions fall short.** A stand-alone anomaly detector gives a binary flag, and the shield has no principled way to use it. An LSTM autoencoder trained on benign data also fails silently under slow, stealthy drift.
4. **Hypothesis.** H1: Under KPI falsification and E2 report loss, a shield that verifies actions against **cross-source physical-consistency invariants** keeps a lower SLA-violation rate than a shield that trusts KPIs directly. It does so at a stated maximum efficiency cost in benign conditions. Example invariants: PRB allocation versus reported throughput and MCS, conservation of UE counts across neighbouring cells, and queue-dynamics bounds.
5. **Contribution.**
   - (a) A formal threat model for "shield-input corruption".
   - (b) An invariant-based plausibility layer that degrades gracefully to a conservative fallback.
   - (c) **An empirical demonstration that existing shield designs fail common-mode**, which is the publishable negative result.
6. **Validation.** Controlled interventions in a slicing simulator or ns-O-RAN:
   - Inject falsification, delay and drop at controlled rates.
   - Compare no shield, a KPI-trusting shield (SafeSlice-style projection), the KPI shield plus a MARRS-style detector, and the invariant-checking shield.
   - Metrics: SLA violation rate per slice, time-to-recovery (D4's metric), and benign-case resource overhead.
   - Ablation: drop each invariant in turn.
7. **What makes it publishable.** The common-mode failure is unnamed and unmeasured in this literature, and the evaluation can be run as clean causal interventions. Venues: IEEE ICC/Globecom workshops, ICMLCN, or the Open-AI RAN workshop.
   - *Novelty risk:* Medium. Physical-invariant checks are standard in cyber-physical systems security, for example in smart grids. The novelty is applying them to O-RAN slicing shields and measuring the common-mode effect, not inventing invariant checking.

### Gap 2: From detector or predictor error to SLA outcome in security- and fault-aware slicing

1. **Why it matters.** An orchestrator acts on imperfect signals: IDS alerts and failure predictions. Papers report F1 for the detector and SLA for the controller separately, so nobody knows **which detector operating point is best for SLAs**, or whether a 2% F1 gain matters at all.
2. **What is missing.** Security-aware slicing papers (B10, B11) give the controller near-perfect attack information or bury detection inside an end-to-end RL reward. Fault-prediction papers (C1, C2) stop at classification. C4 does decision-focused evaluation, but only for demand forecasting.
3. **Why current solutions fall short.** Neither design handles the asymmetric costs of false positives and false negatives per slice. Hard-threshold isolation on a 4% false-positive rate (B11's reported figure), applied every control period, adds up to many unnecessary isolations.
4. **Hypotheses.**
   - H2a: SLA violation per slice depends non-monotonically on the detector's threshold, and the SLA-optimal threshold differs from the F1-optimal one in a way that depends on the slice.
   - H2b: A constrained controller that **tightens its constraints in proportion to a calibrated attack or fault probability** beats both an attack-unaware controller and binary isolate-on-alert, across a range of detector qualities.
     - Calibration can use conformal prediction or temperature scaling.
     - Constraint tightening means a larger safety margin for at-risk slices.
5. **Contribution.**
   - (a) **"Operating-point-to-SLA" curves**, a new evaluation methodology that is easy to reuse.
   - (b) An uncertainty-conditioned constraint-tightening rule for constrained RL or MPC slicing.
   - (c) Evidence about when better detection stops paying off.
6. **Validation.**
   - Train a detector on 5G-NIDD.
   - Replay its scored output, with real FP/FN structure, into a slicing simulator where DDoS traffic is injected into one slice.
   - Sweep the detector threshold and calibration quality. Synthetic degradation gives a controlled independent variable.
   - Repeat with a failure predictor in place of the detector to show the method generalizes to C.
7. **What makes it publishable.** It answers a question practitioners ask ("how good does my IDS need to be?"), and the methodology works independently of any particular model. Novelty risk is low to medium, because C4 already did this for demand forecasting. Cite it as the precedent and extend the idea to security and faults.

### Gap 3: Byzantine-robust FL when clients are non-IID by slice type

1. **Why it matters.** If an IDS is federated across slices or edge nodes, the clients differ systematically: eMBB, URLLC and mMTC traffic look nothing alike. Byzantine-robust aggregators (Krum, median, trimmed mean) remove updates that are statistical outliers.
2. **What is missing.** B3 shows that the non-IID gap exists for slice IDS. B6 notes that non-IID data hurts poisoning detection. B1 handles non-IID data but is not Byzantine-robust. I found no study that measures **who pays** for robust aggregation when the honest outliers are minority slice types.
3. **Why current solutions fall short.** A robust aggregator can quietly reduce detection recall on the URLLC slice, which has the strictest SLA, even when no attacker is present. That is a reliability failure caused by a security mechanism.
4. **Hypotheses.**
   - H3a: Under honest conditions, standard robust aggregators reduce recall on minority slice types more than on majority types, compared with FedAvg.
   - H3b: Slice-stratified robust aggregation (robust aggregation inside each slice-type group, then cross-group combination) recovers minority-slice recall while keeping comparable resistance to sign-flip, label-flip and scaling attacks.
5. **Contribution.** A careful measurement study (H3a) plus a simple, justified aggregation design (H3b) and a slice-partitioned benchmark protocol built from 5G-NIDD and other 5G datasets.
6. **Validation.** Offline FL simulation with Flower or plain PyTorch. Vary the fraction of malicious clients, the attack type and the degree of slice skew. Report per-slice recall and FPR, not just global F1.
7. **What makes it publishable.** H3a is a clean, falsifiable empirical claim with direct security-reliability implications.
   - *Novelty risk:* **High.** Clustered and personalized Byzantine-robust FL is an active general-ML topic, and I did not survey it here. **Search that literature first.** If grouped robust aggregation exists, your contribution narrows to the slice-specific measurement and benchmark. That is still a workshop-level contribution.

### Gap 4 (secondary): Security-QoS interactions as xApp conflicts

Security xApps (isolation, rate-limiting) and QoS xApps (PRB allocation) change different parameters that affect the same KPIs, which is exactly O-RAN's definition of an indirect conflict. Conflict work (D16) studies only QoS and energy xApps.
- *Hypothesis:* Co-deploying an independently trained DDoS-mitigation xApp with a slicing xApp produces measurable oscillation or SLA degradation that neither shows alone.
- *Novelty:* Moderate. It is publishable as a short paper, but probably too thin as your main thesis.

---

## 7. Recommended central research question

The original question ("can an orchestrator keep SLAs under traffic, attacks, failures, bad telemetry and compromised AI?") is a programme, not a testable question. It cannot be falsified as written.

I recommend narrowing it to a single mechanism that still covers all four areas:

> **How should a safety-constrained slice controller act when the signals it relies on — KPI telemetry, intrusion alerts and failure predictions — are themselves unreliable or adversarially manipulated, and how do errors in those signals propagate into slice-level SLA violations?**

How the four areas map onto this question:
- **A** is the controlled system: constrained slicing.
- **B** and **C** are imperfect *signals*: IDS alerts and failure predictions, each with a measurable error profile.
- **D** is (i) the adversary corrupting those signals and (ii) the safety layer that must stay valid anyway.

This framing combines Gap 1 and Gap 2 into one contribution: a **signal-trust-aware safety layer** evaluated with **operating-point-to-SLA analysis**. Gap 3 can be a separate, self-contained secondary study.

---

## 8. Testable hypotheses (consolidated)

| ID | Hypothesis | Independent variable(s) | Dependent variable(s) | Evidence type |
|---|---|---|---|---|
| H1 | Shields that trust KPIs fail together with the policy under telemetry falsification; invariant-checking shields reduce this | falsification rate/type, shield type | per-slice SLA violation, recovery time, benign overhead | causal *within simulator* (controlled intervention) |
| H2a | SLA-optimal detector threshold ≠ F1-optimal threshold, and differs by slice | detector threshold, calibration | per-slice SLA violation, unnecessary-isolation rate | causal within simulator |
| H2b | Uncertainty-conditioned constraint tightening beats binary isolation and attack-unaware control across detector quality | controller type × detector AUC | as above | causal within simulator |
| H3a | Robust aggregation imposes a recall cost concentrated on minority slices | aggregator, skew | per-slice recall/FPR | causal within FL simulation |
| H3b | Slice-stratified robust aggregation reduces that cost while keeping attack resistance | aggregator, % Byzantine, attack type | per-slice recall, attack success | causal within FL simulation |

**Correlation, prediction and causation.** Because you control the injections in simulation, these are interventional, causal results **about the simulator**. They do not prove the same mechanism holds on a real network. That is external validity, which needs real traces such as 5G-NIDD, OpenRAN Gym or Colosseum datasets, or testbed runs. When you report results from detectors trained on datasets, keep "this predicts attacks in dataset X" separate from "this works in deployment".

---

## 9. Potential contributions, ranked by defensibility

1. **An empirical demonstration that xApp safety layers fail together with the policy when telemetry is corrupted** (Gap 1). This is a negative result, and those are often more publishable than one more architecture.
2. **The operating-point-to-SLA methodology** (Gap 2). It is reusable, independent of any model, and clearly separates the quality of perception from the quality of control.
3. **An uncertainty-conditioned constraint-tightening rule** for slicing control (Gap 2b). It is simple, interpretable, and has a clear baseline story.
4. **Invariant-based telemetry plausibility checks** as a shield input (Gap 1).
5. **Per-slice fairness analysis of Byzantine-robust FL-IDS**, plus a slice-partitioned benchmark protocol (Gap 3).

**Before you claim novelty, run these extra searches:**
- IEEE Xplore and ACM DL for "telemetry integrity" + "xApp", and "data integrity attack" + "RAN slicing".
- General ML literature on "clustered Byzantine-robust federated learning" and "fairness of robust aggregation".
- "Decision-focused learning" applied to anomaly or intrusion detection.
- Cyber-physical systems work on "physics-based attack detection", which is the source to cite for the idea behind invariants.
- The reference lists of A5 (the Aug 2026 AI-RAN survey) and D3 (Rogue Cell).

---

## 10. Honest feasibility assessment for an independent undergraduate

**What you can realistically do:**
- **Gap 3 is the most feasible.** It is all offline FL simulation on public data and runs on one GPU or even a CPU. Its only real risk is novelty, so check the general clustered-robust-FL literature first.
- **Gap 2 is feasible** with a lightweight Python slicing simulator (queueing per slice, PRB allocation, injected DDoS load) plus a detector trained on 5G-NIDD. Constrained RL is optional. A simple **model-predictive or rule-based constrained controller** is enough to test H2 and is easier to defend. Do not make "we trained PPO" the contribution.
- **Gap 1 is feasible in a custom simulator.** It becomes much harder in ns-O-RAN or OSC RIC because of tooling overhead. Start with your own simulator and say plainly that your invariants hold only for the simulator's physics.

**What will be hard or out of reach:**
- Colosseum or real O-RAN testbed access. You will probably need a lab collaborator, so treat it as optional.
- Realistic multi-slice attack traffic with ground truth. No public dataset has per-slice labels, so you will be building partitions synthetically. State this as a limitation.
- Formal verification of neural policies. A5 calls it an open scalability problem, so stay away from it.
- Building "the full integrated system" covering everything in your original prompt. That is a multi-person, multi-year programme. A **single sharp mechanism with clean experiments** is worth more than a large architecture diagram, and reviewers will judge the experiments, not the diagram.

**Limitations of simulation-based research to state up front:**
- Simulator physics determines which invariants hold.
- Attacks are mostly volumetric. Stealthy and adaptive adversaries are under-represented.
- An adaptive attacker who knows your invariants could try to satisfy them while still causing harm. Evaluate at least one invariant-aware attacker, or say clearly that you did not.
- Detector scores replayed from 5G-NIDD do not reflect the feedback loop between the controller's actions and the traffic the IDS sees.

**Bottom line:** Aim for one primary contribution, Gap 1 and Gap 2 under the central question in Section 7, plus optionally Gap 3 as a separate short paper. Choose these over a four-area integrated architecture. That scope is defensible and publishable at workshop or conference level, and one person can finish it in about 6–12 months of part-time work.

---

## Sources (all URLs consulted)

- SafeSlice — https://arxiv.org/abs/2503.12753
- RSLAQ — https://arxiv.org/abs/2504.09187
- OnSlicing — https://arxiv.org/abs/2111.01616
- Safe & Accelerated DRL O-RAN slicing — https://arxiv.org/abs/2309.07265
- Constraint-Aware DRL (background) — https://arxiv.org/abs/2110.04320
- PSASlicing (NSF PAR) — https://par.nsf.gov/servlets/purl/10588212
- DRL for 6G AI-RAN survey — https://arxiv.org/abs/2608.14877
- DRL end-to-end slicing challenges — https://arxiv.org/abs/2207.14766
- Fed-DRL O-RAN slicing — https://arxiv.org/abs/2206.11328 ; https://arxiv.org/abs/2208.01736 ; SliceFed https://arxiv.org/abs/2603.11390
- Reinforced FL — https://arxiv.org/abs/2402.05541
- FLAccShield — https://www.itu.int/pub/S-JNL-VOL7.ISSUE2-2026-A15 ; preprint https://sciety.org/articles/activity/10.21203/rs.3.rs-6449209/v1
- Native slicing security with FL — https://arxiv.org/abs/2410.05312
- Djaidja et al. — https://orbilu.uni.lu/handle/10993/60424
- Decentralized FL IDS (NetSys 2025 workshop) — https://opus.bibliothek.uni-augsburg.de/opus4/files/125247/125247.pdf
- PROTEAN — https://arxiv.org/abs/2507.05524
- WeiDetect — https://arxiv.org/abs/2504.04367
- Nowroozi et al. — https://gala.gre.ac.uk/id/eprint/49321/
- FL testbed poisoning — https://arxiv.org/abs/2409.09794
- SecureDyn-FL — https://arxiv.org/abs/2601.06466 ; PenTiDef — https://arxiv.org/abs/2602.17973
- Oulu GTP DDoS FL — https://oulurepo.oulu.fi/bitstream/handle/10024/49020/nbnfioulu-202404292986.pdf
- 6G-V2X slicing FL — https://orbilu.uni.lu/bitstream/10993/60278/1/Camera_Ready__Multi_process_Federated_Learning_with_Stacking_for_Securing_6G_V2X_Network_Slicing_at_Cross_Borders.pdf
- EURECOM in-slice DDoS — https://www.eurecom.fr/publication/7160/download/comsys-publi-7160_1.pdf
- SMRL — https://scholar.hit.edu.cn/en/publications/5g-slice-mutation-to-overcome-distributed-denial-of-service-attac/
- SecureNet-RL — https://link.springer.com/article/10.1186/s13638-025-02497-2
- 5G-NIDD — https://arxiv.org/abs/2212.01298 ; https://ieee-dataport.org/node/10203
- CF-GNN — https://arxiv.org/abs/2502.11505 ; GFT-MPNN — https://arxiv.org/abs/2406.06595
- GNN DT QoE — https://arxiv.org/abs/2508.02373
- DTaaS predictive slicing — https://arxiv.org/abs/2511.01989
- Garrido et al. (NALDEP) — https://www.eurecom.fr/publication/7647/download/comsys-publi-7647.pdf
- OpenTwin — https://arxiv.org/abs/2605.24662
- Colosseum DT — https://arxiv.org/abs/2404.17317 ; Digital Twin for O-RAN — https://arxiv.org/abs/2410.02954 ; ONDT — https://arxiv.org/abs/2610.07889
- Google Cloud GraphML DT — https://cloud.google.com/blog/topics/telecommunications/graphml-and-digital-twins-enable-autonomous-networks
- E-GraphSAGE — https://arxiv.org/abs/2103.16329 ; GNN-NIDS structural defense — https://arxiv.org/abs/2608.24454
- MalO-RAN (Lacava et al.) — https://par.nsf.gov/servlets/purl/10638569
- ORAN-DEFEND — https://arxiv.org/abs/2607.06647
- Experimental adversarial attacks on ML xApps — https://arxiv.org/abs/2309.03844 ; Black-box evasion O-RAN apps — https://arxiv.org/abs/2510.18160
- Rogue Cell — https://arxiv.org/abs/2505.01816
- Tashman & Cherkaoui — https://arxiv.org/abs/2604.01049
- NYCU DRL O-RAN attacks — https://speed.cs.nycu.edu.tw/~ydlin/papers/Unmasking_Vulnerabilities_Adversarial_Attacks_against_DRL-based_Resource_Allocation_in_O-RAN.pdf ; https://speed.cs.nycu.edu.tw/~ydlin/papers/Efficient_Adversarial_Attacks_Against_DRL-Based_Resource_Allocation_in_Intelligent_O-RAN_for_V2X.pdf
- Robust network slicing (Wang et al.) — https://arxiv.org/abs/2311.11206
- Smart jamming DTRL slicing — https://arxiv.org/abs/2410.05153
- Attack/defend NextG slicing (background) — https://arxiv.org/abs/2101.05768
- Constrained DRL + blockchain slicing — https://arxiv.org/abs/2403.09693
- Habler et al. AML in O-RAN — https://arxiv.org/abs/2201.06093
- Secure intelligent O-RAN (LLMs) — https://arxiv.org/abs/2411.08640
- Graph-RL connection management attacks — https://arxiv.org/abs/2405.03891
- EXPLORA — https://arxiv.org/abs/2310.13667
- XRL O-RAN slicing — https://arxiv.org/abs/2501.10292
- XAI-on-RAN — https://arxiv.org/abs/2511.17514
- XAI in O-RAN survey — https://arxiv.org/abs/2307.00319
- On AI Verification in O-RAN — https://arxiv.org/abs/2510.18417
- VeriRAN — https://www.tkn.tu-berlin.de/bib/basaran2026veriran/
- Verification-guided falsification safe RL — https://arxiv.org/abs/2506.03469
- xApp conflicts — https://arxiv.org/abs/2305.13464 ; https://arxiv.org/abs/2411.03326 ; https://arxiv.org/abs/2412.14119 ; https://arxiv.org/abs/2504.06867 ; https://arxiv.org/abs/2607.22857
- Zero-trust O-RAN — https://arxiv.org/abs/2511.18568 ; O-RAN security review — https://arxiv.org/abs/2603.21211
- O-RAN WG11 — https://www.o-ran.org/blog/o-ran-alliance-security-update-2025 ; https://www.o-ran.org/blog/the-o-ran-alliance-security-working-group-continues-to-advance-o-ran-security
- Alert prioritization with adversarial RL (background) — https://arxiv.org/abs/1906.08805
