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

// cands: [{ uci, len }] — all losing moves; len = how long it resists (bigger is longer, same unit as tol).
// Among the moves of the most principled kind (take the bait > keep checking > quiet) that resist about as long as the
// best one (within tol), it picks one at random: repeat an exercise and the defence varies, the theme stays.
export function instructivePick(fen, cands, { tol = 0, rnd = Math.random } = {}) {
  if (!cands.length) return null;
  const scored = [];
  for (const cand of cands) {
    const c = new Chess(fen);
    let m; try { m = c.move({ from: cand.uci.slice(0, 2), to: cand.uci.slice(2, 4), promotion: cand.uci[4] || "q" }); } catch { continue; }
    if (!m) continue;
    let s = 0;
    if (c.isCheckmate()) s += 1000;
    if (c.moves({ verbose: true }).some((x) => { const t = new Chess(c.fen()); t.move(x); return t.isCheckmate(); })) s -= 30; // walks into mate in one
    const drop = hangs(c, m);
    if (drop) s -= 20;
    if (m.captured) s += m.captured === "p" ? 6 : 8;  // take the bait: the trick only works if the offer is accepted
    if (m.promotion) s += 8;
    if (c.inCheck() && !drop) s += 4;                 // keep checking (Lucena, Philidor…)
    scored.push({ uci: cand.uci, s, len: cand.len || 0 });
  }
  if (!scored.length) return cands[0].uci;
  const top = Math.max(...scored.map((x) => x.s));
  const group = scored.filter((x) => x.s === top);
  const longest = Math.max(...group.map((x) => x.len));
  const pool = group.filter((x) => x.len >= longest - tol);
  return pool[Math.floor(rnd() * pool.length)].uci;
}

// among equally good moves (same result, about as strong), pick one at random so a repeated exercise varies
export const pickVaried = (arr, rnd = Math.random) => arr[Math.floor(rnd() * arr.length)];

// Would this move hand material to the opponent? Used for the computer's winning TRIES in drawn positions: the
// tablebase says every move draws, so without this it might drop its rook or pawn ("still a draw") and the
// exercise is over before it started. Flags: anything the opponent can then win, and trading pieces off.
export function givesMaterial(fen, uci) {
  const c = new Chess(fen);
  let m; try { m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || "q" }); } catch { return false; }
  if (!m) return false;
  for (const x of c.moves({ verbose: true })) {
    if (!x.captured) continue;
    const t = new Chess(c.fen()); t.move(x);
    const back = t.moves({ verbose: true }).some((y) => y.to === x.to && y.captured);
    const gain = V[x.captured] - (back ? V[x.piece] : 0) + (m.captured ? -V[m.captured] : 0);
    if (gain > 0) return true;
    if (x.captured !== "p" && back && V[x.captured] <= V[x.piece] && !m.captured) continue; // they'd lose on the trade
    if (x.captured !== "p" && gain >= 0 && m.captured) return true;                        // we started a piece trade
  }
  return false;
}
