// Coach reviews made on this device: one at a time, in the background, kept in IndexedDB (they are too big for localStorage).
// The work itself happens in coachworker.js. Reviews belong to a player and a game: key "<player>|<game>".
const MB = 26;                                              // first use: Python, the coach and the opening book
export const DEPTHS = { fast: { name: "Normal", perPly: 1700 }, instant: { name: "Quick", perPly: 700 } };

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
  try { const all = await tx(["info"], "readonly", (t) => t.objectStore("info").getAll()); return all.filter((x) => !pid || x.pid === pid).sort((a, b) => b.made - a.made); } catch { return []; }
}
export const info = (key) => tx(["info"], "readonly", (t) => t.objectStore("info").get(key)).catch(() => null);
export async function load(key) { const s = await tx(["data"], "readonly", (t) => t.objectStore("data").get(key)); return s ? JSON.parse(s) : null; }
export const remove = (key) => tx(["info", "data"], "readwrite", (t) => { t.objectStore("info").delete(key); t.objectStore("data").delete(key); });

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
const speedKey = "chesscoach.reviewspeed";
const speeds = () => { try { return JSON.parse(localStorage.getItem(speedKey)) || {}; } catch { return {}; } };
export function seconds(g, depth) { return Math.round(((speeds()[depth] || DEPTHS[depth].perPly) * g.san.length) / 1000); }
export const timeText = (s) => (s < 50 ? `about ${Math.max(10, Math.round(s / 10) * 10)} seconds` : s < 90 ? "about a minute" : `about ${Math.round(s / 60)} minutes`);
export async function firstUse() { try { return !(await (await caches.open("cc-coach-1")).match(new URL("coach/pyodide/pyodide.asm.wasm", location.href).href)); } catch { return false; } }
export const SIZE = `${MB} MB`;

// ---------- the job
let worker = null, lock = null;
export const job = { key: null, state: "idle", text: "", share: 0, name: "" };
const subs = new Set();
export const watch = (f) => { subs.add(f); return () => subs.delete(f); };
const tell = () => subs.forEach((f) => { try { f(job); } catch (e) { console.error(e); } });
const STEPS = [[/^Loading/, "Loading the coach"], [/^engine|^Looking/, "Looking at every move"], [/^verifying|^deeper|recommended/, "Checking the mistakes again, deeper"], [/tactics|sacrifice/, "Testing tactics and sacrifices"], [/.*/, "Writing the explanation"]];

export function start(pid, g, depth, headline) {
  if (job.state === "busy") return false;
  if (!g.san?.length) return false;
  Object.assign(job, { key: keyOf(pid, g), state: "busy", text: "Loading the coach", share: 0, name: headline });
  const total = seconds(g, depth) * 1000; let t0 = 0, timer = 0;
  const end = (state, text) => { clearInterval(timer); lock?.release?.().catch?.(() => {}); lock = null; Object.assign(job, { state, text, share: state === "done" ? 1 : 0 }); tell(); };
  navigator.wakeLock?.request("screen").then((l) => { if (job.state === "busy") lock = l; else l.release(); }).catch(() => {});       // a phone that sleeps stops the work
  try { worker ||= new Worker(new URL("coachworker.js", import.meta.url), { type: "module" }); } catch (e) { end("error", e.message); return false; }
  timer = setInterval(() => { if (t0) { const x = (Date.now() - t0) / total; job.share = x < 0.8 ? x : 1 - 0.2 * Math.exp(-(x - 0.8) / 0.4); tell(); } }, 700);
  const w = worker, fail = (text) => { w.terminate(); if (worker === w) worker = null; end("error", text); };
  w.onerror = (e) => { e.preventDefault?.(); fail(e.message || "the review could not start in this browser"); };
  w.onmessage = async ({ data: m }) => {
    if (m.type === "step") { if (m.started) t0 = Date.now(); job.text = STEPS.find(([r]) => r.test(m.text))[1]; tell(); }
    else if (m.type === "error") fail(m.text);
    else if (m.type === "done") {
      const ms = Date.now() - t0, d = JSON.parse(m.json); d.orientation = g.color;
      const acc = [d.summary?.white?.accuracy, d.summary?.black?.accuracy], key = keyOf(pid, g);
      const rec = { key, pid, gid: g.id, made: Date.now(), depth, white: g.white, black: g.black, date: g.date, result: d.headers?.Result || "", opening: g.opening || "", moves: Math.ceil(g.san.length / 2), acc };
      try { await tx(["info", "data"], "readwrite", (t) => { t.objectStore("info").put(rec); t.objectStore("data").put(JSON.stringify(d), key); }); } catch (e) { return end("error", `the review could not be saved: ${e?.message || e}`); }
      try { const s = speeds(); s[depth] = Math.round(ms / g.san.length); localStorage.setItem(speedKey, JSON.stringify(s)); } catch {}
      end("done", "");
    }
  };
  w.postMessage({ cmd: "review", pgn: pgnOf(g), depth });
  tell();
  return true;
}
export function cancel() { if (job.state !== "busy") return; worker?.terminate(); worker = null; const l = lock; lock = null; l?.release?.().catch?.(() => {}); Object.assign(job, { state: "idle", text: "", share: 0 }); tell(); }

// ---------- the box on the game page
const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export function bar() { return `<div class="cr-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(job.share * 100)}"><i style="width:${Math.max(3, job.share * 100)}%"></i></div>`; }
export function box(el, pid, g, { open }) {
  const key = keyOf(pid, g); let have = null, first = false, stop = null;
  const draw = () => {
    if (!document.body.contains(el)) { stop?.(); return; }
    if (job.state === "busy" && job.key === key) {
      if (!el.querySelector(".cr-bar")) { el.innerHTML = `<h3>Coach review</h3>${bar()}<p class="small"><span data-t></span> <button class="btn secondary small" data-c>Stop</button></p><p class="small muted">You can use the rest of the app meanwhile. Keep it open: a phone stops the work when the app is closed.</p>`; el.querySelector("[data-c]").onclick = () => cancel(); }
      el.querySelector(".cr-bar i").style.width = `${Math.max(3, job.share * 100)}%`; el.querySelector(".cr-bar").setAttribute("aria-valuenow", Math.round(job.share * 100)); el.querySelector("[data-t]").textContent = `${job.text}…`; return;
    }
    const other = job.state === "busy", err = job.state === "error" && job.key === key;
    el.innerHTML = `<h3>Coach review</h3>${err ? `<p style="color:var(--bad)">The review stopped: ${h(job.text)}.</p>` : ""}
      ${have ? `<p class="small">Made on ${new Date(have.made).toLocaleDateString()}.</p><div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn" data-o>Open the review</button><button class="btn secondary" data-d="fast" ${other ? "disabled" : ""}>Make it again</button></div>`
      : `<p class="small">Every move explained: why it was good or bad, the threats, the plans, and the moments that decided the game.</p>
      <div class="row" style="gap:8px;flex-wrap:wrap">${Object.entries(DEPTHS).map(([d, x]) => `<button class="btn ${d === "fast" ? "" : "secondary"}" data-d="${d}" ${other ? "disabled" : ""}>${x.name} (${timeText(seconds(g, d))})</button>`).join("")}</div>
      ${other ? `<p class="small muted">Another review is being made: ${h(job.name)}.</p>` : first ? `<p class="small muted">The first time, ${SIZE} is downloaded (use wifi). After that it works offline.</p>` : ""}`}`;
    el.querySelector("[data-o]")?.addEventListener("click", () => open(key));
    el.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => start(pid, g, b.dataset.d, `${g.white} – ${g.black}`)));
  };
  const look = async () => { have = await info(key); draw(); };
  let was = job.state;
  stop = watch(() => { if (was !== job.state) { was = job.state; look(); } else if (job.state === "busy") draw(); });
  firstUse().then((x) => { first = x; look(); });
}
