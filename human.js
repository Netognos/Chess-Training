// What a mistake says about the player's level: could players of his rating find the better move, or punish the bad one?
// Pure functions, no engine and no network. The costs of every move come from the review (map.mv), the chance that a player of a
// given rating plays a move comes from a model of human play (humanworker.js). Missing numbers mean: no label, never a guess.
//   probs  = { key(fen, own, opp): { uci: p } }      levels = { white: { elo, assumed? }, black: {...} }      k = index in review.plies
// The label never changes the mark of a move; it stands next to it.
const LIM = { hard: .25, left: 1 / 3, found: .6, avoid: .7, normal: .25, top: .15, vn: .4, name: .25, even: 5, calm: .6, tempt: .4, strong: .35, up: .5 };
const TOP = 2000;
const wp = (cp) => 100 / (1 + Math.exp(-0.00368208 * cp));
const cpOf = (e) => e.cp ?? ((e.mate || (e.wp ?? 0) - 50) > 0 ? 1500 : -1500);
const isBad = (p) => p?.cls === "mistake" || p?.cls === "blunder";
const other = (c) => (c === "w" ? "b" : "w"), full = (c) => (c === "w" ? "white" : "black"), Name = (c) => (c === "w" ? "White" : "Black");
const elo = (levels, c) => Math.round(levels[full(c)].elo);
// the model takes any rating from 600 to 2600, here in steps of 50; TOP stands for "a strong club player" in the second question
export const level = (e) => Math.min(2600, Math.max(600, Math.round(e / 50) * 50));
export const key = (fen, own, opp) => `${fen}|${level(own)}|${level(opp)}|m3`;

// { "e2e4": cost in tenths of a pawn } (200 = mate); null when the squares have not arrived
function costs(map) {
  if (!map?.mv) return null;
  const o = {};
  for (const f in map.mv) for (const t of map.mv[f]) o[f + t[0]] = t[1];
  return o;
}
const share = (pr, C, ok) => { let s = 0; for (const u in pr) { const c = C[u.slice(0, 4)]; if (c !== undefined && ok(c)) s += pr[u]; } return s; };
const next = (review, k) => (k + 1 < review.plies.length ? review.plies[k + 1] : null);
const nextMap = (review, k) => (next(review, k) || { map: review.end_map }).map;

// ---------- what has to be predicted
export function need(review) {
  const out = [];
  review.plies.forEach((p, k) => {
    if (!isBad(p)) return;
    const D = costs(nextMap(review, k));
    out.push({ k, fen: p.fen, who: "own" });
    if (!D || Object.keys(D).length) out.push({ k, fen: p.fen_after, who: "reply" });
  });
  return out;
}
// second round, only for "normal": would a stronger player find it? For the text (2000) and for training (200 above the player)
export const needMore = (labels, review) => Object.keys(labels).filter((k) => labels[k].key === "normal")
  .flatMap((k) => ["strong", "up"].map((who) => ({ k: +k, fen: review.plies[k].fen, who })));
const ratings = (x, levels) => {
  const c = x.fen.split(" ")[1], me = elo(levels, c);
  return (x.who === "strong" ? [TOP, TOP] : x.who === "up" ? [me + 200, me + 200] : [me, elo(levels, other(c))]).map(level);
};
// the list for the worker, without doubles and without what is already known: [[fen, own, opp], ...]
export function items(list, levels, probs = {}) {
  const seen = new Map();
  for (const x of list) { const it = [x.fen, ...ratings(x, levels)], q = key(...it); if (!probs[q]) seen.set(q, it); }
  return [...seen.values()];
}

const pieceOn = (fen, sq) => {
  const row = (fen.split(" ")[0].split("/")[8 - sq[1]] || "").replace(/\d/g, (n) => " ".repeat(+n)), x = (row["abcdefgh".indexOf(sq[0])] || " ").toLowerCase();
  return { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" }[x] || null;
};

// short notation of a move, good enough for a sentence (two pieces that can go to the same square are not told apart)
const san = (fen, u) => {
  const m = pieceOn(fen, u.slice(0, 2)), to = u.slice(2, 4), x = pieceOn(fen, to) || (m === "pawn" && u[0] !== u[2]) ? "x" : "";
  if (m === "king" && Math.abs(u.charCodeAt(0) - u.charCodeAt(2)) > 1) return u[2] > "e" ? "O-O" : "O-O-O";
  return m === "pawn" ? `${x ? `${u[0]}x` : ""}${to}${u[4] ? `=${u[4].toUpperCase()}` : ""}` : `${{ knight: "N", bishop: "B", rook: "R", queen: "Q", king: "K" }[m]}${x}${to}`;
};

// ---------- the labels. F: finds a good move; V: avoids this mistake; H: the opponent punishes it; left: what it costs after the usual replies
function label(review, k, probs, levels) {
  const p = review.plies[k], nx = next(review, k), c = p.color, sg = c === "w" ? 1 : -1, own = elo(levels, c), opp = elo(levels, other(c));
  const C = costs(p.map), pr = probs[key(p.fen, own, opp)];
  if (!C || !pr || !p.eval || p.loss == null) return null;
  const base = sg * cpOf(p.eval), W = wp(base), good = (x) => x <= 3 || W - wp(base - 10 * x) <= 4;
  const F = share(pr, C, good), V = share(pr, C, (x) => W - wp(base - 10 * x) <= p.loss / 2);
  const at = (q) => { const d = probs[q]; return d ? share(d, C, good) : null; };
  const seen = Object.keys(pr).filter((u) => C[u.slice(0, 4)] !== undefined && good(C[u.slice(0, 4)])).sort((x, y) => pr[y] - pr[x])[0];      // the good move that they play most
  let H = null, left = null, punished = null, calm = 0, tempt = null;
  const D = costs(nextMap(review, k));
  if (nx && !D) return null;                                             // the squares after the move are still on their way: "hard" cannot be ruled out
  if (D && Object.keys(D).length && p.eval_after) {
    const rep = probs[key(p.fen_after, opp, own)];
    if (!rep) return null;
    const aft = sg * cpOf(p.eval_after), keeps = (x) => W - wp(aft + 10 * x) >= (W - wp(aft)) / 2;
    let tot = 0, ex = 0;
    for (const u in rep) { const x = D[u.slice(0, 4)]; if (x !== undefined) { tot += rep[u]; ex += rep[u] * wp(aft + 10 * x); } }
    H = share(rep, D, keeps); left = tot ? W - ex / tot : null;
    calm = share(rep, D, (x) => W - wp(aft + 10 * x) <= LIM.even);          // replies after which he stands no worse than before
    const a = nx?.alternatives?.[0]?.uci, top = Object.keys(rep).sort((x, y) => rep[y] - rep[x])[0], man = pieceOn(p.fen_after, top.slice(0, 2));
    if (a && top !== a && top.slice(2, 4) === a.slice(2, 4) && pieceOn(p.fen_after, a.slice(2, 4)) && rep[top] >= LIM.tempt && !keeps(D[top.slice(0, 4)] ?? 0)) tempt = man;
    const x = nx ? D[nx.uci.slice(0, 4)] : undefined;
    if (x !== undefined) punished = keeps(x);
  }
  const alt0 = p.alternatives?.[0], ply = p.ply ?? k;
  const m = p.eval_after?.mate, mated = m && Math.abs(m) === 1 && m * sg < 0;             // mate in one is never "hard to punish"
  // a move that lets a win slip is about finding the win, not about the answer; a move that loses a lot at once is about avoiding it
  const after = p.eval_after ? sg * cpOf(p.eval_after) : 0, chance = p.mark === "missed" || base >= 250 && after > -150, quick = m && m * sg < 0 && Math.abs(m) <= 3;
  const homely = alt0 && /^[NB]/.test(alt0.san) && ply < 30 && /[18]$/.test((alt0.uci || "").slice(0, 2));      // bringing out a knight or bishop is no hidden move
  const plain = homely || alt0 && /x/.test(alt0.san) && ply < 24 || ply < 12;                       // a capture in the opening, or a book position: nobody "often misses" it
  // a small man that simply takes a bigger one is no hidden move, whatever the model says
  const VAL = { pawn: 1, knight: 3, bishop: 3, rook: 5, queen: 9, king: 99 }, easy = (fen, u) => u && pieceOn(fen, u.slice(2, 4)) && VAL[pieceOn(fen, u.slice(2, 4))] >= VAL[pieceOn(fen, u.slice(0, 2))];
  const real = after <= -50 || base - after >= 200;                                         // there is something to punish
  const hard = real && !easy(p.fen_after, nx?.alternatives?.[0]?.uci) && !chance && H !== null && left !== null && !mated && H <= LIM.hard && left <= LIM.left * p.loss;
  const alt = alt0, ans = nx?.alternatives?.[0]?.san || (p.lines || []).find((l) => l.kind === "refutation")?.moves?.find((x, i) => i || x.uci !== p.uci)?.san;
  return {
    key: hard ? "hard" : F >= LIM.found || V >= LIM.avoid ? "find" : !quick && !plain && !easy(p.fen, alt0?.uci) && F <= (own >= 1850 ? LIM.top : LIM.normal) && V <= (base - after >= 250 ? .25 : LIM.vn) ? "normal" : null,
    F, V, seen: seen && san(p.fen, seen), H, left, calm: after >= base - 400 ? calm : 0, tempt, loss: p.loss, better: alt?.san || null, bestP: alt ? pr[alt.uci] ?? null : null, reply: ans || null, punished,
    strong: at(key(p.fen, TOP, TOP)), up: at(key(p.fen, own + 200, own + 200)), rated: { color: c, own, opp },
  };
}
// key null = judged, but the numbers do not decide; no entry = not judged (yet)
export function labels(review, probs, levels) {
  const o = {};
  review.plies.forEach((p, k) => { const l = isBad(p) && label(review, k, probs, levels); if (l) o[k] = l; });
  return o;
}

// ---------- the words
const around = (e) => { const r = level(e); return r <= 600 ? "rated 600 or lower" : r >= 2600 ? "rated 2600+" : `around ${r}`; };
const rough = (p) => { const n = Math.round(p * 10); return n < 1 ? "fewer than 1 in 10" : n > 9 ? "almost all" : `about ${n} in 10`; };
const same = (a, b) => a.replace(/[+#]/g, "") === b.replace(/[+#]/g, "");
const cap = (s) => s[0].toUpperCase() + s.slice(1);
export const chip = (l, mine = true) => (!l?.key ? "" : { find: mine ? "You could find this" : "Findable", normal: "Normal to miss", hard: "Hard to punish" }[l.key]);

// side (optional) = the colour of the reader, only for "you" or "yours"
export function sentence(l, review, k, levels, voice = "club", side = null) {
  if (!l?.key) return "";
  const p = review.plies[k], c = p.color, r = around(elo(levels, c)), adv = voice === "advanced", beg = voice === "beginner", X = l.better;
  if (l.key === "find") {
    if (l.F >= LIM.found) {
      const who = adv ? `${cap(rough(l.F))} players ${r}` : `Most players ${r}`, name = X && l.bestP >= LIM.name ? X : l.seen, plus = X && name && !same(name, X) && !beg ? ` (${X} is stronger still)` : "";      // the coach names the best move: both have to be in one sentence
      return beg ? `${who} see a good move here${name ? `: ${name}` : ""}.` : `${who} find a good move here${name ? `, such as ${name}${plus}` : ""}.`;
    }
    const who = adv ? `${rough(l.V)} players ${r}` : `most players ${r}`, hid = X && l.F <= LIM.normal;
    return hid ? `${X} is hard to see, but ${who} ${beg ? "do not play" : "avoid"} ${p.san}.` : `${cap(who)} ${beg ? "do not play" : "avoid"} ${p.san}.`;
  }
  if (l.key === "normal") {
    const x = X || "a good move here";
    if (l.strong !== null && l.strong < LIM.strong) return beg ? `Hard to see: even strong players often miss ${x}.` : k % 4 > 1 && !adv ? `${x} is not easy to find: many strong club players miss it too.` : `Hard to see: even strong club players often miss ${x}${adv ? `; ${rough(l.strong)} find a good move` : ""}.`;
    return adv ? `Hard to see: ${rough(X ? l.bestP ?? l.F : l.F)} players ${r} find ${x}.` : `Hard to see: few players ${r} find ${x}.`;
  }
  const o = around(elo(levels, other(c))), nx = next(review, k), a = l.reply;
  const calm = l.calm >= LIM.calm && !l.tempt && !l.punished && voice === "club";
  let t = adv ? `${a ? `The punishment is ${a}: ` : ""}${a ? rough(l.H) : cap(rough(l.H))} opponents ${o} find it.` : `${a ? `The punishment is ${a}, but most` : "Most"} opponents ${o} ${a ? (l.tempt ? `take with the ${l.tempt}` : beg ? "do not see it" : "miss it") : "miss the best answer"}${calm ? ", so it often goes unpunished" : ""}.`;
  if (l.punished) {
    const same = !a || nx.san === a, who = side && side[0] === c ? "Yours" : "You";
    t += !side ? (same ? " In the game it was found." : ` ${nx.san} punished it too.`) : same ? ` ${who} found it.` : ` ${who} played ${nx.san}.`;
  }
  return t;
}

// one line for the first card, and the moves behind each part
export function overview(labels, review, side) {
  const g = { find: [], normal: [], hard: [], open: [], unknown: [] }, s = side[0];
  review.plies.forEach((p, k) => { if (isBad(p) && p.color === s) g[labels[k] ? labels[k].key || "open" : "unknown"].push(k); });
  const n = Object.values(g).reduce((a, x) => a + x.length, 0);
  const words = { find: "you could find", normal: "normal to miss", hard: "hard to punish", open: "that could go either way", unknown: "without an estimate" };
  const only = { find: "was one you could find", normal: "was normal to miss", hard: "was hard to punish", open: "has no clear answer", unknown: "has no estimate" };
  const parts = Object.keys(words).filter((x) => g[x].length).map((x) => ({ key: x, moves: g[x], text: n === 1 ? only[x] : `${g[x].length} ${words[x]}` }));
  const lead = n === 1 ? "Your only mistake" : `Your ${n} mistakes:`;
  const text = n === g.unknown.length ? "" : `${lead} ${parts.map((x) => x.text).join(", ")}.`;
  return { n, parts, text, lead };
}
// over several games: silent below 10 own mistakes with a label
export const across = (games, n, find) => (n < 10 || !find ? "" : `In your last ${games} games you could find ${find} of ${n} mistakes. Start with those.`);

// two lines for a tap on the chip
export function explain(l, levels) {
  if (!l) return [];
  const { color: c } = l.rated, me = levels[full(c)], op = levels[full(other(c))], one = (x, w) => `${w} ${Math.round(x.elo)}${x.assumed ? " (assumed)" : ""}`;
  const first = {
    find: "It is a mistake that most players of this level do not make: they find a good move, or at least avoid this one.",
    normal: "Few players of this level find the good move, and most go wrong in a similar way. It is still a mistake.",
    hard: "It is a real mistake, but most opponents of this level do not find a reply that punishes it. The better move stays better.",
  }[l.key] || "The numbers do not decide here: it is neither easy nor hard for this level.";
  return [first, `Level used: ${one(me, Name(c))}, ${one(op, Name(other(c)))} (Lichess rapid). An estimate from a model of human play.`];
}

// ---------- training. item: { key, F, up, loss, seen: games with the same pattern, fails, due }: a copy in the order to train, with
// group 1 to 4, task "move" or "refute" (find the punishment, from the other side) and later: true for what can wait
export function trainOrder(list) {
  const grade = (x) => {
    const task = x.key === "hard" && !(x.F >= LIM.found) ? "refute" : "move";
    const wait = x.key === "normal" && !(x.up >= LIM.up || x.seen >= 3);
    const group = x.fails >= 2 || x.key === "find" ? 1 : task === "refute" ? 4 : x.key === "normal" ? 3 : 2;
    return { ...x, group, task, later: wait && group !== 1 && x.due == null };
  };
  const day = (a, b) => (a.due == null || b.due == null ? (a.due == null) - (b.due == null) : a.due < b.due ? -1 : a.due > b.due ? 1 : 0);
  return list.map(grade).sort((a, b) => a.later - b.later || day(a, b) || a.group - b.group || (b.loss || 0) - (a.loss || 0));
}
