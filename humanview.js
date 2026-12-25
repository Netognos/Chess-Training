// "What should you have found?": brings the human-move model (humanworker.js), the ratings (rating.js) and the rules (human.js)
// to one review. The review page asks `at(k)` for a move and `summary(side)` for the game, and draws again when `change` is called.
import { need, needMore, items, key, labels, chip, sentence, overview, explain } from "./human.js";
import { levelsOf, toMaia } from "./rating.js";

export const MB = 45;                                        // what the first use downloads, compressed as the server sends it
const CACHE = "cc-maia-3", OFF = "chesscoach.human";
let worker = null, load = 0, id = 0, rest = 0; const wait = new Map(), hear = new Set();
export const wanted = { get: () => { try { return localStorage.getItem(OFF) || ""; } catch { return ""; } }, set: (v) => { try { localStorage.setItem(OFF, v); } catch { /* private mode */ } } };      // "" not asked, "1" yes, "0" no
export async function here() { try { return !!(await (await caches.open(CACHE)).match(new URL("maia/maia3.onnx", import.meta.url).href)); } catch { return false; } }
function ask(list) {
  if (!worker) {
    worker = new Worker(new URL("humanworker.js", import.meta.url), { type: "module" });
    worker.onmessage = ({ data: m }) => { if (m.load !== undefined && m.id === undefined) { if (m.load >= 1 || m.load - load > .08) { load = m.load; hear.forEach((f) => f()); } return; } const w = wait.get(m.id); wait.delete(m.id); if (w) m.error ? w.no(new Error(m.error)) : w.ok(m.out); };
    worker.onerror = (e) => { e.preventDefault?.(); for (const w of wait.values()) w.no(new Error(e.message || "the model could not start")); wait.clear(); worker?.terminate(); worker = null; };
  }
  clearTimeout(rest); rest = setTimeout(function stop() { if (wait.size) { rest = setTimeout(stop, 60000); return; } worker?.terminate(); worker = null; }, 90000);      // the memory is given back
  return new Promise((ok, no) => { wait.set(++id, { ok, no }); worker.postMessage({ cmd: "predict", id, items: list }); });
}

// opts: { side: "w"|"b" of the reader, game, profile, saved, keep(saved), change(), judged(list) }
export function humanOf(review, opts = {}) {
  const base = levelsOf(review.headers || {}, { game: opts.game, profile: opts.profile }), S = opts.saved || { probs: {} }, side = opts.side || "w";
  const me = base[side === "w" ? "white" : "black"], always = () => opts.always?.(me.system) || 0, shift = () => S.shift ?? always();      // S.shift only when the reader changed this game
  let L = {}, levels = null, state = "off", again = false, sig = "", gone = false;
  const move = () => { levels = Object.fromEntries(["white", "black"].map((c) => [c, { ...base[c], elo: base[c].elo + shift() }])); };
  const judge = () => { L = labels(review, S.probs, levels); };
  async function run() {
    if (state === "busy") { again = true; return; }
    state = "busy"; opts.change?.();
    try {
      do {
        again = false; judge();
        for (const list of [() => need(review), () => needMore(L, review)]) {      // the second list only for "normal to miss"
          const l = items(list(), levels, S.probs); if (!l.length) continue;
          const out = await ask(l); l.forEach((x, i) => { if (out[i]) S.probs[key(...x)] = out[i]; }); judge();
        }
      } while (again);
      state = "on"; const s = JSON.stringify(Object.entries(L).map(([k, x]) => [k, x.key])) + shift();
      if (s !== sig && !gone) { sig = s; opts.keep?.(S); opts.judged?.(Object.entries(L).filter(([k]) => review.plies[k].color === side).map(([k, x]) => ({ fen: review.plies[k].fen, key: x.key, F: x.F, up: x.up, loss: review.plies[k].loss, after: punish(+k) }))); }
    } catch (e) { state = "error"; console.warn("human moves:", e); }
    opts.change?.();
  }
  // "hard to punish": the exercise is the punishment, seen from the other side
  const punish = (k) => { const q = review.plies[k + 1], a = q?.alternatives?.[0], e = q?.eval; return a ? { on: L[k].key === "hard", before: e ? (q.color === "w" ? 1 : -1) * (e.cp ?? (e.mate > 0 ? 9999 : -9999)) / 100 : 0, fen: q.fen, side: q.color === "w" ? "White" : "Black", answer: a.san, line: a.line, played: review.plies[k].san } : null; };
  // before another level: keep only what the present level uses, so that the store does not grow
  const trim = () => { const use = new Set([...items(need(review), levels), ...items(needMore(L, review), levels)].map((x) => key(...x))); for (const q in S.probs) if (!use.has(q)) delete S.probs[q]; };
  move(); judge();
  const h = () => opts.change?.(); hear.add(h);
  return {
    get state() { return state; }, get load() { return load; }, get levels() { return levels; }, get shift() { return shift(); }, side,
    start: async (yes) => { if (yes) wanted.set("1"); if (yes && review.draft) { state = "wait"; opts.change?.(); return; } if (wanted.get() === "1" && !review.draft) run(); },
    no: () => { wanted.set("0"); opts.change?.(); },
    update: () => { if (state !== "off" && state !== "error") run(); },
    at: (k, voice, all) => { const x = L[k]; if (x && !x.key && all) return { key: null, chip: "Could go either way", text: "At this level some players find the better move and some do not, so there is no label.", more: explain(x, levels) }; if (!x?.key) return null; const mine = review.plies[k].color === side; return { key: x.key, chip: chip(x, mine), text: sentence(x, review, k, levels, voice, side), more: explain(x, levels) }; },
    summary: () => overview(L, review, side),
    // the reader corrects his level: both players move by the same amount
    set: (n) => { trim(); S.shift = Math.max(-1200, Math.min(1200, n)); move(); run(); },
    from: (rating, system) => { const [site, tc] = system.split(" "); trim(); S.shift = Math.round(toMaia(rating, { site, tc }).elo - me.elo); move(); run(); },
    get kept() { return S.shift === undefined || always() === S.shift; }, get system() { return me.system; }, keep: () => { opts.setAlways?.(me.system, S.shift); opts.change?.(); },
    stop: () => { gone = true; hear.delete(h); },
  };
}
