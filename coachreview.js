// Coach reviews made on this device: one at a time, in the background, kept in IndexedDB (they are too big for localStorage).
// The work itself happens in coachworker.js. Reviews belong to a player and a game: key "<player>|<game>".
const MB = 26;                                              // first use: Python, the coach and the opening book
export const DEPTHS = { fast: { name: "Normal", perPly: 700 }, instant: { name: "Quick", perPly: 250 } };

let dbp = null;
const db = () => (dbp ||= new Promise((res, rej) => {
  const r = indexedDB.open("chesscoach-reviews", 1);
  r.onupgradeneeded = () => { r.result.createObjectStore("info", { keyPath: "key" }); r.result.createObjectStore("data"); };
  r.onsuccess = () => res(r.result); r.onerror = () => { dbp = null; rej(r.error); };
}));
async function tx(stores, mode, f) {
  const d = await db();
  return new Promise((res, rej) => { const t = d.transaction(stores, mode); const out = f(t); t.oncomplete = () => res(out?.result); t.onerror = t.onabort = () => rej(t.error); });
}
export const keyOf = (pid, g) => `${pid}|${g.id}`;
export async function list(pid) {
  try { const all = await tx(["info"], "readonly", (t) => t.objectStore("info").getAll()); return all.filter((x) => !x.auto).filter((x) => !pid || x.pid === pid).sort((a, b) => b.made - a.made); } catch { return []; }
}
export const info = (key) => tx(["info"], "readonly", (t) => t.objectStore("info").get(key)).catch(() => null);
// reviews that were made in advance and never opened: only the newest ten are kept
async function tidy() { const all = (await tx(["info"], "readonly", (t) => t.objectStore("info").getAll())).filter((x) => x.auto).sort((a, b) => b.made - a.made); for (const x of all.slice(10)) await remove(x.key); }
const opened = async (key) => { const r = await info(key); if (r?.auto) { delete r.auto; await tx(["info"], "readwrite", (t) => { t.objectStore("info").put(r); }); } if (now?.rec?.key === key) delete now.rec.auto; };
export async function load(key) { opened(key).catch(() => {}); if (live.key === key && live.data) return live.data; const s = await tx(["data"], "readonly", (t) => t.objectStore("data").get(key)); return s ? JSON.parse(s) : null; }
export const remove = (key) => tx(["info", "data"], "readwrite", (t) => { t.objectStore("info").delete(key); t.objectStore("data").delete(key); t.objectStore("data").delete(`${key}#human`); });
// what the human-move model said about a review
export const human = { get: async (key) => { try { const s = await tx(["data"], "readonly", (t) => t.objectStore("data").get(`${key}#human`)); return s ? JSON.parse(s) : null; } catch { return null; } }, set: (key, x) => tx(["data"], "readwrite", (t) => { t.objectStore("data").put(JSON.stringify(x), `${key}#human`); }).catch(() => {}) };

// ---------- the PGN of a stored game
const esc = (s) => String(s).replace(/[\\"]/g, "\\$&");
export function pgnOf(g) {
  const res = g.score === 0.5 ? "1/2-1/2" : g.score == null ? "*" : (g.score === 1) === (g.color === "w") ? "1-0" : "0-1";
  const elo = g.color === "w" ? [g.playerElo, g.opponentElo] : [g.opponentElo, g.playerElo];
  const H = { Event: g.event, Site: g.site, Date: g.date, White: g.white, Black: g.black, Result: res, WhiteElo: elo[0], BlackElo: elo[1], TimeControl: g.timeControl, Termination: g.termination };
  const moves = g.san.map((s, i) => (i % 2 ? s : `${i / 2 + 1}. ${s}`)).join(" ");
  return Object.entries(H).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `[${k} "${esc(v)}"]`).join("\n") + `\n\n${moves} ${res}\n`;
}

// ---------- the time a review takes on this device
const speedKey = "chesscoach.textspeed";
const speeds = () => { try { return JSON.parse(localStorage.getItem(speedKey)) || {}; } catch { return {}; } };
export function seconds(g, depth) { return Math.round(((speeds()[depth] || DEPTHS[depth].perPly) * g.san.length) / 1000); }
export const timeText = (s) => (s < 50 ? `about ${Math.max(10, Math.round(s / 10) * 10)} seconds` : s < 90 ? "about a minute" : `about ${Math.round(s / 60)} minutes`);
export async function firstUse() { try { return !(await (await caches.open("cc-coach-1")).match(new URL("coach/pyodide/pyodide.asm.wasm", location.href).href)); } catch { return false; } }
export const SIZE = `${MB} MB`;

// ---------- the job
// first look -> text -> worth and squares of the pieces. "busy" lasts until the text is there; the squares follow silently.
let worker = null, lock = null, idle = 0;
export const job = { key: null, state: "idle", text: "", share: 0, name: "", left: 0 };
export const live = { key: null, data: null, first: false, grid: false };        // the review that is being made: what is ready of it
const subs = new Set(), seers = new Set();
export const watch = (f) => { subs.add(f); return () => subs.delete(f); };
export const follow = (f) => { seers.add(f); return () => seers.delete(f); };      // f(what, indexes): "first", "text", "values", "squares", "done"
const tell = () => subs.forEach((f) => { try { f(job); } catch (e) { console.error(e); } });
const show = (what, ks) => seers.forEach((f) => { try { f(what, ks); } catch (e) { console.error(e); } });
const STEPS = [[/^Loading/, "Loading the coach"], [/^engine|^Looking/, "Looking at every move"], [/^verifying|^deeper|recommended/, "Checking the mistakes again, deeper"], [/tactics|sacrifice/, "Testing tactics and sacrifices"], [/.*/, "Writing the explanation"]];
const mapOf = (d, k) => (k < d.plies.length ? (d.plies[k].map ||= {}) : (d.end_map ||= {}));
export const missing = (d) => { const l = []; for (let k = 0; k <= d.plies.length; k++) if (!(k < d.plies.length ? d.plies[k].map : d.end_map)?.mv) l.push(k); return l; };
let warmed = null, timer = 0, now = null;             // now: { t0, rec, depth, orientation, quiet: made in advance, nobody asked yet }
const AHEAD = "chesscoach.ahead";
export const ahead = { get: () => { try { return localStorage.getItem(AHEAD) !== "0"; } catch { return true; } }, set: (v) => { try { localStorage.setItem(AHEAD, v ? "1" : "0"); } catch { /* private mode */ } } };

const save = async () => { const d = live.data; if (!d || d.draft || !now?.rec) return; const { key, rec } = now, json = JSON.stringify(d); await tx(["info", "data"], "readwrite", (t) => { t.objectStore("info").put(rec); t.objectStore("data").put(json, key); }); };
const end = (state, text) => { clearInterval(timer); lock?.release?.().catch?.(() => {}); lock = null; Object.assign(job, { state, text, share: state === "done" ? 1 : 0, left: 0 }); tell(); };
function stopWorker() { worker?.terminate(); worker = null; warmed = null; live.grid = false; }
const later = () => { clearTimeout(idle); idle = setTimeout(() => { if (job.state !== "busy" && !live.grid && !now?.quiet) stopWorker(); }, 300_000); };      // the coach uses memory: gone after five quiet minutes
function getWorker() {
  if (worker) return worker;
  const w = worker = new Worker(new URL("coachworker.js", import.meta.url), { type: "module" });
  const fail = (text) => { const was = job.state; stopWorker(); if (now?.quiet) { now = null; Object.assign(live, { key: null, data: null, first: false }); } if (was === "busy") end("error", text); };
  w.onerror = (e) => { e.preventDefault?.(); fail(e.message || "the review could not start in this browser"); };
  w.onmessage = async ({ data: m }) => {
    if (worker !== w) return;
    if (m.type === "warm") { warmed = m; return later(); }
    if (m.type === "step") { if (m.started && now) now.t0 = Date.now(); if (job.state !== "busy") return; job.text = STEPS.find(([r]) => r.test(m.text))[1]; tell(); return; }
    if (m.type === "error") { if (m.cmd === "warm") return stopWorker(); return fail(m.text); }
    if (!now) return;
    if (m.type === "first") { if (!live.first) firstLook(m.json); return; }
    if (m.type === "text") {
      const d = JSON.parse(m.json); d.orientation = now.orientation; Object.assign(live, { data: d, first: true, grid: true });
      now.rec.acc = [d.summary?.white?.accuracy, d.summary?.black?.accuracy]; now.rec.result = d.headers?.Result || "";
      try { const x = speeds(); x[now.depth] = Math.round((Date.now() - now.t0) / d.plies.length); localStorage.setItem(speedKey, JSON.stringify(x)); } catch { /* private mode */ }
      const quiet = now.quiet; now.quiet = false;
      try { await save(); if (quiet) tidy().catch(() => {}); } catch (e) { return end("error", `the review could not be saved: ${e?.message || e}`); }
      end("done", ""); show("text"); return;
    }
    const d = live.data; if (!d) return;
    if (m.type === "values") { JSON.parse(m.json).forEach((x, k) => { const o = mapOf(d, k); delete o.x; Object.assign(o, x); }); show("values"); }
    else if (m.type === "squares") { const x = JSON.parse(m.json); for (const [k, mv] of Object.entries(x)) mapOf(d, +k).mv = mv; show("squares", Object.keys(x).map(Number)); }
    else if (m.type === "done") { live.grid = false; try { await save(); } catch { /* the text is saved already */ } show("done"); later(); }
  };
  return w;
}
function firstLook(json) { const d = JSON.parse(json); d.orientation = now.orientation; Object.assign(live, { data: d, first: true }); show("first"); tell(); }
export const look = (k) => { if (worker && live.data) worker.postMessage({ cmd: "look", k }); };       // the position on the screen goes first
// the coach is loaded and has a first look at the game while its page is open, before anybody asks
export function warm(g) { if (job.state === "busy" || live.grid || !g.san?.length) return; const pgn = pgnOf(g); if (warmed?.pgn === pgn) return; try { getWorker().postMessage({ cmd: "warm", pgn }); } catch { /* no workers here */ } }
// the whole review, made while its game is on the screen: when somebody asks for it, it is ready or nearly ready
export async function prepare(pid, g, depth, headline) {
  if (job.state === "busy" || live.grid || now?.quiet || !g.san?.length || !ahead.get()) return;
  try { const b = await navigator.getBattery?.(); if (b && !b.charging && b.level < 0.2) return warm(g); } catch { /* not known here */ }
  if (job.state === "busy" || live.grid || now?.quiet) return;
  begin(pid, g, depth, headline, true);
}
export function leave(key) { if (now?.quiet && now.key === key) { stopWorker(); now = null; Object.assign(live, { key: null, data: null, first: false }); } }      // the game was closed before anybody asked

export function start(pid, g, depth, headline) {
  if (job.state === "busy") return false;
  if (!g.san?.length) return false;
  if (now?.quiet) {
    if (now.key === keyOf(pid, g) && now.depth === depth) return adopt(headline);
    stopWorker(); now = null;
  }
  return begin(pid, g, depth, headline, false);
}
// somebody asks for the review that is being made in advance
function adopt(headline) {
  now.quiet = false; delete now.rec.auto;
  Object.assign(job, { key: now.key, state: "busy", text: "Looking at every move", share: 0, name: headline }); count();
  if (live.first) show("first");
  tell(); return true;
}
function count() {
  navigator.wakeLock?.request("screen").then((l) => { if (job.state === "busy") lock = l; else l.release(); }).catch(() => {});       // a phone that sleeps stops the work
  const total = now.total, step = () => { if (now?.t0) { const x = (Date.now() - now.t0) / total; job.share = x < 0.8 ? x : 1 - 0.2 * Math.exp(-(x - 0.8) / 0.4); job.left = Math.max(1, Math.round(total * (1 - x) / 1000)); tell(); } };
  job.left = Math.round(total / 1000); clearInterval(timer); timer = setInterval(step, 700); step();
}
function begin(pid, g, depth, headline, quiet) {
  if (live.grid) { save().catch(() => {}); stopWorker(); }                       // the squares of another game can wait; they go on when it is opened
  const key = keyOf(pid, g), pgn = pgnOf(g), total = seconds(g, depth) * 1000;
  if (!quiet) Object.assign(job, { key, state: "busy", text: "Loading the coach", share: 0, name: headline });
  Object.assign(live, { key, data: null, first: false, grid: false });
  now = { key, t0: 0, total, depth, quiet, orientation: g.color, rec: { ...(quiet ? { auto: true } : {}), key, pid, gid: g.id, made: Date.now(), depth, white: g.white, black: g.black, date: g.date, result: "", opening: g.opening || "", moves: Math.ceil(g.san.length / 2), acc: [] } };
  if (!quiet) count();
  try { getWorker().postMessage({ cmd: "review", pgn, depth }); } catch (e) { if (quiet) now = null; else end("error", e.message); return false; }
  if (warmed?.pgn === pgn) firstLook(warmed.json);
  tell();
  return true;
}
// a stored review whose squares were not finished
export function finish(key, d) {
  if (job.state === "busy" || live.grid || !d?.web || !d.plies?.length || !missing(d).length || d.plies.some((p) => p.map?.mv && !p.map.v)) return;
  info(key).then((rec) => {
    if (!rec || job.state === "busy" || live.grid) return;
    const miss = new Set(missing(d)), have = []; for (let k = 0; k <= d.plies.length; k++) if (!miss.has(k)) have.push(k);
    Object.assign(live, { key, data: d, first: true, grid: true }); now = { key, t0: 0, depth: rec.depth, orientation: d.orientation, rec };
    try { getWorker().postMessage({ cmd: "grid", json: JSON.stringify(d), have, values: !d.plies.every((p) => p.map?.v) }); show("grid"); } catch { live.grid = false; }
  });
}
export function cancel() { if (job.state !== "busy") return; stopWorker(); Object.assign(live, { key: null, data: null, first: false }); end("idle", ""); show("stopped"); }

// ---------- the box on the game page
const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export function bar() { return `<div class="cr-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(job.share * 100)}"><i style="width:${Math.max(3, job.share * 100)}%"></i></div>`; }
export function box(el, pid, g, { open }) {
  const key = keyOf(pid, g); let have = null, first = false, stop = null, mine = false;
  const draw = () => {
    if (!document.body.contains(el)) { stop?.(); return; }
    if (job.state === "busy" && job.key === key) {
      if (!el.querySelector(".cr-bar")) { el.innerHTML = `<h3>Coach review</h3>${bar()}<p class="small"><span data-t></span> <button class="btn small" data-f hidden>Open it now</button> <button class="btn secondary small" data-c>Stop</button></p><p class="small muted">You can use the rest of the app meanwhile. Keep it open: a phone stops the work when the app is closed.</p>`; el.querySelector("[data-c]").onclick = () => cancel(); el.querySelector("[data-f]").onclick = () => open(key); }
      el.querySelector("[data-f]").hidden = !live.first;
      el.querySelector(".cr-bar i").style.width = `${Math.max(3, job.share * 100)}%`; el.querySelector(".cr-bar").setAttribute("aria-valuenow", Math.round(job.share * 100)); el.querySelector("[data-t]").textContent = `${job.text}…`; return;
    }
    const other = job.state === "busy", err = job.state === "error" && job.key === key;
    el.innerHTML = `<h3>Coach review</h3>${err ? `<p style="color:var(--bad)">The review stopped: ${h(job.text)}.</p>` : ""}
      ${have ? `<p class="small">Made on ${new Date(have.made).toLocaleDateString()}.</p><div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn" data-o>Open the review</button><button class="btn secondary" data-d="fast" ${other ? "disabled" : ""}>Make it again</button></div>`
      : `<p class="small">Every move explained: why it was good or bad, the threats, the plans, and the moments that decided the game. You can look at it after a few seconds; the explanations are ready after the time on the button.</p>
      <div class="row" style="gap:8px;flex-wrap:wrap">${Object.entries(DEPTHS).map(([d, x]) => `<button class="btn ${d === "fast" ? "" : "secondary"}" data-d="${d}" ${other ? "disabled" : ""}>${x.name} (${timeText(seconds(g, d))})</button>`).join("")}</div>
      <p class="small"><label><input type="checkbox" data-ah ${ahead.get() ? "checked" : ""}> Start by itself when I open a game (faster, uses some battery)</label></p>
      ${other ? `<p class="small muted">Another review is being made: ${h(job.name)}.</p>` : first ? `<p class="small muted">The first time, ${SIZE} is downloaded (use wifi). After that it works offline.</p>` : ""}`}`;
    el.querySelector("[data-ah]")?.addEventListener("change", (e) => { ahead.set(e.target.checked); if (!e.target.checked) leave(key); });
    el.querySelector("[data-o]")?.addEventListener("click", () => open(key));
    el.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => { if (start(pid, g, b.dataset.d, `${g.white} – ${g.black}`)) { mine = true; if (live.first) { mine = false; open(key); } } }));
  };
  const look = async () => { have = await info(key); draw(); };
  const seen = follow((what) => { if (!document.body.contains(el)) return seen(); if (what === "text" && live.key === key) look(); if (what === "first" && mine && live.key === key) { mine = false; open(key); } });      // the first look opens by itself
  let was = job.state;
  stop = watch(() => { if (was !== job.state) { was = job.state; look(); } else if (job.state === "busy") draw(); });
  firstUse().then(async (x) => { first = x; await look(); if (!first && !have) setTimeout(() => {
    if (!document.body.contains(el)) return;
    if (!ahead.get()) return warm(g);
    prepare(pid, g, "fast", `${g.white} – ${g.black}`); const t = setInterval(() => { if (!document.body.contains(el)) { clearInterval(t); leave(key); } }, 1000);
  }, 600); });
}
