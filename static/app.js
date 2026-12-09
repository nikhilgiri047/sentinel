/* Sentinel ward UI: live SSE feed, ECG-style rhythm trace, prognosis dial. */
"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let monitors = [];
let selectedId = null;
let incidents = [];
let auditRows = [];
let streamOk = false;
let shownScores = new Map();

const verdictClass = {
  HEALTHY: "", GUARDED: "warn", "AT RISK": "warn", CRITICAL: "bad", UNKNOWN: ""
};
function scoreClass(score) {
  if (score == null) return "";
  if (score >= 85) return "good";
  if (score >= 65) return "warn";
  return "bad";
}
function fmtTime(ts) {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleTimeString([], { hour12: false });
}
function fmtDurHours(h) {
  if (h == null) return "no forecast";
  if (h < 1) return `~${Math.round(h * 60)} min`;
  if (h < 48) return `~${h.toFixed(1)} h`;
  return `~${(h / 24).toFixed(1)} days`;
}

/* ---------- theme + clock ---------- */
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("sentinel-theme", t); } catch (e) { /* private mode */ }
}
applyTheme((() => { try { return localStorage.getItem("sentinel-theme"); } catch (e) { return null; } })() || "dark");
$("#theme-btn").addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});
function tickClock() {
  const el = $("#ward-clock");
  if (el) el.textContent = new Date().toLocaleTimeString([], { hour12: false });
}
tickClock(); setInterval(tickClock, 1000);

/* ---------- data loading ---------- */
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function loadAll(silent) {
  try {
    const [stats, inc] = await Promise.all([
      api("/api/v1/stats"),
      api("/api/v1/incidents").catch(() => ({ incidents: [] })),
    ]);
    monitors = stats.monitors || [];
    incidents = inc.incidents || [];
    if (!streamOk) {
      auditRows = await api("/api/v1/audit").then(d => d.audit || []).catch(() => []);
    }
    render();
  } catch (e) {
    const pill = $("#live-label");
    pill.classList.add("err");
    pill.lastChild.textContent = " ward feed unreachable — retrying…";
    $("#foot-live").textContent = "ward feed: unreachable (is Sentinel running?)";
    if (!silent) console.error(e);
  }
}

function connectStream() {
  const es = new EventSource("/api/v1/stream");
  es.onopen = () => {
    streamOk = true;
    const pill = $("#live-label");
    pill.classList.remove("err");
    pill.lastChild.textContent = " live · ward feed";
    $("#foot-live").textContent = "ward feed: live (SSE)";
  };
  es.onmessage = (ev) => {
    try {
      const payload = JSON.parse(ev.data);
      if (payload.monitors) monitors = payload.monitors;
      if (payload.incidents) incidents = payload.incidents;
      render();
    } catch (e) { /* malformed frame: ignore */ }
  };
  es.onerror = () => {
    streamOk = false;
    const pill = $("#live-label");
    pill.classList.add("err");
    pill.lastChild.textContent = " ward feed reconnecting…";
  };
}

/* ---------- rendering ---------- */
function animateNumber(id, value) {
  const el = $(id);
  if (!el) return;
  const to = Number(value) || 0;
  if (!shownScores.has(id)) {
    // First paint: show the true value immediately, never a mid-count fiction.
    shownScores.set(id, to);
    el.textContent = String(to);
    return;
  }
  const from = shownScores.get(id) || 0;
  shownScores.set(id, to);
  if (reduced || from === to) { el.textContent = String(to); return; }
  const t0 = performance.now();
  const step = (t) => {
    const p = Math.min(1, (t - t0) / 650);
    const eased = 1 - Math.pow(1 - p, 3);
    el.textContent = String(Math.round(from + (to - from) * eased));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function render() {
  const q = ($("#bed-search").value || "").toLowerCase();
  const visible = monitors.filter(m =>
    !q || m.name.toLowerCase().includes(q) || (m.url || "").toLowerCase().includes(q));

  $("#bed-count").textContent = `${monitors.length} bed${monitors.length === 1 ? "" : "s"}`;
  $("#bed-empty").hidden = visible.length > 0;

  const list = $("#bed-list");
  list.innerHTML = "";
  visible.forEach((m, i) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.className = `bed ${m.state || "unknown"}${m.id === selectedId ? " selected" : ""}`;
    b.setAttribute("role", "option");
    b.setAttribute("aria-selected", m.id === selectedId ? "true" : "false");
    b.dataset.id = m.id;
    b.style.animationDelay = `${Math.min(i * 45, 400)}ms`;
    const prog = m.prognosis || {};
    const lat = m.last_check && m.last_check.latency_ms != null ? `${Math.round(m.last_check.latency_ms)}ms` : "—";
    b.innerHTML = `<span class="bed-dot" aria-hidden="true"></span>
      <span class="bed-main"><span class="bed-name"></span><span class="bed-url"></span></span>
      <span class="bed-meta"><span class="score ${scoreClass(prog.score)}">${prog.score ?? "—"}</span><br>${lat} · ${prog.verdict || "—"}</span>`;
    b.querySelector(".bed-name").textContent = m.name;
    b.querySelector(".bed-url").textContent = m.url;
    b.addEventListener("click", () => selectMonitor(m.id, true));
    li.appendChild(b);
    list.appendChild(li);
  });

  // ward vitals
  const openCodes = monitors.filter(m => m.open_incident).length;
  const scores = monitors.map(m => m.prognosis && m.prognosis.score).filter(v => v != null);
  const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null;
  animateNumber("#stat-census", monitors.length);
  $("#stat-census-sub").textContent = `${monitors.filter(m => m.enabled).length} actively monitored`;
  animateNumber("#stat-codes", openCodes);
  $("#stat-codes-sub").textContent = openCodes ? "⚠ incident" + (openCodes > 1 ? "s" : "") + " need attention" : "no active incidents";
  $(".alarm-card").classList.toggle("has-codes", openCodes > 0);
  $("#stat-prognosis").textContent = avg == null ? "—" : String(avg);
  const totalChecks = monitors.reduce((a, m) => a + (m.checks ? m.checks.length : 0), 0);
  $("#stat-probes").textContent = totalChecks ? `${totalChecks}+` : "0";

  renderTriage();
  renderAlarm();
  renderCodes();
  if (selectedId) renderDetail(monitors.find(m => m.id === selectedId));
  drawEcg();
}

function renderCodes() {
  const rows = [];
  for (const inc of incidents.slice(0, 8)) {
    const mon = monitors.find(m => m.id === inc.monitor_id);
    const closed = inc.ended_at != null;
    rows.push({
      ts: inc.started_at, cls: closed ? "good" : "bad",
      what: `${closed ? "Recovered" : "CODE"} · ${mon ? mon.name : inc.monitor_id} — ${inc.reason || "probe failures"}` +
        (closed ? ` (down ${Math.max(1, Math.round((inc.ended_at - inc.started_at) / 60))} min)` : ""),
    });
  }
  for (const a of auditRows.slice(0, 10)) {
    rows.push({ ts: a.ts, cls: "good", what: `${a.action} · ${a.target || ""} ${a.detail || ""}`.trim() });
  }
  rows.sort((a, b) => b.ts - a.ts);
  $("#code-count").textContent = `${incidents.length} incident${incidents.length === 1 ? "" : "s"}`;
  $("#code-empty").hidden = rows.length > 0;
  const ul = $("#code-list");
  ul.innerHTML = "";
  rows.slice(0, 14).forEach(r => {
    const li = document.createElement("li");
    li.className = `code-item ${r.cls}`;
    li.innerHTML = `<time></time><span class="what"></span>`;
    li.querySelector("time").textContent = fmtTime(r.ts);
    li.querySelector(".what").textContent = r.what;
    ul.appendChild(li);
  });
}

function sortedByPrognosis(list) {
  return [...list].sort((a, b) => {
    const sa = a.prognosis && a.prognosis.score != null ? a.prognosis.score : 999;
    const sb = b.prognosis && b.prognosis.score != null ? b.prognosis.score : 999;
    return sa - sb;
  });
}

function renderTriage() {
  const lane = $("#triage-lane");
  if (!lane) return;
  lane.innerHTML = "";
  if (!monitors.length) return;
  const label = document.createElement("span");
  label.className = "triage-label";
  label.textContent = "Triage \u00b7 worst first";
  lane.appendChild(label);
  for (const m of sortedByPrognosis(monitors)) {
    const prog = m.prognosis || {};
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `triage-chip ${scoreClass(prog.score)}${m.id === selectedId ? " sel" : ""}`;
    chip.title = `${m.url} \u00b7 ${prog.verdict || "\u2014"}`;
    chip.textContent = `${m.name} \u00b7 ${prog.score ?? "\u2014"}${m.open_incident ? " \u25bc" : ""}`;
    chip.addEventListener("click", () => selectMonitor(m.id, false));
    lane.appendChild(chip);
  }
}

function renderAlarm() {
  const banner = $("#alarm-banner");
  if (!banner) return;
  const open = sortedByPrognosis(monitors.filter(m => m.open_incident));
  if (!open.length) { banner.hidden = true; banner.dataset.target = ""; return; }
  const worst = open[0];
  const inc = incidents.find(i => i.monitor_id === worst.id && i.ended_at == null);
  const score = worst.prognosis && worst.prognosis.score != null ? worst.prognosis.score : "\u2014";
  $("#alarm-title").textContent = open.length > 1 ? `CODE BLUE \u00d7${open.length}` : "CODE BLUE";
  $("#alarm-text").textContent = `${worst.name} down \u00b7 prognosis ${score} \u00b7 ${(inc && inc.reason) || "probe failures"}`;
  banner.dataset.target = worst.id;
  banner.hidden = false;
}

const alarmBannerEl = $("#alarm-banner");
if (alarmBannerEl) {
  const openWorst = () => { if (alarmBannerEl.dataset.target) selectMonitor(alarmBannerEl.dataset.target, true); };
  alarmBannerEl.addEventListener("click", openWorst);
  alarmBannerEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openWorst(); }
  });
}

function selectMonitor(id, focusList) {
  selectedId = id;
  render();
  const m = monitors.find(x => x.id === id);
  if (m) {
    $("#ecg-bed-name").textContent = `LEAD II · ${m.name}`;
    $("#ecg-summary").textContent = m.prognosis ? m.prognosis.summary : "";
    const hc = (m.checks || []).length;
    $("#hr-value").textContent = hc ? String(hc) : "—";
  }
  if (focusList) {
    const btn = $(`button.bed[data-id="${CSS.escape(id)}"]`);
    if (btn) btn.focus({ preventScroll: true });
  }
  drawEcg(); drawLatency();
}

function renderDetail(m) {
  if (!m) {
    $("#patient-name").textContent = "Select a bed";
    $("#patient-url").textContent = "Vitals, prognosis and history will appear here.";
    return;
  }
  const prog = m.prognosis || {};
  const sig = prog.signals || {};
  $("#patient-name").textContent = m.name;
  $("#patient-url").textContent = `${m.url} · every ${m.interval_sec}s · warn ≥${m.warn_latency_ms}ms`;
  const chip = $("#patient-state");
  chip.textContent = m.open_incident ? "CODE BLUE — DOWN" : (m.last_check ? "MONITORING · UP" : "AWAITING FIRST PROBE");
  chip.className = `state-chip ${m.open_incident ? "down" : ""}${m.last_check && !m.open_incident ? " up" : ""}`;

  const score = prog.score;
  const circ = 314.16;
  const fill = $("#dial-fill");
  fill.style.strokeDashoffset = String(score == null ? circ : circ * (1 - score / 100));
  fill.style.stroke = score == null ? "var(--ink-faint)" : (score >= 85 ? "var(--ecg)" : score >= 65 ? "var(--amber)" : "var(--red)");
  $("#dial-score").textContent = score == null ? "—" : String(score);
  $("#dial-score").style.color = score == null ? "var(--ink-faint)" : (score >= 85 ? "var(--ecg)" : score >= 65 ? "var(--amber)" : "var(--red)");

  const v = $("#patient-verdict");
  v.textContent = prog.verdict || "—";
  v.className = `verdict ${verdictClass[prog.verdict] || ""}`;
  $("#patient-summary").textContent = prog.summary || "";
  $("#sig-burn").textContent = sig.burn_rate != null ? `${sig.burn_rate}×` : "—";
  $("#sig-lat").textContent = sig.latency_trend_ms_per_hour != null ? `${sig.latency_trend_ms_per_hour > 0 ? "+" : ""}${sig.latency_trend_ms_per_hour} ms` : "—";
  $("#sig-cert").textContent = sig.cert_days != null ? `${Math.round(sig.cert_days)} days` : "n/a";
  $("#sig-flaps").textContent = sig.flaps != null ? String(sig.flaps) : "—";
  $("#sig-lastlat").textContent = sig.last_latency_ms != null ? `${Math.round(sig.last_latency_ms)} ms` : "—";
  $("#sig-forecast").textContent = fmtDurHours(prog.forecast_hours);

  $("#toggle-btn").textContent = m.enabled ? "Pause monitoring" : "Resume monitoring";
  const strip = $("#rhythm-strip");
  strip.innerHTML = "";
  const checks = m.checks || [];
  checks.slice(-40).forEach((c, i) => {
    const seg = document.createElement("i");
    seg.className = c.ok ? "" : "fail";
    seg.style.animationDelay = `${i * 12}ms`;
    seg.title = `${fmtTime(c.ts)} · ${c.ok ? "ok" : "fail"} · ${c.latency_ms != null ? Math.round(c.latency_ms) + "ms" : "—"}`;
    strip.appendChild(seg);
  });
  for (let i = checks.length; i < 40; i++) {
    const seg = document.createElement("i");
    seg.className = "none";
    strip.appendChild(seg);
  }
  drawLatency(m);
}

/* ---------- ECG canvas: live oscilloscope sweep ---------- */
let ecgRAF = null;
let ecgId = null;
let ecgRendered = 0;
let ecgPts = [];
let ecgMarks = [];
let ecgLastTs = 0;
let ecgColorAt = 0;
let ecgCachedColors = null;
const ECG_SPEED = 120;

function ecgColors(ts) {
  if (ecgCachedColors && ts - ecgColorAt < 500) return ecgCachedColors;
  const css = getComputedStyle(document.documentElement);
  ecgCachedColors = {
    ecg: css.getPropertyValue("--ecg").trim() || "#2fe6a8",
    red: css.getPropertyValue("--red").trim() || "#ff5d6c",
    amber: css.getPropertyValue("--amber").trim() || "#ffb454",
    line: css.getPropertyValue("--line").trim() || "rgba(94,234,190,.16)",
  };
  ecgColorAt = ts;
  return ecgCachedColors;
}

function beatWave(x, slot, H, midY, ok, c) {
  if (!ok) return [{ x, y: midY, c }, { x: x + slot, y: midY, c: "r" }];
  const F = (f, dy) => ({ x: x + slot * f, y: midY + dy, c });
  return [
    { x, y: midY, c },
    F(0.18, 0), F(0.28, -H * 0.07), F(0.38, 0),
    F(0.46, H * 0.045), F(0.54, -H * 0.34), F(0.62, H * 0.09),
    F(0.72, 0), F(0.84, -H * 0.11), F(1, 0),
  ];
}

function buildInitialEcg(checks, W, H) {
  ecgPts = []; ecgMarks = [];
  if (!checks.length) return;
  const midY = H * 0.55;
  let slot = Math.min(48, Math.max(18, W / Math.max(10, checks.length)));
  let shown = checks;
  const fit = Math.max(4, Math.floor((W - 30) / slot));
  if (shown.length > fit) shown = shown.slice(shown.length - fit);
  let x = W - 16 - slot * shown.length;
  if (x < 8) x = 8;
  ecgPts.push({ x: Math.max(0, x - 6), y: midY, c: "g" });
  for (const c of checks.slice(0, checks.length - shown.length)) { /* skipped history */ }
  for (const c of shown) {
    ecgPts.push(...beatWave(x, slot, H, midY, !!c.ok, c.ok ? "g" : "r"));
    if (!c.ok) ecgMarks.push({ x: x + slot / 2 });
    x += slot;
  }
}

function appendEcgChecks(fresh, W, H) {
  if (!fresh.length) return;
  const canvas = $("#ecg-canvas");
  const midY = (canvas ? canvas.height : 220) * 0.55;
  let x = ecgPts.length ? Math.max(...ecgPts.map(p => p.x)) : W - 16;
  if (x > W - 4) x = W - 4;
  const slot = 42;
  for (const c of fresh) {
    ecgPts.push(...beatWave(x, slot, H, midY, !!c.ok, c.ok ? "g" : "r"));
    if (!c.ok) ecgMarks.push({ x: x + slot / 2 });
    x += slot;
  }
}

function syncEcg() {
  const m = monitors.find(x => x.id === selectedId);
  const panel = $(".ecg-panel");
  if (!m) {
    ecgId = null; ecgRendered = 0; ecgPts = []; ecgMarks = [];
    if (panel) panel.classList.remove("alarming", "beat-flash");
    return;
  }
  const canvas = $("#ecg-canvas");
  const W = canvas ? canvas.width : 860;
  const H = canvas ? canvas.height : 220;
  const checks = m.checks || [];
  const down = !!m.open_incident || (checks.length > 0 && !checks[checks.length - 1].ok);
  if (panel) panel.classList.toggle("alarming", down);
  if (m.id !== ecgId || checks.length < ecgRendered) {
    buildInitialEcg(checks, W, H);
    ecgRendered = checks.length;
  } else if (checks.length > ecgRendered) {
    const fresh = checks.slice(ecgRendered);
    appendEcgChecks(fresh, W, H);
    ecgRendered = checks.length;
    if (panel && fresh.length && fresh[fresh.length - 1].ok && !reduced) {
      panel.classList.remove("beat-flash");
      void panel.offsetWidth;
      panel.classList.add("beat-flash");
      setTimeout(() => panel.classList.remove("beat-flash"), 480);
    }
  }
  ecgId = m.id;
}

function drawEcgFrame(ts) {
  const canvas = $("#ecg-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const cols = ecgColors(ts);
  const midY = H * 0.55;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = cols.line; ctx.lineWidth = 1; ctx.globalAlpha = 1;
  for (let x = 0; x <= W; x += 43) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  for (let y = 0; y <= H; y += 36) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

  const m = monitors.find(x => x.id === selectedId);
  const checks = (m && m.checks) || [];
  if (!checks.length || !ecgPts.length) {
    ctx.strokeStyle = cols.ecg; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(0, midY); ctx.lineTo(W, midY); ctx.stroke();
    ctx.fillStyle = cols.ecg; ctx.font = "15px monospace";
    ctx.fillText("awaiting first heartbeat\u2026", 18, midY - 14);
    return;
  }

  const down = !!m.open_incident || !checks[checks.length - 1].ok;
  let maxX = -Infinity;
  for (const p of ecgPts) if (p.x > maxX) maxX = p.x;
  if (maxX < W - 1) ecgPts.push({ x: W, y: midY, c: down ? "r" : "g" });

  ctx.lineWidth = 2.4; ctx.lineJoin = "round"; ctx.lineCap = "round"; ctx.shadowBlur = 0;
  for (let i = 0; i + 1 < ecgPts.length; i++) {
    const a = ecgPts[i], b = ecgPts[i + 1];
    if (b.x < 0 || a.x > W) continue;
    const fade = Math.max(0.18, Math.min(1, ((a.x + b.x) / 2) / W));
    ctx.globalAlpha = fade;
    ctx.strokeStyle = b.c === "r" ? cols.red : cols.ecg;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  }
  ctx.globalAlpha = 1;

  ctx.fillStyle = cols.red; ctx.font = "bold 13px monospace";
  for (const mk of ecgMarks) {
    if (mk.x < 0 || mk.x > W) continue;
    ctx.globalAlpha = Math.max(0.25, mk.x / W);
    ctx.fillText("\u00d7", mk.x - 4, midY - 13);
  }
  ctx.globalAlpha = 1;

  let head = null;
  for (const p of ecgPts) if (p.x <= W && (!head || p.x > head.x)) head = p;
  if (head) {
    const hc = head.c === "r" ? cols.red : cols.ecg;
    ctx.shadowColor = hc; ctx.shadowBlur = 12;
    ctx.fillStyle = "#ffffff";
    ctx.beginPath(); ctx.arc(head.x, head.y, 3.4, 0, Math.PI * 2); ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = hc; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(head.x, head.y, 7, 0, Math.PI * 2); ctx.stroke();
  }
}

function ecgTick(ts) {
  ecgSyncAndDraw(ts);
  ecgRAF = requestAnimationFrame(ecgTick);
}

function ecgSyncAndDraw(ts) {
  const dt = ecgLastTs ? Math.min(100, ts - ecgLastTs) / 1000 : 0;
  ecgLastTs = ts;
  const dx = ECG_SPEED * dt;
  if (dx > 0) {
    for (const p of ecgPts) p.x -= dx;
    for (const mk of ecgMarks) mk.x -= dx;
    ecgPts = ecgPts.filter(p => p.x > -80);
    ecgMarks = ecgMarks.filter(mk => mk.x > -12);
  }
  drawEcgFrame(ts);
}

function drawEcg() {
  const canvas = $("#ecg-canvas");
  if (!canvas) return;
  if (reduced) { drawEcgStatic(); return; }
  syncEcg();
  if (!ecgRAF) { ecgLastTs = 0; ecgRAF = requestAnimationFrame(ecgTick); }
}

function drawEcgStatic() {
  const canvas = $("#ecg-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const cols = ecgColors(performance.now());
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = cols.line; ctx.lineWidth = 1;
  for (let x = 0; x <= W; x += 43) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  for (let y = 0; y <= H; y += 36) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
  const m = monitors.find(x => x.id === selectedId);
  const checks = (m && m.checks) || [];
  const midY = H * 0.55;
  if (!checks.length) {
    ctx.strokeStyle = cols.ecg; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(0, midY); ctx.lineTo(W, midY); ctx.stroke();
    ctx.fillStyle = cols.ecg; ctx.font = "15px monospace";
    ctx.fillText("awaiting first heartbeat\u2026", 18, midY - 14);
    return;
  }
  const slot = Math.max(14, Math.min(46, W / Math.max(12, checks.length)));
  let x = 8;
  ctx.lineWidth = 2.4; ctx.lineJoin = "round"; ctx.lineCap = "round";
  for (const c of checks) {
    const pts = beatWave(x, slot, H, midY, !!c.ok, c.ok ? "g" : "r");
    ctx.strokeStyle = c.ok ? cols.ecg : cols.red;
    ctx.shadowColor = ctx.strokeStyle; ctx.shadowBlur = 5;
    ctx.beginPath();
    pts.forEach((p, i) => { if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y); });
    ctx.stroke();
    if (!c.ok) {
      ctx.shadowBlur = 0;
      ctx.fillStyle = cols.red; ctx.font = "11px monospace";
      ctx.fillText("\u00d7", x + slot / 2 - 3, midY - 12);
    }
    x += slot;
    if (x > W - slot) break;
  }
  ctx.shadowBlur = 0;
}

function drawLatency(m) {
  const canvas = $("#lat-canvas");
  if (!canvas) return;
  m = m || monitors.find(x => x.id === selectedId);
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const css = getComputedStyle(document.documentElement);
  const ecg = css.getPropertyValue("--ecg").trim() || "#2fe6a8";
  const amber = css.getPropertyValue("--amber").trim() || "#ffb454";
  ctx.clearRect(0, 0, W, H);
  const checks = ((m && m.checks) || []).filter(c => c.ok && c.latency_ms != null);
  if (checks.length < 2) {
    ctx.fillStyle = amber; ctx.font = "13px monospace";
    ctx.fillText("collecting samples…", 14, H / 2);
    return;
  }
  const max = Math.max(...checks.map(c => c.latency_ms), (m.warn_latency_ms || 1000)) * 1.15;
  const warnY = H - ((m.warn_latency_ms || 1000) / max) * (H - 18) - 4;
  ctx.strokeStyle = amber; ctx.setLineDash([6, 5]); ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(0, warnY); ctx.lineTo(W, warnY); ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = amber; ctx.font = "11px monospace";
  ctx.fillText(`warn ${m.warn_latency_ms}ms`, 8, warnY - 5);
  ctx.strokeStyle = ecg; ctx.lineWidth = 2.2; ctx.lineJoin = "round";
  ctx.shadowColor = ecg; ctx.shadowBlur = 5;
  ctx.beginPath();
  checks.forEach((c, i) => {
    const px = 8 + (i / Math.max(1, checks.length - 1)) * (W - 16);
    const py = H - (c.latency_ms / max) * (H - 18) - 4;
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  });
  ctx.stroke();
  ctx.shadowBlur = 0;
}

/* ---------- actions ---------- */
function current() { return monitors.find(m => m.id === selectedId); }

$("#probe-btn").addEventListener("click", async () => {
  const m = current();
  if (!m) return;
  const btn = $("#probe-btn");
  btn.classList.add("busy");
  $("#probe-result").textContent = "Probing…";
  try {
    const r = await api(`/api/v1/monitors/${encodeURIComponent(m.id)}/check-now`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const c = r.check;
    const el = $("#probe-result");
    el.className = "result" + (c.ok ? "" : " err");
    el.textContent = c.ok
      ? `⚡ probe ok · ${c.latency_ms != null ? Math.round(c.latency_ms) + "ms" : "—"} · HTTP ${c.status_code ?? "—"}`
      : `⚡ probe failed · ${c.error || "error"}`;
    await loadAll(true);
  } catch (e) {
    $("#probe-result").textContent = `Probe error: ${e.message}`;
    $("#probe-result").className = "result err";
  } finally {
    btn.classList.remove("busy");
  }
});

$("#toggle-btn").addEventListener("click", async () => {
  const m = current();
  if (!m) return;
  try {
    await api(`/api/v1/monitors/${encodeURIComponent(m.id)}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: !m.enabled }),
    });
    await loadAll(true);
  } catch (e) { $("#probe-result").textContent = e.message; }
});

$("#discharge-btn").addEventListener("click", async () => {
  const m = current();
  if (!m) return;
  if (!confirm(`Discharge ${m.name}? Its history and incidents will be deleted.`)) return;
  try {
    await api(`/api/v1/monitors/${encodeURIComponent(m.id)}`, { method: "DELETE" });
    selectedId = null;
    await loadAll(true);
  } catch (e) { $("#probe-result").textContent = e.message; }
});

/* ---------- admit dialog ---------- */
const admitDialog = $("#admit-dialog");
$("#admit-open-btn").addEventListener("click", () => { admitDialog.showModal(); $("#admit-name").focus(); });
$("#admit-cancel").addEventListener("click", () => admitDialog.close());
$("#admit-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const payload = {
    name: $("#admit-name").value.trim(),
    url: $("#admit-url").value.trim(),
    kind: $("#admit-kind").value,
    interval_sec: Number($("#admit-interval").value || 30),
    warn_latency_ms: Number($("#admit-warn").value || 1000),
    keyword: $("#admit-keyword").value.trim(),
  };
  const btn = $("#admit-submit");
  btn.disabled = true;
  $("#admit-result").textContent = "Admitting…";
  try {
    const created = await api("/api/v1/monitors", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    $("#admit-result").textContent = `Admitted ${created.name}.`;
    admitDialog.close();
    await loadAll(true);
    selectMonitor(created.id, false);
  } catch (e) {
    $("#admit-result").textContent = `Could not admit: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
});

/* ---------- help dialog ---------- */
const helpDialog = $("#help-dialog");
$("#help-btn").addEventListener("click", () => helpDialog.showModal());
$("#help-close").addEventListener("click", () => helpDialog.close());

/* ---------- search + keyboard ---------- */
$("#bed-search").addEventListener("input", () => render());
$("#bed-search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const first = $(".bed");
    if (first) first.click();
  }
});

function moveSelection(delta) {
  const ids = monitors.map(m => m.id);
  if (!ids.length) return;
  let i = ids.indexOf(selectedId);
  i = i < 0 ? 0 : Math.min(ids.length - 1, Math.max(0, i + delta));
  selectMonitor(ids[i], true);
}

document.addEventListener("keydown", (e) => {
  const tag = (document.activeElement && document.activeElement.tagName) || "";
  const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
  if (e.key === "Escape") {
    if (typing) document.activeElement.blur();
    return;
  }
  if (typing) return;
  if (helpDialog.open || admitDialog.open) return;
  switch (e.key) {
    case "/":
      e.preventDefault();
      $("#bed-search").focus();
      break;
    case "j": moveSelection(1); break;
    case "k": moveSelection(-1); break;
    case "p": $("#probe-btn").click(); break;
    case "n": admitDialog.showModal(); $("#admit-name").focus(); break;
    case "t": applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"); break;
    case "?": helpDialog.showModal(); break;
  }
});

/* ---------- boot ---------- */
loadAll(false).then(() => {
  if (monitors.length && !selectedId) selectMonitor(monitors[0].id, false);
});
connectStream();
setInterval(() => { if (!streamOk) loadAll(true); }, 4000);
window.addEventListener("resize", () => { drawEcg(); drawLatency(); });
