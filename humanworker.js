// What would players of this level play here? Maia-3 (CSSLab, GPL-3.0, maia/) in ONNX Runtime Web (MIT, vendor/onnx/), in its own worker.
// in:  { cmd: "predict", id, items: [[fen, own rating, opponent's rating], ...] }      ratings on the Lichess rapid scale (rating.js)
// out: { load: 0..1 } during the first download, then { id, out: [{ uci: probability } | null, ...] } or { id, error }
// Nothing is loaded before the first question. The same numbers as research/cu/maia.py (research/tests/test_human_model.py).
import { Chess } from "./vendor/chess.js";

const at = (f) => new URL(f, import.meta.url).href, BATCH = 8;
const FILES = { wasm: ["vendor/onnx/ort-wasm-simd-threaded.wasm", 14848852], model: ["maia/maia3.onnx", 45683801] };
// the model takes any rating from 600 to 2600; steps of 50 are fine enough and let answers be used again
export const rating = (e) => { e = Number.isFinite(+e) && e ? +e : 1500; return Math.min(2600, Math.max(600, Math.round(e / 50) * 50)); };
const flip = (uci) => uci.replace(/\d/g, (d) => 9 - d);

// The board as the model sees it, always from the side to move (for Black the board is turned upside down and the colours change
// places): 64 squares a1..h8, and on each which of the 12 pieces stands there (own P N B R Q K, then the other side's).
export function planes(fen, t, o = 0) {
  const [rows, turn] = fen.split(" "), black = turn === "b";
  t.fill(0, o, o + 768);
  rows.split("/").forEach((row, i) => {
    let f = 0; const r = black ? i : 7 - i;
    for (const c of row) {
      if (c <= "9") { f += +c; continue; }
      const low = c.toLowerCase();
      t[o + (r * 8 + f++) * 12 + "pnbrqk".indexOf(low) + ((c === low) === black ? 0 : 6)] = 1;
    }
  });
  return t;
}

// The legal moves and their places in the model's answer.
export function legal(fen, index) {
  const black = fen.split(" ")[1] === "b";
  return new Chess(fen).moves({ verbose: true }).map((m) => { const u = m.from + m.to + (m.promotion || ""); return [u, index[black ? flip(u) : u]]; });
}
export function share(moves, a, o = 0) {      // softmax over the legal moves, most played first
  if (!moves.length) return null;
  const mx = Math.max(...moves.map(([, i]) => a[o + i])), e = moves.map(([u, i]) => [u, Math.exp(a[o + i] - mx)]), z = e.reduce((s, x) => s + x[1], 0);
  return Object.fromEntries(e.map(([u, v]) => [u, Math.round(v / z * 1e4) / 1e4]).sort((x, y) => y[1] - x[1]));
}

let ready = null;
const seen = new Map();      // answers of this session: a changed level asks only for what is new
async function load() {
  const got = {}, total = FILES.wasm[1] + FILES.model[1]; let told = 0;
  const get = async (k) => {
    const res = await fetch(at(FILES[k][0])); if (!res.ok) throw new Error(`${FILES[k][0]}: ${res.status}`);
    const parts = [], rd = res.body.getReader(); got[k] = 0;
    for (;;) {
      const { done, value } = await rd.read(); if (done) break;
      parts.push(value); got[k] += value.length;
      const s = Math.min(0.99, ((got.wasm || 0) + (got.model || 0)) / total); if (s >= told + 0.02) postMessage({ load: told = s });
    }
    return new Uint8Array(await new Blob(parts).arrayBuffer());
  };
  const [ort, index, wasm, model] = await Promise.all([import("./vendor/onnx/ort.wasm.bundle.min.mjs"),
    fetch(at("maia/moves3.json")).then((r) => { if (!r.ok) throw new Error(`maia/moves3.json: ${r.status}`); return r.json(); }), get("wasm"), get("model")]);
  ort.env.wasm.numThreads = 1; ort.env.wasm.wasmBinary = wasm; ort.env.logLevel = "error";
  const net = await ort.InferenceSession.create(model, { executionProviders: ["wasm"] });
  postMessage({ load: 1 });
  return { ort, net, index };
}
async function predict(items) {
  const { ort, net, index } = await (ready ||= load().catch((e) => { ready = null; throw e; }));      // a failed download can be tried again
  const keys = items.map(([fen, a, b]) => `${fen.split(" ").slice(0, 4).join(" ")}|${rating(a)}|${rating(b)}`), todo = [], asked = new Set();
  if (seen.size > 4000) seen.clear();
  keys.forEach((k, i) => {
    if (seen.has(k) || asked.has(k)) return;
    let mv = []; try { mv = legal(items[i][0], index); } catch { /* not a position: no answer */ }
    if (mv.length) { asked.add(k); todo.push([k, items[i], mv]); } else seen.set(k, null);
  });
  for (let s = 0; s < todo.length; s += BATCH) {
    const part = todo.slice(s, s + BATCH), n = part.length, t = new Float32Array(n * 768);
    part.forEach(([, [fen]], i) => planes(fen, t, i * 768));
    const lvl = (j) => new ort.Tensor("float32", Float32Array.from(part, ([, it]) => rating(it[j])), [n]);
    const { logits_move: moves } = await net.run({ tokens: new ort.Tensor("float32", t, [n, 64, 12]), elo_self: lvl(1), elo_oppo: lvl(2) }, ["logits_move"]);
    const w = moves.data.length / n; part.forEach(([k, , mv], i) => seen.set(k, share(mv, moves.data, i * w)));
  }
  return keys.map((k) => seen.get(k));
}
if (typeof WorkerGlobalScope !== "undefined") {
  let queue = Promise.resolve();      // one question at a time
  onmessage = ({ data: d }) => {
    if (d.cmd === "predict") queue = queue.then(() => predict(d.items)).then((out) => postMessage({ id: d.id, out }), (e) => postMessage({ id: d.id, error: String(e.message || e) }));
  };
}
