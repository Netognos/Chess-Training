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
    const drop = hangs(c, m) || givesMaterial(fen, cand.uci); // never leave something hanging (…Ke2?? Qxb2)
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

// Winning TRIES in a position that is a draw with best play (every move scores 0.00, so the engine alone plays aimlessly).
// Picks, among moves that don't drop material, the one that makes the most practical progress:
// check, push a passed pawn safely, bring the king to the pawn's path / the enemy king, attack the defender's pawns.
const dist = (a, b) => Math.max(Math.abs(a.charCodeAt(0) - b.charCodeAt(0)), Math.abs(+a[1] - +b[1]));
function pressure(fen, uci) {
  const c = new Chess(fen), me = c.turn(), them = me === "w" ? "b" : "w";
  const find = (col, type) => { const out = []; for (const r of c.board()) for (const x of r) if (x && x.color === col && x.type === type) out.push(x.square); return out; };
  const myPawns = find(me, "p"), theirK = find(them, "k")[0];
  // the square in front of my most advanced pawn: where my king should go
  const front = (sqs) => { if (!sqs.length) return null; const adv = sqs.sort((a, b) => me === "w" ? +b[1] - +a[1] : +a[1] - +b[1])[0]; const r = me === "w" ? Math.min(8, +adv[1] + 1) : Math.max(1, +adv[1] - 1); return adv[0] + r; };
  const target = front(myPawns.slice()) || theirK;
  const kBefore = find(me, "k")[0];
  const m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || "q" });
  let s = 0;
  if (c.isStalemate() || c.isInsufficientMaterial()) return -100;
  if (c.inCheck()) s += 1.5;
  if (m.piece === "p") { const safe = !c.moves({ verbose: true }).some((x) => x.to === m.to && x.captured); s += safe ? 1 + (me === "w" ? +m.to[1] : 9 - +m.to[1]) / 8 : -5; }
  if (m.piece === "k" && target) s += 1.5 * (dist(kBefore, target) - dist(m.to, target));
  if (m.piece === "k" && theirK) s += 0.5 * (dist(kBefore, theirK) - dist(m.to, theirK));
  // the defender's options shrink: fewer legal replies is more pressure
  s -= c.moves().length / 15;
  // attack an enemy pawn or piece (not the king)
  const t = new Chess(c.fen().replace(` ${them} `, ` ${me} `));
  try { if (t.moves({ verbose: true }).some((x) => x.captured && x.captured !== "k")) s += 1; } catch { /* side to move in check */ }
  return s;
}
// seen: positions (first 4 FEN fields) that already occurred — repeating them only hands the defender a draw by repetition
export function pressurePick(fen, ucis, rnd = Math.random, seen = null) {
  const safe = ucis.filter((u) => !givesMaterial(fen, u)); const pool = safe.length ? safe : ucis;
  if (!pool.length) return null;
  const key = (u) => { const c = new Chess(fen); c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || "q" }); return c.fen().split(" ").slice(0, 4).join(" "); };
  const sc = pool.map((u) => ({ u, s: pressure(fen, u) - (seen && seen.has(key(u)) ? 4 : 0) }));
  const top = Math.max(...sc.map((x) => x.s));
  const best = sc.filter((x) => x.s >= top - 0.75);
  return best[Math.floor(rnd() * best.length)].u;
}

// Does this move let the opponent win material by force a move later (a fork, a skewer, a check that picks up a piece)?
// After the move, for some reply of the opponent, every answer of ours still leaves something to be taken.
export function losesSoon(fen, uci, maxReplies = 40) {
  const c = new Chess(fen);
  let m; try { m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || "q" }); } catch { return false; }
  if (!m) return false;
  const replies = c.moves({ verbose: true });
  // checks and captures first: that is where forks come from
  replies.sort((a, b) => (/[+#]/.test(b.san) - /[+#]/.test(a.san)) || (!!b.captured - !!a.captured));
  for (const r of replies.slice(0, maxReplies)) {
    if (!/[+#]/.test(r.san) && !r.captured) continue;
    const t = new Chess(c.fen()); t.move(r);
    if (t.isCheckmate()) return true;
    const ours = t.moves({ verbose: true });
    if (ours.length && ours.every((a) => givesMaterial(t.fen(), a.from + a.to + (a.promotion || "")) && !a.captured)) return true;
  }
  return false;
}
// Does this move let the opponent promote a pawn right away?
export function allowsPromotion(fen, uci) {
  const c = new Chess(fen);
  try { c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || "q" }); } catch { return false; }
  // allowed unless the new piece can be taken at once without losing the piece that takes it
  return c.moves({ verbose: true }).some((x) => x.promotion && !(() => { const t = new Chess(c.fen()); t.move(x);
    return t.moves({ verbose: true }).some((y) => { if (y.to !== x.to || !y.captured) return false; const u = new Chess(t.fen()); u.move(y); return !u.moves({ verbose: true }).some((z) => z.to === x.to && z.captured) || y.piece === "p"; }); })());
}
