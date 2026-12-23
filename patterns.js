// The pattern behind a mistake: which trick or habit it was, how it worked on this board, and how to see it next time.
// The same rules as research/cu/patterns.py (names and advice are shared; tests/test_patterns_js.py compares both on real games).
//   find({ fen, played, best, bestLine, ref })  SAN moves; bestLine: moves from fen, ref: moves after the move that was played
//   -> { k: key, how: "allowed" | "missed", text } or null
import { Chess } from "./vendor/chess.js";
import { attacks, attackers, put, passed, free, pinner, target } from "./piece_story.js";

export const NAMES = {
  backrank: ["Back rank", "A king behind its own unmoved pawns has no way out: count who guards the first rank before a rook or queen leaves it, or give the king a square with h3 or h6."],
  net: ["Mating net", "When the king has few squares, look at every check first, also the ones that give something up."],
  hunt: ["Open king", "Against a king without pawns in front of it, checks come first: each one gains a move for the next piece."],
  fork: ["Double attack", "Look for one move that attacks two things: loose pieces, the king and the queen are the usual targets."],
  skewer: ["Skewer", "Two pieces on one line, the big one in front: when it steps away, the one behind it falls."],
  pin: ["Pin", "A pinned piece does not really guard anything: do not count it as a defender."],
  pinmove: ["Moving a pinned piece", "Before you move a piece, look behind it: when an enemy bishop, rook or queen lines up with something more valuable, moving it opens the line."],
  discovered: ["Discovered attack", "When a piece stands in front of a bishop, rook or queen, ask what opens when it moves away."],
  guard: ["Removing the guard", "Ask what each enemy piece protects; take or chase that piece, and what it protected falls."],
  overload: ["Overloaded guard", "One piece with two jobs can do only one of them: make it choose."],
  trapped: ["Trapped piece", "Before a piece goes deep into the enemy camp, find its way back; when an enemy piece has no way back, attack it."],
  guardleft: ["The guard walked away", "Before you move a piece, ask what it was protecting."],
  enprise: ["Moved to a square under attack", "Before you let go of a piece, look at every enemy piece and pawn that can reach that square."],
  loose: ["Loose piece", "Pieces that nothing protects are the first targets: check yours and the opponent's after every move."],
  count: ["Count the captures", "Count attackers and guards of the square, and what each of them is worth, before you leave it as it is."],
  promote: ["The pawn gets through", "A passed pawn close to promotion is worth more than a piece: calculate its run first."],
  square: ["The square of the pawn", "Draw a square from the pawn to its promotion rank: a king that can step into it catches the pawn, a king outside does not."],
  opposition: ["The opposition", "With one square between the kings, the side that does not have to move is better off."],
  tradepawn: ["Trade into a pawn ending", "Pawn endings cannot be repaired: count them out to the end before the last pieces come off."],
  tworook: ["Two pieces for a rook", "In the opening and middlegame two active minor pieces are usually stronger than a rook and a pawn."],
  tension: ["Tension between pawns", "When two pawns can take each other, ask at every move what happens if you take, and what happens if the other side does."],
  castle: ["King stuck in the centre", "Keep castling possible until the king is safe; a check that makes the king move costs more than a pawn."],
  protect: ["Protect what is attacked", "Before your own plan, check what the last move of the opponent attacks."],
  weakpawn: ["Weak pawn", "A pawn that no pawn can protect ties a piece to it: attack it, and avoid having one."],
  develop: ["Centre and development", "In the opening every move should bring out a piece, fight for the centre or make the king safe."],
  ending: ["Count out the pawn ending", "In a pawn ending calculate to the end: one step decides."],
  chase: ["The opponent gains time", "After choosing a move, ask what the other side can attack next: a move that attacks something gives your opponent a free move."],
  gain: ["Attack with gain of time", "Between two good moves, choose the one that attacks something: the other side has to answer it."],
  check: ["A check you did not count on", "Before you move, look at every check the opponent has in reply, also the silly-looking ones: a check always has to be answered."],
  passer: ["Passed pawn", "A passed pawn must be pushed or stopped: ask at every trade who gets one."],
  trade: ["The wrong trade", "Before you trade, picture the board without those pieces: who has the better pieces, pawns and king then?"],
  further: ["Look one move further", "Follow the captures until nobody can take any more, and only then judge the position."],
  tempo: ["Losing time to an attack", "Do not put a piece where a cheaper one can hit it: the opponent makes a useful move and yours has to move again."],
};
const PN = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" }, W = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 }, VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
const F = "abcdefgh", sn = (i) => F[i & 7] + ((i >> 3) + 1), I = (s) => (+s[1] - 1) * 8 + F.indexOf(s[0]), fl = (i) => i & 7, rw = (i) => i >> 3;
const isW = (x) => x === x.toUpperCase(), K = (x) => x.toLowerCase(), rk = (i, w) => (w ? rw(i) + 1 : 8 - rw(i)), L = (w, x) => (w ? x.toUpperCase() : x);
const dist = (a, b) => Math.max(Math.abs(fl(a) - fl(b)), Math.abs(rw(a) - rw(b)));
const the = (b, i) => (K(b[i]) === "k" ? "the king" : `the ${PN[K(b[i])]} on ${sn(i)}`);
function boardOf(c) { const b = Array(64); for (const row of c.board()) for (const q of row) if (q) b[I(q.square)] = q.color === "w" ? q.type.toUpperCase() : q.type; return b; }
function between(a, z) {
  const df = Math.sign(fl(z) - fl(a)), dr = Math.sign(rw(z) - rw(a)), x = Math.abs(fl(z) - fl(a)), y = Math.abs(rw(z) - rw(a)), o = [];
  if (a === z || (x && y && x !== y)) return o;
  for (let i = a + df + 8 * dr; i !== z; i += df + 8 * dr) o.push(i);
  return o;
}
const men = (b, w) => { const o = []; for (let i = 0; i < 64; i++) if (b[i] && isW(b[i]) === w) o.push(i); return o; };
const balance = (b, w) => b.reduce((s, x) => s + (x ? (isW(x) === w ? 1 : -1) * VAL[K(x)] : 0), 0);
// {b: boards, m: moves} along a line of SAN or UCI moves; stops at the first one that cannot be played
function walk(fen, line, n = 13) {
  const c = new Chess(fen), bs = [boardOf(c)], ms = [], chk = [c.inCheck()];
  for (const u of line.slice(0, n)) {
    let m = null;
    try { m = /^[a-h][1-8][a-h][1-8][nbrq]?$/.test(u) ? c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }) : c.move(u); } catch { m = null; }
    if (!m) break;
    ms.push({ from: I(m.from), to: I(m.to), san: m.san, w: m.color === "w", p: m.piece, cap: m.captured || null, promo: m.promotion || null, mate: m.san.endsWith("#"), check: /[+#]$/.test(m.san), flags: m.flags });
    bs.push(boardOf(c)); chk.push(c.inCheck());
  }
  return { bs, ms, chk, c };
}
// what the line wins for side w once the captures are over (research/cu/material.outcome)
function netOf(r, w, n = 11, plies = 10) {
  let bs = r.bs.slice(0, n + 1), ms = r.ms.slice(0, n);
  const base = balance(bs[0], w), quiet = [];
  for (let i = 0; i < bs.length; i++) {
    if (r.chk[i] || (i < ms.length && ms[i].cap)) continue;
    if (i === ms.length && i > 0 && ms[i - 1].cap && attackers(bs[i], ms[i - 1].to, !ms[i - 1].w).length) continue;
    quiet.push(i);
  }
  if (!quiet.length) quiet.push(bs.length - 1);
  let end = quiet.find((i) => i >= Math.min(plies, bs.length - 1));
  if (end === undefined || end > plies + 6) { const c = quiet.filter((i) => i <= plies + 6); end = c.length ? c[c.length - 1] : quiet[quiet.length - 1]; }
  const at = (i) => balance(bs[i], w) - base, e = at(end);
  return e > 0 ? Math.min(e, at(quiet[quiet.length - 1]), at(bs.length - 1)) : e;
}
// what side w wins by starting to capture on s
export function see(b0, s, w) {
  const b = b0.slice(), gains = []; let side = w, t = b[s] && K(b[s]);
  if (!t) return 0;
  for (;;) {
    let a = null;
    for (const q of attackers(b, s, side)) { if (K(b[q]) === "k" && attackers(b, s, !side).length) continue; if (a === null || W[K(b[q])] < W[K(b[a])]) a = q; }
    if (a === null) break;
    gains.push(W[t] === 100 ? 0 : W[t]); t = K(b[a]); b[s] = L(side, t); b[a] = undefined; side = !side;
  }
  return gains.reduceRight((v, g) => Math.max(0, g - v), 0);
}
const pinRay = (b, d) => { const p = pinner(b, d); if (p === null) return null; const k = b.indexOf(L(isW(b[d]), "k")); return { p, ray: [...between(k, p), p] }; };
const mated = (b, k, w) => attacks(b, k).filter((s) => !(b[s] && isW(b[s]) === w));

// the first pattern that really wins something for the side that starts the line: [key, sentence, index of the move] or null
function detect(r, who, moved = null, before = null) {
  const { bs, ms } = r, foe = !who, n = Math.min(ms.length, 11);
  if (!n || ms[0].w !== who) return null;
  const net = netOf(r, who), last = bs[n], lm = ms[n - 1];
  if (lm.mate && lm.w === who) {
    const k = last.indexOf(L(foe, "k")), own = attacks(last, k).filter((s) => last[s] === L(foe, "p") && rk(s, foe) === 2);
    if (rk(k, foe) === 1 && rk(lm.to, foe) === 1 && "rq".includes(K(last[lm.to])) && own.length >= 2) { const pw = own.sort((a, b) => a - b).map(sn); return ["backrank", `${lm.san} is mate: the pawns on ${pw.slice(0, -1).join(", ")} and ${pw[pw.length - 1]} leave the king no way out`, n - 1]; }
    const out = mated(last, k, foe);
    return ["net", `${lm.san} is mate: the king on ${sn(k)} ${out.length >= 1 && out.length <= 3 ? `cannot go to ${out.map(sn).join(" or ")}, ${["", "which is", "both", "all"][out.length]} covered` : "has no square left"}`, n - 1];
  }
  for (let k = 0; k < Math.min(n, moved ? 3 : 5); k += 2) {
    const b = bs[k], x = bs[k + 1], m = ms[k], t = m.to, pt = K(x[t]), got = new Map();
    for (let i = n - 1; i > k; i--) if (i <= k + 5 && ms[i].w === who && ms[i].cap) got.set(ms[i].to, i);
    if (m.promo) return ["promote", `${m.san}: the pawn is through`, k];
    if (net < 1) break;
    if (see(x, t, foe) <= 0) {
      const hit = attacks(x, t).filter((s) => x[s] && isW(x[s]) === foe && (K(x[s]) === "k" || W[K(x[s])] > W[pt] || !attackers(x, s, foe).length));
      const big = hit.filter((s) => K(x[s]) !== "p" || hit.length > 2).sort((p, q) => W[K(x[q])] - W[K(x[p])] || p - q);
      if (big.length >= 2 && big.some((s) => got.has(s)) && !(k === 0 && moved && t === moved.to && m.cap)) return ["fork", `${m.san} attacks ${the(x, big[0])} and ${the(x, big[1])} at the same time`, k];
    }
    if ("brq".includes(pt) && k + 2 < n) {
      const f = ms[k + 1], z = ms[k + 2];
      if (z.from === t && K(b[f.from] || "p") !== "p" && attacks(x, t).includes(f.from) && z.cap && between(t, z.to).includes(f.from) && x[z.to] && isW(x[z.to]) === foe && W[K(x[f.from])] >= W[K(x[z.to])]) return ["skewer", `${m.san} hits ${the(x, f.from)}; when it steps aside, ${the(x, z.to)} behind it falls`, k];
    }
    for (const s of men(b, who)) {
      if (s === m.from || !"brq".includes(K(b[s])) || s === t) continue;
      if (!x[s]) continue; const was = attacks(b, s), nw = attacks(x, s).filter((q) => !was.includes(q) && x[q] && isW(x[q]) === foe && K(x[q]) !== "p" && (K(x[q]) === "k" || got.has(q))).sort((p, q) => p - q);
      if (nw.length && (K(x[nw[0]]) !== "k" || got.size)) return ["discovered", `${m.san} opens the line of ${the(x, s)}, which now hits ${the(x, nw[0])}`, k];
    }
    if (m.cap) {
      const guards = attackers(b, t, foe), tied = guards.map((d) => { const z = K(b[d]) === "k" ? null : pinRay(b, d); return z && !z.ray.includes(t) ? z.p : null; });
      if (guards.length && tied.every((p) => p !== null)) return ["pin", `${the(b, guards[0])} is pinned to its king by ${the(b, tied[0])}, so it cannot take back on ${sn(t)}`, k];
      if (b[t] && K(b[t]) !== "p") { const z = pinRay(b, t); if (z) return ["pin", `${the(b, t)} is pinned to its king by ${the(b, z.p)} and cannot get away`, k]; }
      if (k + 2 < n && ms[k + 2].cap && b[t]) {
        const y = ms[k + 2].to;
        if (y !== t && b[y] && isW(b[y]) === foe && attacks(b, t).includes(y) && attackers(b, y, foe).length === 1 && K(b[y]) !== "k" && x[y] === bs[k + 2][y]) return ["guard", `${m.san} takes ${the(b, t)}, the only guard of ${the(b, y)}`, k];
      }
    }
    if (k + 2 < n && (m.cap || m.check) && ms[k + 1].to === t) {
      const d = ms[k + 1].from, y = ms[k + 2].to;
      if (y !== t && ms[k + 2].cap && K(x[d]) !== "k" && x[y] && isW(x[y]) === foe && attacks(x, d).includes(y) && attackers(x, y, foe).length === 1 && !attacks(bs[k + 2], t).includes(y)) return ["overload", `${the(x, d)} guards ${sn(t)} and ${the(x, y)}; after ${m.san} it cannot do both`, k];
    }
    if (!m.cap) for (const s of got.keys()) if (x[s] && isW(x[s]) === foe && W[K(x[s])] >= 3 && K(x[s]) !== "k" && attacks(x, t).includes(s) && !attacks(b, m.from).includes(s) && !free(x, s).length) return ["trapped", `${m.san} attacks ${the(x, s)}, which has no safe square to go to`, k];
    if (m.cap && k === 0 && b[t] && see(b, t, who) >= 1) {
      const v = the(b, t), by = the(b, m.from);
      if (moved && moved.to === t && before && before[t] && W[K(before[t])] >= W[K(b[t])]) continue;      // one half of a trade
      if (moved && moved.to === t && K(b[t]) !== "p") return ["enprise", `${v} went to a square where ${by} can take it${attackers(b, t, foe).length ? "" : ", and nothing protects it there"}`, k];
      if (moved && before && before[t] === b[t] && attacks(before, moved.from).includes(t) && !attacks(b, moved.to).includes(t) && see(before, t, who) < 1) return ["guardleft", `${the(before, moved.from)} protected ${v}; without it ${by} can take`, k];
      const a = attackers(b, t, who).length, d = attackers(b, t, foe).length, times = (q) => (q < 3 ? ["", "once", "twice"][q] : `${q} times`);
      if (!d) return ["loose", `nothing protects ${v}, and ${by} attacks it`, k];
      if (W[K(b[m.from])] < W[K(b[t])]) return ["count", `${v} is protected, but ${by} is worth less: the trade costs material`, k];
      if (a > d) return ["count", `${v} is attacked ${times(a)} and protected ${times(d)}`, k];
    }
  }
  const ch = ms.slice(0, 8).filter((m, i) => i % 2 === 0 && m.check).map((m) => m.san);
  if (ch.length >= 3 && bs[0].includes(L(who, "q"))) return ["hunt", `one check follows the other (${ch.slice(0, 3).join(", ")})`, 0];
  return null;
}

const pure = (b) => !b.some((x) => x && !"kp".includes(K(x)));
const outside = (b, p, w, turn) => { const q = (w ? 56 : 0) + fl(p), n = Math.min(5, 8 - rk(p, w)); return dist(b.indexOf(L(!w, "k")), q) - (turn !== w ? 1 : 0) > n && !between(p, q).some((i) => b[i]) && !b[q]; };
function ending(q, b, a, x, m, bm, ref, us) {
  const turn = !us;
  if (!pure(b)) {
    const y = ref.bs[1], r0 = ref.ms[0];
    if (m.cap && (pure(a) || (y && r0 && pure(y) && r0.to === m.to)) && !pure(x)) return ["tradepawn", `after ${m.san}${pure(a) ? "" : ` ${r0.san}`} only kings and pawns are left, and that ending is worse than the one before`, 0];
    return null;
  }
  for (const p of men(a, !us).filter((s) => K(a[s]) === "p")) if (passed(a, p) && outside(a, p, !us, turn) && x[p] === a[p] && !outside(x, p, !us, turn)) return ["square", `the king can no longer catch the pawn on ${sn(p)}; after ${bm.san} it still could`, 0];
  for (const p of men(b, us).filter((s) => K(b[s]) === "p")) if (x[p] === b[p] && a[p] === b[p] && passed(b, p) && outside(x, p, us, turn) && !outside(a, p, us, turn)) return ["square", `after ${bm.san} the enemy king could not catch the pawn on ${sn(p)}; now it can`, 0];
  const opp = (z) => { const g = z.indexOf("K"), h = z.indexOf("k"); return dist(g, h) === 2 && (fl(g) === fl(h) || rw(g) === rw(h)); };
  if (bm.p === "k" && opp(x) && !opp(a)) return ["opposition", `${bm.san} puts the kings on ${sn(x.indexOf("K"))} and ${sn(x.indexOf("k"))} with one square between them and the other side to move`, 0];
  return null;
}
function twoForRook(full, us) {
  if (full.ms.length < 4) return null;
  const a = full.bs[0], z = full.bs[4], n = (b, w, t) => men(b, w).filter((s) => t.includes(K(b[s]))).length, d = (w, t) => n(a, w, t) - n(z, w, t);
  if (d(us, "nb") !== 2 || d(!us, "nb") !== 0 || d(us, "r") !== 0 || d(!us, "r") !== 1 || d(us, "q") !== d(!us, "q")) return null;
  const p = d(!us, "p") - d(us, "p");
  return ["tworook", `two minor pieces go for a rook${p === 1 ? " and a pawn" : p > 1 ? ` and ${p} pawns` : ""}`, 0];
}
// no trick: what the board says about the quiet move
function quiet(q, b, a, x, m, bm, ref, best, us, net) {
  const S = L(us, "k"), cr = q.fen.split(" ")[2], mine = us ? /[KQ]/ : /[kq]/, r0 = ref.ms[0], big = (z, s, by) => z[s] && isW(z[s]) !== isW(z[by]) && !"pk".includes(K(z[s])) && (W[K(z[s])] > W[K(z[by])] || !attackers(z, s, isW(z[s])).length);
  const forced = ref.ms.slice(0, 3).some((y) => y.w === us && y.p === "k" && !/[kq]/.test(y.flags));
  if (mine.test(cr) && b.some((s) => s && K(s) === "q") && ((bm.p === "k" && /[kq]/.test(bm.flags)) || (m.p === "k" && !/[kq]/.test(m.flags)) || (r0 && r0.check && forced))) return ["castle", bm.p === "k" && /[kq]/.test(bm.flags) ? `${bm.san} would have brought the king to safety` : `the king on ${sn(b.indexOf(S))} loses the right to castle`];
  // the answer attacks something first: that is what had to be seen
  const y0 = ref.bs[1], hit = r0 && !r0.cap ? attacks(y0, r0.to).find((s) => big(y0, s, r0.to) && !attacks(a, r0.from).includes(s)) : undefined;
  const bal = ref.bs.map((z) => balance(z, !us));
  // an enemy passed pawn that starts to run
  const run = ref.ms.filter((y) => y.w !== us && y.p === "p" && (y.promo || !y.cap)), last = run[run.length - 1];
  const passer = last && (last.promo || (run.filter((y) => fl(y.to) === fl(last.to)).length >= 2 && rk(last.to, !us) >= 6 && passed(ref.bs[ref.ms.indexOf(last) + 1], last.to))) ? ["passer", `the pawn on the ${F[fl(last.from)]}-file starts to run (${run.filter((y) => fl(y.to) === fl(last.to)).map((y) => y.san).slice(0, 3).join(", ")})`] : null;
  // a trade of equal pieces after which the other side is better off
  const trade = m.cap && r0 && r0.cap && r0.to === m.to && m.cap !== "p" && Math.abs(W[m.cap] - W[m.p]) <= 1 ? ["trade", `${m.san} ${r0.san} trades ${m.p === m.cap ? `${PN[m.p]}s` : `the ${PN[m.p]} for the ${PN[m.cap]}`}, and what is left is better for the other side`] : null;
  if (net >= 1) {
    // the capture after which the material is gone for good
    const c = ref.ms.map((y, i) => [y, i]).find(([y, i]) => y.w !== us && y.cap && bal.slice(i + 1).every((z) => z >= bal[0] + 1)), then = c ? `${c[0].san} takes the ${PN[c[0].cap]} on ${sn(c[0].to)}` : "";
    if (hit !== undefined && !free(y0, hit).length) return ["trapped", `${r0.san} attacks ${the(y0, hit)}, which has no safe square to go to`];
    if (r0 && r0.check && !r0.cap) return ["check", `${r0.san} comes with check${c && c[1] ? `, and later ${then}` : ""}`];
    if (hit !== undefined) return [hit === m.to ? "tempo" : "chase", `${r0.san} attacks ${the(y0, hit)}${hit === m.to ? ", which has only just come there" : " and wins time"}${c ? `; later ${then}` : ""}`];
    if (passer || trade) return passer || trade;
    if (c && c[1] > 3) return ["further", ""]; // a capture far down the line is not what the player had to see
    return ["further", c ? `${c[1] ? `after ${ref.ms.slice(0, Math.min(c[1], 2)).map((y) => y.san).join(" ")}${c[1] > 2 ? " and the moves that follow" : ""}, ` : ""}${then}` : ""];
  }
  const hang = men(b, us).filter((s) => K(b[s]) !== "k" && see(b, s, !us) >= 1 && a[s] === b[s] && see(a, s, !us) >= 1).find((s) => bm.from === s || (x[s] === b[s] && see(x, s, !us) < 1));
  if (hang !== undefined) return ["protect", `${the(b, hang)} was attacked, and ${m.san} did nothing about it`];
  if (hit !== undefined) return [hit === m.to ? "tempo" : "chase", `${r0.san} attacks ${the(y0, hit)}${hit === m.to ? ", which has only just come there" : " and wins time"}`];
  if (passer && !pure(b)) return passer;
  if (trade) return trade;
  if (pure(b)) return ["ending", ""];
  const weak = (z, i) => attacks(z, i).find((s) => z[s] && K(z[s]) === "p" && isW(z[s]) !== isW(z[i]) && target(z, s, isW(z[i])));
  if (r0 && !r0.cap) { const s = weak(ref.bs[1], r0.to); if (s !== undefined && !attacks(a, r0.from).includes(s)) return ["weakpawn", `${r0.san} attacks the pawn on ${sn(s)}, which no pawn protects`]; }
  if (!bm.cap) { const h = attacks(x, bm.to).find((s) => big(x, s, bm.to) && !attacks(b, bm.from).includes(s)); if (h !== undefined) return ["gain", `${bm.san} attacks ${the(x, h)}`];
    const s = weak(x, bm.to); if (s !== undefined && !attacks(b, bm.from).includes(s)) return ["weakpawn", `${bm.san} attacks the pawn on ${sn(s)}, which no pawn protects`]; }
  if (+q.fen.split(" ")[5] <= 14 && (("nb".includes(bm.p) && rk(bm.from, us) === 1) || (bm.p === "p" && [27, 28, 35, 36].includes(bm.to))) && !("nb".includes(m.p) && rk(m.from, us) === 1)) return ["develop", bm.p === "p" ? `${bm.san} fights for the centre` : `${bm.san} brings out the ${PN[bm.p]}`];
  return null;
}
const toList = (x) => (Array.isArray(x) ? x : String(x || "").replace(/\d+\.+/g, " ").split(/\s+/).filter(Boolean));

export function find(q) {
  if (!q.best || !q.played) return null;
  const us = q.fen.split(" ")[1] === "w", full = walk(q.fen, [q.played, ...toList(q.ref)], 14), line = toList(q.bestLine).length ? toList(q.bestLine) : [q.best], best = walk(q.fen, line, 13);
  if (!full.ms.length || !best.ms.length || full.ms[0].san === best.ms[0].san) return null;
  const m = full.ms[0], bm = best.ms[0], b = full.bs[0], a = full.bs[1], x = best.bs[1];
  if (m.mate) return null;
  const cut = (r) => ({ bs: r.bs.slice(1), ms: r.ms.slice(1), chk: r.chk.slice(1) }), ref = cut(full), after = cut(best);
  const SHOCK = ["net", "backrank", "promote", "hunt"], got = [];
  const e = ending(q, b, a, x, m, bm, ref, us); if (e) got.push(["allowed", e]);
  const t = twoForRook(full, us); if (t) got.push(["allowed", t]);
  let miss = detect(best, us), allow = ref.ms.length ? detect(ref, !us, m, b) : null;
  const lose = ref.ms.length ? netOf(ref, !us, 10) : 0, keep = after.ms.length ? netOf(after, !us, 10) : 0;
  if (miss && !SHOCK.includes(miss[0]) && netOf(best, us) - Math.max(0, netOf(full, us)) < 1) miss = null;
  if (allow && !SHOCK.includes(allow[0]) && lose - Math.max(0, keep) < 1) allow = null;
  const one = [["allowed", allow], ["missed", miss]];
  got.push(...(q.missedFirst || (miss && SHOCK.includes(miss[0]) && !(allow && SHOCK.includes(allow[0]))) ? one.reverse() : one).filter((z) => z[1]));
  // the moved piece stood in a line: the enemy bishop, rook or queen now takes what was behind it (…Nxd5?? Bxd8)
  const r0 = ref.ms[0];
  if (r0 && r0.cap && "brq".includes(r0.p) && m.to !== r0.to && W[r0.cap] > W[m.p] && between(r0.from, r0.to).includes(m.from) && (W[r0.cap] > W[r0.p] || !attackers(a, r0.to, us).length)) got.unshift(["allowed", ["pinmove", `the ${PN[m.p]} on ${sn(m.from)} stood between the ${PN[r0.p]} on ${sn(r0.from)} and ${the(b, r0.to)}; after ${m.san}, ${r0.san} takes it`, 0]]);
  // you take something "free", but a check later in the line wins it back (the Elephant trap: Nxd5?? Nxd5 Bxd8 Bb4+)
  const chk = ref.ms.slice(1, 6).find((y) => y.w !== us && y.check && !y.mate);
  if (m.cap && chk && got.length && ["enprise", "count", "loose"].includes(got[0][1][0]) && lose >= 1) got[0] = ["allowed", ["check", `you win something with ${m.san}, but after ${ref.ms.slice(0, ref.ms.indexOf(chk)).map((y) => y.san).join(" ")} the check ${chk.san} wins it back with interest`, 0]];
  if (!got.length && bm.p === "p" && bm.cap === "p" && ref.ms[0] && ref.ms[0].cap === "p" && ref.ms[0].p === "p" && ref.ms[0].from === bm.to) got.push(["missed", ["tension", `the pawns on ${sn(bm.from)} and ${sn(bm.to)} could take each other; ${m.san} leaves the choice to the other side, which takes first`, 0]]);
  let how, k, text;
  if (got.length) { const at = got[0][1][2]; how = got[0][0]; [k, text] = got[0][1]; if (at && !["net", "backrank"].includes(k)) text = `${how === "missed" ? `after ${bm.san}` : "a move later"}, ${text}`; }
  else { const z = quiet(q, b, a, x, m, bm, ref, best, us, lose - Math.max(0, keep)); if (!z) return null; [k, text] = z; how = ["gain", "castle", "develop"].includes(k) ? "missed" : "allowed"; }
  if (text && !/^(?:[a-h](?:[1-8]|x)|[NBRQKO])/.test(text)) text = text[0].toUpperCase() + text.slice(1);
  return { k, how, text: text ? text + "." : "" };
}

// the pattern in the solution of a puzzle (the side to move wins something), or null
export function inSolution(fen, line) { const r = walk(fen, toList(line), 13); const z = r.ms.length ? detect(r, r.ms[0].w) : null; return z ? z[0] : null; }
