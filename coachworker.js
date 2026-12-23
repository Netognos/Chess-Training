// The full coach review on this device: Python (Pyodide) runs the same code as research/cu, Stockfish runs in the same worker.
// in:  { cmd: "review", pgn, depth }      out: { type: "step" | "busy" | "done" | "error" }
import "./vendor/stockfish/stockfish-19-sync.js";
import { loadPyodide } from "./coach/pyodide/pyodide.mjs";
import { makeSearch, BOOT } from "./coachengine.js";

const post = (m) => self.postMessage(m), at = (u) => new URL(u, import.meta.url).href;
const SF = "vendor/stockfish/stockfish-19-lite-single.wasm";
async function get(u) { const r = await fetch(at(u)); if (!r.ok) throw new Error(`${u} could not be loaded (${r.status})`); return new Uint8Array(await r.arrayBuffer()); }

let ready = null;
async function boot() {
  post({ type: "step", text: "Loading the coach" });
  const [wasm, zip, masters] = await Promise.all([get(SF), get("coach/coach.zip"), get("knowledge/openings/masters.bin")]);
  const engine = await makeSearch(globalThis.StockfishFactory, () => ({ wasmBinary: wasm.slice().buffer, locateFile: () => at(SF) }));
  const py = await loadPyodide({ indexURL: at("coach/pyodide/") });
  py.FS.mkdirTree("/app");
  py.unpackArchive(zip, "zip", { extractDir: "/app" });
  py.FS.writeFile("/app/knowledge/openings/masters.bin", masters);
  let last = 0;
  py.globals.set("search", (...a) => { const r = engine.search(...a), t = Date.now(); if (t - last > 400) { last = t; post({ type: "busy", n: engine.count() }); } return r; });
  py.runPython(BOOT);
  return py;
}

self.onmessage = async ({ data }) => {
  if (data.cmd !== "review") return;
  try {
    const py = await (ready ||= boot());
    post({ type: "step", text: "Looking at the moves", started: true });
    py.globals.set("pgn", data.pgn); py.globals.set("depth", data.depth);
    py.globals.set("say", (m) => post({ type: "step", text: String(m) }));
    post({ type: "done", json: py.runPython("web.review(pgn, depth, say)") });
  } catch (e) {
    ready = null;
    const t = String(e?.message || e).trim().split("\n").pop();
    post({ type: "error", text: t.slice(0, 300) });
  }
};
