// The full coach review on this device: Python (Pyodide) runs the same code as research/cu.
// Stockfish runs in several workers at once where Python can wait for them (WebAssembly stack switching); otherwise in this one.
// The review comes in steps, so that nobody has to wait for the last one:
//   "first"   evaluations, marks and lines after a short search (a second or two)
//   "text"    the real review with all explanations; it replaces the first look
//   "squares" { index: moves with their cost }: the position on the screen first ("values": the worth of the pieces, for older reviews)
// in:  { cmd: "warm", pgn } | { cmd: "review", pgn, depth } | { cmd: "grid", json, have } | { cmd: "look", k } | { cmd: "rest" }
// out: { type: "step" | "first" | "text" | "values" | "squares" | "done" | "error", ... }
import { loadPyodide } from "./coach/pyodide/pyodide.mjs";
import createPython from "./coach/pyodide/pyodide.asm.mjs";
import { makeSearch } from "./coachengine.js";
import { ID } from "./coach/id.js";

const post = (m) => self.postMessage(m), at = (u) => new URL(u, import.meta.url).href;
const SF = "vendor/stockfish/stockfish-19-lite-single.wasm";
async function get(u) { const r = await fetch(at(u)); if (!r.ok) throw new Error(`${u} could not be loaded (${r.status})`); return new Uint8Array(await r.arrayBuffer()); }

// ---------- several engines
const cores = navigator.hardwareConcurrency || 2, MANY = Math.max(1, Math.min(navigator.deviceMemory && navigator.deviceMemory < 4 ? 3 : 6, cores > 4 ? cores - 2 : cores));
async function makePool(wasm, n) {
  const free = [], queue = [], quiet = [], jobs = new Map(); let id = 0;      // quiet: searches for later, when no engine is needed for now
  const next = () => { while (free.length && (queue.length || quiet.length)) { const w = free.pop(), t = queue.shift() || quiet.shift(); jobs.set(t.id, { ...t, w }); w.postMessage({ id: t.id, ...t.msg }); } };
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
  const ask = (line, share) => async (json, kind, limit, multipv, step) => {
    const fens = JSON.parse(json), unit = kind === "keep" ? step : kind === "quick" ? 192 : limit <= 2000 ? 24 : 1, size = unit * Math.max(1, Math.min(share, Math.floor(fens.length / unit / (n * 5))));
    const parts = [];
    for (let i = 0; i < fens.length; i += size) { const f = JSON.stringify(fens.slice(i, i + size)); parts.push(new Promise((ok, no) => line.push({ id: id++, ok, no, msg: { fens: f, kind, limit, multipv, step } }))); }
    next();
    return "[" + (await Promise.all(parts)).map((x) => x.slice(1, -1)).filter(Boolean).join(",") + "]";
  };
  return { search: ask(queue, 1e9), later: ask(quiet, 4) };
}

// ---------- Python
let ready = null, many = false, want = -1, seen = new Set(), rest = false;
// The coach, started once, is kept as an image of the memory: the next start takes a fraction of a second instead of some seconds.
// The image is made on this device after the first normal start. It belongs to one version of the coach and one browser.
const IMAGE = at(`coach/image-${ID}-${[...navigator.userAgent].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7)}`), STORE = "cc-coach-1";
const digest = async (d) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", d))].map((x) => x.toString(16).padStart(2, "0")).join("");
async function readImage() {
  try {
    const store = await caches.open(STORE), r = await store.match(IMAGE); if (!r) return null;
    // a start that never finished left its mark: do not try this image again
    if (await store.match(`${IMAGE}-try`)) { await store.delete(IMAGE); await store.delete(`${IMAGE}-try`); return null; }
    const a = await r.arrayBuffer(), n = new Uint32Array(a, 0, 1)[0], head = JSON.parse(new TextDecoder().decode(new Uint8Array(a, 4, n))); let p = 16 * Math.ceil((4 + n) / 16);
    const files = head.files.map(([name, len]) => { const f = [name, new Uint8Array(a, p, len)]; p += len; return f; }); p = 16 * Math.ceil(p / 16);
    const memory = new Uint8Array(a, p, head.memory);
    if (await digest(memory) !== head.sum) { await store.delete(IMAGE); return null; }
    await store.put(`${IMAGE}-try`, new Response("1"));
    return { files, memory };
  } catch { return null; }
}
async function writeImage(memory, files) {
  try {
    const store = await caches.open(STORE); for (const k of await store.keys()) if (/\/coach\/image-/.test(k.url)) await store.delete(k);
    const head = new TextEncoder().encode(JSON.stringify({ files: files.map(([n, d]) => [n, d.length]), memory: memory.length, sum: await digest(memory) })), pad = (n) => new Uint8Array(16 * Math.ceil(n / 16) - n), size = files.reduce((x, f) => x + f[1].length, 0);
    await store.put(IMAGE, new Response(new Blob([new Uint32Array([head.length]), head, pad(4 + head.length), ...files.map((f) => f[1]), pad(size), memory])));
  } catch { /* no room, or no cache here: the next start is a normal one */ }
}
function filesOf(py, dir) { const out = []; for (const n of py.FS.readdir(dir)) { if (n === "." || n === "..") continue; const p = `${dir}/${n}`; if (py.FS.isDir(py.FS.stat(p).mode)) out.push(...filesOf(py, p)); else if (!/\.py[c]?$|masters\.bin$/.test(n)) out.push([p, py.FS.readFile(p)]); } return out; }
const PATHS = 'import sys\nsys.path[:0] = ["/app", "/app/research"]\nsys.setrecursionlimit(3000)\n';
async function startPython(masters) {
  const image = await readImage();
  if (image) {
    try {
      const need = image.memory.length - new Uint32Array(image.memory.buffer, image.memory.byteOffset, 2)[1];
      const py = await loadPyodide({ indexURL: at("coach/pyodide/"), _loadSnapshot: image.memory, createPyodideModule: async (o) => { const M = await createPython(o); if (M.HEAP8.length < need) M.growMemory(need); return M; } });
      for (const [p, d] of image.files) { py.FS.mkdirTree(p.slice(0, p.lastIndexOf("/"))); py.FS.writeFile(p, d); }
      py.FS.mkdirTree("/app/knowledge/openings"); py.FS.writeFile("/app/knowledge/openings/masters.bin", await masters);
      py.runPython("from cu import web");
      caches.open(STORE).then((c) => c.delete(`${IMAGE}-try`)).catch(() => {});
      return py;
    } catch (e) { console.warn("the image of the coach could not be used", e); caches.open(STORE).then((c) => c.delete(IMAGE)).catch(() => {}); }
  }
  const [py, zip] = await Promise.all([loadPyodide({ indexURL: at("coach/pyodide/"), _makeSnapshot: true }), get("coach/coach.zip")]);
  py.FS.mkdirTree("/app"); py.unpackArchive(zip, "zip", { extractDir: "/app" });
  py.runPython(`${PATHS}from cu import web\nweb.warm()\n`);
  // the files of an old and a new version can meet while the app updates itself: then no image
  const mark = (await digest(zip.slice())).slice(0, 12);
  if (mark === ID) try { const memory = py.makeMemorySnapshot(); await writeImage(memory, filesOf(py, "/app")); } catch (e) { console.warn("no image of the coach", e); }
  py.FS.writeFile("/app/knowledge/openings/masters.bin", await masters);
  return py;
}
async function boot() {
  post({ type: "step", text: "Loading the coach" });
  const engine = get(SF), masters = get("knowledge/openings/masters.bin"); engine.catch(() => {}); masters.catch(() => {});
  const python = startPython(masters); let pool = null, search = null;
  if (MANY > 1 && "Suspending" in WebAssembly) { try { pool = await makePool(await engine, MANY); } catch { pool = null; } }
  const py = await python;
  if (pool && await py.runPythonAsync("from pyodide.ffi import can_run_sync\ncan_run_sync()").catch(() => false)) many = true;
  else {
    const wasm = await engine;
    await import("./vendor/stockfish/stockfish-19-sync.js");
    search = (await makeSearch(globalThis.StockfishFactory, () => ({ wasmBinary: wasm.buffer, locateFile: () => at(SF) }))).search;
  }
  py.globals.set("search", many ? pool.search : search); py.globals.set("later", many ? pool.later : null);
  await py.runPythonAsync(`from cu import web\nweb.start(search, ${many ? "True, later" : "False"})\n`);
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
