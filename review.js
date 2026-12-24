// Coach review: shows a game reviewed by research/scripts/review_game.py move by move.
// "Next" plays a move first; then the text explains it, on the position it leads to. Arrows: green = what was better,
// orange = what the opponent threatens now, blue = what the player who just moved wants next (reason and goal in the card).
// st.k = number of moves played: P[st.k - 1] is the move being explained, P[st.k] the next one. Where the middlegame and the
// endgame start, a card gives the big lines for both sides. Tapping a piece shows what it is worth here and on every other
// square. Every line (better move, why the move fails, the threat) can be stepped through on the board.
//   mount(el, data, opts)   one review (also used by the self-contained .html files)
//   reviewPage(root)        the app page: reviews in reviews/index.json, or open a review file
import { Board } from "./board.js";
import { attackers, attacks, facts, compare, pawnFacts, kingState } from "./piece_story.js";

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
// the coach (our own drawing) and the signs for the kind of move
const COACH = `<svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="32" fill="#2a4d40"/><path d="M10 60c3-12 12-16 22-16s19 4 22 16a32 32 0 0 1-44 0z" fill="#b8892b"/><circle cx="32" cy="28" r="14" fill="#e8b996"/><path d="M17 27c-1-12 7-18 16-17 9 0 15 6 14 17-2-6-5-8-8-9-6 3-13 3-18 2-2 2-3 4-4 7z" fill="#4a3326"/><g fill="none" stroke="#22303a" stroke-width="1.6"><circle cx="26" cy="29" r="4.2"/><circle cx="38" cy="29" r="4.2"/><path d="M30.200 29h3.600"/></g><path d="M27 36q5 4 10 0" fill="none" stroke="#7a3f2d" stroke-width="1.800" stroke-linecap="round"/></svg>`;
const BOOK = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1 3q4-1.500 7 .800 3-2.300 7-.800v10q-4-1-7 1-3-2-7-1z" fill="currentColor"/></svg>`;
const SIGN = { best: "★", good: "✓", book: BOOK, inaccuracy: "?!", mistake: "?", blunder: "??", missed: "○" };
const VERDICT = { best: "is the best move", good: "is a good move", book: "is opening theory", inaccuracy: "is an inaccuracy", mistake: "is a mistake", blunder: "is a blunder", missed: "misses a chance" };
const kindOf = (p) => (p.mark === "missed" ? "missed" : p.cls);

function evalStr(e) {
  if (!e) return "";
  if (e.mate === 0) return "#";
  if (e.mate !== null && e.mate !== undefined) return e.mate > 0 ? `#${e.mate}` : `#-${-e.mate}`;
  return e.cp === null || e.cp === undefined ? "" : Math.abs(e.cp) < 5 ? "0.0" : (e.cp > 0 ? "+" : "") + (e.cp / 100).toFixed(1);
}

// ---------- the board as a list of 64
const idx = (sq) => (+sq[1] - 1) * 8 + FILES.indexOf(sq[0]);
const name = (i) => FILES[i % 8] + (Math.floor(i / 8) + 1);
function pieces(fen) { const b = []; fen.split(" ")[0].split("/").forEach((row, r) => { let f = 0; for (const ch of row) { if (/\d/.test(ch)) f += +ch; else { b[(7 - r) * 8 + f] = ch; f++; } } }); return b; }

export function mount(el, data, opts = {}) {
  const P = data.plies || [];
  const N = P.length;
  const H = data.headers || {};
  const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
  const st = { view: "summary", sheet: null, retry: null, k: 0, line: null, j: 0, row: null, sel: null, at: null, layers: new Set(["best", "threat", "plan"]), orient: opts.orientation || data.orientation || "w", full: store.get("rvFull") === "1", puzzle: null, shown: false };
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
  const icon = (kind) => `<span class="rv-sign b-${kind}">${SIGN[kind] || ""}</span>`;
  el.innerHTML = `
    <div class="rv-app" data-view="summary">
      <header class="rv-top">
        <button class="rv-ic" data-a="back" aria-label="Back">←</button><b>Game review</b>
        <span><button class="rv-ic rv-onplay" data-a="flip" aria-label="Flip the board" title="Flip the board (f)">⇅</button><button class="rv-ic" data-a="report" aria-label="Full coach report" title="Full coach report">☰</button></span>
      </header>
      <section class="rv-summary"><div class="rv-sumscroll"></div><div class="rv-foot"><button class="rv-go" data-a="start">Start review</button></div></section>
      <section class="rv-play">
        <div class="rv-talk"><div class="rv-coach">${COACH}</div><div class="rv-bubble" aria-live="polite"></div></div>
        <div class="rv-boardwrap"><div class="rv-evalbar"><div class="rv-evalfill"></div><span class="rv-evaltxt"></span></div><div class="rv-board"></div></div>
        <div class="rv-strip"><button class="rv-ic" data-a="prev" aria-label="Back one move">‹</button><div class="rv-moves"></div><button class="rv-ic" data-a="next" aria-label="Next move">›</button></div>
        <nav class="rv-acts"></nav>
      </section>
      <div class="rv-sheet" hidden><div class="rv-sheetbox"><div class="rv-sheethead"><b></b><button class="rv-ic" data-a="close" aria-label="Close">✕</button></div><div class="rv-panel"></div></div></div>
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
    const marks = P.map((p, i) => ["mistake", "blunder", "inaccuracy"].includes(p.cls) ? `<circle cx="${x(i + 1).toFixed(1)}" cy="${y(p.eval_after?.wp ?? 50).toFixed(1)}" r="4" class="g-${p.cls}"/>` : "").join("");
    const box = $(".rv-graph");
    box.innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none"><rect width="${W}" height="${Hh}" class="g-bg"/><path d="${area}" class="g-area"/><line x1="0" x2="${W}" y1="${Hh / 2}" y2="${Hh / 2}" class="g-mid"/>${marks}</svg>`;
    box.firstChild.addEventListener("click", (e) => { const r = e.currentTarget.getBoundingClientRect(); go(Math.round(((e.clientX - r.left) / r.width) * N)); });
  }

  // ---------- the first screen: how the game went
  function summary() {
    const S = data.summary || {};
    const count = (c, kind) => P.filter((p) => (p.color === "w" ? "white" : "black") === c && kindOf(p) === kind).length;
    const rows = [["best", "Best"], ["good", "Good"], ["book", "Theory"], ["missed", "Missed chance"], ["inaccuracy", "Inaccuracy"], ["mistake", "Mistake"], ["blunder", "Blunder"]];
    const say = CV?.summary || CV?.teach?.story?.[0] || CV?.main_story || `The game ended ${data.result || ""}. Let's go through it.`;
    const elo = (n) => (H[n + "Elo"] && H[n + "Elo"] !== "?" ? ` <span class="muted">(${esc(H[n + "Elo"])})</span>` : "");
    $(".rv-sumscroll").innerHTML = `
      <div class="rv-talk"><div class="rv-coach">${COACH}</div><div class="rv-bubble">${esc(say)}</div></div>
      <div class="rv-graph" title="Winning chances for White (tap to jump)"></div>
      <table class="rv-score">
        <tr><th></th>${SIDES.map(([c, n]) => `<th><i class="rv-dot ${c}"></i>${esc(H[n] || n)}${elo(n)}</th>`).join("")}</tr>
        <tr class="rv-acc"><td>Accuracy</td>${SIDES.map(([c]) => `<td><b class="${c}">${esc(S[c]?.accuracy ?? "–")}</b></td>`).join("")}</tr>
        ${rows.map(([k, l]) => `<tr><td>${icon(k)} ${l}</td>${SIDES.map(([c]) => `<td class="n-${k}">${count(c, k)}</td>`).join("")}</tr>`).join("")}
      </table>
      <p class="rv-meta">${esc([data.opening?.name, H.Date && !/\?\?/.test(H.Date) ? H.Date : "", data.result || H.Result].filter(Boolean).join(" · "))}</p>
      <button class="btn secondary rv-wide" data-a="report">Full coach report: story, key moments, lessons</button>`;
    graph();
  }

  // ---------- move list
  function moves() {
    let h = "";
    P.forEach((p, i) => {
      const ph = ["middlegame", "endgame"].find((x) => phaseAt(x) === i);
      if (ph) h += `<span class="rv-phase">${PHASES[ph]}</span>`;
      if (p.color === "w" || i === 0 || ph) h += `<span class="rv-num">${p.num.replace("...", "…")}</span>`;
      const k = kindOf(p);
      h += `<button class="rv-mv c-${k === "missed" ? "inaccuracy" : p.cls}" data-k="${i}" title="${k === "missed" ? "Missed chance" : esc(CLS_TEXT[p.cls])}">${esc(p.san)}${k === "missed" ? "<sup>○</sup>" : p.symbol ? `<sup>${p.symbol}</sup>` : ""}</button>`;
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
        const z = movesOf(sq).find((x) => x.i === i);
        if (name(i) === sq) { cls = "here"; txt = b[i]?.toLowerCase() === "k" ? kingMark(b, idx(sq)) : worth()[sq] === undefined ? "" : trading() === sq ? "⇄" : worth()[sq].toFixed(1); }
        else if (z) { cls = z.c <= 3 ? "up2" : z.c <= 5 ? "up1" : z.c <= 9 ? "eq" : z.c <= 19 ? "dn1" : "dn2"; txt = z.c <= 3 ? "✓" : z.c === 200 ? "mate" : `−${(z.c / 10).toFixed(z.c >= 100 ? 0 : 1)}`; if (st.at === i) cls += " at"; }
      } else if (st.layers.has("values") && b[i]) {
        const x = b[i].toLowerCase(), val = trading() === name(i) ? undefined : worth()[name(i)], n = { p: 1, ...NORMAL }[x];
        if (x === "k") { const k = kingState(b, i, mateOn(b, i), riskOn(b, i)); cls = "val " + { safe: "", active: "hi", open: "lo", danger: "lo", passive: "" }[k.s]; txt = kingMark(b, i); }
        else if (val !== undefined && (x !== "p" || val >= 1.5)) { cls = "val " + (val >= n * 1.15 ? "hi" : val <= n * 0.85 ? "lo" : ""); txt = val.toFixed(1); }
      }
      h += `<span class="${cls}">${txt === "" ? "" : `<b>${txt}</b>`}</span>`;
    }
    over.innerHTML = h;
  }
  function badge() {
    $(".rv-badge-on")?.remove();
    const p = P[st.k - 1];
    if (!p || st.line || st.retry || st.sel || (st.puzzle && !st.shown)) return;
    const [x, y] = board._xy(p.uci.slice(2, 4));
    const b = document.createElement("span");
    b.className = "rv-badge-on";
    b.style.left = `${Math.min(x + 0.42, 7.72) * 12.5}%`; b.style.top = `${Math.max(y - 0.42, 0.28) * 12.5}%`;
    b.innerHTML = icon(kindOf(p));
    $(".rv-board").appendChild(b);
  }
  function draw() {
    board.interactive = !!st.retry && !st.retry.done; board.intercept = board.interactive ? tried : null;
    badge();
    if (st.retry) {
      const p = P[st.k - 1];
      board.setFen(st.retry.fen || p.fen, { last: st.retry.last || null }); evalBar(p.eval); over.innerHTML = ""; board.setArrows([]); board.setMarks(null);
      return;
    }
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
    if (st.sel) {                                  // one piece: the move that was tapped
      const z = st.at === null ? null : movesOf(st.sel).find((x) => x.i === st.at);
      board.setArrows(z ? [{ from: st.sel, to: name(z.i), color: z.c <= 5 ? "#1f6fd1" : "#c0392b", opacity: 0.85 }] : []);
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
  // its moves now: [{i, c: what the move costs in tenths of a pawn, r: the reply that proves it}], the best first
  const movesOf = (sq) => (mapNow()?.mv?.[sq] || []).map(([t, c, r]) => ({ i: idx(t), c, r })).sort((x, y) => x.c - y.c);
  // the worth that is shown: it changes only when something about the piece changed, and a number far from normal has a reason on the board
  let shown = null;
  function worth(k = st.k) {
    if (!shown) { shown = []; let old = null, keys = null;
      for (let n = 0; n <= N; n++) {
        const m = P[n] ? P[n].map : data.end_map, b = pieces(P[n] ? P[n].fen : data.end_fen), out = {}, now = {}, last = P[n - 1]?.uci, few = b.filter((x) => x && !"pk".includes(x.toLowerCase())).length <= 5;
        for (const [q, raw] of Object.entries(m?.v || {})) {
          const x = b[idx(q)]; if (!x) continue;
          const t = x.toLowerCase(), u = { p: 1, ...NORMAL }[t], F = t === "p" ? pawnFacts(b, idx(q)) : facts(b, idx(q));
          let v = raw;
          if (F.bad.some((z) => z.k === "pin")) v = Math.min(v, u);
          if (t === "p" && !F.good.some((z) => z.k === "passed")) v = Math.min(v, 1.9);
          if (!(v > u ? F.good : F.bad).length && !(few && v > u)) v = u + (v - u) * 0.4;
          now[q] = [...F.good, ...F.bad].map((z) => z.k).sort().join();
          const was = old && last && last.slice(2, 4) !== q ? old[q] : undefined;
          if (was !== undefined && keys[q] === now[q] && Math.abs(v - was) < 0.5 * u) v = was + (v - was) * 0.25;
          out[q] = Math.round(v * 10) / 10;
        }
        shown.push(out); old = out; keys = now;
      } }
    return shown[k] || {};
  }
  const trading = (k = st.k) => (P[k] ? P[k].map : data.end_map)?.x;
  const isWhite = (x) => x === x.toUpperCase(), turnNow = () => fenNow().split(" ")[1];
  const mateOn = (b, i) => { const e = (P[st.k] || {}).eval, m = e?.mate; return m !== null && m !== undefined && m !== 0 && Math.abs(m) <= 6 && (m > 0) !== isWhite(b[i]); };
  const riskOn = (b, i) => { const l = Object.entries(mapNow()?.mv || {}).filter(([q]) => b[idx(q)] && isWhite(b[idx(q)]) === isWhite(b[i])).flatMap(([, x]) => x); const th = (P[st.k]?.lines || []).some((z) => z.kind === "threat" && /[+#]/.test(z.moves?.[0]?.san || "")) && (turnNow() === "w") === isWhite(b[i]) ? 0.2 : 0; return Math.max(th, l.length ? l.filter((x) => x[1] === 200).length / l.length : 0); };
  const kingMark = (b, i) => { const k = kingState(b, i, mateOn(b, i), riskOn(b, i)); return k.n === undefined ? KING[k.s][1] : `${k.n}/10`; };
  const KING = { safe: ["safe", "✓"], open: ["a bit open", "!"], danger: ["in danger", "!!"], active: ["active", "✓"], passive: ["far from the play", "–"] };
  const f1 = (x) => Math.max(0, x).toFixed(1), signed = (g) => (g > 0 ? "+" : "−") + Math.abs(g).toFixed(1);
  const sentence = (l) => { const x = l.join("; "); return x ? x[0].toUpperCase() + x.slice(1) + "." : ""; };
  // the way of the piece now on sq through the whole game: [{k: position, sq, v: worth}]
  function career(sq) {
    const out = [], add = (k, q) => { const v = trading(k) === q ? undefined : worth(k)[q]; if (v !== undefined) out.push({ k, sq: q, v }); };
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
      if (p.uci.slice(0, 2) === q) { if (p.uci.length > 4) break; q = p.uci.slice(2, 4); } else if (p.uci.slice(2, 4) === q) break; else if (r && r[0] === q) q = r[1];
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
  const NAME = { p: "pawn", ...PIECE };
  const side = (w) => (w ? "White" : "Black");
  // what a move costs, said with the reply that proves it
  function price(b, s, z) {
    if (z.c <= 3) return b[z.i] ? `takes the ${NAME[b[z.i].toLowerCase()]}` : "a good square now: it costs nothing";
    const x = b.slice(); x[z.i] = x[s]; x[s] = undefined;
    const to = /([a-h][1-8])[^a-h1-8]*$/.exec(z.r || ""), hit = /x/.test(z.r || "") && to ? x[idx(to[1])] : null;
    const c = (z.c / 10).toFixed(1), much = z.c === 200 ? "it runs into mate" : z.c >= 150 ? "it loses the game" : `it costs ${c} pawn${c === "1.0" ? "" : "s"}`;
    if (!z.r) return much;
    return `${much}: the answer is ${z.r}${/#/.test(z.r) ? ", mate" : hit && idx(to[1]) === z.i ? ", which takes it" : hit ? `, which takes the ${NAME[hit.toLowerCase()]} on ${to[1]}` : ""}`;
  }
  const past = (t) => t.replace(/^it (has|is|covers|attacks|guards|protects|stands|takes|aims|stops|supports|can)\b/, (_, v) => "it " + ({ has: "had", is: "was", covers: "covered", attacks: "attacked", guards: "guarded", protects: "protected", stands: "stood", takes: "took", aims: "aimed", stops: "stopped", supports: "supported", can: "could" })[v]).replace(/^it still stands/, "it still stood").replace(/ can take it$/, " could take it").replace(/ stands in its way$/, " stood in its way").replace(/ blocks its/, " blocked its").replace(/ closes the/, " closed the");
  // why the worth of the same piece changed with the last move
  function changed(sq, v) {
    if (!st.k) return "";
    const p = career(sq).find((x) => x.k === st.k - 1); if (!p) return "";
    const b1 = pieces(fenNow()), b0 = pieces(P[st.k - 1].fen), n = { p: 1, ...NORMAL }[b1[idx(sq)].toLowerCase()], d = v - p.v;
    if (Math.abs(d) < Math.max(0.5, 0.18 * n)) return "";
    const A = facts(b0, idx(p.sq)), B = facts(b1, idx(sq)), fresh = (x, y) => x.filter((z) => !y.some((q) => q.k === z.k)).map((z) => z.t);
    const why = d > 0 ? fresh(B.good, A.good) : fresh(B.bad, A.bad), gone = d > 0 ? fresh(A.bad, B.bad) : fresh(A.good, B.good);
    const last = P[st.k - 1], text = why.length ? `now ${why[0]}` : gone.length ? `before this ${past(gone[0])}` : last.uci.slice(2, 4) === sq ? "it has moved to another square" : /x/.test(last.san) ? "after the trade the pieces that are left have other jobs" : P[st.k]?.alternatives?.[0]?.san ? `the best line is now ${P[st.k].alternatives[0].san}, and this piece plays ${d > 0 ? "a bigger" : "a smaller"} part in it` : "";
    return ` <b>${d > 0 ? "Up" : "Down"} from ${p.v.toFixed(1)}</b> with ${esc(last.san)}${text ? `: ${esc(text)}` : ""}.`;
  }
  // the best move of a side, and whether everything else loses something: one urgent thing
  function urgent(b, w) {
    const l = Object.entries(mapNow()?.mv || {}).filter(([q]) => b[idx(q)] && isWhite(b[idx(q)]) === w).flatMap(([q, x]) => x.map(([t, c]) => ({ q, t, c }))).sort((x, y) => x.c - y.c);
    if (!l.length) return null;
    const p = b[idx(l[0].q)], pawn = p.toLowerCase() === "p", hit = !!b[idx(l[0].t)];
    return { q: l[0].q, san: `${pawn ? (hit ? l[0].q[0] : "") : p.toUpperCase()}${hit ? "x" : ""}${l[0].t}`, sure: l[0].c <= 3, next: l.find((x) => x.c >= 10 || x.q !== l[0].q || x.t !== l[0].t)?.c || 0, only: l.filter((x) => x.c < 15).length <= 2 && l.length > 6 };
  }
  // the reasons for a square, only what is new there and true
  function gains(b, s, i) {
    const x = b.slice(); x[i] = x[s]; x[s] = undefined;
    const pawnHit = attackers(x, i, !isWhite(b[s])).some((q) => x[q].toLowerCase() === "p"), now = attacks(b, s).map(name);
    return compare(b, s, i).up.filter((z) => !(pawnHit && /pawn can/.test(z.t)) && !(z.k === "king" && (z.t.match(/[a-h][1-8]/g) || []).every((q) => now.includes(q))));
  }
  function movePart(b, s, w) {
    const l = movesOf(st.sel), mine = (turnNow() === "w") === w, now = mine ? "" : `, if it were ${side(w)}'s turn`;
    if (!l.length) return `<p class="rv-text">${mine ? (attackers(b, b.indexOf(w ? "K" : "k"), !w).length ? `${side(w)} is in check, and this piece cannot help.` : "It has no legal move now.") : (mapNow()?.mv && Object.keys(mapNow().mv).some((q) => isWhite(b[idx(q)]) === w)) ? "It would have no legal move now." : `${side(!w)} is in check and must answer that first, so the moves of ${side(w)} are not shown.`}</p>`;
    const row = (z, t) => `<li><button class="rv-step${st.at === z.i ? " on" : ""}" data-at="${name(z.i)}"><b>${name(z.i)}</b> ${esc(t)}</button></li>`;
    const nice = (z) => { const u = b[z.i] ? null : gains(b, s, z.i)[0]; return b[z.i] ? price(b, s, z) : u ? u.t : "costs nothing"; };
    const good = l.filter((z) => z.c <= 3).slice(0, 3), U = urgent(b, w), better = U && U.sure && U.q !== st.sel ? ` Better first: ${U.san}.` : "";
    if (U && U.only && U.sure && U.q !== st.sel) return `<p class="rv-text"><b>One thing is urgent${now}:</b> ${U.san}. Nearly every other move loses something, so this ${NAME[b[s].toLowerCase()]} has to wait.</p>`;
    const looks = l.filter((z) => z.c >= 10 && gains(b, s, z.i).length && !compare(b, s, z.i).taken).sort((x, y) => gains(b, s, y.i)[0].w - gains(b, s, x.i)[0].w).slice(0, 2);
    return `${good.length ? `<p class="rv-text"><b>Good moves with it now${now}</b></p><ul class="rv-steps">${good.map((z) => row(z, nice(z))).join("")}</ul>` : l[0].c < 10 ? `<p class="rv-text"><b>Nothing urgent for it${now}.</b> Its best move is to ${name(l[0].i)}.${better}</p>`
        : `<p class="rv-text"><b>It should stay${now}:</b> every move with it costs something. The least bad is ${name(l[0].i)}: ${esc(price(b, s, l[0]))}.${better}</p>`}
      ${looks.length ? `<p class="rv-text"><b>Looks good, but there is no time for it</b></p><ul class="rv-steps">${looks.map((z) => row(z, `${gains(b, s, z.i)[0].t}, but ${price(b, s, z)}`)).join("")}</ul>` : ""}`;
  }
  function pieceCard() {
    const map = mapNow(), b = pieces(fenNow());
    if (!st.sel || !b[idx(st.sel)] || !map) return "";
    const s = idx(st.sel), t = b[s].toLowerCase(), w = isWhite(b[s]), v = worth()[st.sel], n = { p: 1, ...NORMAL }[t], F = t === "p" ? pawnFacts(b, s) : facts(b, s), z = st.at === null ? null : movesOf(st.sel).find((x) => x.i === st.at);
    let head, title = `The ${NAME[t]} on ${st.sel}`;
    if (t === "k") { const k = kingState(b, s, mateOn(b, s), riskOn(b, s)); title += `: ${KING[k.s][0]}${k.n === undefined ? "" : `, ${k.n} out of 10`}`; head = `${sentence(k.why)}`; }
    else if (trading() === st.sel) { title += ": being traded"; head = "It has just taken something and is taken back next. Its worth counts again when the trade is over."; }
    else if (v === undefined) head = "No number for it here.";
    else {
      title += `: worth ${v.toFixed(1)}`;
      const own = Object.entries(worth()).filter(([q]) => b[idx(q)] && isWhite(b[idx(q)]) === w && b[idx(q)].toLowerCase() !== "p").map(([q, x]) => ({ q, r: x / NORMAL[b[idx(q)].toLowerCase()] })).sort((x, y) => y.r - x.r);
      const place = t === "p" || own.length < 3 ? "" : own[0].q === st.sel && own[0].r >= 1.1 ? ` It does the most of ${side(w)}'s pieces.` : own[own.length - 1].q === st.sel && own[own.length - 1].r <= 0.9 ? ` It does the least of ${side(w)}'s pieces.` : "";
      head = `A ${NAME[t]} usually counts for ${n}. This one does ${v >= n * 1.4 ? "much more" : v >= n * 1.15 ? "more" : v <= n * 0.45 ? "far less" : v <= n * 0.85 ? "less" : "about that"}${v <= 0.1 * n ? ": it is lost, or the game no longer depends on it" : ""}.${place}${changed(st.sel, v)}`;
    }
    const big = Object.keys(map.v || {}).filter((q) => b[idx(q)] && isWhite(b[idx(q)]) === w && b[idx(q)].toLowerCase() !== "p").length;
    if (t !== "k" && t !== "p" && v >= n * 1.15 && !F.good.length && big <= 3) F.good.push({ t: `it is one of only ${big} piece${big === 1 ? "" : "s"} that ${side(w)} has left` });
    const good = t === "k" ? [] : F.good.slice(0, 3).map((x) => esc(x.t)), bad = t === "k" ? [] : F.bad.filter((x) => x.k !== "few" || !attackers(b, b.indexOf(w ? "K" : "k"), !w).length).slice(0, 3).map((x) => esc(x.t));
    const up = z ? (t === "p" ? [] : gains(b, s, z.i).slice(0, 2)) : [];
    return `<div class="rv-card rv-piece"><h3>${title}</h3>
      ${z ? `<div class="rv-at"><p class="rv-text"><b>To ${name(z.i)}:</b> ${esc(price(b, s, z))}.${up.length ? ` <span class="muted">There ${esc(up.map((x) => x.t).join("; "))}.</span>` : ""}</p></div>` : ""}
      <p class="rv-text">${head}</p>
      ${good.length ? `<p class="rv-text"><b>What it does.</b> ${sentence(good)}</p>` : ""}
      ${bad.length ? `<p class="rv-text"><b>What holds it back.</b> ${sentence(bad)}</p>` : ""}
      ${movePart(b, s, w)}
      ${t === "k" ? "" : careerPart(st.sel)}
      <p class="small muted">✓ on a square: the move costs nothing. −2.0: the move loses that much elsewhere on the board (in pawns).${t === "k" ? "" : " The worth is what the position would lose without the piece."}</p>
      <button class="btn small secondary" data-a="unsel">✕ Close</button></div>`;
  }
  // all pieces at once, while the numbers are on the board
  function valuesCard() {
    const map = mapNow();
    if (st.sel || !st.layers.has("values") || !map?.v || (st.puzzle && !st.shown)) return "";
    const b = pieces(fenNow()), l = Object.entries(worth()).map(([sq, v]) => ({ sq, v, x: b[idx(sq)] })).filter((z) => z.x && NORMAL[z.x.toLowerCase()]).map((z) => ({ ...z, d: z.v / NORMAL[z.x.toLowerCase()] - 1 }));
    const line = (z, up) => { const F = facts(b, idx(z.sq)), r = (up ? F.good : F.bad)[0]; return `<button class="rv-step" data-sel="${z.sq}"><b>${PIECE[z.x.toLowerCase()]} ${z.sq}: ${z.v.toFixed(1)}</b>${r ? ` <span class="muted">${esc(r.t)}</span>` : ""}</button>`; };
    const pawn = (w) => { const q = Object.entries(worth()).map(([sq, v]) => ({ sq, v })).filter((z) => b[idx(z.sq)] === (w ? "P" : "p") && z.v >= 1.5).sort((x, y) => y.v - x.v)[0]; return q ? `<li>Key pawn <button class="rv-step" data-sel="${q.sq}"><b>${q.sq}: ${q.v.toFixed(1)}</b> <span class="muted">${esc(pawnFacts(b, idx(q.sq)).good[0]?.t || "")}</span></button></li>` : ""; };
    const king = (w) => { const i = b.indexOf(w ? "K" : "k"), k = kingState(b, i, mateOn(b, i), riskOn(b, i)); return `<li>King <button class="rv-step" data-sel="${name(i)}"><b>${name(i)}: ${KING[k.s][0]}</b> <span class="muted">${esc(k.why[0] || "")}</span></button></li>`; };
    const each = (w) => { const m = l.filter((z) => (z.x === z.x.toUpperCase()) === w).sort((p, q) => q.d - p.d); if (!m.length) return `<ul class="rv-list">${pawn(w)}${king(w)}</ul>`;
      const hi = m[0].d >= 0.12 ? `<li><span class="rv-do">Best</span> ${line(m[0], true)}</li>` : "", z = m[m.length - 1], lo = z.d <= -0.12 ? `<li><span class="rv-dont">Worst</span> ${line(z, false)}</li>` : "";
      return `<ul class="rv-list">${hi}${lo || (hi ? "" : "<li>All about normal.</li>")}${pawn(w)}${king(w)}</ul>`; };
    const old = st.k ? worth(st.k - 1) : null, mv = P[st.k - 1]?.uci, ch = old ? l.map((z) => { const q = mv.slice(2, 4) === z.sq ? mv.slice(0, 2) : z.sq; return { ...z, c: old[q] === undefined ? 0 : z.v - old[q] }; }).filter((z) => Math.abs(z.c) >= 0.5).sort((p, q) => Math.abs(q.c) - Math.abs(p.c)).slice(0, 3) : [];
    return `<div class="rv-card rv-values"><h3>What the pieces are worth now</h3><div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div>${each(sd === "white")}</div>`).join("")}</div>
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
  // everything about the move just played (the "Explain" sheet)
  function explainHtml() {
    const now = P[st.k], p = P[st.k - 1];
    const chips = `<div class="rv-layers">${LAYERS.map(([k, l]) => `<label class="rv-chip"><input type="checkbox" data-layer="${k}" ${st.layers.has(k) ? "checked" : ""}> <span class="rv-sw rv-sw-${k}"></span>${l}</label>`).join("")}</div>`;
    if (!p) return `${chips}<div class="rv-card"><p class="rv-text">Each move is played on the board first and explained after it. Blue arrows show what that player wants next. Tap any piece for its story: what it is worth, why, and where it would be worth more or less.</p></div>${openingCard()}`;
    const mom = MOM.find((m) => +m.ply === +p.ply), brief = BRIEF[st.k];
    return `${chips}
      <div class="rv-card">
        <p class="rv-text">${esc(shortText(p))}</p>
        ${patternLine(p.pattern)}
        ${mom?.critical ? `<p class="rv-text small"><b>Critical moves:</b> ${esc(mom.critical)}.</p>` : ""}
        ${p.easier && !mom?.text.includes(p.easier) ? `<p class="rv-text small">${esc(p.easier)}</p>` : ""}
        ${mom?.ask ? `<p class="rv-rule"><b>Ask yourself:</b> ${esc(mom.ask)}</p>` : ""}
        ${mom?.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
        <button class="btn small secondary" data-a="full">Engine details ${st.full ? "▴" : "▾"}</button>
      </div>${compareCard(p)}${structureNow(p)}${brief ? briefCard(brief) : planNow(p)}${st.full ? engineCard(p) : ""}${now ? "" : endCard()}`;
  }
  function sheet() {
    const box = $(".rv-sheet"), was = box.dataset.kind || "";
    box.hidden = !st.sheet; box.dataset.kind = st.sheet || "";
    if (!st.sheet) { $(".rv-panel").innerHTML = ""; return; }
    $(".rv-sheethead b").textContent = st.sheet === "report" ? "Coach report" : "More about this move";
    $(".rv-panel").innerHTML = st.sheet === "report" ? (CV ? coachViewCard() : "") + openingCard() : explainHtml();
    if (was !== st.sheet) $(".rv-panel").scrollTop = 0;
  }

  // ---------- what the coach says under its picture
  function comment(p) {
    const mom = MOM.find((m) => +m.ply === +p.ply);
    return mom?.text || shortText(p);
  }
  function lineBubble() {
    const L = st.line, cur = st.j ? L.moves[st.j - 1] : null;
    return `<div class="rv-say"><span class="rv-tag l-${L.kind}">${esc(LINE_NAMES[L.kind] || "Line")}</span> <b>${esc(L.name)}</b></div>
      <div class="rv-lmoves">${L.moves.map((m, i) => `<button class="rv-lm${i < st.j ? " done" : ""}${i === st.j - 1 ? " cur" : ""}" data-j="${i + 1}">${esc(m.san)}</button>`).join(" ")}</div>
      <p class="rv-text">${cur ? (cur.note ? `<b>${esc(cur.san)}</b> ${esc(cur.note)}.` : "") : L.kind === "threat" ? "This is what the opponent would do if your move ignored it." : "Press Next to play the line on the board."}</p>`;
  }
  function moveBubble() {
    const p = P[st.k - 1], now = P[st.k];
    if (!p) return `<p class="rv-text">${esc(CV?.teach?.opening || (data.opening?.name ? `We start with the ${data.opening.name}.` : "Let's go through the game."))}</p><p class="rv-text muted">Press Next to play the first move.</p>`;
    const kind = kindOf(p), ls = linesNow(), rest = ls.map((l, i) => [l, i]).filter(([l]) => l.kind !== "best");
    const mom = MOM.find((m) => +m.ply === +p.ply), brief = BRIEF[st.k], plan = p.plan_now;
    return `<div class="rv-say">${icon(kind)}<b class="rv-verdict">${esc(p.num.replace("...", "…"))} ${esc(p.san)} ${VERDICT[kind]}</b><span class="rv-evchip">${esc(evalStr(p.eval_after))}</span></div>
      <p class="rv-text">${esc(comment(p))}</p>
      ${brief ? `<p class="rv-text"><b>The ${esc(brief.phase)} starts here.</b> ${esc(brief.stand || "")}</p>` : plan && !plan.same ? `<p class="rv-text"><i class="rv-sw rv-sw-plan"></i> <b>${esc(plan.side)}'s plan:</b> ${esc(plan.goal)}.</p>` : ""}
      ${mom?.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
      ${rest.length ? `<div class="rv-lines">${rest.map(([l, i]) => `<button class="btn small secondary rv-line l-${l.kind}" data-line="${i}">▶ ${esc(l.name)}</button>`).join("")}</div>` : ""}
      ${now ? "" : `<p class="rv-text"><b>That was the game: ${esc(data.result || "")}.</b> <button class="rv-link" data-a="report">Read the full report</button></p>`}`;
  }
  function retryBubble() {
    const p = P[st.k - 1], R = st.retry;
    return `<div class="rv-say"><b class="rv-verdict">Your turn: find a better move for ${p.color === "w" ? "White" : "Black"}</b></div>
      <p class="rv-text" id="rvTried">${esc(R.msg || `In the game, ${p.san} was played. Move a piece on the board.`)}</p>`;
  }
  // the best move in the position before the move just played, as a line to step through
  function bestLine() {
    const p = P[st.k - 1]; if (!p) return null;
    const l = (p.lines || []).find((x) => x.kind === "best"); if (l) return l;
    const a = p.alternatives?.[0];
    return a ? { name: `${a.san}: ${a.line}`, kind: "alt", start: p.fen, moves: a.moves || altMoves(p.fen, a.line) } : null;
  }
  function tried(from, to, promotion) {
    const p = P[st.k - 1];
    board.setFen(p.fen);
    const m = board.play({ from, to, promotion }); if (!m) return draw();
    const bare = (x) => String(x || "").replace(/[+#!?]+$/, "");
    const alts = p.alternatives || [], a = alts.find((x) => bare(x.san) === bare(m.san)), top = alts[0];
    const gap = a && top && a.eval?.wp !== undefined && top.eval?.wp !== undefined ? Math.abs(top.eval.wp - a.eval.wp) : null;
    const good = a && (a === top || (gap !== null && gap <= 3 && bare(a.san) !== bare(p.san)));
    st.retry = good ? { done: true, fen: board.fen(), last: [from, to], msg: a === top ? `Yes! ${m.san} is the best move here.` : `Good: ${m.san} is about as strong as ${top.san}.` }
      : { msg: bare(m.san) === bare(p.san) ? `${m.san} is what was played in the game. Try another move.` : `${m.san} is not the best here. Try again, or show the answer.` };
    draw(); bubble(); actions();
  }
  function bubble() {
    const b = $(".rv-play .rv-bubble");
    const piece = st.line || st.retry ? "" : pieceCard() || valuesCard();
    const row = st.row ? `<p class="rv-text"><b>${esc(st.row.k)}.</b> ${esc(st.row.t)}</p>` : "";
    b.innerHTML = st.line ? lineBubble() : st.retry ? retryBubble() : st.puzzle && P[st.k] && +st.puzzle.ply === +P[st.k].ply ? puzzleCard(st.puzzle) : piece || row || moveBubble();
    b.scrollTop = 0;
  }
  function actions() {
    const b = (a, sign, label, off) => `<button class="rv-act" data-a="${a}" ${off ? "disabled" : ""}><i>${sign}</i>${label}</button>`;
    const main = (a, label, off) => `<button class="rv-go" data-a="${a}" ${off ? "disabled" : ""}>${label}</button>`;
    const p = P[st.k - 1];
    $(".rv-acts").innerHTML = st.line ? b("lexit", "✕", "Close line") + b("prev", "‹", "Back") + main("next", "Next", st.j >= st.line.moves.length)
      : st.retry ? b("unretry", "✕", "Stop") + b("best", "★", "Answer", !bestLine()) + main(st.retry.done ? "carry" : "unretry", st.retry.done ? "Continue" : "Back to game")
      : b("explain", "💡", "Explain") + b("best", "★", "Best", !bestLine() || p?.cls === "best" || p?.cls === "book") + b("retry", "↺", "Retry", !p || !p.alternatives?.length || p.cls === "best" || p.cls === "book") + main("next", st.k ? "Next" : "Start", !P[st.k]);
  }
  function panel() { bubble(); actions(); sheet(); }

  // ---------- navigation
  const view = (v) => { st.view = v; $(".rv-app").dataset.view = v; };
  function render() {
    draw(); panel();
    el.querySelectorAll(".rv-mv").forEach((b) => b.classList.toggle("cur", +b.dataset.k === st.k - 1 && !st.line));
    const box = $(".rv-moves"), cur = box.querySelector(".rv-mv.cur") || (st.k ? null : box.firstElementChild);
    if (cur) box.scrollLeft = cur.offsetLeft - box.clientWidth / 2 + cur.clientWidth / 2;
  }
  function go(k) { view("move"); Object.assign(st, { k: Math.max(0, Math.min(N, k)), line: null, row: null, sel: null, at: null, puzzle: null, retry: null, sheet: null }); render(); }
  function openLine(L) { view("move"); st.line = L; st.sel = st.row = st.at = st.retry = st.sheet = null; st.j = L.kind === "refutation" && P[st.k - 1] && L.moves[0]?.uci === P[st.k - 1].uci ? 1 : 0; render(); }
  // a piece or a row of the briefing tapped in a sheet is shown on the board
  const onBoard = () => { view("move"); st.sheet = null; draw(); panel(); };
  function act(a) {
    if (a === "next") { if (st.line) { st.j = Math.min(st.line.moves.length, st.j + 1); render(); } else go(st.k + 1); }
    else if (a === "prev") { if (st.line) { if (st.j === 0) st.line = null; else st.j--; render(); } else go(st.k - 1); }
    else if (a === "first") go(0);
    else if (a === "last") go(N);
    else if (a === "start") go(0);
    else if (a === "back") { if (st.sheet) act("close"); else if (st.view === "move") { view("summary"); summary(); } else opts.onClose?.(); }
    else if (a === "explain") { st.sheet = "explain"; sheet(); }
    else if (a === "report") { st.sheet = "report"; sheet(); }
    else if (a === "close") { st.sheet = null; sheet(); }
    else if (a === "best") { const L = bestLine(); if (L) openLine(L); }
    else if (a === "retry") { st.retry = {}; st.line = st.sel = st.row = st.at = null; render(); }
    else if (a === "unretry") { st.retry = null; render(); }
    else if (a === "carry") go(st.k);
    else if (a === "flip") { st.orient = st.orient === "w" ? "b" : "w"; board.setOrientation(st.orient); render(); }
    else if (a === "lexit") { st.line = null; render(); }
    else if (a === "unsel") { st.sel = st.at = null; render(); }
    else if (a === "full") { st.full = !st.full; store.set("rvFull", st.full ? "1" : "0"); sheet(); }
    else if (a === "addpz") { const n = opts.addPuzzles((CV.exercises || []).map((x) => ({ ...x, game: `${H.White || "?"} - ${H.Black || "?"}`, date: H.Date || "" }))); const t = $("#rvAdded"); if (t) t.textContent = n ? `${n} added: they come back in Train → Puzzles.` : "Already in your puzzles."; }
    else if (a.startsWith("pz:")) { const m = MOM[+a.slice(3)]; go(+m.ply - 1); st.puzzle = m; st.shown = false; render(); }
    else if (a === "pzshow") { st.shown = true; render(); }
    else if (a.startsWith("lv:")) { setLevel(a.slice(3)); summary(); render(); st.sheet = "report"; sheet(); }
    else if (a === "pzexit") go(st.k + 1);
  }
  el.addEventListener("click", (e) => {
    const s = e.target.closest(".rv-board .sq");
    if (s && !st.retry) {                          // a piece: its map; the same piece or an empty square: close it
      const q = s.dataset.sq, can = st.sel && st.sel !== q && movesOf(st.sel).some((x) => x.i === idx(q)), open = !can && mapNow()?.v && pieces(fenNow())[idx(q)] && !(st.puzzle && !st.shown);
      const g = can && !(st.puzzle && !st.shown) ? true : null;
      if (g !== null) { st.at = st.at === idx(q) ? null : idx(q); draw(); panel(); }                 // another square: why it is worth more or less there
      else if (open || st.sel) { st.sel = open && st.sel !== q ? q : null; st.row = st.at = null; draw(); panel(); }
      return;
    }
    const t = e.target.closest("[data-pattern],[data-at],[data-sel],[data-a],[data-line],[data-row],[data-j],[data-k],[data-pos],[data-alt],[data-cmp]");
    if (!t || t.disabled || !el.contains(t) || t.closest(".rv-moves")) return;
    const d = t.dataset;
    if (d.pattern) opts.onPattern(d.pattern);
    else if (d.to !== undefined) { go(+d.to); st.sel = pieces(fenNow())[idx(d.at)] ? d.at : null; onBoard(); }  // the piece at another moment
    else if (d.at) { st.at = st.at === idx(d.at) ? null : idx(d.at); onBoard(); }
    else if (d.sel) { if (pieces(fenNow())[idx(d.sel)]) { st.sel = d.sel; st.at = null; onBoard(); } }
    else if (d.a) act(d.a);
    else if (d.line !== undefined) openLine(linesNow()[+d.line]);
    else if (d.row !== undefined) { const [c, sd, i] = d.row.split(":"); const r = BRIEF[c].sides[sd][+i]; st.row = st.row === r ? null : r; st.sel = null; onBoard(); }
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
  el.addEventListener("change", (e) => { const c = e.target.closest("[data-layer]"); if (!c) return; c.checked ? st.layers.add(c.dataset.layer) : st.layers.delete(c.dataset.layer); if (c.dataset.layer === "values") store.set("rvValues", c.checked ? "1" : "0"); draw(); bubble(); });
  const key = (e) => {
    if (!document.body.contains(el)) { document.removeEventListener("keydown", key); return; }
    if (e.target.closest && e.target.closest("input,textarea,select")) return;
    if (e.key === "ArrowRight") { act("next"); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { act("prev"); e.preventDefault(); }
    else if (e.key === "Home") act("first");
    else if (e.key === "End") act("last");
    else if (e.key === "Escape") { if (st.sheet) act("close"); else if (st.line) act("lexit"); else if (st.sel) act("unsel"); else if (st.retry) act("unretry"); }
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

  summary(); moves(); render();
  if (!opts.onClose) $(".rv-app").classList.add("rv-own");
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
  // a review fills the screen; "back" returns to the list
  const show = (data) => { view.innerHTML = ""; const d = document.createElement("div"); view.appendChild(d); mount(d, data, { orientation: orient(data), onPattern, addPuzzles, onClose: () => { view.innerHTML = ""; } }); };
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
