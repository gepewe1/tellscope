"use strict";
/* TellScope — VALORANT tactical scouting (Cloud9 x JetBrains, Category 1).
   Renders aggregated GRID scouting data: utility heatmaps, hard-number
   hotspots, Operator profiles and generated anti-strat cards. */

const RAMP = [
  [0.0, [0, 60, 255, 0]],
  [0.25, [0, 60, 255, 120]],
  [0.45, [0, 207, 255, 160]],
  [0.62, [0, 255, 157, 190]],
  [0.78, [255, 230, 0, 220]],
  [0.9, [255, 115, 0, 240]],
  [1.0, [255, 0, 0, 255]],
];

function rampColor(t) {
  for (let i = 1; i < RAMP.length; i++) {
    if (t <= RAMP[i][0]) {
      const [t0, c0] = RAMP[i - 1];
      const [t1, c1] = RAMP[i];
      const f = (t - t0) / Math.max(1e-9, t1 - t0);
      return c0.map((v, k) => Math.round(v + (c1[k] - v) * f));
    }
  }
  return RAMP[RAMP.length - 1][1];
}

/* Draw binned density ([x, y, weight] in 0..1 map space) as a heatmap. */
function drawHeatmap(canvas, bins) {
  const W = canvas.width, H = canvas.height;
  const off = document.createElement("canvas");
  off.width = W; off.height = H;
  const octx = off.getContext("2d");
  octx.clearRect(0, 0, W, H);
  if (bins && bins.length) {
    const maxW = Math.max(...bins.map((b) => b[2]));
    const R = W * 0.055;
    for (const [x, y, w] of bins) {
      const a = 0.16 + 0.5 * (w / maxW);
      const g = octx.createRadialGradient(x * W, y * H, 0, x * W, y * H, R);
      g.addColorStop(0, `rgba(0,0,0,${a})`);
      g.addColorStop(1, "rgba(0,0,0,0)");
      octx.fillStyle = g;
      octx.beginPath();
      octx.arc(x * W, y * H, R, 0, Math.PI * 2);
      octx.fill();
    }
  }
  const src = octx.getImageData(0, 0, W, H);
  const ctx = canvas.getContext("2d");
  const out = ctx.createImageData(W, H);
  for (let i = 0; i < src.data.length; i += 4) {
    const t = src.data[i + 3] / 255;
    const [r, g, b, a] = rampColor(t);
    out.data[i] = r; out.data[i + 1] = g; out.data[i + 2] = b; out.data[i + 3] = a;
  }
  ctx.putImageData(out, 0, 0);
}

function possessive(name) { return name.endsWith("s") ? name + "\u2019" : name + "\u2019s"; }

function topHotspot(layer) {
  return layer && layer.hotspots && layer.hotspots.length ? layer.hotspots[0] : null;
}

function antiStratText({ team, map, side, abilityLabel, layer, mode }) {
  const top = topHotspot(layer);
  if (!top) return "Not enough charted data in this slice to call a tell yet.";
  const who = mode === "self" ? "Our own" : possessive(team);
  const pct = top.pct;
  if (abilityLabel && abilityLabel.includes("Trapwire")) {
    return `${who} ${abilityLabel} lands at ${top.zone} in ${pct}% of charted casts on ${map} (${side}). ` +
      `Counter: default a utility clear through ${top.zone} before committing — a single Shock Bolt / ` +
      `Trailblazer pass deletes the wire and the info it protects. Expect the re-clear to be timed, so ` +
      `vary the clear timing by ±10s across the half.`;
  }
  if (abilityLabel && abilityLabel.includes("Alarmbot")) {
    return `${who} ${abilityLabel} guards ${top.zone} ${pct}% of the time on ${map} (${side}). ` +
      `Counter: bait the bot with a shoulder peek or drone, then hit the opposite site while the ` +
      `Nanoswarm window is down — the setup is thinnest in the 15s after the bot triggers.`;
  }
  if (abilityLabel && abilityLabel.includes("Recon")) {
    return `${who} ${abilityLabel} most often scans ${top.zone} (${pct}% of casts, ${map} ${side}). ` +
      `Counter: play one player off-angle to shoot the bolt instantly and fake the info — when the ` +
      `scan comes back empty, this team rotates early. Punish with a delayed hit on the scanned site.`;
  }
  return `${who} ${abilityLabel} concentrates at ${top.zone} (${pct}% of charted casts on ${map}, ${side}). ` +
    `Counter: build the default around clearing ${top.zone} first, and track whether the tell survives ` +
    `the first three rounds before committing a full execute to it.`;
}

function operatorAntiStrat(team, opData, mode) {
  if (!opData || !opData.players || !opData.players.length) return "No Operator data in this slice.";
  const p = [...opData.players].sort((a, b) => b.opRoundsPct - a.opRoundsPct)[0];
  const early = p.timing["0-20s"] || 0;
  const who = mode === "self" ? "Our primary Operator" : `${possessive(team)} primary Operator`;
  return `${who} is ${p.player}: Operator in ${p.opRoundsPct}% of rounds, set up at ${p.topZone}, ` +
    `with ${early}% of Op kills inside the first 20 seconds. ` +
    (early >= 50
      ? `Counter: he hunts the opening pick — open rounds with a drone/dog or a jiggle, never a dry wide swing, and flash the ${p.topZone} line before crossing.`
      : `Counter: his Op is a mid-round anchor — take early space away from ${p.topZone} for free, then force rotations before challenging the line.`);
}

/* ------------------------------- UI wiring ------------------------------- */
const state = { data: null, mode: "opponent", team: null, map: null, side: "defense", layer: "utility", ability: null };
const $ = (id) => document.getElementById(id);

function teams() { return Object.keys(state.data.teams); }
function mapsFor(team) { return Object.keys(state.data.teams[team] || {}); }
function abilitiesFor() {
  const node = state.data.teams[state.team]?.[state.map]?.[state.side] || {};
  return Object.keys(node);
}
function currentLayer() {
  const node = state.data.teams[state.team]?.[state.map];
  if (!node) return null;
  if (state.layer === "operator") return node.operator || null;
  return node[state.side]?.[state.ability] || null;
}

function fillSelect(el, values, keep) {
  el.innerHTML = "";
  for (const v of values) {
    const o = document.createElement("option");
    o.value = v; o.textContent = v;
    el.appendChild(o);
  }
  if (keep && values.includes(keep)) el.value = keep;
}

function renderMapChrome() {
  const svg = $("mapSvg");
  const mapNode = state.data.maps[state.map];
  const zones = mapNode ? mapNode.zones : {};
  let html = `<rect x="14" y="14" width="972" height="972" rx="36" fill="#0a1f33" stroke="#1e3c58" stroke-width="3"/>`;
  for (const site of mapNode?.sites || []) {
    const zs = Object.entries(zones).filter(([n]) => n.startsWith(site + " "));
    if (zs.length) {
      const cx = zs.reduce((s, [, z]) => s + z.x, 0) / zs.length * 1000;
      const cy = zs.reduce((s, [, z]) => s + z.y, 0) / zs.length * 1000;
      html += `<circle cx="${cx}" cy="${cy}" r="120" fill="rgba(0,174,239,0.07)" stroke="rgba(0,174,239,0.35)" stroke-width="2" stroke-dasharray="8 8"/>` +
        `<text x="${cx}" y="${cy + 14}" text-anchor="middle" font-size="64" font-weight="800" fill="rgba(0,174,239,0.30)">${site}</text>`;
    }
  }
  for (const [, z] of Object.entries(zones)) {
    html += `<circle cx="${z.x * 1000}" cy="${z.y * 1000}" r="7" fill="#9fd8f5" opacity="0.65"/>`;
  }
  svg.innerHTML = html;

  const labels = $("zoneLabels");
  labels.innerHTML = "";
  for (const [name, z] of Object.entries(zones)) {
    const d = document.createElement("div");
    d.className = "zone-label";
    d.style.left = `${z.x * 100}%`;
    d.style.top = `${z.y * 100}%`;
    d.textContent = name;
    labels.appendChild(d);
  }
}

function renderZonePcts(layer) {
  const wrap = $("mapWrap");
  wrap.querySelectorAll(".zone-pct").forEach((e) => e.remove());
  if (!$("numbersToggle").checked || !layer || !layer.hotspots) return;
  const zones = state.data.maps[state.map]?.zones || {};
  for (const h of layer.hotspots.slice(0, 5)) {
    const z = zones[h.zone];
    if (!z) continue;
    const d = document.createElement("div");
    d.className = "zone-pct";
    d.style.left = `${z.x * 100}%`;
    d.style.top = `${z.y * 100}%`;
    d.textContent = `${h.pct}%`;
    wrap.appendChild(d);
  }
}

function render() {
  const node = state.data.teams[state.team]?.[state.map];
  const isOp = state.layer === "operator";
  $("abilityLabel").style.display = isOp ? "none" : "block";
  $("stageTitle").textContent = isOp
    ? `Operator setup profiler — ${state.team} · ${state.map}`
    : `${state.ability} — ${state.team} · ${state.map} · ${state.side}`;
  $("stageMeta").textContent = state.mode === "self" ? "Self-scout: our own tendencies, before opponents find them" : "Opponent scouting report";

  renderMapChrome();
  const layer = currentLayer();

  if (isOp) {
    const op = node?.operator;
    drawHeatmap($("heatCanvas"), op ? op.setupBins : []);
    $("evMatches").textContent = op ? op.matches : "–";
    $("evRounds").textContent = op ? op.rounds : "–";
    $("evCasts").textContent = op ? op.players.reduce((s, p) => s + Math.round(p.opRoundsPct * op.rounds / 100), 0) : "–";
    $("hotspotList").innerHTML = op && op.players.length
      ? op.players.map((p) => `<li><div><span class="z">${p.player}</span><span class="n">top setup: ${p.topZone} · aggression ${(p.aggression * 100).toFixed(0)}%</span></div><span class="p">${p.opRoundsPct}%</span></li>`).join("")
      : "<li>No Operator data in this slice.</li>";
    $("antistratText").textContent = operatorAntiStrat(state.team, op, state.mode);
    renderOperatorCard(op);
    renderZonePcts(null);
  } else {
    drawHeatmap($("heatCanvas"), layer ? layer.bins : []);
    $("evMatches").textContent = layer ? layer.matches : "–";
    $("evRounds").textContent = layer ? layer.rounds : "–";
    $("evCasts").textContent = layer ? layer.totalCasts : "–";
    $("hotspotList").innerHTML = layer && layer.hotspots.length
      ? layer.hotspots.slice(0, 5).map((h) => `<li><div><span class="z">${h.zone}</span><span class="n">${h.count} of ${layer.totalCasts} casts</span></div><span class="p">${h.pct}%</span></li>`).join("")
      : "<li>No data in this slice.</li>";
    $("antistratText").textContent = antiStratText({
      team: state.team, map: state.map, side: state.side,
      abilityLabel: state.ability, layer, mode: state.mode,
    });
    renderOperatorCard(node?.operator);
    renderZonePcts(layer);
  }
}

function renderOperatorCard(op) {
  const body = $("operatorBody");
  if (!op || !op.players || !op.players.length) {
    body.innerHTML = "<p>No Operator data in this slice.</p>";
    return;
  }
  const p = [...op.players].sort((a, b) => b.opRoundsPct - a.opRoundsPct)[0];
  const buckets = ["0-20s", "20-40s", "40-70s", "70s+"];
  body.innerHTML =
    `<table class="op"><tr><th>Player</th><th>Op rounds</th><th>Top setup</th><th>Aggression</th></tr>` +
    op.players.map((pl) => `<tr><td><strong>${pl.player}</strong></td><td>${pl.opRoundsPct}%</td><td>${pl.topZone}</td><td>${(pl.aggression * 100).toFixed(0)}%</td></tr>`).join("") +
    `</table>` +
    `<h3 style="margin-top:14px">${p.player} — Op kills by round clock</h3>` +
    `<div class="timing">` + buckets.map((b) => `<div class="bar" style="height:${Math.max(6, p.timing[b] || 0)}%"><span>${p.timing[b] || 0}%</span></div>`).join("") + `</div>` +
    `<div class="timing-labels">` + buckets.map((b) => `<small>${b}</small>`).join("") + `</div>`;
}

function syncControls() {
  fillSelect($("teamSelect"), teams(), state.team);
  state.team = $("teamSelect").value;
  fillSelect($("mapSelect"), mapsFor(state.team), state.map);
  state.map = $("mapSelect").value;
  if (state.layer === "utility") {
    fillSelect($("abilitySelect"), abilitiesFor(), state.ability);
    state.ability = $("abilitySelect").value;
  }
}

async function init() {
  const res = await fetch("data/aggregates.json");
  state.data = await res.json();
  $("sampleBanner").hidden = !!state.data.real;
  state.team = state.data.teams["Cloud9"] && state.mode === "self" ? "Cloud9" : teams()[0];
  state.map = mapsFor(state.team)[0];
  syncControls();
  render();

  $("modeOpponent").addEventListener("click", () => setMode("opponent"));
  $("modeSelf").addEventListener("click", () => setMode("self"));
  $("teamSelect").addEventListener("change", (e) => { state.team = e.target.value; syncControls(); render(); });
  $("mapSelect").addEventListener("change", (e) => { state.map = e.target.value; syncControls(); render(); });
  $("sideSelect").addEventListener("change", (e) => { state.side = e.target.value; syncControls(); render(); });
  $("layerSelect").addEventListener("change", (e) => { state.layer = e.target.value; syncControls(); render(); });
  $("abilitySelect").addEventListener("change", (e) => { state.ability = e.target.value; render(); });
  $("numbersToggle").addEventListener("change", render);
}

function setMode(mode) {
  state.mode = mode;
  $("modeOpponent").classList.toggle("active", mode === "opponent");
  $("modeSelf").classList.toggle("active", mode === "self");
  if (mode === "self" && state.data.teams["Cloud9"]) state.team = "Cloud9";
  syncControls();
  render();
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", init);
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = { rampColor, antiStratText, operatorAntiStrat, topHotspot };
}
