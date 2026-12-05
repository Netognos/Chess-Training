// Lichess Syzygy tablebases (positions with up to 7 pieces): perfect knowledge of win / draw / loss.
// Used in the endgame trainer so the computer side plays the most testing move instead of "any move that wins / holds".
import { Chess } from "./vendor/chess.js";
import { instructivePick, pickVaried, givesMaterial, pressurePick } from "./defend.js";
import { isKPK, probeKPK } from "./kpk.js";

const URL = "https://tablebase.lichess.ovh/standard?fen=";
const cache = new Map();
const pieces = (fen) => fen.split(" ")[0].replace(/[^a-zA-Z]/g, "").length;

// Answers are kept on this device (IndexedDB), so an endgame you played once online also works offline afterwards.
let dbP = null;
const db = () => dbP ||= new Promise((res) => {
  try { const r = indexedDB.open("chesscoach-tb", 1); r.onupgradeneeded = () => r.result.createObjectStore("pos"); r.onsuccess = () => res(r.result); r.onerror = () => res(null); }
  catch { res(null); }
});
const dbGet = async (k) => { const d = await db(); if (!d) return null; return new Promise((res) => { try { const q = d.transaction("pos").objectStore("pos").get(k); q.onsuccess = () => res(q.result || null); q.onerror = () => res(null); } catch { res(null); } }); };
const dbPut = async (k, v) => { const d = await db(); if (!d) return; try { d.transaction("pos", "readwrite").objectStore("pos").put(v, k); } catch { /* full or private mode */ } };
// only what the trainer uses (a full API answer carries much more)
const slim = (r) => ({ category: r.category, dtz: r.dtz ?? null, dtm: r.dtm ?? null, checkmate: !!r.checkmate, stalemate: !!r.stalemate,
  moves: (r.moves || []).map((m) => ({ uci: m.uci, san: m.san, category: m.category, dtz: m.dtz ?? null, dtm: m.dtm ?? null, zeroing: !!m.zeroing, checkmate: !!m.checkmate, stalemate: !!m.stalemate })) });
export async function tbCacheSize() { const d = await db(); if (!d) return 0; return new Promise((res) => { try { const q = d.transaction("pos").objectStore("pos").count(); q.onsuccess = () => res(q.result); q.onerror = () => res(0); } catch { res(0); } }); }

// result for the side to move → TB JSON, or null (more than 7 pieces, offline and never seen, rate-limited…)
export async function probe(fen) {
  if (pieces(fen) > 7) return null;
  if (isKPK(fen)) { try { return probeKPK(fen); } catch { /* fall through to the online tablebase */ } }
  const key = fen.split(" ").slice(0, 4).join(" ");
  if (cache.has(key)) return cache.get(key);
  const p = (async () => {
    const saved = await dbGet(key); if (saved) return { ...saved, saved: true };
    if (typeof navigator !== "undefined" && navigator.onLine === false) return null;
    for (let tries = 0; tries < 2; tries++) {
      try {
        const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), 6000);
        const r = await fetch(URL + encodeURIComponent(fen), { signal: ctl.signal }); clearTimeout(t);
        if (r.status === 429) { await new Promise((res) => setTimeout(res, 1200)); continue; }
        if (!r.ok) return null;
        const j = slim(await r.json()); dbPut(key, j); return j;
      } catch { /* network */ }
    }
    return null;
  })();
  cache.set(key, p);
  const res = await p; if (!res) cache.delete(key);
  return res;
}

// How good a move is for the side that plays it. Each TB move carries the result for the OPPONENT after the move.
const SCORE = { loss: 3, "maybe-loss": 2.5, "blessed-loss": 2, draw: 2, "cursed-win": 2, "maybe-win": 1, win: 0, unknown: 2 };
export const moveScore = (m) => SCORE[m.category] ?? 2;
export const resultWord = (s) => (s >= 3 ? "win" : s >= 2 ? "draw" : "loss");
const after = (fen, uci) => { const c = new Chess(fen); c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] }); return c.fen(); };

// The computer's move: keep the best result, and among equally good moves choose the one that leaves you the fewest
// good answers (the most testing move). When losing it also prefers long resistance (Lichess lists those first).
export async function testingMove(fen, { seen } = {}) {
  const t = await probe(fen);
  if (!t || !t.moves?.length) return null;
  const best = Math.max(...t.moves.map(moveScore));
  const cands = t.moves.filter((m) => moveScore(m) === best);
  if (best >= 3 || cands.length === 1) return { move: cands[0], best, tb: t }; // winning: fastest win (listed first)
  // lost anyway: resist as long as possible (longest distance to mate / to the next capture), and don't hand over
  // material for nothing — a defender that drops its rook spoils the lesson (you never get to show the technique)
  if (best <= 0) {
    const len = (m) => Math.abs(m.dtm ?? m.dtz ?? 0) - (m.zeroing ? 1000 : 0) - (m.checkmate ? 1e6 : 0);
    // the principled defence: take the bait, keep checking, never drop material (see defend.js)
    const u = instructivePick(fen, cands.map((m) => ({ uci: m.uci, len: len(m) })), { tol: 4 }); // resists within 2 moves of the longest
    const pick = cands.find((m) => m.uci === u) || cands.slice().sort((a, b) => len(b) - len(a))[0];
    return { move: pick, best, tb: t };
  }
  // can't win (a drawing exercise): make real winning tries. Never hand over material ("still a draw" for the
  // tablebase, but the lesson would be over); among the safe drawing moves, the most practical pressure (defend.js),
  // and of the few best of those, the one that leaves you the fewest good answers
  let pool = cands.filter((m) => !givesMaterial(fen, m.uci));
  if (!pool.length) pool = cands;
  const tries = [];
  { let rest = pool.map((m) => m.uci); for (let i = 0; i < 3 && rest.length; i++) { const u = pressurePick(fen, rest, Math.random, seen); tries.push(u); rest = rest.filter((x) => x !== u); } }
  let fewest = Infinity, ties = [];
  for (const u of tries) {
    const m = pool.find((x) => x.uci === u);
    const a = await probe(after(fen, u)); if (!a || !a.moves?.length) continue;
    const top = Math.max(...a.moves.map(moveScore));
    const nGood = a.moves.filter((x) => moveScore(x) === top).length;
    if (nGood < fewest) { fewest = nGood; ties = [m]; } else if (nGood === fewest) ties.push(m);
  }
  return { move: ties.length ? pickVaried(ties) : pool.find((x) => x.uci === tries[0]) || pool[0], best, tb: t };
}

// Grade a move that was played in `fen`: did it keep the best possible result?
export async function gradeTB(fen, uci) {
  const t = await probe(fen);
  if (!t || !t.moves?.length) return null;
  const m = t.moves.find((x) => x.uci === uci); if (!m) return null;
  const best = Math.max(...t.moves.map(moveScore));
  const mine = moveScore(m);
  const good = t.moves.filter((x) => moveScore(x) === best).map((x) => x.san);
  return { ok: mine >= best, before: resultWord(best), after: resultWord(mine), good, bestUci: t.moves.find((x) => moveScore(x) === best).uci, dtz: m.dtz };
}
