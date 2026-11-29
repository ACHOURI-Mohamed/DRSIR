/* DRSIR dashboard - plain JavaScript, no build step. Libraries vendored in /static/vendor. */
"use strict";

const PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"];
const RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"];
const ALGO_LABEL = {drsir: "DRSIR", drsir_onehot: "DRSIR one-hot*", rsir: "RSIR", dijkstra_hops: "Dijkstra (sauts)",
  dijkstra_delay: "Dijkstra_delay", dijkstra_loss: "Dijkstra_loss", dijkstra_bw: "Dijkstra_bw", dijkstra_comp: "Dijkstra_comp", drsir_onehot_warm: "DRSIR one-hot + chaud*"};
const ALGO_ORDER = ["drsir", "drsir_onehot", "rsir", "dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp",
  "drsir_onehot_warm"];

const $ = (id) => document.getElementById(id);
const fmt = (x, d = 2) => (x === null || x === undefined || Number.isNaN(x)) ? "–" : Number(x).toFixed(d);
const hhmmss = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR");

let STATE = null, SNAP = null, cy = null, sel = {link: null, src: null, dst: null}, charts = {}, tNext = null;

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (e) { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}
const post = (path, body) => api(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});

function toast(msg, err) {
  const t = $("toast");
  t.textContent = msg; t.className = "show" + (err ? " err" : "");
  clearTimeout(toast.h); toast.h = setTimeout(() => (t.className = ""), 3500);
}

/* ------------------------------------------------------------------ state & header */
async function loadState() {
  try { STATE = await api("/api/state"); } catch (e) {
    STATE = null; $("backend").className = "badge none"; $("backend").textContent = "AUCUNE EXÉCUTION";
    return false;
  }
  const b = STATE.backend === "mininet" ? "mininet" : "sim";
  $("backend").className = "badge " + b;
  $("backend").textContent = b === "mininet" ? "MININET (émulation)" : "SIMULÉ";
  $("simBanner").classList.toggle("hidden", b !== "sim");
  $("topo").textContent = {geant23: "GÉANT 23 nœuds", ba48: "BA 48 nœuds", debug8: "debug 8 nœuds"}[STATE.topology] || STATE.topology;
  const algo = $("algo");
  if (!algo.options.length) {
    for (const a of STATE.algorithms) algo.add(new Option(ALGO_LABEL[a] || a, a));
  }
  algo.value = STATE.algorithm;
  const tm = $("tm");
  if (!tm.options.length) {
    for (const m of STATE.matrices) tm.add(new Option(m.replace("TM-", "") + ":00", m));
    if (STATE.topology === "debug8" || !STATE.matrices.length) tm.add(new Option("uniforme 0,5 Mbit/s", "uniform:0.5"));
    const peak = {geant23: "TM-11", ba48: "TM-10"}[STATE.topology];
    if (peak) tm.value = peak;
  }
  const tr = (STATE.dataplane || {}).traffic;
  $("trafficState").textContent = tr ? `en cours : ${tr.tm} (${fmt(tr.total_mbps, 1)} Mbit/s, ${tr.flows} flux)` : "aucun trafic";
  if (!cy) buildGraph();
  return true;
}

/* ------------------------------------------------------------------ topology graph (SVG)
   Cytoscape.js computes the layout only (headless); the graph is drawn in SVG. The canvas
   renderer of Cytoscape left nodes and labels blank on a cold browser start (texture cache),
   which a projector demo cannot afford. */
const SVGNS = "http://www.w3.org/2000/svg";
const TOPO = {edges: {}, nodes: {}, overlay: null, svg: null};
function svgEl(tag, attrs, parent) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
const ekey = (u, v) => `${Math.min(u, v)}-${Math.max(u, v)}`;
function capLabel(cap) { return cap >= 10 ? `${cap.toFixed(0)} M` : (cap >= 1 ? `${+cap.toFixed(2)} M` : `${(cap * 1000).toFixed(0)} k`); }

function buildGraph() {
  const host = $("cy"); host.innerHTML = "";
  // fixed start positions (circle) + randomize:false -> the same layout on every load
  const N = STATE.nodes.length;
  const els = STATE.nodes.map((n, i) => ({data: {id: "n" + n},
      position: {x: 450 + 300 * Math.cos(2 * Math.PI * i / N), y: 280 + 300 * Math.sin(2 * Math.PI * i / N)}}))
    .concat(STATE.links.map((l) => ({data: {id: `e${l.u}-${l.v}`, source: "n" + l.u, target: "n" + l.v}})));
  const lay = cytoscape({headless: true, elements: els, styleEnabled: false});
  lay.layout({name: "cose", animate: false, randomize: false, nodeRepulsion: 60000, idealEdgeLength: 95,
    nodeOverlap: 40, gravity: 0.6, numIter: 2500, initialTemp: 600, coolingFactor: 0.97,
    boundingBox: {x1: 0, y1: 0, w: 900, h: 560}}).run();
  const pos = {};
  lay.nodes().forEach((n) => { pos[+n.id().slice(1)] = n.position(); });
  const xs = Object.values(pos).map((p) => p.x), ys = Object.values(pos).map((p) => p.y);
  const pad = 30, minX = Math.min(...xs) - pad, minY = Math.min(...ys) - pad;
  const w = Math.max(...xs) - minX + pad, h = Math.max(...ys) - minY + pad;
  const svg = svgEl("svg", {viewBox: `${minX} ${minY} ${w} ${h}`, width: "100%", height: "100%",
    preserveAspectRatio: "xMidYMid meet", role: "img", "aria-label": "Topologie du réseau"}, host);
  const gEdges = svgEl("g", {}, svg), gOver = svgEl("g", {"pointer-events": "none"}, svg);
  const gLabels = svgEl("g", {"pointer-events": "none"}, svg), gNodes = svgEl("g", {}, svg);
  const many = STATE.links.length > 60;
  TOPO.edges = {}; TOPO.nodes = {}; TOPO.overlay = gOver; TOPO.svg = svg; TOPO.pos = pos;
  for (const l of STATE.links) {
    const a = pos[l.u], b = pos[l.v], k = ekey(l.u, l.v);
    const line = svgEl("line", {x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: RAMP[0], "stroke-width": 3, "stroke-linecap": "round"}, gEdges);
    const hit = svgEl("line", {x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "transparent", "stroke-width": 16, class: "hit"}, gEdges);
    hit.style.cursor = "pointer";
    const title = svgEl("title", {}, hit); title.textContent = `Lien ${l.u}-${l.v} (${capLabel(l.capacity_mbps)}bit/s)`;
    hit.addEventListener("click", (ev) => { ev.stopPropagation(); sel = {link: [l.u, l.v], src: null, dst: null}; renderDetails(); });
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    const bg = svgEl("rect", {x: mx - 15, y: my - 6, width: 30, height: 12, rx: 3, fill: "#fcfcfb", opacity: 0.85}, gLabels);
    const txt = svgEl("text", {x: mx, y: my + 3.5, "text-anchor": "middle", "font-size": 9, fill: "#52514e"}, gLabels);
    txt.textContent = capLabel(l.capacity_mbps);
    const cross = svgEl("text", {x: mx, y: my + 6, "text-anchor": "middle", "font-size": 18, "font-weight": 800,
      fill: "#d03b3b", stroke: "#fcfcfb", "stroke-width": 3, "paint-order": "stroke"}, gLabels);
    cross.textContent = "✕"; cross.style.display = "none";
    TOPO.edges[k] = {line, hit, labels: [bg, txt], cross, u: l.u, v: l.v, cap: l.capacity_mbps};
  }
  for (const n of STATE.nodes) {
    const p = pos[n];
    const g = svgEl("g", {transform: `translate(${p.x},${p.y})`}, gNodes);
    g.style.cursor = "pointer";
    const c = svgEl("circle", {r: 14, fill: "#52514e", stroke: "#fcfcfb", "stroke-width": 2}, g);
    const t = svgEl("text", {"text-anchor": "middle", y: 4.5, "font-size": 12.5, "font-weight": 700, fill: "#fff"}, g);
    t.textContent = n;
    g.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (sel.src === null || sel.dst !== null) sel = {link: null, src: n, dst: null};
      else if (n !== sel.src) sel.dst = n;
      renderDetails();
    });
    TOPO.nodes[n] = {g, c};
  }
  svg.addEventListener("click", () => { sel = {link: null, src: null, dst: null}; renderDetails(); });
  const showCap = (on) => Object.values(TOPO.edges).forEach((e) => e.labels.forEach((x) => (x.style.display = on ? "" : "none")));
  $("showCap").checked = !many; showCap(!many);
  $("showCap").onchange = () => showCap($("showCap").checked);
  cy = TOPO;   // non-null marker: graph built
}

function linkUtil(u, v) {
  const a = SNAP.links[`${u}-${v}`], b = SNAP.links[`${v}-${u}`];
  const ua = a ? a.bwu_mbps / a.capacity_mbps : 0, ub = b ? b.bwu_mbps / b.capacity_mbps : 0;
  return Math.min(1, Math.max(ua, ub));
}

function paintGraph() {
  if (!cy || !SNAP) return;
  const down = new Set((SNAP.down || []).map(([u, v]) => ekey(u, v)));
  for (const [k, e] of Object.entries(TOPO.edges)) {
    const util = linkUtil(e.u, e.v);
    const isDown = down.has(k);
    e.cross.style.display = isDown ? "" : "none";
    e.labels.forEach((x) => x.classList.toggle("hidden", isDown));
    if (isDown) {
      e.line.setAttribute("stroke", "#d03b3b"); e.line.setAttribute("stroke-width", 4); e.line.setAttribute("stroke-dasharray", "8 6");
    } else {
      e.line.setAttribute("stroke", RAMP[Math.min(RAMP.length - 1, Math.floor(util * RAMP.length))]);
      e.line.setAttribute("stroke-width", (2 + 10 * util).toFixed(1)); e.line.removeAttribute("stroke-dasharray");
    }
  }
}

function clearMarks() {
  TOPO.overlay.innerHTML = "";
  for (const [n, x] of Object.entries(TOPO.nodes)) {
    x.c.setAttribute("r", 14); x.c.setAttribute("fill", "#52514e"); x.c.setAttribute("stroke", "#fcfcfb"); x.c.setAttribute("stroke-width", 2);
  }
}
function markNode(n, kind) {
  const x = TOPO.nodes[n]; if (!x) return;
  x.c.setAttribute("r", 18); x.c.setAttribute("fill", "#0b0b0b"); x.c.setAttribute("stroke", "#eb6834"); x.c.setAttribute("stroke-width", 4);
  if (kind === "dst") x.c.setAttribute("stroke-dasharray", "5 3"); else x.c.removeAttribute("stroke-dasharray");
}
function markPath(path, kind) {
  if (!path) return;
  for (let i = 0; i + 1 < path.length; i++) {
    const a = TOPO.pos[path[i]], b = TOPO.pos[path[i + 1]];
    svgEl("line", kind === "installed"
      ? {x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "#eb6834", "stroke-width": 8, "stroke-linecap": "round", opacity: 0.9}
      : {x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "#0b0b0b", "stroke-width": 2.5, "stroke-dasharray": "6 4"}, TOPO.overlay);
  }
}

/* ------------------------------------------------------------------ details panel */
async function renderDetails() {
  clearMarks();
  const body = $("detBody");
  if (sel.link) {
    const [u, v] = sel.link;
    const a = SNAP && SNAP.links[`${u}-${v}`], b = SNAP && SNAP.links[`${v}-${u}`];
    const down = (SNAP.down || []).some(([x, y]) => (x === u && y === v) || (x === v && y === u));
    $("detTitle").textContent = `Lien ${u} – ${v}`;
    const row = (m, dir) => m ? `<tr><td>${dir}</td><td>${fmt(m.bwa_mbps, 3)}</td><td>${fmt(m.bwu_mbps, 3)}</td><td>${fmt(m.delay_ms, 3)}</td><td>${fmt(100 * m.loss, 2)}</td></tr>` : "";
    const cap = STATE.links.find((l) => (l.u === Math.min(u, v) && l.v === Math.max(u, v))).capacity_mbps;
    body.innerHTML = `<div class="kv"><span>Capacité</span><b>${fmt(cap, 2)} Mbit/s</b><span>État</span><b style="color:${down ? "#d03b3b" : "#0ca30c"}">${down ? "EN PANNE" : "actif"}</b>
      <span>Utilisation</span><b>${fmt(100 * linkUtil(u, v), 1)} %</b></div>
      <table><tr><th>Sens</th><th>Bande disp. (Mbit/s)</th><th>Débit (Mbit/s)</th><th>Délai (ms)</th><th>Perte (%)</th></tr>
      ${row(a, `${u} → ${v}`)}${row(b, `${v} → ${u}`)}</table>
      <p><button id="linkBtn" class="${down ? "primary" : "danger"}">${down ? "Rétablir le lien" : "Mettre le lien en panne"}</button></p>`;
    $("linkBtn").onclick = async () => {
      try { await post("/api/link", {u: Math.min(u, v), v: Math.max(u, v), up: down}); toast(down ? "Lien rétabli" : "Lien mis en panne"); }
      catch (e) { toast("Échec : " + e.message, true); }
    };
    return;
  }
  if (sel.src !== null) markNode(sel.src, "src");
  if (sel.dst !== null) markNode(sel.dst, "dst");
  if (sel.src !== null && sel.dst === null) {
    $("detTitle").textContent = `Source ${sel.src}`;
    body.innerHTML = `<p class="hint">Cliquez maintenant le nœud de destination.</p>`;
    return;
  }
  if (sel.src === null) { $("detTitle").textContent = "Détails"; body.innerHTML = `<p class="hint">Sélectionnez un lien ou une paire source-destination dans le graphe.</p>`; return; }
  let p;
  try { p = await api(`/api/pair?src=${sel.src}&dst=${sel.dst}`); } catch (e) { body.textContent = e.message; return; }
  markPath(p.installed, "installed"); markPath(p.shortest, "shortest");
  $("detTitle").textContent = `Paire ${sel.src} → ${sel.dst}`;
  const inst = p.installed ? p.installed.join(" → ") : "–";
  const rows = p.candidates.map((c) => {
    const chosen = p.installed && c.path.join() === p.installed.join();
    return `<tr class="${chosen ? "chosen" : ""}"><td>${c.index}</td><td class="path">${c.path.join("-")}</td><td>${c.hops}</td>
      <td>${fmt(c.bwa_mbps, 2)}</td><td>${fmt(c.delay_ms, 2)}</td><td>${fmt(100 * c.loss, 2)}</td><td>${fmt(c.cost, 1)}</td><td>${fmt(c.q, 1)}</td></tr>`;
  }).join("");
  body.innerHTML = `<div class="kv"><span>Chemin installé</span><b class="path">${inst}</b>
    <span>Plus court chemin</span><b class="path">${p.shortest ? p.shortest.join(" → ") : "–"}</b>
    <span>Algorithme</span><b>${ALGO_LABEL[p.algorithm] || p.algorithm || "–"}</b></div>
    <div style="max-height:330px;overflow-y:auto"><table><tr><th>#</th><th>Chemin candidat</th><th>Sauts</th><th>Bande disp.</th><th>Délai ms</th><th>Perte %</th><th>Coût R</th><th>Q</th></tr>${rows}</table></div>
    <p class="hint">${p.q_available ? "Coût R = récompense (à minimiser) ; Q = valeur estimée par l'agent." : "Coût et Q disponibles avec DRSIR et RSIR."}</p>`;
}

/* ------------------------------------------------------------------ KPIs */
async function refreshSnapshot() {
  try { SNAP = await api("/api/snapshot"); } catch (e) { return; }
  const c = SNAP.last_cycle || {};
  $("kDelay").textContent = fmt(c.mean_delay_ms, 3);
  $("kLoss").textContent = fmt(c.mean_loss !== undefined && c.mean_loss !== null ? 100 * c.mean_loss : null, 2);
  $("kThr").textContent = fmt(c.mean_throughput_mbps, 2);
  $("kStretch").textContent = fmt(c.mean_stretch, 3);
  const algo = (SNAP.routing || {}).algorithm || STATE.algorithm;
  $("kAlgo").textContent = ALGO_LABEL[algo] || algo || "–";
  $("kAlgoSub").textContent = c.trigger ? `déclencheur : ${c.trigger === "periodic" ? "périodique" : "topologie"}` : " ";
  $("kCycle").textContent = SNAP.cycle_id ?? "–";
  tNext = SNAP.t_next !== null && SNAP.t_next !== undefined ? Date.now() / 1000 + SNAP.t_next : null;
  $("kTimes").textContent = `${fmt(c.t_lear, 2)} / ${fmt(c.t_inst, 3)} s`;
  $("kChanged").textContent = c.n_changed ?? "–";
  paintGraph();
  if (sel.link || (sel.src !== null && sel.dst !== null)) renderDetails();
}
setInterval(() => {
  if (tNext === null) { $("kNext").textContent = "prochain : –"; return; }
  $("kNext").textContent = `prochain dans ${Math.max(0, tNext - Date.now() / 1000).toFixed(0)} s`;
}, 500);

/* ------------------------------------------------------------------ time series */
function marksPlugin(getMarks) {
  return {hooks: {draw: [(u) => {
    const ctx = u.ctx, marks = getMarks();
    ctx.save(); ctx.lineWidth = 2;
    for (const m of marks) {
      const x = u.valToPos(m.t, "x", true);
      if (x < u.bbox.left || x > u.bbox.left + u.bbox.width) continue;
      ctx.strokeStyle = {link_down: "#d03b3b", link_up: "#0ca30c", algorithm_switch: "#6250d6"}[m.kind] || "#8a8984";
      ctx.setLineDash(m.kind.startsWith("traffic") ? [4, 4] : []);
      ctx.beginPath(); ctx.moveTo(x, u.bbox.top); ctx.lineTo(x, u.bbox.top + u.bbox.height); ctx.stroke();
    }
    ctx.restore();
  }]}};
}
let MARKS = [];
function makeTs(el, color, label) {
  const w = el.clientWidth || 400;
  return new uPlot({width: w, height: 190, legend: {show: false}, cursor: {drag: {x: false, y: false}},
    plugins: [marksPlugin(() => MARKS)],
    scales: {x: {time: true}},
    axes: [{stroke: "#52514e", grid: {stroke: "#e4e3df"}, size: 36,
             values: (u, ticks) => ticks.map((t) => new Date(t * 1000).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"}))},
           {stroke: "#52514e", grid: {stroke: "#e4e3df"}, size: 56}],
    series: [{}, {label, stroke: color, width: 2, points: {size: 6, fill: color}}]}, [[], []], el);
}
async function refreshTs() {
  let d; try { d = await api("/api/timeseries?limit=360"); } catch (e) { return; }
  MARKS = d.marks;
  const rows = d.cycles.filter((r) => r.trigger === "periodic");
  const x = rows.map((r) => r.t);
  if (!charts.delay) {
    charts.delay = makeTs($("tsDelay"), PALETTE[0], "Délai (ms)");
    charts.loss = makeTs($("tsLoss"), PALETTE[1], "Perte (%)");
    charts.thr = makeTs($("tsThr"), PALETTE[2], "Débit (Mbit/s)");
  }
  charts.delay.setData([x, rows.map((r) => r.mean_delay_ms)]);
  charts.loss.setData([x, rows.map((r) => (r.mean_loss ?? 0) * 100)]);
  charts.thr.setData([x, rows.map((r) => r.mean_throughput_mbps)]);
}

/* ------------------------------------------------------------------ agent panel */
async function refreshTraining() {
  let d; try { d = await api("/api/training"); } catch (e) { return; }
  const el = $("agentChart");
  if (!d.episodes.length) { $("agentSub").textContent = "pas d'entraînement (algorithme sans apprentissage)"; return; }
  const x = d.episodes.map((r) => r.episode + 1), y = d.episodes.map((r) => r.reward);
  if (!charts.agent) {
    charts.agent = new uPlot({width: el.clientWidth || 400, height: 200, legend: {show: false},
      axes: [{stroke: "#52514e", grid: {stroke: "#e4e3df"}, label: "épisode", labelSize: 18},
             {stroke: "#52514e", grid: {stroke: "#e4e3df"}, size: 60, label: "coût par épisode", labelSize: 18}],
      scales: {x: {time: false}},
      series: [{}, {stroke: PALETTE[0], width: 2}]}, [x, y], el);
  } else charts.agent.setData([x, y]);
  const last = d.episodes[d.episodes.length - 1];
  const losses = d.episodes.filter((r) => r.loss !== null).map((r) => r.loss);
  $("agentSub").textContent = `${ALGO_LABEL[d.algorithm] || d.algorithm}, cycle ${d.cycle_id}`;
  $("agentKv").innerHTML = `<span>Épisodes</span><b>${d.episodes.length}</b><span>ε final</span><b>${fmt(last.epsilon, 3)}</b>
    <span>Perte (MSE) finale</span><b>${losses.length ? fmt(losses[losses.length - 1], 2) : "–"}</b>
    <span>Durée d'entraînement</span><b>${fmt(d.duration_s, 2)} s</b>`;
}

/* ------------------------------------------------------------------ reaction & log */
async function refreshReaction() {
  let d; try { d = await api("/api/reactions"); } catch (e) { return; }
  const r = d.reactions.find((x) => (x.change || "").includes("down")) || d.reactions[0];
  if (!r) return;
  const p = d.paper || {};
  // t_inst includes the pre-install counter read (t_snap) when it was recorded: show it as its own segment
  const snap = r.t_snap != null ? r.t_snap : null;
  const segs = [["c-chad", "détection", r.t_chad], ["c-proc", "k chemins", r.t_proc], ["c-lear", "apprentissage", r.t_lear]]
    .concat(snap != null ? [["c-snap", "lecture des compteurs", snap], ["c-inst", "installation des règles", (r.t_inst || 0) - snap]]
                         : [["c-inst", "installation", r.t_inst]]);
  const total = segs.reduce((s, x) => s + (x[2] || 0), 0);
  const scale = Math.max(total, p.total || 0);
  const bar = (items) => `<div class="bar">${items.map(([c, n, v]) => v > 0 ? `<div class="seg ${c}" style="width:${100 * v / scale}%" title="${n} ${fmt(v, 3)} s">${v / scale > 0.08 ? fmt(v, v < 0.1 ? 3 : 2) + " s" : ""}</div>` : "").join("")}</div>`;
  const sim = r.simulated_timing ? " (temps modélisés : simulateur)" : "";
  $("reaction").innerHTML = `
    <div class="timeline"><div class="cap"><span>Mesuré : lien ${(r.link || []).join("-")} ${(r.change || "").includes("down") ? "en panne" : "rétabli"}${sim}</span><b>${fmt(total, 3)} s</b></div>${bar(segs)}</div>
    ${p.total ? `<div class="timeline"><div class="cap"><span>Article (même topologie)</span><b>${fmt(p.total, 1)} s</b></div>${bar([["c-chad", "détection", p.t_chad], ["c-lear", "apprentissage", p.t_lear], ["c-inst", "installation", p.t_inst]])}</div>` : ""}
    <div class="legend"><span><span class="seg c-chad" style="display:inline-block;width:12px;height:12px;border-radius:3px"></span> détection (t_chad)</span>
    <span><span class="seg c-proc" style="display:inline-block;width:12px;height:12px;border-radius:3px"></span> recalcul des k chemins</span>
    <span><span class="seg c-lear" style="display:inline-block;width:12px;height:12px;border-radius:3px"></span> apprentissage (t_lear)</span>
    ${snap != null ? `<span><span class="seg c-snap" style="display:inline-block;width:12px;height:12px;border-radius:3px"></span> lecture des compteurs (t_snap)</span>` : ""}
    <span><span class="seg c-inst" style="display:inline-block;width:12px;height:12px;border-radius:3px"></span> installation (t_inst${snap != null ? " − t_snap" : ""})</span></div>
    <p class="hint">Bout en bout mesuré (commande → dernière règle installée) : <b>${fmt(r.t_end_to_end, 3)} s</b> · ${r.n_changed} paires reroutées.</p>`;
}
async function refreshLog() {
  let ev; try { ev = await api("/api/events?limit=80"); } catch (e) { return; }
  $("log").innerHTML = ev.map((e) => `<li class="${e.kind}"><span class="t">${hhmmss(e.t)}</span><span class="x">${e.text}</span></li>`).join("");
}

/* ------------------------------------------------------------------ controls */
$("algo").onchange = async () => {
  try { await post("/api/algorithm", {algorithm: $("algo").value}); toast("Algorithme : " + ALGO_LABEL[$("algo").value] + " (au prochain cycle)"); }
  catch (e) { toast("Échec : " + e.message, true); }
};
$("tmStart").onclick = async () => {
  try { const r = await post("/api/traffic/start", {tm: $("tm").value}); toast(`Trafic ${r.traffic.tm} démarré (${fmt(r.traffic.total_mbps, 1)} Mbit/s)`); loadState(); }
  catch (e) { toast("Échec : " + e.message, true); }
};
$("tmStop").onclick = async () => {
  try { await post("/api/traffic/stop"); toast("Trafic arrêté"); loadState(); } catch (e) { toast("Échec : " + e.message, true); }
};

/* ------------------------------------------------------------------ results view */
let CAMP = null;
async function loadCampaigns() {
  const list = await api("/api/campaigns");
  const s = $("rCamp"); s.innerHTML = "";
  for (const c of list) s.add(new Option(`${c.profile} · ${c.label}`, c.name));
  if (list.length) await loadCampaign();
  else $("rTable").innerHTML = `<p class="hint">Aucune campagne terminée (runs/campaign-*).</p>`;
}
async function loadCampaign() {
  CAMP = await api("/api/campaign/" + $("rCamp").value);
  const topos = [...new Set(CAMP.rows.map((r) => r.topology))];
  const t = $("rTopo"), prev = t.value; t.innerHTML = "";
  for (const x of topos) t.add(new Option({geant23: "GÉANT 23 nœuds (Fig. 4)", ba48: "BA 48 nœuds (Fig. 5)"}[x] || x, x));
  if (topos.includes(prev)) t.value = prev;
  const lab = $("rLabel"); lab.textContent = CAMP.label || ""; lab.className = "badge " + ((CAMP.label || "").startsWith("SIM") ? "sim" : "mininet");
  renderResults();
}
function renderResults() {
  if (!CAMP) return;
  const topo = $("rTopo").value, metric = $("rMetric").value;
  const rows = CAMP.rows.filter((r) => r.topology === topo);
  const hours = [...new Set(rows.map((r) => r.hour))].sort((a, b) => a - b);
  const algos = ALGO_ORDER.filter((a) => rows.some((r) => r.algorithm === a));
  const scale = metric.includes("loss") ? 100 : 1;
  const data = [hours.map((_, i) => i)];
  for (const a of algos) data.push(hours.map((h) => { const r = rows.find((x) => x.algorithm === a && x.hour === h); return r && r[metric] !== null ? r[metric] * scale : null; }));
  const el = $("rChart"); el.innerHTML = "";
  new uPlot({width: el.clientWidth || 700, height: 420,
    scales: {x: {time: false}},
    axes: [{stroke: "#52514e", grid: {stroke: "#e4e3df"}, values: (u, vals) => vals.map((v) => Number.isInteger(v) && hours[v] !== undefined ? hours[v] + ":00" : "")},
           {stroke: "#52514e", grid: {stroke: "#e4e3df"}, size: 64}],
    series: [{label: "heure", value: (u, v) => v === null ? "" : hours[v] + ":00"},
      ...algos.map((a, i) => ({label: ALGO_LABEL[a], stroke: PALETTE[ALGO_ORDER.indexOf(a)], width: 2,
        dash: a.startsWith("drsir_onehot") ? [8, 5] : undefined, points: {size: 8, fill: PALETTE[ALGO_ORDER.indexOf(a)]}}))]}, data, el);
  $("rTitle").textContent = `${$("rMetric").selectedOptions[0].text} au fil de la journée${metric.includes("loss") ? " (%)" : ""}`;
  const mean = (a, k) => { const v = rows.filter((r) => r.algorithm === a && r[k] !== null).map((r) => r[k]); return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null; };
  $("rTable").innerHTML = `<table><tr><th>Algorithme</th><th>Stretch</th><th>Délai ms</th><th>Perte %</th><th>Débit</th><th>Perte e2e %</th></tr>
    ${algos.map((a) => `<tr><td><span style="color:${PALETTE[ALGO_ORDER.indexOf(a)]}">■</span> ${ALGO_LABEL[a]}</td><td>${fmt(mean(a, "mean_stretch"), 3)}</td>
    <td>${fmt(mean(a, "mean_delay_ms"), 2)}</td><td>${fmt(100 * mean(a, "mean_loss"), 2)}</td><td>${fmt(mean(a, "mean_throughput_mbps"), 2)}</td>
    <td>${fmt(100 * mean(a, "e2e_loss"), 2)}</td></tr>`).join("")}</table>
    <p class="hint">* DRSIR one-hot : amélioration proposée (hors article). Perte e2e : vérité terrain des récepteurs.</p>`;
}
$("rCamp").onchange = loadCampaign; $("rTopo").onchange = renderResults; $("rMetric").onchange = renderResults;
$("tabLive").onclick = () => { $("tabLive").classList.add("on"); $("tabResults").classList.remove("on"); $("live").classList.remove("hidden"); $("results").classList.add("hidden"); };
$("tabResults").onclick = () => { $("tabResults").classList.add("on"); $("tabLive").classList.remove("on"); $("results").classList.remove("hidden"); $("live").classList.add("hidden"); loadCampaigns(); };

/* ------------------------------------------------------------------ live updates */
async function refreshAll() {
  if (!STATE && !(await loadState())) return;
  await refreshSnapshot();
  refreshTs(); refreshTraining(); refreshReaction(); refreshLog();
}
let pending = null;
function schedule() { if (pending) return; pending = setTimeout(async () => { pending = null; await refreshAll(); }, 400); }
const es = new EventSource("/api/stream");
es.addEventListener("update", (m) => {
  const d = JSON.parse(m.data);
  if (STATE && d.run !== STATE.run_dir) { STATE = null; cy = null; $("cy").innerHTML = ""; $("algo").innerHTML = ""; $("tm").innerHTML = ""; }
  schedule();
});
setInterval(loadState, 5000);
refreshAll();
