// The full coach review on this device: Python (Pyodide) runs the same code as research/cu.
// Stockfish runs in several workers at once where Python can wait for them (WebAssembly stack switching); otherwise in this one.
// The review comes in steps, so that nobody has to wait for the last one:
//   "first"   evaluations, marks and lines after a short search (a second or two)
//   "text"    the real review with all explanations; it replaces the first look
//   "squares" { index: moves with their cost }: the position on the screen first ("values": the worth of the pieces, for older reviews)
// in:  { cmd: "warm", pgn } | { cmd: "review", pgn, depth } | { cmd: "grid", json, have } | { cmd: "look", k } | { cmd: "rest" }
// out: { type: "step" | "first" | "text" | "values" | "squares" | "done" | "error", ... }
import { loadPyodide } from "./coach/pyodide/pyodide.mjs";
import { makeSearch, BOOT } from "./coachengine.js";

const post = (m) => self.postMessage(m), at = (u) => new URL(u, import.meta.url).href;
const SF = "vendor/stockfish/stockfish-19-lite-single.wasm";
async function get(u) { const r = await fetch(at(u)); if (!r.ok) throw new Error(`${u} could not be loaded (${r.status})`); return new Uint8Array(await r.arrayBuffer()); }

// ---------- several engines
const cores = navigator.hardwareConcurrency || 2, MANY = Math.max(1, Math.min(navigator.deviceMemory && navigator.deviceMemory < 4 ? 3 : 6, cores > 4 ? cores - 2 : cores));
async function makePool(wasm, n) {
  const free = [], queue = [], jobs = new Map(); let id = 0;
  const next = () => { while (free.length && queue.length) { const w = free.pop(), t = queue.shift(); jobs.set(t.id, { ...t, w }); w.postMessage({ id: t.id, ...t.msg }); } };
  await Promise.all(Array.from({ length: n }, () => new Promise((ok, no) => {
    const w = new Worker(at("engineworker.js"), { type: "module" });
    w.onerror = (e) => { e.preventDefault?.(); no(new Error(e.message || "an engine could not start")); };
    w.onmessage = ({ data: m }) => {
      if (m.ready) { free.push(w); ok(); return; }
      if (m.id === undefined) return no(new Error(m.error));
      const j = jobs.get(m.id); jobs.delete(m.id); free.push(w); m.error ? j.no(new Error(m.error)) : j.ok(m.out); next();
    };
    w.postMessage({ wasm });
  })));
  // the list is cut where the engine forgets everything anyway, so the answers do not depend on the number of engines
  return async (json, kind, limit, multipv, step) => {
    const fens = JSON.parse(json), unit = kind === "keep" ? step : kind === "quick" ? 192 : limit <= 2000 ? 24 : 1, size = unit * Math.max(1, Math.floor(fens.length / unit / (n * 5)));
    const parts = [];
    for (let i = 0; i < fens.length; i += size) { const f = JSON.stringify(fens.slice(i, i + size)); parts.push(new Promise((ok, no) => queue.push({ id: id++, ok, no, msg: { fens: f, kind, limit, multipv, step } }))); }
    next();
    return "[" + (await Promise.all(parts)).map((x) => x.slice(1, -1)).filter(Boolean).join(",") + "]";
  };
}

// ---------- Python
let ready = null, many = false, want = -1, seen = new Set(), rest = false;
async function boot() {
  post({ type: "step", text: "Loading the coach" });
  const files = Promise.all([get(SF), get("coach/coach.zip"), get("knowledge/openings/masters.bin")]);
  const [py, [wasm, zip, masters]] = await Promise.all([loadPyodide({ indexURL: at("coach/pyodide/") }), files]);
  py.FS.mkdirTree("/app");
  py.unpackArchive(zip, "zip", { extractDir: "/app" });
  py.FS.writeFile("/app/knowledge/openings/masters.bin", masters);
  let search = null;
  if (MANY > 1 && await py.runPythonAsync("from pyodide.ffi import can_run_sync\ncan_run_sync()").catch(() => false)) {
    try { search = await makePool(wasm, MANY); many = true; } catch { search = null; }
  }
  if (!search) {
    await import("./vendor/stockfish/stockfish-19-sync.js");
    search = (await makeSearch(globalThis.StockfishFactory, () => ({ wasmBinary: wasm.slice().buffer, locateFile: () => at(SF) }))).search;
  }
  py.globals.set("search", search);
  await py.runPythonAsync(BOOT + `\nweb.start(search, ${many ? "True" : "False"})\n`);
  py.globals.set("say", (m) => post({ type: "step", text: String(m) }));
  py.globals.set("ask", () => (want >= 0 && !seen.has(want) ? want : -1));
  py.globals.set("tell", (k, json) => { seen.add(k); post({ type: "squares", json }); });
  return py;
}
const run = (py, code, v = {}) => { for (const [k, x] of Object.entries(v)) py.globals.set(k, x); return py.runPythonAsync(code); };
const breath = () => new Promise((r) => setTimeout(r, 0));       // messages from the page come in here

let warm = null;                                                  // { pgn, json }: the first look, made before anybody asked
async function first(py, pgn) { if (warm?.pgn !== pgn) warm = { pgn, json: await run(py, "web.first(pgn)", { pgn }) }; return warm.json; }
async function grid(py, n, have) {
  const todo = new Set(Array.from({ length: n + 1 }, (_, i) => i).filter((k) => !have.has(k))); let from = Math.max(0, want);
  while (todo.size && !rest) {
    if (todo.has(want)) { from = want; const k = want; todo.delete(k); post({ type: "squares", json: await run(py, `web.squares([${k}])`) }); }
    else {
      const l = [...todo], ks = [...l.filter((k) => k >= from), ...l.filter((k) => k < from)].slice(0, many ? 3 : 1);
      ks.forEach((k) => todo.delete(k)); post({ type: "squares", json: await run(py, `web.squares([${ks}])`) });
    }
    await breath();
  }
}
async function work(d) {
  const py = await (ready ||= boot());
  if (d.cmd === "warm") { post({ type: "warm", pgn: d.pgn, json: await first(py, d.pgn) }); return; }
  rest = false; seen = new Set(); let n, have = new Set();
  if (d.cmd === "review") {
    post({ type: "step", text: "Looking at the moves", started: true });
    post({ type: "first", json: await first(py, d.pgn) });
    await breath();
    const json = await run(py, "web.text(pgn, depth, say, ask, tell)", { pgn: d.pgn, depth: d.depth });
    warm = null; post({ type: "text", json }); n = JSON.parse(json).plies.length;
  } else { await run(py, "web.resume(stored)", { stored: d.json }); n = JSON.parse(d.json).plies.length; have = new Set(d.have); }
  await breath();
  if (d.values) post({ type: "values", json: await run(py, "web.values()") });
  await breath();
  await grid(py, n, have);
  post({ type: "done", all: !rest });
}
let chain = Promise.resolve();
self.onmessage = ({ data }) => {
  if (data.cmd === "look") { want = data.k; return; }
  if (data.cmd === "rest") { rest = true; return; }
  chain = chain.then(() => work(data)).catch((e) => {
    ready = null; const t = String(e?.message || e).trim().split("\n").pop();
    post({ type: "error", text: t.slice(0, 300), cmd: data.cmd });
  });
};
