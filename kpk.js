// Own tablebase for king + pawn against king (KPK), computed in the browser (about a second, once).
// Perfect win/draw knowledge plus the distance (in plies) to a safe promotion, so the endgame trainer plays and grades
// these positions perfectly offline. Answers in the same shape as the Lichess tablebase API (see tb.js).
import { Chess } from "./vendor/chess.js";

const F = (s) => s & 7, R = (s) => s >> 3;               // square index: a1 = 0, h8 = 63
const sq = (name) => (name.charCodeAt(0) - 97) + 8 * (+name[1] - 1);
const nm = (s) => String.fromCharCode(97 + F(s)) + (R(s) + 1);
const KD = [-9, -8, -7, -1, 1, 7, 8, 9];
const kingTo = (s) => { const out = []; for (const d of KD) { const t = s + d; if (t < 0 || t > 63 || Math.abs(F(t) - F(s)) > 1) continue; out.push(t); } return out; };
const KN = Array.from({ length: 64 }, (_, s) => kingTo(s));
const adj = (a, b) => a !== b && Math.abs(F(a) - F(b)) <= 1 && Math.abs(R(a) - R(b)) <= 1;
const pawnAtt = (p, s) => R(s) === R(p) + 1 && Math.abs(F(s) - F(p)) === 1; // white pawn on p attacks s

// after promotion on square q (piece "q" or "r"), black to move: 1 = win for White, 0 = draw
function promoResult(wk, bk, q, piece) {
  const att = (s) => { // does the new piece attack s (the white king may block)
    const df = F(s) - F(q), dr = R(s) - R(q);
    if (s === q) return false;
    const straight = df === 0 || dr === 0, diag = Math.abs(df) === Math.abs(dr);
    if (!(straight || (piece === "q" && diag))) return false;
    const sf = Math.sign(df), sr = Math.sign(dr);
    for (let f = F(q) + sf, r = R(q) + sr; f !== F(s) || r !== R(s); f += sf, r += sr) if (f + 8 * r === wk) return false;
    return true;
  };
  if (adj(bk, q) && !adj(wk, q)) return 0;           // the new piece is simply taken
  const check = att(bk);
  const free = KN[bk].some((t) => t !== wk && !adj(t, wk) && (t === q ? !adj(wk, q) : !att(t)));
  if (free) return 1;
  return check ? 1 : 0;                                // mate, or stalemate
}

let T = null; // Int16Array: -1 = draw, n >= 0 = White wins, n plies to a safe promotion; index ((stm*64+wk)*64+bk)*64+p
const ix = (stm, wk, bk, p) => ((stm * 64 + wk) * 64 + bk) * 64 + p;
const legal = (stm, wk, bk, p) => wk !== bk && wk !== p && bk !== p && !adj(wk, bk) && R(p) >= 1 && R(p) <= 6 && !(stm === 0 && pawnAtt(p, bk));

// White's moves: [type, wk, p, promoPiece] ; Black's: new bk (or -2 when it takes the pawn)
function wMoves(wk, bk, p) {
  const out = [];
  for (const t of KN[wk]) if (t !== p && !adj(t, bk)) out.push(["k", t, p]);
  const one = p + 8;
  if (one !== wk && one !== bk) {
    if (R(one) === 7) { out.push(["q", wk, one]); out.push(["r", wk, one]); }
    else { out.push(["p", wk, one]); if (R(p) === 1 && p + 16 !== wk && p + 16 !== bk) out.push(["p", wk, p + 16]); }
  }
  return out;
}
function bMoves(wk, bk, p) {
  const out = [];
  for (const t of KN[bk]) { if (adj(t, wk) || t === wk) continue; if (t === p) { out.push(-2); continue; } if (pawnAtt(p, t)) continue; out.push(t); }
  return out;
}

export function buildKPK() {
  if (T) return T;
  T = new Int16Array(2 * 64 * 64 * 64).fill(-1);
  // black to move, mated by the pawn: 0
  for (let wk = 0; wk < 64; wk++) for (let bk = 0; bk < 64; bk++) for (let p = 8; p < 56; p++)
    if (legal(1, wk, bk, p) && pawnAtt(p, bk) && !bMoves(wk, bk, p).length) T[ix(1, wk, bk, p)] = 0;
  for (let n = 1; n < 200; n++) {
    let changed = false;
    for (let wk = 0; wk < 64; wk++) for (let bk = 0; bk < 64; bk++) for (let p = 8; p < 56; p++) {
      if (n % 2 === 1) { // white to move, wins in n plies
        if (!legal(0, wk, bk, p) || T[ix(0, wk, bk, p)] >= 0) continue;
        for (const [ty, k2, p2] of wMoves(wk, bk, p)) {
          if (ty === "q" || ty === "r") { if (n === 1 && promoResult(k2, bk, p2, ty)) { T[ix(0, wk, bk, p)] = 1; changed = true; break; } continue; }
          if (T[ix(1, k2, bk, p2)] === n - 1) { T[ix(0, wk, bk, p)] = n; changed = true; break; }
        }
      } else { // black to move, lost in n plies: every reply loses, the slowest in n-1
        if (!legal(1, wk, bk, p) || T[ix(1, wk, bk, p)] >= 0) continue;
        const ms = bMoves(wk, bk, p); if (!ms.length) continue;
        let worst = -1, ok = true;
        for (const t of ms) { if (t === -2) { ok = false; break; } const d = T[ix(0, wk, t, p)]; if (d < 0) { ok = false; break; } worst = Math.max(worst, d); }
        if (ok && worst + 1 === n) { T[ix(1, wk, bk, p)] = n; changed = true; }
      }
    }
    if (!changed && n > 4) { // two quiet sweeps in a row (one per side) = done
      if (this_quiet) break; this_quiet = true;
    } else this_quiet = false;
  }
  return T;
}
let this_quiet = false;

// mirror a FEN so the pawn is White's (for positions with a black pawn)
const mirrorFen = (fen) => { const [b, stm, , , h, m] = fen.split(" "); const rows = b.split("/").reverse().map((r) => r.replace(/[a-z]/gi, (c) => c === c.toUpperCase() ? c.toLowerCase() : c.toUpperCase())); return `${rows.join("/")} ${stm === "w" ? "b" : "w"} - - ${h || 0} ${m || 1}`; };
const mirrorUci = (u) => u[0] + (9 - +u[1]) + u[2] + (9 - +u[3]) + (u[4] || "");

export const isKPK = (fen) => { const b = fen.split(" ")[0].replace(/[\d/]/g, ""); const s = b.split("").sort().join(""); return s === "KPk" || s === "Kkp"; };

// → { category, dtz, moves: [{ uci, san, category, dtz, zeroing, checkmate, stalemate }] } like the Lichess API
export function probeKPK(fen) {
  if (!isKPK(fen)) return null;
  const black = fen.split(" ")[0].includes("p");
  const f = black ? mirrorFen(fen) : fen;
  const c = new Chess(f); buildKPK();
  let wk, bk, p;
  for (const r of c.board()) for (const x of r) if (x) { const s = sq(x.square); if (x.type === "k") (x.color === "w" ? (wk = s) : (bk = s)); else p = s; }
  const stm = c.turn() === "w" ? 0 : 1;
  const val = (st, a, b, q) => (st === 1 && b === -2) ? -1 : T[ix(st, a, b, q)];
  const real = new Chess(fen);
  const moves = [];
  for (const m of c.moves({ verbose: true })) {
    const uci = m.from + m.to + (m.promotion || "");
    let cat, dtz = null; // category from the OPPONENT's view after the move
    if (stm === 0) {
      if (m.promotion) { const win = (m.promotion === "q" || m.promotion === "r") && promoResult(m.piece === "k" ? sq(m.to) : wk, bk, sq(m.to), m.promotion); cat = win ? "loss" : "draw"; dtz = win ? -1 : null; }
      else { const d = val(1, m.piece === "k" ? sq(m.to) : wk, bk, m.piece === "p" ? sq(m.to) : p); cat = d >= 0 ? "loss" : "draw"; dtz = d >= 0 ? -(d + 1) : null; }
    } else {
      if (m.captured) { cat = "draw"; }
      else { const d = val(0, wk, sq(m.to), p); cat = d >= 0 ? "win" : "draw"; dtz = d >= 0 ? d + 1 : null; }
    }
    const t = new Chess(f); t.move(m);
    const ru = black ? mirrorUci(uci) : uci;
    const rm = new Chess(fen).move({ from: ru.slice(0, 2), to: ru.slice(2, 4), promotion: ru[4] });
    moves.push({ uci: ru, san: rm ? rm.san : m.san, category: cat, dtz, dtm: null, zeroing: m.piece === "p" || !!m.captured, checkmate: t.isCheckmate(), stalemate: t.isStalemate() });
  }
  const d0 = val(stm, wk, bk, p);
  const category = d0 >= 0 ? (stm === 0 ? "win" : "loss") : "draw";
  // the order the API uses: best for the mover first (fastest win / longest loss)
  const rank = { loss: 0, draw: 1, win: 2 };
  moves.sort((a, b) => rank[a.category] - rank[b.category] || (a.category === "loss" ? Math.abs(a.dtz) - Math.abs(b.dtz) : a.category === "win" ? Math.abs(b.dtz) - Math.abs(a.dtz) : 0));
  void real;
  return { category, dtz: d0 >= 0 ? d0 : null, dtm: null, checkmate: c.isCheckmate(), stalemate: c.isStalemate(), moves, local: true };
}
