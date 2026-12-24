// One Stockfish for coachworker.js: several of these work side by side, one per processor core.
// in: { wasm } once, then { id, fens, kind, limit, multipv, step }      out: { ready } | { id, out }
import "./vendor/stockfish/stockfish-19-sync.js";
import { makeSearch } from "./coachengine.js";

let engine = null;
self.onmessage = async ({ data: d }) => {
  try {
    if (d.wasm) { engine = await makeSearch(globalThis.StockfishFactory, () => ({ wasmBinary: d.wasm.slice().buffer, locateFile: (f) => f })); self.postMessage({ ready: true }); return; }
    self.postMessage({ id: d.id, out: engine.search(d.fens, d.kind, d.limit, d.multipv, d.step) });
  } catch (e) { self.postMessage({ id: d.id, error: String(e?.message || e).slice(0, 200) }); }
};
