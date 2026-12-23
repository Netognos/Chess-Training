// Why a piece is worth what it is worth: facts that can be seen on the board, for the square it stands on and for any other.
// facts(b, s) lists what is good and bad about the piece on s; compare(b, s, t) gives what it gains and gives up on t.
// The numbers come from the review (research/cu/square_map.py, piece_story.py); research/scripts/story_check.py checks every
// sentence made here with a second, independent program.
//   b = array of 64 letters (a1 = 0, h8 = 63), undefined = empty
const F = "abcdefgh", NAMES = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
const VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };
const DIAG = [[1, 1], [1, -1], [-1, 1], [-1, -1]], LINE = [[1, 0], [-1, 0], [0, 1], [0, -1]];
const DIRS = { n: [[1, 2], [2, 1], [-1, 2], [-2, 1], [1, -2], [2, -1], [-1, -2], [-2, -1]], b: DIAG, r: LINE, q: [...DIAG, ...LINE], k: [...DIAG, ...LINE] };
const sn = (i) => F[i & 7] + ((i >> 3) + 1), fl = (i) => i & 7;
const white = (x) => x === x.toUpperCase(), kind = (x) => x.toLowerCase();
const rk = (i, w) => (w ? (i >> 3) + 1 : 8 - (i >> 3));
const the = (b, i) => `the ${NAMES[kind(b[i])]} on ${sn(i)}`;
const and = (a) => (a.length > 1 ? `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}` : a[0] || "");
const all = (b, x) => { const o = []; for (let i = 0; i < 64; i++) if (b[i] === x) o.push(i); return o; };
const L = (w, x) => (w ? x.toUpperCase() : x);

export function attacks(b, s) {
  const w = white(b[s]), t = kind(b[s]), out = [];
  if (t === "p") { for (const df of [-1, 1]) { const f = fl(s) + df, r = (s >> 3) + (w ? 1 : -1); if (f >= 0 && f < 8 && r >= 0 && r < 8) out.push(r * 8 + f); } return out; }
  for (const [df, dr] of DIRS[t]) for (let f = fl(s) + df, r = (s >> 3) + dr; f >= 0 && f < 8 && r >= 0 && r < 8; f += df, r += dr) { out.push(r * 8 + f); if (b[r * 8 + f] || t === "n" || t === "k") break; }
  return out;
}
export const attackers = (b, t, w) => { const o = []; for (let i = 0; i < 64; i++) if (b[i] && white(b[i]) === w && i !== t && attacks(b, i).includes(t)) o.push(i); return o; };
export const put = (b, s, t) => { const x = b.slice(); x[t] = x[s]; x[s] = undefined; return x; };
export const passed = (b, p) => { const w = white(b[p]); return !all(b, L(!w, "p")).some((q) => Math.abs(fl(q) - fl(p)) <= 1 && rk(q, w) > rk(p, w)); };
// a pawn that no pawn protects and that is weak for good, or attacked more often than protected
export function target(b, p, w) {
  const d = attackers(b, p, !w);
  if (d.some((q) => kind(b[q]) === "p")) return false;
  const iso = !all(b, L(!w, "p")).some((q) => Math.abs(fl(q) - fl(p)) === 1);
  return (iso && fl(p) !== 0 && fl(p) !== 7) || attackers(b, p, w).length > d.length;
}
// the piece on s would be lost for less than it is worth (cap: what it took to get there)
const onLine = (p, k, s) => { const c = (x, y, z) => (fl(y) - fl(x)) * ((z >> 3) - (x >> 3)) === ((y >> 3) - (x >> 3)) * (fl(z) - fl(x)); return c(p, k, s) && fl(s) >= Math.min(fl(p), fl(k)) && fl(s) <= Math.max(fl(p), fl(k)) && s >> 3 >= Math.min(p >> 3, k >> 3) && s >> 3 <= Math.max(p >> 3, k >> 3); };
function lost(b, s, cap = 0) {
  const w = white(b[s]), a = attackers(b, s, !w).filter((q) => { const p = kind(b[q]) === "k" ? null : pinner(b, q); return p === null || p === s || attacks(b, p).includes(q) && onLine(p, b.indexOf(L(!w, "k")), s); });     // a pinned piece takes nothing beside its line
  if (!a.length) return null;
  const low = a.reduce((x, y) => (VAL[kind(b[y])] < VAL[kind(b[x])] ? y : x)), v = VAL[kind(b[s])];
  if (cap >= v) return null;
  if (VAL[kind(b[low])] < v) return kind(b[low]) === "k" && attackers(b, s, w).length ? null : low;
  return attackers(b, s, w).length ? null : low;
}
export function free(b, s) {
  const w = white(b[s]), out = [];
  for (const t of attacks(b, s)) {
    if (b[t] && (white(b[t]) === w || kind(b[t]) === "k")) continue;
    const x = put(b, s, t), k = x.indexOf(L(w, "k"));
    if (attackers(x, k, !w).length || lost(x, t, b[t] ? VAL[kind(b[t])] : 0) !== null) continue;
    out.push(t);
  }
  return out;
}
// the enemy piece that pins the one on s to its own king
export function pinner(b, s) {
  const w = white(b[s]), k = b.indexOf(L(w, "k"));
  if (k === s) return null;
  const x = b.slice(); x[s] = undefined;
  return attackers(x, k, !w).find((q) => !attacks(b, q).includes(k)) ?? null;
}

// [{k: key, w: weight, t: "it ..."}] what speaks for (good) and against (bad) the piece on s
export function facts(b, s) {
  const w = white(b[s]), t = kind(b[s]), foe = !w, a = attacks(b, s), good = [], bad = [];
  const G = (k, wt, txt) => good.push({ k, w: wt, t: txt }), X = (k, wt, txt) => bad.push({ k, w: wt, t: txt });
  const pawns = all(b, L(w, "p")), their = all(b, L(foe, "p")), queens = b.includes("q") || b.includes("Q"), f = fl(s);
  const home = rk(s, w) === 1 && ((t === "n" && (f === 1 || f === 6)) || (t === "b" && (f === 2 || f === 5)));
  if (home) X("home", 3.2, "it still stands on its first square");
  const by = lost(b, s), pin = pinner(b, s);
  if (by !== null && t !== "k") X("lost", 9, `${the(b, by)}${VAL[kind(b[by])] < VAL[t] && attackers(b, s, w).length ? ", which is worth less," : ""} can take it`);
  if (pin !== null) X("pin", 5, `it is pinned: behind it stands its own king, and ${the(b, pin)} looks at both`);
  const lean = pin === null && t !== "q" && t !== "k" ? behind(b, s) : null;
  if (lean) X("lean", 4.6, `if it moves, ${the(b, lean[0])} can take ${the(b, lean[1])} behind it`);
  if ((t === "n" || t === "b") && rk(s, w) >= 4 && rk(s, w) <= 6 && f >= 1 && f <= 6) {
    const pr = pawns.find((p) => attacks(b, p).includes(s));
    if (!their.some((p) => Math.abs(fl(p) - f) === 1 && rk(p, w) > rk(s, w))) G("post", pr !== undefined ? 5 : 3.5, `no pawn can chase it away${pr !== undefined ? `, and the pawn on ${sn(pr)} protects it` : ""}`);
  }
  if (t !== "k") {
    const push = their.map((p) => { const q = p + (w ? -8 : 8); return b[q] || !attacks({ ...b, [q]: b[p] }, q).includes(s) ? null : [p, q]; }).filter(Boolean)[0];
    if (push && by === null) X("chase", 2, `the pawn on ${sn(push[0])} can attack it by going to ${sn(push[1])}`);
  }
  const weak = a.filter((p) => b[p] === L(foe, "p") && target(b, p, w)).sort((x, y) => rk(y, foe) - rk(x, foe));
  for (const p of weak.slice(0, 2)) G(`weak${p}`, 4, `it attacks the pawn on ${sn(p)}, which no pawn protects`);
  if (t !== "k") {
    const hit = a.filter((q) => b[q] && white(b[q]) === foe && !"pk".includes(kind(b[q])) && (VAL[kind(b[q])] > VAL[t] || !attackers(b, q, foe).length)).sort((x, y) => VAL[kind(b[y])] - VAL[kind(b[x])]).slice(0, 3);
    if (hit.length > 1) G(`fork${hit[0]}`, 6, `it attacks ${and(hit.map((p) => the(b, p)))} at the same time`);
    else for (const p of hit) G(`hit${p}`, 4, `it attacks ${the(b, p)}${attackers(b, p, foe).length ? "" : ", which nothing protects"}`);
  }
  const stop = s + (w ? 8 : -8);
  if (b[stop] === L(foe, "p") && passed(b, stop) && rk(stop, foe) >= 3) G(`stop${stop}`, t === "r" || t === "q" ? 3 : 4.5, `it stops the passed pawn on ${sn(stop)}`);
  if (queens && t !== "k") {
    const k = b.indexOf(L(foe, "k")), ring = a.filter((q) => Math.abs(fl(q) - fl(k)) <= 1 && Math.abs((q >> 3) - (k >> 3)) <= 1 && q !== k);
    if (ring.length >= 2 || (ring.length && f !== 3 && ![3, 4].includes(fl(k)))) G("king", 3 + 0.3 * Math.min(3, ring.length), `it aims at ${and(ring.slice(0, 3).map(sn))}, next to the enemy king`);
  }
  if (t === "r") {
    const own = pawns.filter((p) => fl(p) === f), ahead = own.filter((p) => rk(p, w) > rk(s, w)), pas = ahead.find((p) => passed(b, p));
    if (rk(s, w) === 7 && their.some((p) => rk(p, w) >= 7)) G("7th", 4.5, "it is on the seventh rank, where pawns still stand on their first squares");
    if (pas !== undefined) G("behind", 4, `it stands behind its own passed pawn on ${sn(pas)}`);
    else if (!own.length) { const op = !their.some((p) => fl(p) === f); G(`file${f}`, op ? 4 : 3.5, `it has the ${op ? "open" : "half-open"} ${F[f]}-file${op ? " (no pawns on it)" : " (no own pawn on it)"}`); }
    else if (ahead.length) X("front", 2.5, `its own pawn on ${sn(ahead.reduce((x, y) => (rk(y, w) < rk(x, w) ? y : x)))} closes the file in front of it`);
  }
  if (t !== "k") {
    const n = free(b, s).length, many = { n: 6, b: 8, r: 9, q: 15 }[t], few = { n: 2, b: 3, r: 3, q: 5 }[t];
    if (n >= many) G("free", 2.5, `it has ${n} safe squares to go to`);
    if (n <= few) X("few", n ? 3 : 4, `it has ${n ? `only ${n} safe square${n > 1 ? "s" : ""}` : "no safe square"} to go to`);
    if (t === "b" || t === "q") {
      const own = a.filter((p) => b[p] === L(w, "p") && rk(p, w) > rk(s, w));
      if (t === "b" && own.length && n <= 5) X("block", 3.5, `its own pawn${own.length > 1 ? "s" : ""} on ${and(own.slice(0, 3).map(sn))} block${own.length > 1 ? "" : "s"} its diagonal${own.length > 1 ? "s" : ""}`);
    }
    if (t === "b") {
      const same = pawns.filter((p) => (fl(p) + (p >> 3) - f - (s >> 3)) % 2 === 0);
      if (same.length >= 5) X("colour", 2.5, `${same.length} of its own pawns stand on squares of its colour`);
    }
    guards(b, s, w, t, a, G);
    const need = a.filter((p) => b[p] && white(b[p]) === w && kind(b[p]) !== "k" && attackers(b, p, foe).length && attackers(b, p, w).length <= attackers(b, p, foe).length);
    if (need.length) { const p = need.reduce((x, y) => (VAL[kind(b[y])] > VAL[kind(b[x])] ? y : x)); G(`need${p}`, 2.5, `it protects ${the(b, p)}, which is attacked`); }
  }
  // it helps an own passed pawn over the line
  if (t !== "k") for (const p of pawns.filter((q) => rk(q, w) >= 6 && passed(b, q))) {
    const q = p + (w ? 8 : -8);
    if (a.includes(q) && fl(q) === fl(p)) { G(`help${p}`, 5.5, b[q] && white(b[q]) === foe ? `it attacks ${the(b, q)}, which stops the pawn on ${sn(p)}` : `it guards ${sn(q)}, the next square of the passed pawn on ${sn(p)}`); break; }
  }
  if (t === "n") {
    const c = [27, 28, 35, 36].filter((q) => a.includes(q));
    if (c.length >= 2) G("centre", 2, `it covers ${and(c.map(sn))} in the centre`);
    if ((f === 0 || f === 7 || s < 8 || s > 55) && a.length <= 4 && !home) X("edge", 3, `it stands on the edge of the board, where a knight covers only ${a.length} squares`);
  }
  if (t === "k") {
    const c = Math.max(Math.abs(f - 3.5), Math.abs((s >> 3) - 3.5));
    if (!queens && c <= 1.5) G("mid", 3, `it stands ${c < 1 ? "in" : "close to"} the centre, where a king belongs in the endgame`);
    for (const p of pawns.filter((q) => passed(b, q) && Math.max(Math.abs(fl(q) - f), Math.abs((q >> 3) - (s >> 3))) <= 1).slice(0, 1)) G(`own${p}`, 3.5, `it supports its own passed pawn on ${sn(p)}`);
    if (queens) {
      const cover = pawns.filter((p) => Math.abs(fl(p) - f) <= 1 && rk(p, w) > rk(s, w) && rk(p, w) - rk(s, w) <= 2).length;
      if (cover >= 2) G("cover", 3, `${cover} of its own pawns stand in front of it`);
      if (!cover) X("bare", 3.5, "no pawn of its own stands in front of it");
    }
  }
  const o = (x, y) => y.w - x.w;
  return { good: good.sort(o).filter((z, i, l) => !l.some((q) => q !== z && q.k.startsWith("help") && z.k.startsWith("hit") && q.t.includes(z.t.split(",")[0].replace(/^it /, "")))), bad: bad.sort(o) };
}

// a pawn: what makes it strong or weak
export function pawnFacts(b, s) {
  const w = white(b[s]), foe = !w, good = [], bad = [], f = fl(s), own = all(b, L(w, "p")), step = w ? 8 : -8, left = 8 - rk(s, w);
  const G = (k, t) => good.push({ k, w: 1, t }), X = (k, t) => bad.push({ k, w: 1, t });
  if (passed(b, s)) { G("passed", `it is a passed pawn, ${left} step${left === 1 ? "" : "s"} from promotion`); const z = b[s + step]; if (z) X("block", `${the(b, s + step)} stands in its way`); }
  const hit = attacks(b, s).filter((q) => b[q] && white(b[q]) === foe && kind(b[q]) !== "p" && kind(b[q]) !== "k"), hold = attacks(b, s).filter((q) => b[q] && white(b[q]) === w && kind(b[q]) !== "k" && attackers(b, q, foe).length);
  if (hit.length) G("hit", `it attacks ${and(hit.map((q) => the(b, q)))}`);
  if (hold.length) G("hold", `it protects ${and(hold.map((q) => the(b, q)))}, which is attacked`.replace(/ and (.*), which is attacked$/, " and $1, which are attacked"));
  const k = b.indexOf(L(w, "k")); if (Math.abs(fl(k) - f) <= 1 && rk(k, w) <= 2 && rk(s, w) > rk(k, w) && rk(s, w) <= 3 && (b.includes(L(foe, "q")) || b.includes(L(foe, "r")))) G("cover", "it stands in front of its own king");
  if ([3, 4].includes(f) && [4, 5].includes(rk(s, w))) G("centre", "it holds the centre");
  const mate = own.filter((q) => q !== s && attacks(b, q).includes(s)), next = own.some((q) => Math.abs(fl(q) - f) === 1), at = attackers(b, s, foe), by = attackers(b, s, w);
  if (mate.length) G("chain", `the pawn on ${sn(mate[0])} protects it`);
  if (at.length && !by.length) X("lost", `${the(b, at[0])} can take it for nothing`); else if (at.length > by.length) X("few", `it is attacked ${at.length} times and protected ${by.length === 1 ? "once" : `${by.length} times`}`);
  if (!next) X("alone", "no pawn on the files next to it can protect it");
  if (own.some((q) => q !== s && fl(q) === f)) X("double", "it is doubled: another own pawn stands on the same file");
  return { good, bad };
}

// the king: {s: safe | open | danger, or in the endgame active | passive, why: [...]}
// an own queen or rook behind the piece, on the line of a cheaper enemy piece: [attacker, the one behind] or null
function behind(b, s) {
  const w = white(b[s]);
  for (const q of attackers(b, s, !w).filter((p) => "brq".includes(kind(b[p])))) {
    const x = b.slice(); x[s] = undefined;
    const t = attacks(x, q).find((z) => !attacks(b, q).includes(z) && b[z] && white(b[z]) === w && "qr".includes(kind(b[z])) && (VAL[kind(b[z])] > VAL[kind(b[q])] || !attackers(x, z, w).length));
    if (t !== undefined) return [q, t];
  }
  return null;
}

export function kingState(b, s, mate = false, risk = 0) {
  const w = white(b[s]), foe = !w, ring = attacks(b, s), f = fl(s), why = [];
  const men = [...b.keys()].filter((p) => b[p] && white(b[p]) === foe && !"pk".includes(kind(b[p]))), hunters = men.filter((p) => attacks(b, p).some((q) => ring.includes(q) || q === s));
  const heavy = men.filter((p) => "rq".includes(kind(b[p]))).length, queen = b.includes(L(foe, "q")), check = attackers(b, s, foe);
  if (mate) return { s: "danger", n: 0, why: ["the engine sees a forced mate against it", ...(hunters.length ? [`${and(hunters.slice(0, 3).map((p) => the(b, p)))} aim${hunters.length === 1 ? "s" : ""} at it`] : [])] };
  if (!queen && men.length <= 3) {
    if (check.length) why.push(`${the(b, check[0])} gives check`);
    const c = Math.max(Math.abs(f - 3.5), Math.abs((s >> 3) - 3.5)), near = [...all(b, "p"), ...all(b, "P")].filter((p) => Math.max(Math.abs(fl(p) - f), Math.abs((p >> 3) - (s >> 3))) <= 2).length;
    if (c <= 1.5 || near >= 3 && rk(s, w) > 1) return { s: "active", why: [...why, c <= 1.5 ? "it stands in or near the centre, where a king belongs in the endgame" : `${near} pawns are within its reach`] };
    return { s: "passive", why: [...why, "in the endgame the king is a strong piece: bring it to the centre or to the pawns"] };
  }
  const cover = all(b, L(w, "p")).filter((p) => Math.abs(fl(p) - f) <= 1 && rk(p, w) > rk(s, w) && rk(p, w) - rk(s, w) <= 2).length;
  const bare = ring.filter((q) => attackers(b, q, foe).length && !attackers(b, q, w).some((p) => p !== s) && !(b[q] && white(b[q]) === w && false));
  const open = [f - 1, f, f + 1].filter((x) => x >= 0 && x < 8 && !all(b, L(w, "p")).some((p) => fl(p) === x) && men.some((p) => "rq".includes(kind(b[p])) && fl(p) === x));
  let n = hunters.length + bare.length * 0.8 + (cover === 0 ? 1.6 : cover === 1 ? 0.8 : 0) + open.length + (check.length ? 1.5 : 0) + (queen ? 0.5 : -0.5);
  if (check.length) why.push(`${the(b, check[0])} gives check`);
  if (hunters.length) why.push(`${and(hunters.slice(0, 3).map((p) => the(b, p)))} aim${hunters.length === 1 ? "s" : ""} at the squares around it`);
  if (bare.length) why.push(`only the king itself guards ${and(bare.slice(0, 3).map(sn))}`);
  if (open.length) why.push(`the ${F[open[0]]}-file is open towards it`);
  why.push(cover >= 2 ? `${cover} of its own pawns stand in front of it` : cover === 1 ? "only one of its own pawns stands in front of it" : "no pawn of its own stands in front of it");
  if (risk) { n = Math.max(n + 1, 2.6) + (risk > 0.33 ? 2.4 : 0); why.unshift(risk > 0.33 ? "many moves here run into mate" : "it can be attacked with a check at once, or a careless move runs into mate"); }
  const st = n >= 5 ? "danger" : n >= 2.6 ? "open" : "safe";
  return { s: st, n: Math.max(0, Math.min(10, Math.round(10 - 1.45 * n))), why: st === "safe" ? why.reverse() : why };
}

// what the piece prevents: the quiet half of its work, which is only seen when it is gone
function guards(b, s, w, t, a, G) {
  const foe = !w, own = b.indexOf(L(w, "k")), king = b.indexOf(L(foe, "k")), near = (p, q) => Math.max(Math.abs(fl(p) - fl(q)), Math.abs((p >> 3) - (q >> 3)));
  const alone = (q) => !attackers(b, q, w).some((p) => p !== s);
  // a square where an enemy knight would hit two big pieces
  let best = null;
  for (const n of all(b, L(foe, "n"))) for (const q of attacks(b, n)) {
    if (!a.includes(q) || (b[q] && white(b[q]) === foe) || !alone(q)) continue;
    const hit = attacks(put(b, n, q), q).filter((p) => p !== s && b[p] && white(b[p]) === w && "krq".includes(kind(b[p])));
    if (hit.length >= 2 && (!best || hit.includes(own))) best = { n, q, hit };
  }
  if (best) G(`forksq${best.q}`, 5, `it guards ${sn(best.q)}: without it the knight on ${sn(best.n)} could go there and attack ${and(best.hit.slice(0, 2).map((p) => (p === own ? "the king" : the(b, p))))} together`);
  // the way of an enemy passed pawn
  for (const p of all(b, L(foe, "p")).filter((q) => rk(q, foe) >= 5 && passed(b, q))) {
    const step = w ? -8 : 8, way = []; for (let q = p + step; q >= 0 && q < 64; q += step) way.push(q);
    const q = way.find((x) => a.includes(x) && !attackers(b, x, w).some((y) => y !== s));
    if (q !== undefined && !way.includes(s)) { G(`path${q}`, 4.5, `it is the only one that guards ${sn(q)}, on the way of the passed pawn on ${sn(p)}`); break; }
  }
  // the first rank in front of which its own pawns stand
  if ((t === "r" || t === "q") && rk(own, w) === 1 && rk(s, w) === 1 && (b.includes(L(foe, "r")) || b.includes(L(foe, "q")))) {
    const front = [-1, 0, 1].map((d) => (fl(own) + d >= 0 && fl(own) + d < 8 ? own + d + (w ? 8 : -8) : null)).filter((x) => x !== null);
    const mate = !all(b, L(w, "r")).concat(all(b, L(w, "q"))).some((p) => p !== s && rk(p, w) === 1);
    if (mate && front.every((q) => b[q] === L(w, "p"))) G("first", 4, "it guards the first rank, where its own king has no way out");
  }
  // squares next to the enemy king
  const out = attacks(b, king).filter((q) => !(b[q] && white(b[q]) === foe)), open = out.filter((q) => !attackers(b, q, w).length), mine = out.filter((q) => a.includes(q) && alone(q));
  const hunters = [...b.keys()].filter((p) => b[p] && white(b[p]) === w && !"pk".includes(kind(b[p])) && attacks(b, p).some((q) => out.includes(q)));
  if (mine.length && hunters.length >= 2 && open.length <= 2 && (b.includes(L(w, "q")) || b.includes(L(w, "r")))) G("flight", 4, `it takes ${and(mine.slice(0, 3).map(sn))} away from the enemy king, which has ${open.length ? `only ${open.length} free square${open.length > 1 ? "s" : ""}` : "no free square"} left`);
  // squares next to its own king that the other side already looks at
  const hot = attacks(b, own).filter((q) => q !== s && a.includes(q) && near(q, own) === 1 && !(b[q] && white(b[q]) === foe) && attackers(b, q, foe).some((p) => kind(b[p]) !== "k") && !attackers(b, q, w).some((p) => p !== s && p !== own));
  if (hot.length && b.includes(L(foe, "q"))) G(`shield${hot[0]}`, 3.8, `besides the king it is the only one that guards ${sn(hot[0])}, which ${the(b, attackers(b, hot[0], foe).filter((p) => kind(b[p]) !== "k").sort((x, y) => VAL[kind(b[y])] - VAL[kind(b[x])])[0])} attacks`);
}

// what changes when the piece on s stands on t: {up: [...], down: [...]}; texts read after "there"
export function compare(b, s, t) {
  const x = put(b, s, t), A = facts(b, s), B = facts(x, t), has = (l, k) => l.some((z) => z.k === k);
  const off = { free: "freedom of movement", centre: "its grip on the centre", king: "its aim at the enemy king", post: "a square where no pawn can chase it away", behind: "its place behind the passed pawn", "7th": "the seventh rank", mid: "its place near the centre", first: "its watch over the first rank", flight: "its grip on the squares around the enemy king", cover: "the pawns in front of it" };
  const gone = (z) => {
    if (off[z.k]) return `it loses ${off[z.k]}`;
    const q = +z.k.replace(/\D/g, "");
    if (z.k.startsWith("file")) return `it leaves the ${F[q]}-file`;
    if (z.k.startsWith("forksq")) return `it no longer guards ${sn(q)}, where a knight could attack two pieces`;
    if (z.k.startsWith("path") || z.k.startsWith("shield")) return `it no longer guards ${sn(q)}${z.k.startsWith("path") ? ", on the way of the passed pawn" : ", next to its own king"}`;
    if (q === t) return null;
    if (z.k.startsWith("fork")) return attacks(x, t).includes(q) ? "it attacks fewer pieces at once" : `it no longer attacks ${the(b, q)}`;
    return z.k.startsWith("help") ? `it no longer helps the pawn on ${sn(q)}` : z.k.startsWith("need") ? `it no longer protects ${the(b, q)}` : z.k.startsWith("stop") ? `it no longer stops the pawn on ${sn(q)}` : z.k.startsWith("own") ? `it no longer supports the pawn on ${sn(q)}` : `it no longer attacks ${the(b, q)}`;
  };
  const rid = { lost: "it can no longer be taken for nothing", lean: "it is off that line", pin: "it is out of the pin", chase: "no pawn can attack it with one step", few: "it has more squares to go to", block: "its own pawns no longer block it", front: "no own pawn stands in front of it", edge: "it leaves the edge of the board", home: "it comes into play", bare: "it has pawns in front of it" };
  const up = [...B.good.filter((z) => !has(A.good, z.k)), ...A.bad.filter((z) => rid[z.k] && !has(B.bad, z.k)).map((z) => ({ ...z, w: z.w - 0.5, t: rid[z.k] }))];
  const down = [...B.bad.filter((z) => !has(A.bad, z.k) || (z.k === "lost" && t !== s)), ...A.good.filter((z) => !has(B.good, z.k)).map((z) => ({ ...z, w: z.w - 0.5, t: gone(z) })).filter((z) => z.t)];
  const o = (p, q) => q.w - p.w;
  return { up: up.sort(o), down: down.sort(o), taken: has(B.bad, "lost") };
}
