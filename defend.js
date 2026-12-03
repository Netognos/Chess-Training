// How the computer defends a LOST endgame so the lesson can happen.
// The engine's "best" defence often dodges the theme (it runs with the king instead of taking the bait, or stops
// checking), so you never get to show the trick. When every move loses anyway, the computer instead plays the
// critical, principled try: take what's offered, keep checking, harass the pawn — but never just drop material.
// Pure function, shared by the app (tablebase and Stockfish paths) and the offline checker (tools/egsim.mjs).
import { Chess } from "./vendor/chess.js";

const V = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };

// does the move simply hand over material? (the moved piece can be taken for profit)
function hangs(c, m) {
  if (m.piece === "k") return false;
  const caps = c.moves({ verbose: true }).filter((x) => x.to === m.to && x.captured);
  if (!caps.length) return false;
  const cheapest = Math.min(...caps.map((x) => V[x.piece]));
  if (cheapest < V[m.piece]) return true;
  // taken by an equal or bigger piece: only bad if we can't take back
  const t = new Chess(c.fen());
  t.move(caps.find((x) => V[x.piece] === cheapest));
  return !t.moves({ verbose: true }).some((x) => x.to === m.to && x.captured);
}

// cands: [{ uci, len }] — all losing moves; len = how long it resists (bigger is longer). Returns the uci to play.
export function instructivePick(fen, cands) {
  if (!cands.length) return null;
  let best = null, bestS = -Infinity;
  for (const cand of cands) {
    const c = new Chess(fen);
    let m; try { m = c.move({ from: cand.uci.slice(0, 2), to: cand.uci.slice(2, 4), promotion: cand.uci[4] || "q" }); } catch { continue; }
    if (!m) continue;
    let s = (cand.len || 0) / 1000;
    if (c.isCheckmate()) s += 1000;
    if (c.moves({ verbose: true }).some((x) => { const t = new Chess(c.fen()); t.move(x); return t.isCheckmate(); })) s -= 30; // walks into mate in one
    const drop = hangs(c, m);
    if (drop) s -= 20;
    if (m.captured) s += m.captured === "p" ? 6 : 8;  // take the bait: the trick only works if the offer is accepted
    if (m.promotion) s += 8;
    if (c.inCheck() && !drop) s += 4;                 // keep checking (Lucena, Philidor…)
    if (s > bestS) { bestS = s; best = cand.uci; }
  }
  return best || cands[0].uci;
}
