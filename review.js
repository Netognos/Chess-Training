// Coach review: shows a game reviewed by research/scripts/review_game.py move by move.
// "Next" plays a move first; then the text explains it, on the position it leads to. Arrows: green = what was better,
// orange = what the opponent threatens now, blue = what the player who just moved wants next (reason and goal in the card).
// st.k = number of moves played: P[st.k - 1] is the move being explained, P[st.k] the next one. Where the middlegame and the
// endgame start, a card gives the big lines for both sides. Tapping a piece shows what it is worth here and on every other
// square. Every line (better move, why the move fails, the threat) can be stepped through on the board.
//   mount(el, data, opts)   one review (also used by the self-contained .html files)
//   reviewPage(root)        the app page: reviews in reviews/index.json, or open a review file
import { Board } from "./board.js";
import { facts, compare } from "./piece_story.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CLS_TEXT = { best: "Best", good: "Good", inaccuracy: "Inaccuracy", mistake: "Mistake", blunder: "Blunder", book: "Theory" };
const LAYERS = [["best", "Better move"], ["threat", "Threat"], ["plan", "Plan (explained below)"], ["values", "Piece values"]];
const LINE_NAMES = { best: "Better move", refutation: "Why it fails", threat: "The threat", alt: "Alternative", tactic: "The tactic", end: "What would follow" };
const LINE_COLORS = { refutation: "#c0392b", threat: "#e67e22", tactic: "#8e44ad" };
const PHASES = { opening: "Opening", middlegame: "Middlegame", endgame: "Endgame" };
const PIECE = { n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
const NORMAL = { n: 3, b: 3, r: 5, q: 9 };
const FILES = "abcdefgh";
const SIDES = [["white", "White"], ["black", "Black"]];

function evalStr(e) {
  if (!e) return "";
  if (e.mate === 0) return "#";
  if (e.mate !== null && e.mate !== undefined) return e.mate > 0 ? `#${e.mate}` : `#-${-e.mate}`;
  return e.cp === null || e.cp === undefined ? "" : Math.abs(e.cp) < 5 ? "0.0" : (e.cp > 0 ? "+" : "") + (e.cp / 100).toFixed(1);
}

// ---------- what a piece is worth on every square (research/cu/square_map.py)
const STEPS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";       // -3.0 ... +3.0 in steps of 0.1
const idx = (sq) => (+sq[1] - 1) * 8 + FILES.indexOf(sq[0]);
const name = (i) => FILES[i % 8] + (Math.floor(i / 8) + 1);
function gainOn(map, sq, i) { const row = map?.m?.[sq]; return !row || row[i] === "." ? null : (STEPS.indexOf(row[i]) - 30) / 10; }
function pieces(fen) { const b = []; fen.split(" ")[0].split("/").forEach((row, r) => { let f = 0; for (const ch of row) { if (/\d/.test(ch)) f += +ch; else { b[(7 - r) * 8 + f] = ch; f++; } } }); return b; }
const RAYS = { n: [[1, 2], [2, 1], [-1, 2], [-2, 1], [1, -2], [2, -1], [-1, -2], [-2, -1]], b: [[1, 1], [1, -1], [-1, 1], [-1, -1]], r: [[1, 0], [-1, 0], [0, 1], [0, -1]] };
RAYS.q = RAYS.k = [...RAYS.b, ...RAYS.r];
// squares the piece can reach in up to three moves while everything else stands still: {square: path}; never over a square where it is lost
const byPawn = (b, i, me) => { const w = me === me.toUpperCase(), d = w ? 7 : -9, p = w ? "p" : "P", f = i % 8; return (f > 0 && b[i + d] === p) || (f < 7 && b[i + d + 2] === p); };
function reach(fen, map, sq) {
  const b = pieces(fen), from = idx(sq), t = b[from].toLowerCase(), slide = "brq".includes(t);
  const out = { [from]: [from] };
  let front = [from];
  for (let n = 0; n < 3; n++) {
    const next = [];
    for (const a of front) for (const [df, dr] of RAYS[t]) {
      let f = (a % 8) + df, r = Math.floor(a / 8) + dr;
      while (f >= 0 && f < 8 && r >= 0 && r < 8) {
        const i = r * 8 + f, g = gainOn(map, sq, i);
        if (b[i] && i !== from) break;
        if (g !== null && g > -0.8 && !(i in out)) { out[i] = [...out[a], i]; if (!byPawn(b, i, b[from])) next.push(i); }          // never on from a square where a pawn takes it
        if (!slide) break;
        f += df; r += dr;
      }
    }
    front = next;
  }
  delete out[from];
  return out;
}

export function mount(el, data, opts = {}) {
  const P = data.plies || [];
  const N = P.length;
  const H = data.headers || {};
  const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
  const st = { k: 0, line: null, j: 0, row: null, sel: null, at: null, layers: new Set(["best", "threat", "plan"]), orient: opts.orientation || data.orientation || "w", full: store.get("rvFull") === "1", puzzle: null, shown: false };
  if (store.get("rvValues") === "1") st.layers.add("values");
  const CV0 = data.coach_view || null;
  const LV_NAMES = { beginner: "Beginner (under 1200)", club: "Club (1200–1800)", advanced: "Advanced (1800+)" };
  const mySide = st.orient === "b" ? "black" : "white";
  st.level = store.get("rvLevel") || CV0?.default_level?.[mySide] || "club";
  let CV = CV0 ? (CV0.levels?.[st.level] || CV0) : null;
  let MOM = CV?.moments || [];
  const setLevel = (lv) => { st.level = lv; CV = CV0.levels?.[lv] || CV0; MOM = CV.moments || []; store.set("rvLevel", lv); };
  // index of the first position of a phase (older review files counted from 1)
  const phaseAt = (ph) => { const v = data.phase_start?.[ph]; return v === null || v === undefined ? null : (data.version || 0) >= 5 ? v : v - 1; };
  const BRIEF = Object.fromEntries((data.briefing || []).map((c) => [c.ply, c]));
  const mapNow = () => (st.line ? null : P[st.k] ? P[st.k].map : data.end_map);
  const fenNow = () => P[st.k]?.fen || data.end_fen || P[N - 1]?.fen_after;
  const sideName = (sd) => H[sd === "white" ? "White" : "Black"] || (sd === "white" ? "White" : "Black");
  el.classList.add("rv");
  el.innerHTML = `
    <div class="rv-head">
      <div class="rv-players"><b>${esc(H.White || "White")}</b> – <b>${esc(H.Black || "Black")}</b> <span class="rv-res">${esc(data.result || H.Result || "")}</span></div>
      <div class="rv-meta">${esc([H.Event, H.Date].filter((x) => x && x !== "?" && !/\?\?/.test(x)).join(" · "))}</div>
      <div class="rv-sum" title="Accuracy: 100% means that every move was as good as the engine's">${SIDES.map(([c, n]) => { const s = data.summary?.[c] || {}; return `<span class="rv-side"><i class="rv-dot ${c}"></i>${n}: <b>${s.accuracy ?? "–"}%</b> accuracy · <span class="c-inaccuracy">${s.inaccuracies ?? 0} ?!</span> <span class="c-mistake">${s.mistakes ?? 0} ?</span> <span class="c-blunder">${s.blunders ?? 0} ??</span></span>`; }).join("")}</div>
    </div>
    <div class="rv-graph" title="Winning chances for White (click to jump)"></div>
    <div class="rv-main">
      <div class="rv-left">
        <div class="rv-boardwrap"><div class="rv-evalbar"><div class="rv-evalfill"></div><span class="rv-evaltxt"></span></div><div class="rv-board"></div></div>
        <div class="rv-ctrl">
          <button class="rv-b" data-a="first" title="Start (Home)">⏮</button><button class="rv-b" data-a="prev" title="Back (←)">◀</button>
          <button class="rv-b rv-next" data-a="next" title="Next (→)">▶</button><button class="rv-b" data-a="last" title="End (End)">⏭</button>
          <button class="rv-b" data-a="flip" title="Flip the board (f)">⇅</button>
        </div>
        <div class="rv-layers">${LAYERS.map(([k, l]) => `<label class="rv-chip"><input type="checkbox" data-layer="${k}" ${st.layers.has(k) ? "checked" : ""}> <span class="rv-sw rv-sw-${k}"></span>${l}</label>`).join("")}</div>
        <div class="rv-moves"></div>
      </div>
      <div class="rv-panel"></div>
    </div>`;
  const $ = (s) => el.querySelector(s);
  const board = new Board($(".rv-board"), { orientation: st.orient, interactive: false });
  const over = document.createElement("div");
  over.className = "rv-over";
  $(".rv-board").appendChild(over);

  // ---------- evaluation graph
  function graph() {
    const W = 600, Hh = 90;
    const pts = [N ? P[0].eval : null, ...P.map((p) => p.eval_after)].map((e, i) => [i, e ? e.wp : 50]);
    const x = (i) => (i / Math.max(1, pts.length - 1)) * W, y = (w) => Hh - (w / 100) * Hh;
    const area = `M0,${Hh} ` + pts.map(([i, w]) => `L${x(i).toFixed(1)},${y(w).toFixed(1)}`).join(" ") + ` L${W},${Hh} Z`;
    const marks = P.map((p, i) => ["mistake", "blunder", "inaccuracy"].includes(p.cls) ? `<circle cx="${x(i + 1).toFixed(1)}" cy="${y(p.eval_after?.wp ?? 50).toFixed(1)}" r="3.2" class="g-${p.cls}"/>` : "").join("");
    const ph = ["middlegame", "endgame"].map((k) => { const i = phaseAt(k); return i === null ? "" : `<line x1="${x(i)}" x2="${x(i)}" y1="0" y2="${Hh}" class="g-phase"/><text x="${x(i) + 3}" y="11" class="g-ptxt">${k}</text>`; }).join("");
    $(".rv-graph").innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none"><rect width="${W}" height="${Hh}" class="g-bg"/><path d="${area}" class="g-area"/><line x1="0" x2="${W}" y1="${Hh / 2}" y2="${Hh / 2}" class="g-mid"/>${ph}${marks}<line class="g-cur" x1="0" x2="0" y1="0" y2="${Hh}"/></svg>`;
    $(".rv-graph svg").addEventListener("click", (e) => { const r = e.currentTarget.getBoundingClientRect(); go(Math.round(((e.clientX - r.left) / r.width) * N)); });
  }
  function graphCursor() { const c = el.querySelector(".g-cur"); if (c) { const xx = (st.k / Math.max(1, N)) * 600; c.setAttribute("x1", xx); c.setAttribute("x2", xx); } }

  // ---------- move list
  function moves() {
    let h = "";
    P.forEach((p, i) => {
      const ph = ["middlegame", "endgame"].find((x) => phaseAt(x) === i);
      if (ph) h += `<span class="rv-phase">${PHASES[ph]}</span>`;
      if (p.color === "w" || i === 0 || ph) h += `<span class="rv-num">${p.num.replace("...", "…")}</span>`;
      const missed = p.mark === "missed";
      h += `<button class="rv-mv c-${missed ? "inaccuracy" : p.cls}" data-k="${i}" title="${missed ? "Missed chance" : esc(CLS_TEXT[p.cls])}${p.loss ? ` (−${p.loss}%)` : ""}">${esc(p.san)}${missed ? "<sup>○</sup>" : p.symbol ? `<sup>${p.symbol}</sup>` : ""}</button>`;
    });
    h += `<span class="rv-result">${esc(data.result || "")}</span>`;
    $(".rv-moves").innerHTML = h;
    $(".rv-moves").onclick = (e) => { const b = e.target.closest(".rv-mv"); if (b) go(+b.dataset.k + 1); };
  }

  // ---------- board for the current state
  function evalBar(e) {
    const w = e ? e.wp : 50;
    $(".rv-evalfill").style.height = `${w}%`;
    $(".rv-evaltxt").textContent = evalStr(e);
    $(".rv-evalbar").classList.toggle("flip", st.orient === "b");
  }
  function overlay() {
    const map = mapNow(), sq = st.sel, b = map ? pieces(fenNow()) : [];
    let h = "";
    if (map && !(st.puzzle && !st.shown)) for (let v = 0; v < 64; v++) {
      const i = st.orient === "w" ? (7 - Math.floor(v / 8)) * 8 + (v % 8) : Math.floor(v / 8) * 8 + (7 - (v % 8));
      let cls = "", txt = "";
      if (sq) {
        const g = gainOn(map, sq, i), val = map.v?.[sq];
        if (name(i) === sq) { cls = "here"; txt = val === undefined ? "" : val.toFixed(1); }
        else if (g !== null) {
          cls = g >= 0.6 ? "up2" : g >= 0.2 ? "up1" : g > -0.3 ? "eq" : g > -1 ? "dn1" : "dn2";
          txt = val === undefined ? (g > 0 ? "+" : g < 0 ? "−" : "") + Math.abs(g).toFixed(1) : Math.max(0, val + g).toFixed(1);
          if (st.at === i) cls += " at";
        }
      } else if (st.layers.has("values") && b[i]) {
        const val = map.v?.[name(i)], n = NORMAL[b[i].toLowerCase()];
        if (val !== undefined && n) { cls = "val " + (val >= n * 1.08 ? "hi" : val <= n * 0.92 ? "lo" : ""); txt = val.toFixed(1); }
      }
      h += `<span class="${cls}">${txt === "" ? "" : `<b>${txt}</b>`}</span>`;
    }
    over.innerHTML = h;
  }
  function draw() {
    if (st.line) {
      const L = st.line, mv = L.moves;
      const cur = st.j ? mv[st.j - 1] : null, nx = mv[st.j];
      board.setFen(cur ? cur.fen : L.start, { last: cur ? [cur.uci.slice(0, 2), cur.uci.slice(2, 4)] : null });
      board.setArrows([...(cur?.arrows || []), ...(nx ? [{ from: nx.uci.slice(0, 2), to: nx.uci.slice(2, 4), color: LINE_COLORS[L.kind] || "#15781B", opacity: 0.85 }] : [])]);
      board.setMarks(null); overlay();
      return;
    }
    const done = P[st.k - 1], now = P[st.k];
    board.setFen(fenNow(), { last: done ? [done.uci.slice(0, 2), done.uci.slice(2, 4)] : null });
    evalBar(done ? done.eval_after : now?.eval);
    overlay();
    if (st.puzzle && !st.shown) { board.setArrows([]); board.setMarks(null); return; }
    if (st.sel) {                                  // one piece: the way to its best square
      const w = st.at === null ? null : reach(fenNow(), mapNow(), st.sel)[st.at], b = st.at === null ? bestSquares()[0] : w ? { path: w } : null;
      board.setArrows(b ? b.path.slice(1).map((t, n) => ({ from: name(b.path[n]), to: name(t), color: "#1f6fd1", opacity: 0.85 })) : []);
      board.setMarks(null);
      return;
    }
    if (st.row) {                                  // one line of the briefing
      board.setArrows((st.row.arrows || []).map(([a, b]) => ({ from: a, to: b, color: "#1f6fd1", opacity: 0.85 })));
      board.setMarks(st.row.marks?.length ? Object.fromEntries(st.row.marks.map((s) => [s, "hl"])) : null);
      return;
    }
    const arrows = [];
    if (done && st.layers.has("best")) arrows.push(...(done.arrows || []).filter((a) => a.layer === "best"));
    if (now && st.layers.has("threat")) arrows.push(...(now.arrows || []).filter((a) => a.layer === "threat").map((a) => ({ ...a, dash: true })));
    if (done?.plan_now && st.layers.has("plan") && !BRIEF[st.k]) for (const x of done.plan_now.steps) arrows.push(...x.arrows);
    board.setArrows(arrows);
    board.setMarks(null);
  }

  // ---------- one piece: its worth here and elsewhere
  function bestSquares() {
    const map = mapNow(), b = pieces(fenNow()), s = idx(st.sel), least = { r: 0.3, q: 0.5 }[b[s].toLowerCase()] || 0.2;   // smaller steps mean nothing
    return Object.entries(reach(fenNow(), map, st.sel)).map(([i, path]) => ({ i: +i, path, g: gainOn(map, st.sel, +i) })).filter((x) => x.g >= least && !compare(b, s, x.i).taken && compare(b, s, x.i).up.length)
      .sort((a, b) => b.g - a.g || a.path.length - b.path.length).slice(0, 3);
  }
  const f1 = (x) => Math.max(0, x).toFixed(1), signed = (g) => (g > 0 ? "+" : "−") + Math.abs(g).toFixed(1);
  const sentence = (l) => { const x = l.join("; "); return x ? x[0].toUpperCase() + x.slice(1) + "." : ""; };
  // the way of the piece now on sq through the whole game: [{k: position, sq, v: worth}]
  function career(sq) {
    const out = [], add = (k, q) => { const v = (P[k] ? P[k].map : data.end_map)?.v?.[q]; if (v !== undefined) out.push({ k, sq: q, v }); };
    const castle = { e1g1: ["h1", "f1"], e1c1: ["a1", "d1"], e8g8: ["h8", "f8"], e8c8: ["a8", "d8"] };
    const rook = (p) => (/^O-O/.test(p.san) ? castle[p.uci] : null);
    let q = sq;
    for (let k = st.k; k > 0; k--) {
      const p = P[k - 1], r = rook(p);
      if (p.uci.slice(2, 4) === q) { if (p.uci.length > 4) break; q = p.uci.slice(0, 2); } else if (r && r[1] === q) q = r[0];
      add(k - 1, q);
    }
    out.reverse(); add(st.k, sq); q = sq;
    for (let k = st.k; k < N; k++) {
      const p = P[k], r = rook(p);
      if (p.uci.slice(0, 2) === q) q = p.uci.slice(2, 4); else if (p.uci.slice(2, 4) === q) break; else if (r && r[0] === q) q = r[1];
      add(k + 1, q);
    }
    return out;
  }
  const after = (k) => (k ? `after ${esc(P[k - 1].num.replace("...", "…"))} ${esc(P[k - 1].san)}` : "at the start");
  function careerPart(sq) {
    const c = career(sq);
    if (c.length < 6) return "";
    const lo = c.reduce((x, y) => (y.v < x.v ? y : x)), hi = c.reduce((x, y) => (y.v > x.v ? y : x)), top = Math.max(hi.v, 1), X = (p) => ((p.k - c[0].k) / Math.max(1, c[c.length - 1].k - c[0].k)) * 296 + 2, Y = (v) => 40 - (v / top) * 36;
    const now = c.find((p) => p.k === st.k), jump = (p) => `<button class="rv-link" data-at="${p.sq}" data-to="${p.k}">${p.v.toFixed(1)} ${after(p.k)}</button>`;
    return `<p class="rv-text"><b>Through the game.</b> ${hi.v - lo.v < 0.3 ? "Its worth hardly changed." : `Most: ${jump(hi)}. Least: ${jump(lo)}.`}</p>
      <svg class="rv-career" viewBox="0 0 300 44" preserveAspectRatio="none" role="img" aria-label="Its worth through the game"><polyline points="${c.map((p) => `${X(p).toFixed(1)},${Y(p.v).toFixed(1)}`).join(" ")}"/>${now ? `<line x1="${X(now)}" x2="${X(now)}" y1="0" y2="44"/>` : ""}</svg>`;
  }
  // why it is worth that much here, with what was measured (map.f: what one enemy man costs it)
  const openFiles = (b) => [0, 1, 2, 3, 4, 5, 6, 7].filter((f) => ![1, 2, 3, 4, 5, 6].some((r) => b[r * 8 + f]?.toLowerCase() === "p")).length;
  function pieceCard() {
    const map = mapNow(), b = pieces(fenNow());
    if (!st.sel || !map?.m?.[st.sel]) return "";
    const s = idx(st.sel), t = b[s].toLowerCase(), v = map.v?.[st.sel], n = NORMAL[t], best = bestSquares(), F = facts(b, s);
    const num = (g) => (v === undefined ? signed(g) : f1(v + g)), P1 = PIECE[t], loss = map.f?.[st.sel] || [];
    // the fair comparison: the same piece on the other squares of this position (a rook may be worth 6 everywhere)
    const other = [...map.m[st.sel]].map((_, i) => i).filter((i) => !b[i] && i !== s).map((i) => ({ i, g: gainOn(map, st.sel, i) })).filter((x) => x.g !== null), safe = other.filter((x) => x.g > -0.5 * n).map((x) => x.g).sort((x, y) => x - y);
    const avg = v === undefined || safe.length < 6 ? null : Math.max(0, v + safe[safe.length >> 1]), gap = avg === null ? 0 : v - avg, step = { r: 0.5, q: 0.8 }[t] || 0.4;
    const level = v === undefined ? 0 : avg === null ? (v >= n * 1.08 ? 1 : v <= n * 0.92 ? -1 : 0) : gap >= step ? 1 : gap <= -step ? -1 : 0;
    const head = v === undefined ? (t === "k" ? "The numbers show how much better or worse (in pawns) the position gets with the king there." : "This piece is pinned: the numbers show what it gains or loses on the squares it can still use.")
      : `${avg === null ? `A normal ${P1} is worth ${n}. This one is worth ${level > 0 ? "more" : level < 0 ? "less" : "about that"}` : `On an average square of this position ${t === "q" ? "the queen" : `such a ${P1}`} would be worth ${avg.toFixed(1)} (${n} in the textbook${avg - n >= 0.7 && t === "r" && openFiles(b) ? `; rooks count for more here: ${openFiles(b)} open file${openFiles(b) > 1 ? "s" : ""}` : avg - n >= 0.7 && t === "b" && b.filter((x) => x && x.toLowerCase() === "p").length <= 10 ? "; bishops count for more here: few pawns stand in the way" : ""}): this one stands ${level > 0 ? "better than that" : level < 0 ? "worse than that" : "about average"}`}${v === 0 ? ": it does nothing at the moment, or it is lost" : ""}.${F.bad[0]?.k === "lost" ? ` <b>Careful: ${esc(F.bad[0].t)}.</b>` : ""}`;
    const good = F.good.slice(0, 3).map((x) => esc(x.t));
    if (level >= 0 && !good.length && (level > 0 || F.bad.length) && other.length) {                 // nothing special here: then the other squares are worse, and why
      const tally = {}; let hit = 0; for (const x of other.filter((y) => y.g <= -step)) { const c = compare(b, s, x.i), z = c.taken ? "taken" : c.down[0]?.k?.replace(/\d+/g, ""); if (z === "taken") hit++; else if (z && c.down[0].t) (tally[z] ||= { n: 0, t: c.down[0].t }).n++; }
      const top = Object.values(tally).sort((x, y) => y.n - x.n)[0], worseN = other.filter((y) => y.g <= -step).length;
      if (hit * 2 >= worseN || (hit && !top)) good.push("it has no special task now, but it is safe here, which most other squares are not"); else if (top) good.push(`it does no special work, but most other squares are worse: there ${esc(top.t)}`); else if (level > 0) good.push("it is safe here and in nobody's way; most other squares are worse"); else if (v !== undefined) good.push("it does no special work now, but no other square is clearly better either");
    }
    if (level < 0 && !F.bad.length && best.length) { const c = compare(b, s, best[0].i); if (c.up[0]) F.bad.push({ k: "miss", t: `other squares give it more to do: on ${name(best[0].i)} ${c.up[0].t}` }); }
    if (level < 0 && !F.bad.length && v < 0.55 * n) F.bad.push({ k: "miss", t: "it is in trouble: a short look by the engine says that it will be lost or traded badly from here" });
    const bad = F.bad.filter((x) => x.k !== "lost" || v === undefined).slice(0, 3).map((x) => esc(x.t));
    const men = loss.map(([q, d, k]) => `${k === "p" ? `the pawn on ${q} takes squares away from it` : `the ${NAME[b[idx(q)].toLowerCase()]} on ${q} stands in its way`} (without it: ${f1(v - d / 10)})`);
    const row = (i, g, path) => { const c = compare(b, s, i), w = (g > 0 ? c.up : c.down).slice(0, 2).map((x) => x.t), o = (g > 0 ? c.down : []).slice(0, 1).map((x) => x.t);
      return `<li><button class="rv-step${st.at === i ? " on" : ""}" data-at="${name(i)}"><b>${name(i)}: ${num(g)}</b> <span class="muted">(${signed(g)}${path && path.length > 2 ? `, via ${path.slice(1, -1).map(name).join(", ")}` : ""})</span>${w.length ? ` ${esc(w.join("; "))}` : g > 0 ? "" : ""}${o.length ? `<span class="muted">; but ${esc(o[0])}</span>` : ""}</button></li>`; };
    // worse squares: different reasons, and only one where it is simply taken
    const near = [...map.m[st.sel]].map((_, i) => i).filter((i) => !b[i] && i !== s && oneMove(b, s, i)).map((i) => ({ i, g: gainOn(map, st.sel, i) })).filter((x) => x.g !== null && x.g <= -0.3).sort((x, y) => x.g - y.g);
    const worse = []; const seen = new Set();
    for (const x of near) { const c = compare(b, s, x.i), k = c.taken ? "lost" : c.down[0]?.k; if (!k || seen.has(k)) continue; seen.add(k); worse.push(x); if (worse.length === 3) break; }
    const here = st.at !== null && gainOn(map, st.sel, st.at) !== null ? atPart(b, s, st.at, gainOn(map, st.sel, st.at), num) : "";
    const prev = st.k ? career(st.sel).find((p) => p.k === st.k - 1) : null, ch = prev && v !== undefined ? Math.round((v - prev.v) * 10) / 10 : 0;
    return `<div class="rv-card rv-piece"><h3>The ${P1} on ${st.sel}${v === undefined ? "" : `: worth ${v.toFixed(1)}`}</h3>${here}
      <p class="rv-text">${head}${Math.abs(ch) >= 0.4 ? ` The last move (${esc(P[st.k - 1].san)}) changed it by ${signed(ch)}.` : ""}</p>
      ${good.length ? `<p class="rv-text"><b>What it does.</b> ${sentence(good)}</p>` : ""}
      ${bad.length || men.length ? `<p class="rv-text"><b>What holds it back.</b> ${sentence([...bad, ...men.map(esc)])}</p>` : ""}
      ${best.length ? `<p class="rv-text"><b>Worth more on</b></p><ul class="rv-steps">${best.map((x) => row(x.i, x.g, x.path)).join("")}</ul>` : `<p class="rv-text"><b>Worth more on:</b> no square within three moves. ${F.bad.some((x) => x.k === "lost") ? "It is under attack, and no square is clearly better." : F.bad.some((x) => x.k === "few") ? "It has no better square for now." : level < 0 ? "Something else has to change first." : "It is on its best square for now."}</p>`}
      ${worse.length ? `<p class="rv-text"><b>Worth less on</b></p><ul class="rv-steps">${worse.map((x) => row(x.i, x.g)).join("")}</ul>` : ""}
      ${careerPart(st.sel)}
      <p class="small muted">Tap any coloured square to see why. A number is a quick estimate of its worth if it stood there now and the opponent were to move.</p>
      <button class="btn small secondary" data-a="unsel">✕ Close</button></div>`;
  }
  const NAME = { p: "pawn", ...PIECE };
  function oneMove(b, s, i) {
    const t = b[s].toLowerCase();
    return RAYS[t].some(([df, dr]) => { for (let f = (s % 8) + df, r = Math.floor(s / 8) + dr; f >= 0 && f < 8 && r >= 0 && r < 8; f += df, r += dr) { if (r * 8 + f === i) return true; if (b[r * 8 + f] || !"brq".includes(t)) break; } return false; });
  }
  // the square that was tapped
  function atPart(b, s, i, g, num) {
    const c = compare(b, s, i), up = c.up.slice(0, 3).map((x) => esc(x.t)), dn = c.down.slice(0, 3).map((x) => esc(x.t));
    const say = Math.abs(g) < 0.2 ? "about the same as" : g > 0 ? `${g.toFixed(1)} more than` : `${(-g).toFixed(1)} less than`;
    const none = g >= 0.2 ? !up.length : g <= -0.2 ? !dn.length : !up.length && !dn.length;
    return `<div class="rv-at"><p class="rv-text"><b>On ${name(i)}: ${num(g)}</b>, ${say} on ${st.sel}.${b[i] ? ` It takes the ${NAME[b[i].toLowerCase()]} there.` : ""}</p>
      ${up.length ? `<p class="rv-text"><span class="rv-do">+</span> ${sentence(up)}</p>` : ""}${dn.length ? `<p class="rv-text"><span class="rv-dont">−</span> ${sentence(dn)}</p>` : ""}
      ${none ? `<p class="small muted">The number is measured; the board shows no single clear reason for it.</p>` : ""}</div>`;
  }
  // all pieces at once, while the numbers are on the board
  function valuesCard() {
    const map = mapNow();
    if (st.sel || !st.layers.has("values") || !map?.v || (st.puzzle && !st.shown)) return "";
    const b = pieces(fenNow()), l = Object.entries(map.v).map(([sq, v]) => ({ sq, v, x: b[idx(sq)] })).filter((z) => z.x && NORMAL[z.x.toLowerCase()]).map((z) => ({ ...z, d: z.v - NORMAL[z.x.toLowerCase()] }));
    const line = (z, up) => { const F = facts(b, idx(z.sq)), r = (up ? F.good : F.bad)[0]; return `<button class="rv-step" data-sel="${z.sq}"><b>${PIECE[z.x.toLowerCase()]} ${z.sq}: ${z.v.toFixed(1)}</b>${r ? ` <span class="muted">${esc(r.t)}</span>` : ""}</button>`; };
    const side = (w) => { const m = l.filter((z) => (z.x === z.x.toUpperCase()) === w).sort((p, q) => q.d - p.d); if (!m.length) return "<p class=\"small muted\">No pieces left.</p>";
      const hi = m[0].d >= 0.3 ? `<li><span class="rv-do">Best</span> ${line(m[0], true)}</li>` : "", z = m[m.length - 1], lo = z.d <= -0.3 ? `<li><span class="rv-dont">Worst</span> ${line(z, false)}</li>` : "";
      return `<p class="small">Together ${m.reduce((x, q) => x + q.v, 0).toFixed(1)} <span class="muted">(normal ${m.reduce((x, q) => x + NORMAL[q.x.toLowerCase()], 0)})</span></p><ul class="rv-list">${hi}${lo || (hi ? "" : "<li>All about normal.</li>")}</ul>`; };
    const old = P[st.k - 1]?.map?.v, mv = P[st.k - 1]?.uci, ch = old ? l.map((z) => { const q = mv.slice(2, 4) === z.sq ? mv.slice(0, 2) : z.sq; return { ...z, c: old[q] === undefined ? 0 : z.v - old[q] }; }).filter((z) => Math.abs(z.c) >= 0.5).sort((p, q) => Math.abs(q.c) - Math.abs(p.c)).slice(0, 3) : [];
    return `<div class="rv-card rv-values"><h3>What the pieces are worth now</h3><div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div>${side(sd === "white")}</div>`).join("")}</div>
      ${ch.length ? `<p class="rv-text"><b>Changed by ${esc(P[st.k - 1].san)}:</b> ${ch.map((z) => `${z.x === z.x.toUpperCase() ? "White" : "Black"}'s ${PIECE[z.x.toLowerCase()]} on ${z.sq} ${signed(z.c)}`).join(", ")}.</p>` : ""}
      <p class="small muted">Tap a piece for its story.</p></div>`;
  }

  // ---------- the big lines at the start of a phase
  function briefCard(c) {
    if (!c) return "";
    const MORE = ["Strongest piece", "Good trade", "Wants to play"], rows = (sd, more) => (c.sides?.[sd] || []).map((r, i) => MORE.includes(r.k) !== !!more ? "" : `<li><button class="rv-step${st.row === r ? " on" : ""}" data-row="${c.ply}:${sd}:${i}"><b>${esc(r.k)}.</b> ${esc(r.t)}</button></li>`).join("");
    return `<div class="rv-card rv-brief"><h3>The ${c.phase} starts here</h3>
      <p class="small muted">${esc(c.start ? c.start[0].toUpperCase() + c.start.slice(1) + "." : "")}</p>
      <p class="rv-text">${esc(c.stand)}</p>
      ${c.kings ? `<p class="rv-text"><b>The kings.</b> ${esc(c.kings)}</p>` : ""}
      ${c.structure?.text ? `<p class="rv-text"><b>Pawn structure${c.structure.name ? `: ${esc(c.structure.name)}` : ""}.</b> ${esc(c.structure.text)}</p>` : ""}
      ${c.type ? `<p class="rv-text"><b>Type of ending: ${esc(c.type.name)}</b> ${/depends/.test(c.type.result) ? "" : ` (usually: ${esc(String(c.type.result).replace(/^usually /, ""))})`}. ${c.type.stronger === "both sides" ? "For both sides" : `For ${esc(c.type.stronger)}`}: ${esc(c.type.attack)}${c.type.defend ? ` For the defender: ${esc(c.type.defend)}` : ""}</p>` : ""}
      ${c.sides?.white ? `<div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div><ul class="rv-steps">${rows(sd)}</ul>${rows(sd, true) ? `<details class="rv-part"><summary>More</summary><ul class="rv-steps">${rows(sd, true)}</ul></details>` : ""}</div>`).join("")}</div><p class="small muted">Tap a line to see it on the board, or tap a piece to see its best squares.</p>` : ""}</div>`;
  }

  // ---------- the coach view: the game phase by phase, good and bad, key moments (with puzzles), lessons
  const patternLine = (z) => (z ? `<p class="rv-text rv-pattern"><span class="rv-tag">Pattern</span> <b>${esc(z.name)}.</b> ${esc(z.text)}${z.learn ? ` <span class="muted">${esc(z.learn)}</span>` : ""}${opts.onPattern ? ` <button class="rv-link" data-pattern="${esc(z.key)}">Your record with this pattern</button>` : ""}</p>` : "");
  const KIND = { missed: "missed chance", drift: "slow drift", decisive: "decisive", good: "good move", plan: "long-term idea", blunder: "blunder", mistake: "mistake", inaccuracy: "inaccuracy" };
  // a part of the start page; on a phone only the first parts are open
  const wide = () => !window.matchMedia || window.matchMedia("(min-width: 861px)").matches;
  const part = (title, html, open = false) => html ? `<details class="rv-part"${open || wide() ? " open" : ""}><summary>${title}</summary>${html}</details>` : "";
  const moments = (main) => { const l = MOM.map((m, i) => [m, i]).filter(([m]) => main === null || !!m.main === main); return l.length ? `<ol class="rv-moments">${l.map(([m, i]) => `<li><button class="rv-step" data-k="${+m.ply - 1}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.side)} · ${esc(KIND[m.kind] || m.kind)}</span><br>${esc(m.text)}${m.critical ? `<br><span class="small"><b>Critical moves:</b> ${esc(m.critical)}.</span>` : ""}</button>${m.puzzle ? ` <button class="btn small secondary" data-a="pz:${i}">Try it</button>` : ""}</li>`).join("")}</ol>` : ""; };
  // the first page, told by a teacher (research/cu/teacher.py): story, three moments in three steps, one aim per side, one habit
  function teachPart(T) {
    const both = (o, f) => SIDES.map(([sd]) => (o?.[sd] ? `<div><b>${esc(sideName(sd))}</b>${f(o[sd], sd)}</div>` : "")).join("");
    const go = (i, t) => `<button class="rv-link" data-k="${i}">${t}</button>`;
    return `<h4>The story of the game</h4><p class="rv-text">${esc(T.story.join(" "))}</p>
      ${T.opening ? `<h4>The opening in this game</h4><p class="rv-text">${esc(T.opening)}</p>` : ""}
      ${T.moments.length ? `<h4>${["", "The moment", "The two moments", "The three moments"][T.moments.length]} that decided it</h4>${T.moments.map((m) => `<div class="rv-three"><p class="rv-text"><button class="rv-step" data-k="${m.idx}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.turn)}</span></button></p>
        ${[["What goes wrong", m.what], ["What happened", m.used], ["Better", m.better]].filter((x) => x[1]).map(([h, t]) => `<p class="rv-text"><b>${h}.</b> ${esc(t)}</p>`).join("")}</div>`).join("")}` : ""}
      ${T.aims?.white || T.aims?.black ? `<h4>What to aim for when the middlegame starts</h4><div class="rv-two">${both(T.aims, (x) => `<p class="rv-text">${esc(x.text)} ${go(x.idx, "Show the position")}</p>`)}</div>` : ""}
      ${T.habits?.white || T.habits?.black ? `<h4>Take with you</h4><div class="rv-two">${both(T.habits, (x) => `<p class="rv-text">${esc(x.rule)} <span class="muted">${esc(x.here)}</span> ${go(x.idx, "Try it on the board")}</p>`)}</div>` : ""}`;
  }
  function detail(told) {
    const ls = CV.lessons || {};
    return `      ${CV.main_story && !told ? `<h4>The story of the game</h4><p class="rv-text">${esc(CV.main_story)}</p>` : ""}
      ${part("The game, phase by phase", CV.phases ? CV.phases.map((p) => `<div class="rv-ph"><button class="rv-step" data-pos="${p.idx}"><b>${esc(p.title)}</b></button>${p.at !== null && BRIEF[p.at]?.sides?.white ? ` <button class="btn small secondary" data-pos="${p.at}">Big lines for both sides</button>` : ""}<ul class="rv-list">${p.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`).join("") : `<ul class="rv-list">${(CV.story || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`, !CV.main_story)}
      ${told ? part(`All moments (${MOM.length})`, moments(null)) : MOM.some((m) => m.main) ? part(`The ${["", "moment", "two moments", "three moments"][MOM.filter((m) => m.main).length]} that decided the game`, moments(true), true) + part(`Other moments (${MOM.filter((m) => !m.main).length})`, moments(false)) : part(`Key moments (${MOM.length})`, moments(null))}
      ${part("What went well, what to improve", CV.aspects ? `<div class="rv-two">${SIDES.map(([sd]) => `<div><b>${esc(sideName(sd))}</b>${(CV.aspects[sd] || []).map((x) => `<div class="small"><b>${esc(x.part)}</b><ul class="rv-list">${x.good.map((t) => `<li><span class="rv-do">+</span> ${esc(t)}</li>`).join("")}${x.bad.map((t) => `<li><span class="rv-dont">−</span> ${esc(t)}</li>`).join("")}</ul></div>`).join("")}</div>`).join("")}</div>` : "")}
      ${part("Lessons", SIDES.some(([sd]) => ls[sd]?.length) ? `<div class="rv-two">${SIDES.map(([sd]) => ls[sd]?.length ? `<div><b>${esc(sideName(sd))}</b><ul class="rv-list">${ls[sd].map((x) => `<li>${x.moves?.[0] ? `<button class="rv-step" data-k="${x.moves[0] - 1}">${esc(x.text)}</button>` : esc(x.text)}</li>`).join("")}</ul></div>` : "").join("")}</div>` : "")}
      ${part("The type of ending and its plan", (CV.endgame_types || []).length ? `<ul class="rv-list">${CV.endgame_types.map((t) => `<li><button class="rv-step" data-k="${t.idx}"><b>${esc(t.name)}</b> <span class="small muted">from ${esc(t.move)}${/depends/.test(t.result) ? "" : ` · usually ${esc(t.result)}`}</span><br><span class="small">Plan for ${esc(t.stronger)}: ${esc(t.attack)}${t.defend ? ` Defender: ${esc(t.defend)}` : ""}</span></button></li>`).join("")}</ul>` : "")}`;
  }
  function coachViewCard() {
    const ex = CV.exercises || [];
    return `<div class="rv-card rv-coachview"><h3>Coach view</h3>
      ${CV0.levels ? `<div class="rv-levels">${Object.keys(LV_NAMES).map((k) => `<button class="btn small ${k === st.level ? "" : "secondary"}" data-a="lv:${k}">${LV_NAMES[k]}</button>`).join("")}</div>` : ""}
      ${CV.teach ? teachPart(CV.teach) + `<details class="rv-part"><summary>More detail: phases, all moments, strengths, endings</summary>${CV.summary ? `<p class="rv-text">${esc(CV.summary)}</p>` : ""}${detail(true)}</details>` : (CV.summary ? `<p class="rv-text"><b>${esc(CV.summary)}</b></p>` : "") + detail(false)}
      ${ex.length && opts.addPuzzles ? `<p><button class="btn small" data-a="addpz">Add ${ex.length} exercise${ex.length > 1 ? "s" : ""} from this game to my puzzles</button> <span class="small muted" id="rvAdded"></span></p>` : ""}
      <p class="small muted">Tap a moment or a phase to jump to it.</p></div>`;
  }

  // ---------- the explanation panel
  // lines about the move just played, and the threat in the position it leads to
  function linesNow() { const d = P[st.k - 1], n = P[st.k]; return [...((d && d.lines) || []).filter((l) => l.kind !== "threat"), ...((n && n.lines) || []).filter((l) => l.kind === "threat"), ...(!n && data.end_line?.moves?.length ? [data.end_line] : [])]; }
  // a move without a comment of its own still says what it does
  function shortText(p) {
    const t = p.short || p.text || "";
    if (/^[^:]{2,9}\.$/.test(t)) return p.plain ? p.plain[0].toUpperCase() + p.plain.slice(1) + "." : "";
    const r = /^([^:\s]{2,9}): (.*)$/s.exec(t);                 // the heading names the move already
    return r && r[1].replace(/[!?]+$/, "") === p.san ? r[2][0].toUpperCase() + r[2].slice(1) : t;
  }
  function structureNow(p) {
    const d = p.structure_now;
    if (!d) return "";
    return `<div class="rv-card"><h3>${esc(d.title)}</h3><p class="rv-text">${esc(d.text)}</p>
      ${SIDES.map(([c, n]) => (d[c]?.length ? `<p class="rv-text"><b>For ${esc(n)}:</b> ${esc(d[c].join("; "))}.</p>` : "")).join("")}</div>`;
  }
  function planNow(p) {
    const d = p.plan_now;
    if (!d) return "";
    if (d.same) return `<div class="rv-card rv-plannow"><p class="rv-text"><i class="rv-sw rv-sw-plan"></i> <b>${esc(d.side)}'s plan stays the same:</b> ${esc(d.goal)}. Next: ${d.steps.map((x) => `${x.n}. ${esc(x.move)} (${esc(x.why)})`).join("; ")}.</p></div>`;
    return `<div class="rv-card rv-plannow"><h3><i class="rv-sw rv-sw-plan"></i> ${esc(d.side)}'s plan from here</h3>
      <p class="rv-text"><b>Goal:</b> ${esc(d.goal)}.</p>
      <ol class="rv-nm">${d.steps.map((x) => `<li><b>${esc(x.move)}</b> <span class="muted">— ${esc(x.why)}</span></li>`).join("")}</ol>
      <p class="small muted">The blue arrows have the same numbers. Best play for both sides: ${esc(d.line)}</p></div>`;
  }
  function lineCard(L) {
    const cur = st.j ? L.moves[st.j - 1] : null;
    return `<div class="rv-card rv-linecard">
        <div class="rv-lhead"><span class="rv-tag l-${L.kind}">${esc(LINE_NAMES[L.kind] || "Line")}</span> ${esc(L.name)}</div>
        <div class="rv-lmoves">${L.moves.map((m, i) => `<button class="rv-lm${i < st.j ? " done" : ""}${i === st.j - 1 ? " cur" : ""}" data-j="${i + 1}">${esc(m.san)}</button>`).join(" ")}</div>
        ${cur?.note ? `<p class="rv-text"><b>${esc(cur.san)}</b> ${esc(cur.note)}.</p>` : ""}
        <div class="rv-row"><button class="btn small secondary" data-a="prev">◀ Back</button><button class="btn small" data-a="next" ${st.j >= L.moves.length ? "disabled" : ""}>Next move ▶</button><button class="btn small secondary" data-a="lexit">✕ Back to the game</button></div>
        ${L.kind === "threat" ? `<p class="small">The board is the position now, but with the opponent to move: this is what they would do if your move ignored it.</p>` : L.kind === "refutation" ? `<p class="small">First the move played, then the opponent's best answer and how it goes on.</p>` : ""}
        <p class="small muted">One arrow is the next move of the line; red arrows show what the last move attacks. Use ← → to step, Esc to go back.</p></div>`;
  }
  function puzzleCard(m) {
    const pz = m.puzzle;
    return `<div class="rv-card rv-puzzle"><h3>Puzzle: ${esc(pz.side)} to move</h3>
        <p>Find the best move. <span class="muted">Hint: ${esc(pz.hint || "")}</span></p>
        ${st.shown ? `<p class="rv-text"><b>Answer: ${esc(pz.answer)}</b>. ${esc(m.text || "")}</p>${m.line ? `<p class="small muted">${esc(m.line)}</p>` : ""}${m.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(m.rule)}</p>` : ""}` : `<button class="btn" data-a="pzshow">Show the answer</button>`}
        <div class="rv-row"><button class="btn small secondary" data-a="pzexit">Back to the review</button></div></div>`;
  }
  function endCard() {
    return `<div class="rv-card"><h3>Final position: ${esc(data.result || "")}</h3>
        ${data.key_moments?.length ? `<p>Turning points:</p><div class="rv-keys">${data.key_moments.map((ply) => { const q = P[ply - 1]; return q ? `<button class="btn small secondary" data-k="${ply - 1}">${esc(q.num + q.san + q.symbol)} <span class="muted">−${q.loss}%</span></button>` : ""; }).join("")}</div>` : ""}
        <p class="small muted">Reviewed with Stockfish (${(data.engine?.nodes || 0).toLocaleString()} nodes per position)${data.seconds ? ` in ${data.seconds} s` : ""}.</p></div>`;
  }
  // the opening in general: its idea and the usual plans
  function openingCard() {
    const o = data.opening_summary;
    if (!o) return "";
    const plans = Array.isArray(o.plans) ? (o.plans.length ? [[o.plans_for || "both sides", o.plans]] : []) : Object.entries(o.plans || {});
    return `<div class="rv-card">${part("The opening in general", `<p class="rv-text">${esc(o.text)}</p>${plans.map(([who, ps]) => `<p class="small"><b>Typical plans for ${esc(who)}:</b></p><ul class="rv-list">${ps.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`).join("")}${o.rule ? `<p class="small"><b>Remember:</b> ${esc(o.rule)}</p>` : ""}`)}</div>`;
  }
  // the move of theory next to the main move and a rarer one
  function compareCard(p) {
    const c = p.compare;
    if (!c) return "";
    const pc = (x) => (x == null ? "" : x > 0 && x < 1 ? "<1%" : `${Math.round(x)}%`);
    return `<div class="rv-card rv-compare">${part(`${esc(p.san)} and the other moves here`, `${c.text.map((t) => `<p class="rv-text">${esc(t)}</p>`).join("")}
      <table class="rv-alt"><tr class="small muted"><td>Move</td><td>Played</td><td>Score</td><td>Engine</td><td>Usual next moves</td></tr>${c.rows.map((r, i) => `<tr data-cmp="${i}"${r.played ? ' class="on"' : ""}><td><b>${esc(r.san)}</b></td><td>${pc(r.share)}</td><td>${pc(r.score)}</td><td>${r.ev === undefined ? "" : (r.ev > 0 ? "+" : "") + r.ev.toFixed(1)}</td><td class="small">${r.name ? `<b>${esc(r.name)}</b><br>` : ""}<span class="muted">${esc(r.line)}</span></td></tr>`).join("")}</table>
      <p class="small muted">From ${c.total.toLocaleString("en")} games by players rated 2200+. Score and engine number are for ${p.color === "w" ? "White" : "Black"}. Tap a row to play it on the board.</p>`, true)}</div>`;
  }
  // what the engine saw, for who wants the details
  function engineCard(p) {
    return `<div class="rv-card"><h3>Engine details</h3>
        <div class="rv-sub">${p.color === "w" ? "White" : "Black"} · ${esc(p.phase)}${p.loss ? ` · gives away ${p.loss}% winning chances` : ""}</div>
        <p class="rv-text">${esc(p.text)}</p>${p.why ? `<p class="rv-why">${esc(p.why)}</p>` : ""}${p.idea ? `<p class="rv-why rv-idea">${esc(p.idea)}</p>` : ""}
        ${p.alternatives?.length ? `<p class="small"><b>What the engine considered instead of ${esc(p.san)}</b></p><table class="rv-alt">${p.alternatives.map((a, i) => `<tr data-alt="${i}"><td><b>${esc(a.san)}</b></td><td class="rv-ev">${esc(evalStr(a.eval))}</td><td class="small muted">${esc(a.line)}</td></tr>`).join("")}</table>` : ""}</div>`;
  }
  function panel() {
    const pn = $(".rv-panel"), now = P[st.k], p = P[st.k - 1], piece = pieceCard() || valuesCard();
    if (st.line) { pn.innerHTML = lineCard(st.line); return; }
    if (st.puzzle && now && +st.puzzle.ply === +now.ply) { pn.innerHTML = puzzleCard(st.puzzle); return; }
    if (!p) {                                      // the start page
      pn.innerHTML = `${piece}<div class="rv-card"><div class="rv-row"><button class="btn" data-a="next" ${N ? "" : "disabled"}>Start with move 1 ▶</button></div>
        <p class="small muted">Each move is played on the board first and explained after it. Blue arrows show what that player wants next; the card gives the reason and the goal. Tap any piece for its story: what it is worth, why, and where it would be worth more or less.</p></div>${CV ? coachViewCard() : ""}${openingCard()}`;
      return;
    }
    const mom = MOM.find((m) => +m.ply === +p.ply), missed = p.mark === "missed", brief = BRIEF[st.k], ls = linesNow();
    pn.innerHTML = `${piece}
      <div class="rv-card">
        <div class="rv-mhead"><span class="rv-big c-${p.cls}">${esc(p.num.replace("...", "…"))} ${esc(p.san)}${esc(missed ? "" : p.symbol)}</span>
          <span class="rv-badge b-${missed ? "inaccuracy" : p.cls}">${missed ? "Missed chance" : CLS_TEXT[p.cls]}</span><span class="rv-ev">${esc(evalStr(p.eval))} → ${esc(evalStr(p.eval_after))}</span></div>
        <p class="rv-text">${esc(shortText(p))}</p>
        ${patternLine(p.pattern)}
        ${mom?.critical ? `<p class="rv-text small"><b>Critical moves:</b> ${esc(mom.critical)}.</p>` : ""}
        ${p.easier && !mom?.text.includes(p.easier) ? `<p class="rv-text small">${esc(p.easier)}</p>` : ""}
        ${mom?.ask ? `<p class="rv-rule"><b>Ask yourself:</b> ${esc(mom.ask)}</p>` : ""}
        ${mom?.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
        ${ls.length ? `<div class="rv-lines">${ls.map((l, i) => `<button class="btn small secondary rv-line l-${l.kind}" data-line="${i}">▶ ${esc(l.name)}</button>`).join("")}</div>` : ""}
        <div class="rv-row"><button class="btn" data-a="next" ${now ? "" : "disabled"}>Next move ▶</button><button class="btn small secondary" data-a="full">Engine details ${st.full ? "▴" : "▾"}</button></div>
      </div>${compareCard(p)}${structureNow(p)}${brief ? briefCard(brief) : planNow(p)}${st.full ? engineCard(p) : ""}${now ? "" : endCard() + (CV ? coachViewCard() : "")}`;
  }

  // ---------- navigation
  function render() {
    draw(); panel(); graphCursor();
    el.querySelectorAll(".rv-mv").forEach((b) => b.classList.toggle("cur", +b.dataset.k === st.k - 1 && !st.line));
    const cur = el.querySelector(".rv-mv.cur");
    if (cur) { const box = $(".rv-moves"); const r = cur.offsetTop - box.offsetTop; if (r < box.scrollTop || r > box.scrollTop + box.clientHeight - 30) box.scrollTop = r - 40; }
  }
  // on a phone the explanation starts right under the board, also when a move was tapped further down
  function under() { if (getComputedStyle($(".rv-main")).display !== "flex") return; const d = $(".rv-ctrl").getBoundingClientRect().top - $(".rv-boardwrap").getBoundingClientRect().bottom; if (d < -4) window.scrollBy(0, d - 4); }
  function go(k) { Object.assign(st, { k: Math.max(0, Math.min(N, k)), line: null, row: null, sel: null, at: null, puzzle: null }); render(); under(); }
  function openLine(L) { st.line = L; st.sel = st.row = st.at = null; st.j = L.kind === "refutation" && P[st.k - 1] && L.moves[0]?.uci === P[st.k - 1].uci ? 1 : 0; render(); under(); }
  function act(a) {
    if (a === "next") { if (st.line) { st.j = Math.min(st.line.moves.length, st.j + 1); render(); } else go(st.k + 1); }
    else if (a === "prev") { if (st.line) { if (st.j === 0) st.line = null; else st.j--; render(); } else go(st.k - 1); }
    else if (a === "first") go(0);
    else if (a === "last") go(N);
    else if (a === "flip") { st.orient = st.orient === "w" ? "b" : "w"; board.setOrientation(st.orient); render(); }
    else if (a === "lexit") { st.line = null; render(); }
    else if (a === "unsel") { st.sel = st.at = null; render(); }
    else if (a === "full") { st.full = !st.full; store.set("rvFull", st.full ? "1" : "0"); render(); }
    else if (a === "addpz") { const n = opts.addPuzzles((CV.exercises || []).map((x) => ({ ...x, game: `${H.White || "?"} - ${H.Black || "?"}`, date: H.Date || "" }))); const t = $("#rvAdded"); if (t) t.textContent = n ? `${n} added: they come back in Train → Puzzles.` : "Already in your puzzles."; }
    else if (a.startsWith("pz:")) { const m = MOM[+a.slice(3)]; go(+m.ply - 1); st.puzzle = m; st.shown = false; render(); }
    else if (a === "pzshow") { st.shown = true; render(); }
    else if (a.startsWith("lv:")) { setLevel(a.slice(3)); render(); }
    else if (a === "pzexit") go(st.k + 1);
  }
  el.addEventListener("click", (e) => {
    const s = e.target.closest(".rv-board .sq");
    if (s) {                                       // a piece: its map; the same piece or an empty square: close it
      const q = s.dataset.sq, open = mapNow()?.m?.[q] && !(st.puzzle && !st.shown);
      const g = st.sel && q !== st.sel && !open && !(st.puzzle && !st.shown) ? gainOn(mapNow(), st.sel, idx(q)) : null;
      if (g !== null) { st.at = st.at === idx(q) ? null : idx(q); draw(); panel(); }                 // another square: why it is worth more or less there
      else if (open || st.sel) { st.sel = open && st.sel !== q ? q : null; st.row = st.at = null; draw(); panel(); }
      return;
    }
    const t = e.target.closest("[data-pattern],[data-at],[data-sel],[data-a],[data-line],[data-row],[data-j],[data-k],[data-pos],[data-alt],[data-cmp]");
    if (!t || !el.contains(t) || t.closest(".rv-moves")) return;
    const d = t.dataset;
    if (d.pattern) opts.onPattern(d.pattern);
    else if (d.to !== undefined) { go(+d.to); st.sel = mapNow()?.m?.[d.at] ? d.at : null; draw(); panel(); }  // the piece at another moment
    else if (d.at) { st.at = st.at === idx(d.at) ? null : idx(d.at); draw(); panel(); }
    else if (d.sel) { if (mapNow()?.m?.[d.sel]) { st.sel = d.sel; st.at = null; draw(); panel(); } }
    else if (d.a) act(d.a);
    else if (d.line !== undefined) openLine(linesNow()[+d.line]);
    else if (d.row !== undefined) { const [c, sd, i] = d.row.split(":"); const r = BRIEF[c].sides[sd][+i]; st.row = st.row === r ? null : r; st.sel = null; draw(); panel(); }
    else if (d.j !== undefined) { st.j = +d.j; render(); }
    else if (d.pos !== undefined) go(+d.pos);              // a position: nothing is played
    else if (d.k !== undefined) go(+d.k + 1);              // a move: play it, then explain it
    else if (d.cmp !== undefined) {
      const p = P[st.k - 1], r = p.compare.rows[+d.cmp];
      openLine({ name: r.name || `${r.san} and the usual moves`, kind: "alt", start: p.fen, moves: altMoves(p.fen, r.line) });
    }
    else if (d.alt !== undefined) {
      const p = P[st.k - 1], a = p.alternatives[+d.alt];
      openLine({ name: `${a.san}: ${a.line}`, kind: "alt", start: p.fen, moves: a.moves || altMoves(p.fen, a.line) });
    }
  });
  el.querySelectorAll("[data-layer]").forEach((c) => (c.onchange = () => { c.checked ? st.layers.add(c.dataset.layer) : st.layers.delete(c.dataset.layer); if (c.dataset.layer === "values") { store.set("rvValues", c.checked ? "1" : "0"); panel(); } draw(); }));
  const key = (e) => {
    if (!document.body.contains(el)) { document.removeEventListener("keydown", key); return; }
    if (e.target.closest && e.target.closest("input,textarea,select")) return;
    if (e.key === "ArrowRight") { act("next"); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { act("prev"); e.preventDefault(); }
    else if (e.key === "Home") act("first");
    else if (e.key === "End") act("last");
    else if (e.key === "Escape") { if (st.line) act("lexit"); else if (st.sel) act("unsel"); }
    else if (e.key === "f") act("flip");
  };
  document.addEventListener("keydown", key);
  // swipe on the board: left = next, right = back
  let sx = null;
  $(".rv-board").addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; }, { passive: true });
  $(".rv-board").addEventListener("touchend", (e) => { if (sx === null) return; const dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 40) act(dx < 0 ? "next" : "prev"); sx = null; });

  // the SAN of an alternative line is replayed with the board's chess.js
  function altMoves(fen, san) {
    const b = new Board(document.createElement("div"), { interactive: false });
    b.setFen(fen);
    const out = [];
    for (const tok of san.split(/\s+/)) {
      if (!tok || /^\d+\.+$/.test(tok) || /^\d+\./.test(tok) && !/[a-zA-Z]/.test(tok)) continue;
      const m = tok.replace(/^\d+\.+/, "");
      if (!m) continue;
      let r = null; try { r = b.chess.move(m); } catch { r = null; }
      if (!r) break;
      out.push({ san: r.san, uci: r.from + r.to + (r.promotion || ""), fen: b.chess.fen() });
    }
    return out;
  }

  graph(); moves(); render();
  return { go, state: st };
}

// ---------------------------------------------------------------------------------------- the app page
export async function reviewPage(root, { names = [], addPuzzles = null, onPattern = null, device = null, toGames = null } = {}) {
  const mine = names.filter(Boolean).map((x) => String(x).toLowerCase());
  const orient = (d) => d.orientation || (mine.includes(String(d.headers?.Black || "").toLowerCase()) ? "b" : "w");
  root.innerHTML = `<div class="card"><h2>Coach review</h2>
    <p>Every move of a game explained: what was better, why a move fails (step through the punishing line), the threats, and the plans with arrows on the board.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap"><label class="btn secondary" style="cursor:pointer">Open a review file<input type="file" id="rvFile" accept=".json,application/json" hidden></label></div>
    <p class="small muted" style="margin-top:8px">To review one of your games, open it in <a href="#" id="rvGames">My games</a> and tap a button under "Coach review": it is made on this device. A review file from a computer (<code>research/scripts/review_game.py</code>) can be opened here too. For a deeper review without a computer: upload the PGN on github.com to the folder <code>games/</code> of this app's repository; a few minutes later it is in the list below.</p>
    <div id="rvMine"></div>
    <div id="rvList"></div></div><div id="rvView"></div>`;
  const list = root.querySelector("#rvList"), view = root.querySelector("#rvView");
  const show = (data) => { root.querySelector(".card").classList.add("rv-collapsed"); view.innerHTML = ""; const d = document.createElement("div"); view.appendChild(d); mount(d, data, { orientation: orient(data), onPattern, addPuzzles }); d.scrollIntoView({ block: "start" }); };
  const toG = root.querySelector("#rvGames"); if (toG) toG.onclick = (e) => { e.preventDefault(); toGames?.(); };
  const mineBox = root.querySelector("#rvMine"), openMine = async (key) => { const d = await device.load(key); if (d) show(d); };
  const drawMine = async () => {
    const xs = device ? await device.list() : [];
    mineBox.innerHTML = xs.length ? `<h3>Made on this device</h3><table class="rv-index"><tr><th>Game</th><th>Accuracy</th><th></th></tr>${xs.map((x, i) => `<tr data-m="${i}" tabindex="0"><td><b>${esc(x.white)}</b> – <b>${esc(x.black)}</b><div class="small muted">${esc([x.date, x.result, x.opening, x.moves + " moves"].filter(Boolean).join(" · "))}</div></td><td>${esc((x.acc || []).map((a) => a ?? "?").join(" / "))}</td><td><button class="btn secondary small" data-del="${i}" aria-label="Remove this review">✕</button></td></tr>`).join("")}</table>` : "";
    mineBox.querySelectorAll("tr[data-m]").forEach((tr) => { const x = xs[+tr.dataset.m]; tr.onclick = (e) => { if (!e.target.closest("[data-del]")) openMine(x.key); }; tr.onkeydown = (e) => { if (e.key === "Enter" && e.target === tr) openMine(x.key); }; });
    mineBox.querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => { if (b.textContent !== "Remove?") { b.textContent = "Remove?"; return; } await device.remove(xs[+b.dataset.del].key); drawMine(); }));
  };
  drawMine(); if (device?.open) openMine(device.open);
  root.querySelector("#rvFile").onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { show(JSON.parse(await f.text())); } catch (err) { list.innerHTML = `<p style="color:var(--bad)">This is not a review file (${esc(err.message)}).</p>`; }
  };
  try {
    const r = await fetch("reviews/index.json", { cache: "no-cache" });
    if (!r.ok) throw new Error();
    const idx = await r.json();
    if (!idx.length) throw new Error();
    list.innerHTML = `<h3>In the app's own folder</h3><table class="rv-index"><tr><th>Game</th><th>Date</th><th>Result</th><th>Accuracy</th></tr>${idx.map((x, i) => `<tr data-i="${i}" tabindex="0"><td><b>${esc(x.white)}</b> – <b>${esc(x.black)}</b><div class="small muted">${esc(x.event || "")}</div></td><td>${esc(x.date || "")}</td><td>${esc(x.result || "")}</td><td class="small">${x.accuracy ? `${x.accuracy.white ?? "–"} / ${x.accuracy.black ?? "–"}` : ""}</td></tr>`).join("")}</table>`;
    list.querySelectorAll("tr[data-i]").forEach((tr) => {
      const open = async () => { const x = idx[+tr.dataset.i]; const rr = await fetch("reviews/" + x.file); show(await rr.json()); };
      tr.onclick = open; tr.onkeydown = (e) => { if (e.key === "Enter") open(); };
    });
  } catch { list.innerHTML = `<p class="small muted"></p>`; }
}
