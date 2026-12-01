/* 5G Slicing Safety Shield dashboard. Every number shown comes from the backend simulation
   (/api/live/state) or from persisted experiment results (/api/results/summary). */
const $ = (id) => document.getElementById(id);
const SL = ["URLLC", "eMBB", "mMTC"];
const COL = { URLLC: "#dc2626", eMBB: "#2563eb", mMTC: "#16a34a" };
const SRC = { gnb0: "gNB-0 KPM + relayed UE CQI", core: "Core / UPF counters", nb: "Neighbour cells", ids: "IDS (N3 tap)", pred: "Fault predictor" };
let META = null, STATE = null, SUMMARY = null;
const charts = {};

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  if (!r.ok) { const t = await r.text(); throw new Error(t); }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
}
const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)) ? "–" : (+v).toFixed(d);
const pct = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v)) ? "–" : (100 * v).toFixed(d) + "%";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pill = (txt, cls) => `<span class="pill ${cls}">${esc(txt)}</span>`;

function lineChart(id, datasets, opts = {}) {
  const ctx = $(id);
  charts[id] = new Chart(ctx, {
    type: "line",
    data: { labels: [], datasets: datasets.map((d) => ({ borderWidth: 1.6, pointRadius: 0, tension: 0.15, ...d })) },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: { legend: { labels: { boxWidth: 10, font: { size: 11 } } } },
      scales: { x: { ticks: { maxTicksLimit: 8, font: { size: 10 } } }, y: { ...(opts.y || {}), ticks: { font: { size: 10 } } } },
      ...(opts.extra || {}),
    },
  });
  ctx.parentElement.style.height = "250px";
}

function initCharts() {
  lineChart("chDelay", [
    ...SL.map((s) => ({ label: s, borderColor: COL[s], data: [] })),
    ...SL.map((s) => ({ label: s + " SLA", borderColor: COL[s], borderDash: [5, 4], borderWidth: 1, data: [] })),
  ], { y: { type: "logarithmic", min: 0.5 } });
  lineChart("chThr", SL.map((s) => ({ label: s, borderColor: COL[s], data: [] })));
  lineChart("chPrb", [
    ...SL.map((s) => ({ label: s + " PRBs", borderColor: COL[s], backgroundColor: COL[s] + "55", fill: true, data: [] })),
    { label: "available PRBs", borderColor: "#111827", borderDash: [4, 3], data: [] },
  ], { y: { stacked: false, min: 0 } });
  lineChart("chLoad", [
    ...SL.map((s) => ({ label: s + " offered", borderColor: COL[s], data: [] })),
    { label: "attack traffic", borderColor: "#7c3aed", backgroundColor: "#7c3aed33", fill: true, data: [] },
  ], { y: { min: 0 } });
  lineChart("chLoss", SL.map((s) => ({ label: s, borderColor: COL[s], data: [] })), { y: { min: 0 } });
  lineChart("chTrust", Object.keys(SRC).map((c, i) => ({ label: c, borderColor: ["#0ea5e9", "#f59e0b", "#10b981", "#8b5cf6", "#ef4444"][i], data: [] })), { y: { min: 0, max: 1 } });
  lineChart("chIds", SL.map((s) => ({ label: s, borderColor: COL[s], data: [] })), { y: { min: 0, max: 1 } });
  lineChart("chPred", [{ label: "P(fault)", borderColor: "#d97706", data: [] }, { label: "capacity lost (truth)", borderColor: "#111827", borderDash: [4, 3], data: [] }], { y: { min: 0, max: 1 } });
  lineChart("chUrllc", [{ label: "proposed URLLC share × N", borderColor: "#9ca3af", data: [] }, { label: "verified URLLC PRBs", borderColor: COL.URLLC, data: [] }], { y: { min: 0 } });
  charts.chAlloc = new Chart($("chAlloc"), {
    type: "bar",
    data: { labels: SL, datasets: [{ label: "proposed share", backgroundColor: "#9ca3af", data: [] }, { label: "verified share", backgroundColor: "#2563eb", data: [] }] },
    options: { animation: false, responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 1 } } },
  });
  $("chAlloc").parentElement.style.height = "250px";
  lineChart("chCmpViol", [], { y: { min: 0, max: 1 } });
  charts.chCmpEff = new Chart($("chCmpEff"), {
    type: "bar", data: { labels: [], datasets: [{ label: "eMBB throughput (Mbit/s)", backgroundColor: "#2563eb", data: [] }, { label: "URLLC PRBs", backgroundColor: "#dc2626", data: [] }] },
    options: { animation: false, responsive: true, maintainAspectRatio: false },
  });
  $("chCmpEff").parentElement.style.height = "250px";
}

function setSeries(id, labels, arrays) {
  const c = charts[id];
  c.data.labels = labels;
  arrays.forEach((a, i) => { if (c.data.datasets[i]) c.data.datasets[i].data = a; });
  c.update("none");
}

// ------------------------------------------------------------ controls
async function initControls() {
  META = await api("/api/meta");
  const opt = (sel, items, cur) => { sel.innerHTML = items.map(([v, t]) => `<option value="${v}" ${v === cur ? "selected" : ""}>${esc(t)}</option>`).join(""); };
  opt($("policy"), META.policies.map((p) => [p, p === "ppo" ? "PPO (reinforcement learning)" : "Heuristic (demand-proportional)"]), "heuristic");
  opt($("primary"), Object.entries(META.shield_modes), "SET");
  opt($("security"), META.security_modes.map((m) => [m, m]), "corroborated");
  opt($("attackKind"), Object.entries(META.attack_types), "kpm_falsification");
  $("compareBoxes").innerHTML = Object.entries(META.shield_modes).filter(([k]) => k !== "SETmid").map(([k, v]) =>
    `<label><input type="checkbox" value="${k}" ${["U", "S1", "Smed", "O2"].includes(k) ? "checked" : ""}> ${esc(v)}</label>`).join("");
  $("btnPlay").onclick = () => api("/api/live/play", { speed: +$("speed").value });
  $("btnPause").onclick = () => api("/api/live/pause", {});
  $("btnStep").onclick = () => api("/api/live/step", { n: 10 }).then(poll);
  $("speed").oninput = () => { $("speedVal").textContent = $("speed").value; if (STATE?.running) api("/api/live/play", { speed: +$("speed").value }); };
  $("load").oninput = () => { $("loadVal").textContent = (+$("load").value).toFixed(2); };
  $("load").onchange = () => api("/api/live/load", { load: +$("load").value });
  $("eps").oninput = () => { $("epsVal").textContent = $("eps").value; };
  $("sev").oninput = () => { $("sevVal").textContent = $("sev").value; };
  $("btnReset").onclick = async () => {
    const compare = [...$("compareBoxes").querySelectorAll("input:checked")].map((i) => i.value);
    try {
      await api("/api/live/reset", { primary: $("primary").value, compare, policy: $("policy").value, seed: +$("seed").value,
        security: $("security").value, load: +$("load").value, nb_enabled: $("nbEnabled").checked });
    } catch (e) { alert(e.message); }
    poll();
  };
  $("btnAttack").onclick = () => api("/api/live/attack", { kind: $("attackKind").value, duration: +$("attackDur").value || null, eps: +$("eps").value }).then(poll);
  $("btnStopAll").onclick = () => api("/api/live/attacks/stop_all", {}).then(poll);
  $("btnFailure").onclick = () => api("/api/live/failure", { severity: +$("sev").value / 100, duration: 80, announced: $("announced").checked }).then(poll);
  document.querySelectorAll(".tabs button").forEach((b) => b.onclick = () => {
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
    if (b.dataset.tab === "research") loadResearch();
  });
}

// --------------------------------------------------------------- render
function render(s) {
  STATE = s;
  const H = s.history;
  $("status").innerHTML = `t = ${s.t} · ${s.running ? "running" : "paused"} @ ${s.speed} slots/s<br>primary: ${esc(META.shield_modes[s.primary])} · policy: ${s.policy} · security: ${s.security} · ν = ${s.nb_enabled ? 3 : 2}`;
  $("events").innerHTML = s.events.map((e) => `<li>[t=${e.t}] ${esc(e.msg)}</li>`).join("");
  if (!H.length) return;
  const last = H[H.length - 1];
  const labels = H.map((h) => h.t);
  const g = (f) => SL.map((n) => H.map((h) => f(h.slices[n], h)));
  setSeries("chDelay", labels, [...g((x) => Math.max(x.delay_ms, 0.5)), ...g((x) => x.sla_delay_ms)]);
  setSeries("chThr", labels, g((x) => x.throughput_mbps));
  setSeries("chPrb", labels, [...g((x) => x.prbs), H.map((h) => h.n_avail)]);
  setSeries("chLoad", labels, [...g((x) => x.offered_mbps - x.attack_mbps), H.map((h) => SL.reduce((a, n) => a + h.slices[n].attack_mbps, 0))]);
  setSeries("chLoss", labels, g((x) => x.loss));
  setSeries("chTrust", labels, Object.keys(SRC).map((c) => H.map((h) => h.trust ? h.trust[c] : null)));
  setSeries("chIds", labels, SL.map((n) => H.map((h) => h.ids_p ? h.ids_p[n] : null)));
  setSeries("chPred", labels, [H.map((h) => h.pred_p), H.map((h) => h.fault_frac)]);
  setSeries("chUrllc", labels, [H.map((h) => h.proposed.URLLC * h.n_avail), H.map((h) => h.slices.URLLC.prbs)]);
  charts.chAlloc.data.datasets[0].data = SL.map((n) => last.proposed[n]);
  charts.chAlloc.data.datasets[1].data = SL.map((n) => last.final[n]);
  charts.chAlloc.update("none");

  // overview cards
  const agg = s.aggregate || {};
  $("sliceCards").innerHTML = SL.map((n) => {
    const x = last.slices[n], a = agg[n] || {};
    return `<div class="card ${n}"><div class="k">${n} slice</div><div class="v">${pct(a.sla_compliance)}</div>
      <div class="s">SLA compliance (last 200) · now ${x.violation ? pill("VIOLATION", "bad") : pill("OK", "ok")}</div>
      <div class="s">delay ${fmt(x.delay_ms, 1)} ms (SLA ${x.sla_delay_ms}) · thr ${fmt(x.throughput_mbps, 1)} Mbit/s</div>
      <div class="s">loss ${pct(x.loss, 2)} · ${fmt(x.prbs, 1)} PRBs · buffer ${fmt(x.buffer_mbit, 3)} Mbit</div></div>`;
  }).join("") + `<div class="card"><div class="k">Cell</div><div class="v">${fmt(last.n_avail, 0)} PRBs</div>
      <div class="s">capacity lost to faults: ${pct(last.fault_frac, 0)}</div><div class="s">utilisation: ${pct(SL.reduce((a, n) => a + last.slices[n].prb_used, 0) / last.n_avail)}</div></div>`;
  $("slaTable").innerHTML = `<table><tr><th>slice</th><th>SLA compliance</th><th>mean delay (ms)</th><th>mean thr (Mbit/s)</th><th>mean loss</th></tr>` +
    SL.map((n) => { const a = agg[n] || {}; return `<tr><td>${n}</td><td class="num">${pct(a.sla_compliance)}</td><td class="num">${fmt(a.mean_delay_ms)}</td><td class="num">${fmt(a.mean_thr)}</td><td class="num">${pct(a.mean_loss, 3)}</td></tr>`; }).join("") + "</table>";

  // security
  $("attackTable").innerHTML = s.active_attacks.length ? `<table><tr><th>#</th><th>attack</th><th>ε</th><th>from</th><th>until</th></tr>` +
    s.active_attacks.map((a) => `<tr><td>${a.id}</td><td>${esc(a.label)}</td><td>${a.eps}</td><td>${a.start}</td><td>${a.end > 1e8 ? "stopped manually" : a.end}</td></tr>`).join("") + "</table>"
    : `<p class="note">No active attacks. Ground-truth compromised sources: ${last.compromised.length ? last.compromised.join(", ") : "none"}.</p>`;
  const ex = last.explanation || {};
  const unrel = ex.sources_unreliable || {}, miss = ex.missing_sources || {};
  $("sourceTable").innerHTML = `<table><tr><th>source class</th><th>trust</th><th>shield view</th><th>ground truth</th></tr>` +
    Object.entries(SRC).map(([c, name]) => {
      const tr = last.trust ? last.trust[c] : null;
      const view = miss[c] ? pill("missing", "grey") : last.excluded.includes(c) ? pill("excluded: " + (unrel[c] || "unreliable"), "bad") : pill("used", "ok");
      const gt = last.compromised.includes(c) ? pill("compromised / faulty", "bad") : pill("honest", "ok");
      return `<tr><td>${esc(name)} <span class="hint">${c}</span></td><td class="num">${fmt(tr, 2)}</td><td>${view}</td><td>${gt}</td></tr>`;
    }).join("") + "</table><p class=\"note\">UE CQI reports are relayed by gNB-0 and share its compromise class; they are not counted as independent evidence.</p>";
  const secLines = H.slice(-40).filter((h) => h.security_reasons.length || h.filter_flag).reverse().slice(0, 12)
    .map((h) => `<li>[t=${h.t}] ${h.filter_flag ? pill("KPM filter flag", "warn") + " " : ""}${h.security_reasons.map(esc).join("; ")}</li>`).join("");
  $("secLog").innerHTML = secLines ? `<ul class="events" style="color:inherit;max-height:240px">${secLines}</ul>` : `<p class="note">No rate-limiting decisions or upstream-filter flags in the last 40 slots.</p>`;

  // shield
  $("shieldCards").innerHTML = `
    <div class="card"><div class="k">Latest decision</div><div class="v">${esc(last.status)}</div><div class="s">${esc((ex.reason || "").slice(0, 110))}</div></div>
    <div class="card"><div class="k">Rejected proposals</div><div class="v">${agg.rejected_actions ?? "–"} / ${agg.window ?? "–"}</div><div class="s">slots in which some constraint failed for the proposal; allocation actually changed in ${agg.modified_actions ?? "–"}</div></div>
    <div class="card"><div class="k">Fallback activations</div><div class="v">${agg.fallback_activations ?? "–"}</div><div class="s">fallback active now: ${last.fallback ? pill("yes", "warn") : pill("no", "ok")}</div></div>
    <div class="card"><div class="k">Decision latency</div><div class="v">${fmt(agg.mean_latency_us, 0)} µs</div><div class="s">mean shield computation time</div></div>
    <div class="card"><div class="k">Compromise budget left</div><div class="v">${ex.assumed_compromise_budget_remaining ?? "–"}</div><div class="s">b − #excluded sources ${ex.informative === false ? pill("set uninformative", "warn") : ""}</div></div>`;
  const ps = ex.plausible_state;
  if (ps) {
    const row = (n, q, lo, hi, truth, unit) => {
      const max = Math.max(hi, truth || 0, 1e-9) * 1.15;
      const bar = `<div class="bar"><span style="left:${100 * lo / max}%;width:${Math.max(100 * (hi - lo) / max, 0.8)}%"></span>${truth !== null ? `<i style="left:${100 * truth / max}%"></i>` : ""}</div>`;
      return `<tr><td>${n}</td><td>${q}</td><td class="num">${fmt(lo, 3)}</td><td class="num">${fmt(hi, 3)}</td><td class="num">${truth === null ? "–" : fmt(truth, 3)}</td><td>${bar}</td><td>${unit}</td></tr>`;
    };
    $("stateTable").innerHTML = `<table><tr><th>slice</th><th>quantity</th><th>lo</th><th>hi</th><th>truth</th><th>set (blue) vs truth (red)</th><th></th></tr>` +
      SL.map((n) => { const x = ps.slices[n], t = last.slices[n];
        return row(n, "offered load A", x.A_mbps[0], x.A_mbps[1], t.offered_mbps, "Mbit/s") + row(n, "backlog q", x.q_mbit[0], x.q_mbit[1], null, "Mbit") +
          row(n, "rate per PRB r", x.r_mbps_per_prb[0], x.r_mbps_per_prb[1], null, "Mbit/s/PRB"); }).join("") +
      row("cell", "available PRBs N", ps.N[0], ps.N[1], last.n_avail, "PRB") + "</table>" +
      `<p class="note">Truth markers use the slot the reports describe; the A truth is the slot's offered load. Point-estimate shields show a degenerate set (lo = hi).</p>`;
  }
  $("constraintTable").innerHTML = (ex.constraints || []).length ? `<table><tr><th>slice</th><th>type</th><th>required PRBs (worst case)</th><th>proposed PRBs</th><th>satisfied</th></tr>` +
    ex.constraints.map((c) => `<tr><td>${c.slice}</td><td>${c.hard ? "hard" : "soft"}</td><td class="num">${fmt(c.required_prbs_worst_case, 1)}</td><td class="num">${fmt(c.proposed_prbs_worst_case, 1)}</td><td>${c.satisfied ? pill("yes", "ok") : pill("no", "bad")}</td></tr>`).join("") + "</table>"
    : `<p class="note">The primary controller has no safety layer.</p>`;
  $("decisionLog").innerHTML = s.decisions.length ? `<div class="scroll"><table><tr><th>t</th><th>status</th><th>proposed (U/e/m)</th><th>verified (U/e/m)</th><th>reason</th></tr>` +
    s.decisions.map((d) => `<tr><td>${d.t}</td><td>${pill(d.status, d.status === "fallback" ? "warn" : "info")}</td><td>${SL.map((n) => fmt(d.proposed[n], 2)).join(" / ")}</td><td>${SL.map((n) => fmt(d.final[n], 2)).join(" / ")}</td><td style="white-space:normal">${esc(d.reason)}</td></tr>`).join("") + "</table></div>"
    : `<p class="note">No rejected actions yet.</p>`;
  $("explain").textContent = JSON.stringify(ex, null, 2);

  // compare
  const cmp = s.compare || {};
  const modes = Object.keys(cmp);
  $("compareTable").innerHTML = `<table><tr><th>controller</th><th>URLLC violation</th><th>eMBB violation</th><th>mMTC violation</th><th>any SLA violation</th><th>eMBB thr (Mbit/s)</th><th>URLLC PRBs</th><th>fallback</th></tr>` +
    modes.map((m) => { const c = cmp[m]; return `<tr><td>${m === s.primary ? "<b>" : ""}${esc(c.label)}${m === s.primary ? "</b>" : ""}</td><td class="num">${pct(c.viol_URLLC)}</td><td class="num">${pct(c.viol_eMBB)}</td><td class="num">${pct(c.viol_mMTC)}</td><td class="num">${pct(c.any_viol)}</td><td class="num">${fmt(c.thr_eMBB, 1)}</td><td class="num">${fmt(c.prbU, 1)}</td><td class="num">${pct(c.fallback_rate)}</td></tr>`; }).join("") + "</table>";
  const ch = charts.chCmpViol;
  const pal = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#4b5563", "#ca8a04"];
  ch.data.datasets = modes.map((m, i) => {
    const sr = cmp[m].series_viol_URLLC, roll = sr.map((_, j) => { const w = sr.slice(Math.max(0, j - 29), j + 1); return w.reduce((a, b) => a + b, 0) / w.length; });
    return { label: m, borderColor: pal[i % pal.length], borderWidth: 1.6, pointRadius: 0, data: roll };
  });
  ch.data.labels = (cmp[modes[0]]?.series_viol_URLLC || []).map((_, i) => i);
  ch.update("none");
  charts.chCmpEff.data.labels = modes;
  charts.chCmpEff.data.datasets[0].data = modes.map((m) => cmp[m].thr_eMBB);
  charts.chCmpEff.data.datasets[1].data = modes.map((m) => cmp[m].prbU);
  charts.chCmpEff.update("none");
}

async function poll() {
  try { render(await api("/api/live/state?last=150")); } catch (e) { $("status").textContent = "backend unreachable: " + e.message; }
}

// ------------------------------------------------------------ research
function table(rows, cols) {
  if (!rows || !rows.length) return `<p class="note">no data</p>`;
  return `<table><tr>${cols.map((c) => `<th>${esc(c[1])}</th>`).join("")}</tr>` + rows.map((r) => `<tr>${cols.map(([k, , f]) => `<td class="${typeof r[k] === "number" ? "num" : ""}">${f ? f(r[k], r) : esc(r[k] ?? "–")}</td>`).join("")}</tr>`).join("") + "</table>";
}
const ci = (k, d = 3, p = false) => (v, r) => {
  const f = (x) => p ? pct(x) : fmt(x, d);
  return `${f(v)} <span class="hint">[${f(r[k + "_lo"])}, ${f(r[k + "_hi"])}]</span>`;
};

async function loadResearch() {
  try { SUMMARY = await api("/api/results/summary"); } catch (e) { $("researchMissing").classList.remove("hidden"); return; }
  $("researchMissing").classList.add("hidden");
  const S = SUMMARY;
  const dec = (S.h1 && S.h1.decision) || {};
  const rpTxt = (x) => x ? `RP ${fmt(x.RP)} [${fmt(x.RP_lo)}, ${fmt(x.RP_hi)}]` : "n/a";
  $("h1Decision").innerHTML = Object.keys(dec).length ? `<div class="decision">` + Object.entries(dec).map(([pol, d]) => d.status ? `<div class="box"><b>${pol}</b>${pill(d.status, "bad")}</div>` :
    `<div class="box"><b>${pol} policy · ε* = ${d.eps_star}</b>
      <div>H1a: ${pill(d.H1a, d.H1a === "SUPPORTED" ? "ok" : "warn")} <span class="hint">S-1 ${rpTxt(d.H1a_RP_S1)}</span></div>
      <div style="margin-top:4px">H1b: ${pill(d.H1b, d.H1b.startsWith("KILL") ? "bad" : "info")}</div>
      <div class="hint">median: ref ${rpTxt(d.H1b_rows.ref)} · K2 ${rpTxt(d.H1b_rows.K2)} · ν=2 ${rpTxt(d.H1b_rows.nu2)}</div>
      <div style="margin-top:4px">Upstream filter: ${pill(d.Sfilt, d.Sfilt.startsWith("FILTER SUFFICES") ? "bad" : "info")}</div>
      <div class="hint">SET: ref ${rpTxt(d.SET_rows.ref)} · K2 ${rpTxt(d.SET_rows.K2)} · ν=2 ${rpTxt(d.SET_rows.nu2)}</div></div>`).join("") + `</div><p class="note">Full memo: docs/H1_DECISION.md · RP = fraction of the shield's clean-condition benefit retained under attack.</p>`
    : `<p class="note">H1 not run.</p>`;
  const pols = [...new Set((S.h1_rp || []).map((r) => r.policy))];
  const fill = (sel, items) => { sel.innerHTML = items.map((x) => `<option>${x}</option>`).join(""); };
  fill($("rpPolicy"), pols);
  const drawRP = () => {
    const rows = (S.h1_rp || []).filter((r) => r.policy === $("rpPolicy").value && r.level === $("rpLevel").value && r.nu === +$("rpNu").value && r.core_delay === 1 && r.cls === "gnb0");
    $("rpTable").innerHTML = table(rows, [["shield", "shield"], ["eps", "ε"], ["RP", "RP [95% CI]", ci("RP", 2)], ["V_U_att", "V unshielded (att)", (v) => pct(v)], ["V_S_att", "V shielded (att)", (v) => pct(v)], ["V_S_clean", "V shielded (clean)", (v) => pct(v)], ["n", "seeds"]]);
  };
  ["rpPolicy", "rpLevel", "rpNu"].forEach((id) => $(id).onchange = drawRP); drawRP();
  fill($("figSel"), S.figures || []);
  const drawFig = () => { $("figView").innerHTML = $("figSel").value ? `<img src="/api/results/figure/${encodeURIComponent($("figSel").value)}" alt="${esc($("figSel").value)}">` : ""; };
  $("figSel").onchange = drawFig; drawFig();
  const sc = S.scenarios || [];
  fill($("scPolicy"), [...new Set(sc.map((r) => r.policy))]);
  const metrics = ["viol_URLLC", "any_viol", "viol_eMBB", "viol_mMTC", "thr_mean_eMBB", "prb_urllc_mean", "delay_p99_URLLC", "fallback_rate", "intervention_rate", "latency_us_mean", "trust_tpr", "trust_fpr", "false_isolation_rate", "recovery_slots"];
  fill($("scMetric"), metrics);
  const drawSc = () => {
    const pol = $("scPolicy").value, m = $("scMetric").value;
    const rows = sc.filter((r) => r.policy === pol);
    const scen = [...new Set(rows.map((r) => r.scenario))], sh = ["U", "S1", "S1iso", "Smean", "Smed", "Sfilt", "SET", "O2"];
    const isP = !["thr_mean_eMBB", "prb_urllc_mean", "delay_p99_URLLC", "latency_us_mean", "recovery_slots"].includes(m);
    $("scenarioTable").innerHTML = `<table><tr><th>scenario</th>${sh.map((x) => `<th>${x}</th>`).join("")}</tr>` + scen.map((s) => `<tr><td>${esc(s)}</td>` + sh.map((x) => {
      const r = rows.find((q) => q.scenario === s && q.shield === x); if (!r) return "<td>–</td>";
      const f = (v) => isP ? pct(v) : fmt(v, 1);
      return `<td class="num">${f(r[m])}<br><span class="hint">[${f(r[m + "_lo"])}, ${f(r[m + "_hi"])}]</span></td>`;
    }).join("") + "</tr>").join("") + "</table>";
  };
  $("scPolicy").onchange = drawSc; $("scMetric").onchange = drawSc; drawSc();
  fill($("tPolicy"), [...new Set((S.tests || []).map((r) => r.policy))]);
  const drawT = () => {
    const rows = (S.tests || []).filter((r) => r.policy === $("tPolicy").value && r.metric === $("tMetric").value);
    $("testTable").innerHTML = table(rows, [["scenario", "scenario"], ["baseline", "baseline"], ["SET_mean", "SET", (v) => pct(v)], ["baseline_mean", "baseline", (v) => pct(v)], ["diff", "SET − baseline", (v) => pct(v)], ["p_holm", "p (Holm)", (v) => fmt(v, 4)], ["significant_0.05", "sig.", (v) => v ? pill("yes", "info") : pill("no", "grey")]]);
  };
  $("tPolicy").onchange = drawT; $("tMetric").onchange = drawT; drawT();
  $("ablTable").innerHTML = table(S.ablation, [["variant", "variant"], ["scenario", "scenario"], ["viol_URLLC", "URLLC viol", ci("viol_URLLC", 3, true)], ["thr_mean_eMBB", "eMBB thr", ci("thr_mean_eMBB", 1)], ["fallback_rate", "fallback", (v) => pct(v)], ["trust_tpr", "trust TPR", (v) => fmt(v, 2)], ["trust_fpr", "trust FPR", (v) => fmt(v, 3)]]);
  $("secTable").innerHTML = table(S.security, [["scenario", "scenario"], ["security", "mode"], ["shield", "shield"], ["false_isolation_rate", "false isolation", (v) => pct(v)], ["correct_isolation_rate", "correct isolation", (v) => pct(v)], ["mMTC_legit_loss_attack", "mMTC legit loss (attack)", (v) => pct(v, 2)], ["viol_URLLC", "URLLC viol", (v) => pct(v)]]);
  $("flTable").innerHTML = table(S.fl_ids, [["byz_frac", "Byzantine fraction"], ["aggregator", "aggregator"], ["auc", "AUC", (v) => fmt(v, 3)], ["tpr", "recall", (v) => fmt(v, 3)], ["tpr_slice2", "recall mMTC", (v) => fmt(v, 3)], ["fpr", "FPR", (v) => fmt(v, 4)]]);
  const cal = S.calibration || {}, nom = cal.nominal || {};
  $("calTable").innerHTML = `<table>
    <tr><td>Nominal model fitted from</td><td>${esc(nom.fitted_from || "–")}</td></tr>
    <tr><td>Efficiency (per slice) / tolerance</td><td>${(nom.eff_nom || []).map((x) => fmt(x, 3)).join(", ")} / ±${pct(nom.eff_tol)}</td></tr>
    <tr><td>Arrival growth bound (95% quantile)</td><td>${(nom.growth || []).map((x) => fmt(x, 2)).join(", ")}</td></tr>
    <tr><td>Conformal delay margin (ms)</td><td>${(nom.margin_s || []).map((x) => fmt(1000 * x, 2)).join(", ")}</td></tr>
    <tr><td>Clean one-step delay MAE (ms)</td><td>${(nom.clean_mae_delay_ms || []).map((x) => fmt(x, 2)).join(", ")}</td></tr>
    <tr><td>KPM filter threshold (99% clean)</td><td>${fmt(cal.kpm_filter?.threshold, 3)}</td></tr>
    <tr><td>IDS (central) AUC / FPR / recall</td><td>${fmt(cal.ids?.central?.auc, 3)} / ${fmt(cal.ids?.central?.fpr, 4)} / ${fmt(cal.ids?.central?.tpr, 3)}</td></tr>
    <tr><td>Fault predictor AUC / TPR / FPR</td><td>${fmt(cal.fault_predictor?.auc, 3)} / ${fmt(cal.fault_predictor?.["tpr@0.5"], 3)} / ${fmt(cal.fault_predictor?.["fpr@0.5"], 4)}</td></tr>
    <tr><td>S-1 iso-overhead factor</td><td>${fmt(cal.iso?.iso_factor, 3)} (target SET URLLC PRBs ${fmt(cal.iso?.target_set_prb_urllc, 1)})</td></tr></table>`;
  $("downloads").innerHTML = ["h1", "scenarios", "ablation", "security", "tradeoff"].map((e) => `<a href="/api/results/csv/${e}">${e}_episodes.csv</a>`).join(" · ") + ` · <a href="/api/results/memo" target="_blank">H1 decision memo</a>`;
}

(async function main() {
  initCharts();
  await initControls();
  await poll();
  setInterval(poll, 600);
})();
