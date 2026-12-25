// Coach review: shows a game reviewed by research/scripts/review_game.py move by move.
// "Next" plays a move first; then the text explains it, on the position it leads to. Arrows: green = what was better,
// orange = what the opponent threatens now, blue = what the player who just moved wants next (reason and goal in the card).
// st.k = number of moves played: P[st.k - 1] is the move being explained, P[st.k] the next one. Where the middlegame and the
// endgame start, a card gives the big lines for both sides. Tapping a piece shows what it is worth here and on every other
// square. Every line (better move, why the move fails, the threat) can be stepped through on the board.
//   mount(el, data, opts)   one review (also used by the self-contained .html files)
//   reviewPage(root)        the app page: reviews in reviews/index.json, or open a review file
import { Board, IMG } from "./board.js";
import { kingSvg } from "./king.js";
import { attackers, attacks, facts, compare, pawnFacts, kingState, pawnWeak, swing, team, play, pinner } from "./piece_story.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CLS_TEXT = { best: "Best", good: "Good", inaccuracy: "Inaccuracy", mistake: "Mistake", blunder: "Blunder", book: "Theory" };
const LAYERS = [["best", "Better move"], ["threat", "Threat"], ["plan", "Plan"], ["values", "Piece values"], ["ready", "Who can move"]];
const LINE_NAMES = { best: "Better move", refutation: "Why it fails", threat: "The threat", alt: "Alternative", tactic: "The tactic", end: "What would follow", order: "The order of the moves" };
const LINE_COLORS = { refutation: "#c0392b", threat: "#e67e22", tactic: "#8e44ad" };
const PHASES = { opening: "Opening", middlegame: "Middlegame", endgame: "Endgame" };
const PIECE = { n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
const NORMAL = { n: 3, b: 3, r: 5, q: 9 };
const FILES = "abcdefgh";
const SIDES = [["white", "White"], ["black", "Black"]];
// the signs for the kind of move
const BOOK = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1 3q4-1.500 7 .800 3-2.300 7-.800v10q-4-1-7 1-3-2-7-1z" fill="currentColor"/></svg>`;
const SIGN = { best: "★", good: "✓", book: BOOK, inaccuracy: "?!", mistake: "?", blunder: "??", missed: "○", lesson: "!" };
const VERDICT = { best: "is best", good: "is good", book: "is theory", inaccuracy: "is inaccurate", mistake: "is a mistake", blunder: "is a blunder", missed: "misses a chance" };
const kindOf = (p) => (/#/.test(p.san) ? "best" : p.mark === "missed" ? "missed" : p.cls);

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
  const st = { view: "summary", tour: null, peek: null, sheet: null, retry: null, k: 0, line: null, j: 0, row: null, sel: null, at: null, layers: new Set(["best", "threat", "plan"]), orient: opts.orientation || data.orientation || "w", full: store.get("rvFull") === "1", puzzle: null, shown: false };
  if (opts.resume) for (const k of ["k", "sel", "at", "orient", "full", "layers", "view", "sheet", "tour", "hum"]) st[k] = opts.resume[k];      // the same page with better content
  if (!opts.resume) for (const k of ["best", "threat", "plan"]) if (store.get(`rvLayer.${k}`) === "0") st.layers.delete(k);
  if (!opts.resume && store.get("rvValues") === "1") st.layers.add("values");
  
  const CV0 = data.coach_view || null;
  const LV_NAMES = { beginner: "Beginner (under 1200)", club: "Club (1200–1800)", advanced: "Advanced (1800+)" };
  const mySide = st.orient === "b" ? "black" : "white";
  st.level = store.get("rvLevel") || CV0?.default_level?.[mySide] || "club";
  if (!opts.resume && (store.get("rvReady") ?? (st.level === "beginner" ? "0" : "1")) !== "0") st.layers.add("ready");
  let CV = CV0 ? (CV0.levels?.[st.level] || CV0) : null;
  let MOM = CV?.moments || [];
  // ---------- how it is said. beginner: moves in words, no long lines; club: as it is; advanced: with lines and numbers
  const PIECES = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight" }, SAN0 = /(?:\d+\.(?:\.\.)?\s?)?(O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8](?:=[QRBN])?|[a-h][18]=[QRBN])([+#]?)[!?]*/g;
  const moveWords = (m, c) => { const t = m.slice(-2), x = m.includes("x"), p = /=/.test(m) ? m.match(/([a-h][18])=/)[1] : t; return `${m === "O-O" || m === "O-O-O" ? "castling" : `${PIECES[m[0]] || "pawn"} ${x ? "takes" : "to"} ${p}${/=/.test(m) ? " with a new queen" : ""}`}${c === "+" ? " with check" : c === "#" ? " and mate" : ""}`; };
  function say(t) {
    if (!t || st.level !== "beginner") return t;
    let x = String(t).replace(/\s*\([^()]*\)/g, (z) => ((z.match(SAN0) || []).length > 1 || /pawns?\b|view|\d\.\d/.test(z) ? "" : z));      // lines and numbers between brackets
    x = x.replace(/; after \d+\.[^;]*?: /g, "; later ").replace(new RegExp(`(?:(?:${SAN0.source})[ ,]*){3,}`, "g"), (z) => { const f = z.match(SAN0); return `${f[0].trim()} and more `; });
    const seen = new Set();
    x = x.replace(SAN0, (z, m, c) => { if (seen.has(m)) return z; seen.add(m); return `${z} (${moveWords(m, c)})`; });
    const parts = x.split(/; /); if (parts.length > 2) x = `${parts.slice(0, 2).join("; ").replace(/[.;: ]+$/, "")}.`;
    return x.replace(/about [\d.]+ pawns? worse in all/g, "a lot worse").replace(/\s+([.,;:])/g, "$1").replace(/ {2,}/g, " ");
  }
  const deeper = (p) => {                           // for advanced players: the numbers and both lines
    if (st.level !== "advanced" || !p || !["inaccuracy", "mistake", "blunder"].includes(p.cls)) return "";
    const a = p.alternatives || [], r = (p.lines || []).find((l) => l.kind === "refutation"), cut = (x) => x.split(/\s+/).slice(0, 11).join(" ");
    return `<p class="rv-text small"><b>Lines.</b> ${a[0] ? `${esc(cut(a[0].line))} (${esc(evalStr(a[0].eval))})` : ""}${r ? `; played: ${esc(r.moves.slice(0, 8).map((m) => m.san).join(" "))} (${esc(evalStr(p.eval_after))})` : ""}${a[1] && a[1].uci !== p.uci ? `. Second choice: ${esc(a[1].san)} (${esc(evalStr(a[1].eval))})` : ""}.</p>`;
  };
  const setLevel = (lv) => { st.level = lv; CV = CV0.levels?.[lv] || CV0; MOM = CV.moments || []; store.set("rvLevel", lv); };
  // index of the first position of a phase (older review files counted from 1)
  const phaseAt = (ph) => { const v = data.phase_start?.[ph]; return v === null || v === undefined ? null : (data.version || 0) >= 5 ? v : v - 1; };
  const BRIEF = Object.fromEntries((data.briefing || []).map((c) => [c.ply, c]));
  const none = {}, mapNow = () => (st.line ? null : (P[st.k] ? P[st.k].map : data.end_map) || (opts.look ? none : null));
  const fenNow = () => P[st.k]?.fen || data.end_fen || P[N - 1]?.fen_after;
  const sideName = (sd) => H[sd === "white" ? "White" : "Black"] || (sd === "white" ? "White" : "Black");
  el.classList.add("rv");
  // the coach is the king of the player's own colour (king.js); his face follows the game from the player's side
  const YOU = opts.you === undefined ? !!data.orientation : opts.you;
  const isMine = (p) => (p.color === "w") === (mySide === "white");
  function mood() {
    if (st.tour !== null && !st.line && !st.retry) { const b = beat(); if (st.peek === null) { if (b.cover || (b.end && !b.mood)) { const v = st.view, k = st.k; st.view = "summary"; const m = mood0(); st.view = v; st.k = k; return b.mood || m; } if (b.mood) return b.mood; if (b.i === null || b.i === undefined) return "calm"; } }
    const m = mood0(), p = P[st.k - 1];
    if (!YOU || st.view === "summary" || st.retry || st.line || !p || st.k === N) return m;
    const e = p.eval_after || {}, sg = mySide === "white" ? 1 : -1, mate = e.mate ? e.mate * sg : 0, cp = (e.cp || 0) * sg;
    if (mate < 0 || (!mate && cp < -300)) return ["calm", "happy", "sly", "proud"].includes(m) ? (mate < 0 || cp < -700 ? "lost" : "grave") : m;
    return mate > 0 && m === "calm" ? "happy" : m;
  }
  function mood0() {
    if (st.view === "summary") { const r = data.result || H.Result, w = r === "1-0" ? "white" : r === "0-1" ? "black" : ""; return !YOU || !w ? "calm" : w === mySide ? "trophy" : "lost"; }
    if (st.retry) return st.retry.done ? "clap" : "think";
    if (st.puzzle && !st.shown) return "think";
    if (st.line || st.sel || !st.k) return "calm";
    if (st.k === N) { const r = data.result || H.Result; if (YOU && (r === "1-0" || r === "0-1")) return (r === "1-0") === (mySide === "white") ? "trophy" : "lost"; }
    const p = P[st.k - 1], k = kindOf(p), bad = k === "blunder" ? "shocked" : k === "mistake" || k === "missed" ? "worried" : k === "inaccuracy" ? "thinking" : "";
    if (!YOU || isMine(p)) return bad || (k === "best" ? "happy" : "calm");
    return k === "blunder" ? "idea" : ["mistake", "missed", "inaccuracy"].includes(k) ? "sly" : "calm";
  }
  // one short sentence in the coach's own voice before the explanation, only where something happened
  const SAYS = { mine: { blunder: ["Ouch, this one hurts.", "Stop here for a moment."], mistake: ["Careful here.", "Let's look at this one together."], inaccuracy: ["You had a bit more.", "Not bad, but there was better."], missed: ["You had a chance here."] },
    theirs: { blunder: ["This is your chance!", "Look closely: a gift."], mistake: ["Your opponent slips.", "Here you can profit."], inaccuracy: ["Your opponent gives you a little."], missed: ["You got away with one."] } };
  const lead = (p) => { const l = YOU && SAYS[isMine(p) ? "mine" : "theirs"][kindOf(p)]; return l ? l[p.ply % l.length] : ""; };
  const face = (sel, m) => { const c = $(sel); if (c && c.dataset.mood !== m) { c.dataset.mood = m; c.innerHTML = kingSvg(mySide, m); } };
  const HELP = { best: "The green arrow", threat: "The orange dashed arrow", plan: "The blue arrows 1, 2, 3", values: "What every piece is worth here", ready: "A dot on every piece with a good move" };
  const switches = () => `<div class="rv-layers">${LAYERS.map(([k, l]) => `<label class="rv-chip" title="${HELP[k]}"><input type="checkbox" data-layer="${k}" ${st.layers.has(k) ? "checked" : ""}> <span class="rv-sw rv-sw-${k}"></span>${l}</label>`).join("")}</div>`;
  const icon = (kind) => `<span class="rv-sign b-${kind}">${SIGN[kind] || ""}</span>`;
  el.innerHTML = `
    <div class="rv-app" data-view="summary">
      <header class="rv-top">
        <button class="rv-ic" data-a="back" aria-label="Back">←</button><b>Game review</b>
        <span><button class="rv-ic rv-onplay rv-showbtn" data-a="show" title="Choose what is shown on the board">◉<small>Show</small></button><button class="rv-ic rv-onplay" data-a="flip" title="Flip the board (f)">⇅<small>Flip</small></button><button class="rv-ic" data-a="tour" title="The story of the game, page by page">☰<small>Story</small></button></span>
      </header>
      <div class="rv-note"></div>
      <section class="rv-summary"><div class="rv-sumscroll"></div><div class="rv-foot"><button class="rv-go" data-a="start">Start review</button></div></section>
      <section class="rv-play">
        <div class="rv-talk"><div class="rv-coach"></div><div class="rv-bubble" aria-live="polite"></div></div>
        <div class="rv-boardwrap"><div class="rv-evalbar"><div class="rv-evalfill"></div></div><div class="rv-board"></div></div>
        <aside class="rv-show"><div class="rv-showhead"><b>Show on the board</b><button class="rv-link" data-a="show">What do the signs mean?</button></div>${switches()}</aside>
        <div class="rv-cover"></div>
        <div class="rv-strip"><div class="rv-moves"></div><div class="rv-prog"><i></i></div><div class="rv-tabs"></div></div>
        <nav class="rv-acts"></nav><div class="rv-tip" role="status" hidden></div>
      </section>
      <div class="rv-sheet" hidden><div class="rv-sheetbox"><div class="rv-sheethead"><b></b><button class="rv-ic" data-a="close" aria-label="Close">✕</button></div><div class="rv-panel"></div><div class="rv-foot"><button class="rv-go" data-a="close">Back</button></div></div></div>
    </div>`;
  const $ = (s) => el.querySelector(s);
  const board = new Board($(".rv-board"), { orientation: st.orient, interactive: false });
  const over = document.createElement("div");
  over.className = "rv-over";
  $(".rv-board").appendChild(over);

  // ---------- evaluation graph
  function graph(where = ".rv-summary .rv-graph") {
    const W = 600, Hh = 90;
    const pts = [N ? P[0].eval : null, ...P.map((p) => p.eval_after)].map((e, i) => [i, e ? e.wp : 50]);
    const x = (i) => (i / Math.max(1, pts.length - 1)) * W, y = (w) => Hh - (w / 100) * Hh;
    const area = `M0,${Hh} ` + pts.map(([i, w]) => `L${x(i).toFixed(1)},${y(w).toFixed(1)}`).join(" ") + ` L${W},${Hh} Z`;
    const marks = P.map((p, i) => ["mistake", "blunder", "inaccuracy"].includes(p.cls) ? `<circle cx="${x(i + 1).toFixed(1)}" cy="${y(p.eval_after?.wp ?? 50).toFixed(1)}" r="4" class="g-${p.cls}"/>` : "").join("");
    const box = $(where);
    box.innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none"><rect width="${W}" height="${Hh}" class="g-bg"/><path d="${area}" class="g-area"/><line x1="0" x2="${W}" y1="${Hh / 2}" y2="${Hh / 2}" class="g-mid"/>${marks}</svg>`;
    box.firstChild.addEventListener("click", (e) => { const r = e.currentTarget.getBoundingClientRect(); go(Math.round(((e.clientX - r.left) / r.width) * N)); });
  }

  // ---------- the first screen: how the game went
  function summary() {
    const S = data.summary || {};
    const count = (c, kind) => P.filter((p) => (p.color === "w" ? "white" : "black") === c && kindOf(p) === kind).length;
    const rows = [["best", "Best"], ["good", "Good"], ["book", "Theory"], ["missed", "Miss"], ["inaccuracy", "Inaccuracy"], ["mistake", "Mistake"], ["blunder", "Blunder"]];
    const mineToo = (t) => { if (!YOU || !t) return t; const me = mySide === "white" ? "White" : "Black", opp = me === "White" ? "Black" : "White";
      return t.replace(/^.*? \((White|Black)\) won in/, (_, w) => (w === me ? "You won in" : "You lost in")).replace(/Serious mistakes: White (\d+), Black (\d+)/, (_, w, b) => `Serious mistakes: you ${me === "White" ? w : b}, your opponent ${me === "White" ? b : w}`); };
    const say = mineToo(CV?.summary) || CV?.teach?.story?.[0] || CV?.main_story || `The game ended ${data.result || ""}. Let's go through it.`;
    const elo = (n) => (H[n + "Elo"] && H[n + "Elo"] !== "?" ? `<small class="muted">${esc(H[n + "Elo"])}</small>` : "");
    $(".rv-sumscroll").innerHTML = `
      <div class="rv-talk"><div class="rv-coach"></div><div class="rv-bubble">${esc(say)}</div></div>
      <div class="rv-graph" title="Winning chances for White (tap to jump)"></div>
      <table class="rv-score">
        <tr><th></th>${SIDES.map(([c, n]) => `<th title="${esc(H[n] || n)}"><span><i class="rv-dot ${c}"></i>${esc(H[n] || n)}</span>${elo(n)}${YOU && c === mySide ? "<em>you</em>" : ""}</th>`).join("")}</tr>
        <tr class="rv-acc"><td>Accuracy</td>${SIDES.map(([c]) => `<td><b class="${c}">${esc(S[c]?.accuracy ?? "–")}</b></td>`).join("")}</tr>
        ${rows.map(([k, l]) => `<tr><td>${icon(k)} ${l}</td>${SIDES.map(([c]) => `<td class="n-${k}">${count(c, k)}</td>`).join("")}</tr>`).join("")}
      </table>
      <p class="rv-meta">${esc([data.opening?.name, H.Date && !/\?\?/.test(H.Date) ? H.Date : "", data.result || H.Result].filter(Boolean).join(" · "))}</p>
      ${humanLine()}<button class="btn secondary rv-wide" data-a="tour">The story of the game, page by page</button>`;
    graph(); face(".rv-summary .rv-coach", mood());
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
    
    $(".rv-evalbar").classList.toggle("flip", st.orient === "b");
  }
  function overlay() {
    const map = mapNow(), sq = st.sel, b = map ? pieces(fenNow()) : [];
    let h = ""; const R = map && !sq && !st.line && st.layers.has("ready") ? ready(b) : null;
    if (map && !(st.puzzle && !st.shown)) for (let v = 0; v < 64; v++) {
      const i = st.orient === "w" ? (7 - Math.floor(v / 8)) * 8 + (v % 8) : Math.floor(v / 8) * 8 + (7 - (v % 8));
      let cls = "", txt = "";
      if (sq) {
        const z = movesOf(sq).find((x) => x.i === i);
        if (name(i) === sq) { cls = "here"; txt = b[i]?.toLowerCase() === "k" ? kingMark(b, idx(sq)) : worth()[sq] === undefined ? "" : trading() === sq ? "⇄" : worth()[sq].toFixed(1); }
        else if (z) { cls = z.c <= 3 ? "up2" : z.c <= 9 ? "eq" : z.c <= 19 ? "dn1" : "dn2"; txt = z.c <= 3 ? "✓" : z.c === 200 ? "mate" : `−${(z.c / 10).toFixed(z.c >= 100 ? 0 : 1)}`; if (st.at === i) cls += " at"; }
      } else if (st.layers.has("values") && b[i] && b[i].toLowerCase() === "p" && (worth()[name(i)] ?? 1) < 1.5 && pawnWeak(b, i)) { cls = "val lo"; txt = "weak";
      } else if (st.layers.has("values") && b[i]) {
        const x = b[i].toLowerCase(), val = trading() === name(i) ? undefined : worth()[name(i)], n = { p: 1, ...NORMAL }[x];
        if (x === "k") { const k = kingState(b, i, mateOn(b, i), riskOn(b, i)); cls = "val " + { safe: "", active: "hi", open: "lo", danger: "lo", passive: "" }[k.s]; txt = kingMark(b, i); }
        else if (val !== undefined && (x !== "p" || val >= 1.5)) { cls = "val " + (val >= n * 1.15 ? "hi" : val <= n * 0.85 ? "lo" : ""); txt = val.toFixed(1); }
      }
      if (!sq && R && R.show && R.men.has(i)) cls += R.only ? " only" : R.near.has(i) ? " can near" : " can";
      h += `<span class="${cls}">${txt === "" ? "" : `<b>${txt}</b>`}</span>`;
    }
    over.innerHTML = h;
  }
  function badge() {
    $(".rv-badge-on")?.remove();
    const p = P[st.k - 1];
    if (!p || st.line || st.retry || (st.tour !== null && st.peek === null && beat().i !== st.k - 1) || st.sel || (st.puzzle && !st.shown)) return;
    $(`.rv-board [data-sq=${p.uci.slice(0, 2)}]`)?.classList.add("from");
    const [x, y] = board._xy(p.uci.slice(2, 4));
    const b = document.createElement("span");
    b.className = "rv-badge-on";
    b.style.left = `${Math.min(x + 0.44, 7.9) * 12.5}%`; b.style.top = `${Math.max(y - 0.44, 0.02) * 12.5}%`;
    b.innerHTML = icon(kindOf(p));
    $(".rv-board").appendChild(b);
  }
  function draw() { draw0(); badge(); }
  function draw0() {
    $(".rv-board").classList.toggle("rv-inline", !!st.line);
    board.interactive = !!st.retry && !st.retry.done; board.intercept = board.interactive ? tried : null;
    if (st.retry) {
      const p = P[st.k - 1];
      board.setFen(st.retry.fen || p.fen, { last: st.retry.last || (st.tour !== null ? [p.uci.slice(0, 2), p.uci.slice(2, 4)] : null) }); evalBar(p.eval); over.innerHTML = ""; board.setArrows([]); board.setMarks(st.retry.hint ? { [st.retry.hint]: "hl" } : null);
      return;
    }
    if (st.line) {
      const L = st.line, mv = L.moves;
      const cur = st.j ? mv[st.j - 1] : null, nx = mv[st.j];
      board.setFen(cur ? cur.fen : L.start, { last: cur ? [cur.uci.slice(0, 2), cur.uci.slice(2, 4)] : null });
      const show = cur || nx, col = (st.j % 2 === 0 && cur) ? "#6b7280" : LINE_COLORS[L.kind] || "#0b9e3e";      // the move that is being talked about; the answers of the other side in grey
      board.setArrows([...(cur?.arrows || []), ...(show ? [{ from: show.uci.slice(0, 2), to: show.uci.slice(2, 4), color: col, opacity: cur ? 0.5 : 0.9 }] : [])]);
      board.setMarks(null); overlay();
      return;
    }
    const done = P[st.k - 1], now = P[st.k];
    board.setFen(fenNow(), { last: done && !(st.tour !== null && st.peek === null && beat().i !== st.k - 1) ? [done.uci.slice(0, 2), done.uci.slice(2, 4)] : null });
    evalBar(done ? done.eval_after : now?.eval);
    overlay();
    if (st.tour !== null) { const b = beat(); over.innerHTML = ""; board.setArrows(st.peek !== null ? [] : b.arrows || []); board.setMarks(st.peek !== null ? null : b.marks || null); return; }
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
    if (done && st.layers.has("best")) { const bad = !["best", "good", "book"].includes(kindOf(done)), top = done.alternatives?.[0]?.san?.replace(/[+#]/g, ""); if (bad || (top && comment(done).includes(top) && top !== done.san)) arrows.push(...(done.arrows || []).filter((a) => a.layer === "best").map((a) => ({ ...a, color: "#0b9e3e", opacity: 0.95 }))); }
    if (now && st.layers.has("threat")) arrows.push(...(now.arrows || []).filter((a) => a.layer === "threat").map((a) => ({ ...a, dash: true })));
    if (done?.plan_now && !done.plan_now.same && st.noPlan !== st.k && st.layers.has("plan") && !BRIEF[st.k]) for (const x of done.plan_now.steps) arrows.push(...x.arrows);
    board.setArrows(arrows);
    board.setMarks(null);
  }

  // ---------- one piece: its worth here and elsewhere
  // its moves now: [{i, c: what the move costs in tenths of a pawn, r: the reply that proves it}], the best first
  const mapAt = (k) => (st.line ? null : P[k] ? P[k].map : data.end_map);
  const movesOf = (sq, k = st.k) => (mapAt(k)?.mv?.[sq] || []).map(([t, c, r]) => ({ i: idx(t), c, r })).sort((x, y) => x.c - y.c);
  // the worth that is shown: it changes only when something about the piece changed, and a number far from normal has a reason on the board
  let shown = null;
  function worth(k = st.k) {
    if (!shown) { shown = []; let old = null, keys = null;
      for (let n = 0; n <= N; n++) {
        const home = pieces("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w"), calm = Math.min(1, home.filter((x, i) => x && pieces(P[n] ? P[n].fen : data.end_fen)[i] !== x).length / 8);
        const m = P[n] ? P[n].map : data.end_map, b = pieces(P[n] ? P[n].fen : data.end_fen), out = {}, now = {}, last = P[n - 1]?.uci, few = b.filter((x) => x && !"pk".includes(x.toLowerCase())).length <= 5;
        for (const [q, raw] of Object.entries(m?.v || {})) {
          const x = b[idx(q)]; if (!x) continue;
          const t = x.toLowerCase(), u = { p: 1, ...NORMAL }[t], F = t === "p" ? pawnFacts(b, idx(q)) : facts(b, idx(q));
          let v = raw;
          if (!F.bad.some((z) => z.k === "lost")) v = u + (v - u) * calm;      // hardly anything has moved: both sides are still the same
          if (F.bad.some((z) => z.k === "pin" || z.k === "lost")) v = Math.min(v, u);
          if (t === "p" && !F.good.some((z) => z.k === "passed")) v = Math.min(v, 1.9);
          if (t !== "p" && v > 1.3 * u && !F.good.some((z) => z.w >= 4)) v = 1.3 * u;     // no strong reason on the board: no extreme number
          if (!(v > u ? F.good : F.bad).length && !(few && v > u)) v = u + (v - u) * 0.4;
          // no piece that is on the board counts for nothing: half its worth while it can still act, more when it can be given up for something
          if (t !== "p") {
            const mine = (P[n] ? P[n].fen : data.end_fen).split(" ")[1] === (x === x.toUpperCase() ? "w" : "b"), g = mine ? offer(b, q, n) : null;
            v = Math.max(v, (F.bad.some((z) => z.k === "lost") && !mine ? 0.17 : 0.5) * u, g ? Math.min(u, raws(m, b, g.i)) : 0);
          }
          now[q] = [...F.good, ...F.bad].map((z) => z.k).sort().join();
          const was = old && last && last.slice(2, 4) !== q ? old[q] : undefined;
          if (was !== undefined && keys[q] === now[q] && Math.abs(v - was) < 0.5 * u) v = was + (v - was) * 0.25;
          out[q] = Math.round(v * 10) / 10;
        }
        // two equal pieces that can take each other: the one whose side does not want the trade is worth more
        for (const d of duels(b, n)) if (d.keep && out[d.keep] !== undefined && out[d.other] !== undefined) {
          const u = NORMAL[b[idx(d.keep)].toLowerCase()], mid = (out[d.keep] + out[d.other]) / 2, gap = Math.max(0.05 * u, Math.min(0.2 * u, d.gap / 10 / 4, Infinity), (out[d.keep] - out[d.other]) / 2);
          out[d.keep] = Math.round((mid + gap) * 10) / 10; out[d.other] = Math.round((mid - gap) * 10) / 10;
        }
        shown.push(out); old = out; keys = now;
      } }
    return shown[k] || {};
  }
  // the worth of a man that can be taken, as the board shows it
  const raws = (m, b, i) => { const t = b[i].toLowerCase(), v = m?.v?.[name(i)]; return t === "p" ? Math.min(1.9, Math.max(1, v ?? 1)) : { ...NORMAL }[t]; };
  // a good move that gives this piece for less: the square and what it takes
  function offer(b, q, n = st.k) {
    const s = idx(q), w = isWhite(b[s]), l = movesOf(q, n).filter((z) => z.c <= 3 && b[z.i] && VAL0[b[z.i].toLowerCase()] < VAL0[b[s].toLowerCase()]);
    return l.find((z) => attackers(play(b, s, z.i), z.i, !w).length) || null;
  }
  // [{keep, other, gap}]: equal pieces that attack each other; keep: the one that its side does not want to trade (null: no difference)
  function duels(b, n = st.k) {
    const out = [];
    for (let i = 0; i < 64; i++) {
      if (!b[i] || !isWhite(b[i]) || "PK".includes(b[i])) continue;
      for (const j of attacks(b, i)) {
        if (!b[j] || isWhite(b[j]) || b[j].toUpperCase() !== b[i] || !attacks(b, j).includes(i)) continue;
        const cw = movesOf(name(i), n).find((z) => z.i === j)?.c, cb = movesOf(name(j), n).find((z) => z.i === i)?.c;
        if (cw === undefined || cb === undefined || Math.abs(cw - cb) < 6) continue;
        out.push(cw > cb ? { keep: name(i), other: name(j), gap: cw - cb } : { keep: name(j), other: name(i), gap: cb - cw });
      }
    }
    return out;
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
  // the line that proves what a move costs, played out on a board of its own: [{san, uci, b: the board after it}]
  let scratch = null; const played = new Map();
  function follow(k, sq, z) {
    const key = `${k}${sq}${z.i}`; if (played.has(key)) return played.get(key);
    const f = (P[k]?.fen || data.end_fen).split(" "), w = isWhite(pieces(f.join(" "))[idx(sq)]), out = [];
    if ((f[1] === "w") !== w) { f[1] = w ? "w" : "b"; f[3] = "-"; }
    scratch = scratch || new Board(document.createElement("div"), { interactive: false });
    try {
      scratch.setFen(f.join(" "));
      for (const m of [{ from: sq, to: name(z.i), promotion: "q" }, ...(z.r || (P[k]?.alternatives?.[0]?.uci === sq + name(z.i) ? P[k].alternatives[0].line.replace(/\d+\.+/g, " ").trim().split(/\s+/).slice(1).join(" ") : "")).split(" ").filter(Boolean)]) { const r = scratch.chess.move(m); if (!r) break; out.push({ san: r.san, uci: r.from + r.to, took: r.captured, color: r.color, fen: scratch.chess.fen(), b: pieces(scratch.chess.fen()) }); }
    } catch { /* a line that cannot be played is not shown */ }
    played.set(key, out);
    return out;
  }
  // what the answer does
  function answer(L) {
    const r = L[1]; if (!r) return "";
    const i = idx(r.uci.slice(2, 4)), b0 = L[0].b, t = r.uci.slice(2, 4), here = t === L[0].uci.slice(2, 4), w = isWhite(r.b[i]), hits = r.b[i].toLowerCase() === "p" ? pawnFacts(r.b, i).good.filter((x) => x.k === "hit") : facts(r.b, i).good.filter((x) => /^(fork|hit)/.test(x.k));
    const own = [...b0.keys()].filter((q) => r.b[q] && isWhite(r.b[q]) !== w && r.b[q].toLowerCase() !== "k");
    const back = L[2]?.took && L[2].uci.slice(2, 4) === t, mv = VAL0[(L[0].b[idx(L[0].uci.slice(2, 4))] || "").toLowerCase()], rv = VAL0[L[2]?.took];
    let x = /#/.test(r.san) ? "mate" : r.took ? (back ? `which takes ${here ? "it" : `the ${NAME[r.took]} on ${t}`}, and ${L[2].san} takes back${r.took !== L[2].took ? `: the ${NAME[r.took]} for the ${NAME[L[2].took]}` : ""}` : here ? "which takes it" : `which takes the ${NAME[r.took]} on ${t}`) : /=/.test(r.san) ? "with a new queen" : /\+/.test(r.san) ? `with check${hits[0] ? `, and ${hits[0].t}` : ""}` : hits[0] ? `and ${hits[0].t}` : "";
    if (!x || x === "with check") { const pin = own.find((q) => pinner(r.b, q) === i && pinner(b0, q) !== i); if (pin !== undefined) x += `${x ? ", and it" : "which"} pins the ${NAME[r.b[pin].toLowerCase()]} on ${name(pin)} to the king`; else { const l = own.map((q) => facts(r.b, q).bad.find((y) => y.k === "lean" && y.t.includes(`on ${t} `) && !facts(b0, q).bad.some((o) => o.k === "lean")) && q).find((q) => q !== undefined && q !== false); if (l !== undefined) x += `${x ? "; " : "; "}${facts(r.b, l).bad.find((y) => y.k === "lean").t.replace("it moves", `the ${NAME[r.b[l].toLowerCase()]} on ${name(l)} moves`)}`; } }
    if (!x) {                                       // a quiet answer: the best thing it does for the other side
      const a = idx(r.uci.slice(0, 2)), good = swing(b0, a, i).good.filter((y) => y.w >= 3), more = b0[a] && b0[a].toLowerCase() !== "p" ? gains(b0, a, i).filter((y) => y.w >= 3) : [], y = good[0] || more[0];
      if (y && !/^the \w+ gets out/.test(y.t)) x = `and ${y.t}`;
    }
    const g = /#/.test(r.san) ? "" : prize(L, 1);
    return x + (g ? `${x ? "; " : ""}${g}` : "");
  }
  // the biggest thing that the side of move number i wins later in the line, when it is more than it gives back
  function prize(L, i) {
    const net = (n) => (L[n]?.took ? VAL0[L[n].took] : 0), sum = (j) => { let x = 0; for (let n = i; n <= j; n += 2) x += net(n) - net(n + 1); return x; };
    for (const j of [i + 2, i + 4, i + 6, i + 8]) if (L[j] && /#/.test(L[j].san)) return `after ${L.slice(i + 1, j).map((m) => m.san).join(" ")}, ${L[j].san} is mate`;
    const c = [i + 2, i + 4].filter((j) => L[j]?.took && sum(j) - sum(i) >= 1).sort((p, q) => sum(q) - sum(p))[0];
    return c ? `after ${L.slice(i + 1, c).map((m) => m.san).join(" ")}, ${L[c].san} takes the ${NAME[L[c].took]}` : "";
  }
  const VAL0 = { p: 1, n: 3, b: 3, r: 5, q: 9 };
  const loss = (z) => { const c = (z.c / 10).toFixed(1); return z.c === 200 ? "it runs into mate" : z.c >= 150 ? "it loses the game" : st.level === "beginner" ? (z.c < 10 ? "it is a little worse than the best move" : z.c < 25 ? "it is worse, like giving away one or two pawns" : z.c < 60 ? "it is much worse, like losing a knight or a bishop" : "it is as bad as losing a rook or the queen") : `it is about ${c} pawn${c === "1.0" ? "" : "s"} worse than the best move`; };
  const take = (b, s, i) => { const x = play(b, s, i), back = attackers(x, i, !isWhite(b[s])).length > 0, p = b[s].toLowerCase(), q = b[i].toLowerCase(); return back && p !== "k" && VAL0[p] === VAL0[q] ? (p === q ? `trades ${NAME[p]}s` : `trades the ${NAME[p]} for the ${NAME[q]}`) : `takes the ${NAME[q]}`; };
  // what a move costs, said with the reply that proves it
  function price(b, s, z, k = st.k) {
    if (z.c <= 3) return b[z.i] ? take(b, s, z.i) : attackers(b, b.indexOf(isWhite(b[s]) ? "K" : "k"), !isWhite(b[s])).length ? "a good answer to the check" : "a good square now: it costs nothing";
    const L = follow(k, name(s), z), x = answer(L);
    return L[1] ? `${loss(z)}: the answer is ${L[1].san}${x ? `${/^(after|with)/.test(x) ? (x.startsWith("after") ? ";" : "") : ","} ${x}` : ""}` : loss(z);
  }
  // the squares where the other side takes something in the line
  const taken = (L) => [1, 3, 5].filter((n) => L[n]?.took).map((n) => idx(L[n].uci.slice(2, 4)));
  const bare = (x) => String(x || "").replace(/[+#]/g, "");
  // what the other side threatens in position k when the side to move does nothing: { san, n: tenths of a pawn, mate }
  function menace(k) {
    const l = (P[k]?.lines || []).find((x) => x.kind === "threat"), m = l && /\((?:mate in \d+|([\d.]+) pawns)\)/.exec(l.name);
    return m && l.moves?.[0] ? { san: bare(l.moves[0].san), n: m[1] ? Math.round(m[1] * 10) : 200, mate: !m[1] } : null;
  }
  // the first thing to say about a move that costs something: a threat that it ignores, a capture it does not answer, a chance it leaves out
  function point(b, s, z, k) {
    if (z.c < 8 || !P[k] || (P[k].fen.split(" ")[1] === "w") !== isWhite(b[s])) return null;
    const T = menace(k), L = follow(k, name(s), z), U = urgent(b, isWhite(b[s]), k), r = bare(L[1]?.san);
    if (T && T.n >= 8 && r === T.san) return { k: "threat", t: `${L[1].san} was already the threat, and this move does not stop it` };
    if (!U?.sure || U.next < 8 || (U.q === name(s) && idx(U.t) === z.i)) return null;
    const y = movesOf(U.q, k).find((x) => x.i === idx(U.t)), B = follow(k, U.q, y), best = B[0]?.san || U.san, last = P[k - 1], miss = Math.min(z.c, U.next), rest = z.c - miss, gone = last && last.uci.slice(2, 4) === U.t && /x/.test(last.san);
    if (gone) return { k: "back", t: rest <= 5 ? `it does not take back on ${U.t}` : `it does not take back on ${U.t}, and it loses something more` };
    if (T && T.n >= 8 && bare(B[1]?.san) !== T.san) return rest <= 5 ? { k: "threat", t: `it does not deal with the threat ${T.san} as well as ${best} does` } : null;
    if (attackers(b, b.indexOf(isWhite(b[s]) ? "K" : "k"), !isWhite(b[s])).length) return null;
const chance = last && ["inaccuracy", "mistake", "blunder"].includes(last.cls), quiet = !/[x#+=]/.test(L[1]?.san || "x");
    if (chance) return rest <= 4 && quiet ? { k: "miss", t: `the last move, ${last.san}, was a mistake, and this move does not use it: ${best} does` } : rest >= 3 && miss >= 8 ? { k: "both", t: `about ${(miss / 10).toFixed(1)} of that is the chance that ${last.san} gave (${best}); the rest is lost by the move itself` } : null;
    return U.next >= 15 && U.only ? { k: "only", best, t: `every other move here costs ${(U.next / 10).toFixed(1)} pawns or more` } : null;
  }
  // what goes wrong elsewhere because of a move; the men that the answer uses or takes come first
  function harm(b, s, z, k, most) {
    const L = follow(k, name(s), z), hot = L.slice(1).flatMap((m) => [idx(m.uci.slice(0, 2)), idx(m.uci.slice(2, 4))]);
    const U = urgent(b, isWhite(b[s]), k), too = U ? swing(b, idx(U.q), idx(U.t)).bad.map((x) => x.k) : [];
    return once(swing(b, s, z.i).bad.filter((x) => !too.includes(x.k) && (!/^(hang|left)/.test(x.k) || taken(L).includes(x.q)) && (L[1]?.uci.slice(2, 4) !== name(z.i) || hot.includes(x.q)) && !(x.k.startsWith("self") && L[1])).map((x) => ({ ...x, w: x.w + (hot.includes(x.q) ? 6 : 0) })).filter((x) => x.w >= (z.c >= 10 ? 3 : 4)).sort((p, q) => q.w - p.w)).slice(0, most);
  }
  // one thing once: a text about a man that an earlier text already named is left out
  function once(l) {
    const seen = new Set();
    return l.filter((x) => { const t = typeof x === "string" ? x : x.t, men = t.match(/the \w+ on [a-h][1-8]/g) || [], key = /taken for nothing|out of danger/.test(t) ? "danger" : men[0] || t; if (seen.has(key) || men.some((m) => seen.has(m) && /attack|threat|weak|take|protect/.test(t))) return false; men.forEach((m) => seen.add(m)); seen.add(key); return true; });
  }
  // the better choice, compared with the move z: the same piece first, otherwise the best move of that side
  // the review's own reason for the best move of the side to move, when it gave one
  function told(k, uci) {
    const p = P[k]; if (!p || p.alternatives?.[0]?.uci !== uci) return "";
    const t = shortText(p), san = p.alternatives[0].san.replace(/[+#]/g, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (p.uci === uci) { const x = t.split(/(?<=[a-z0-9+)])\. /)[0].replace(/\.$/, ""); return x && x.length < 170 && !/better|instead|only|book|theory|best/i.test(x) ? x : ""; }
    const m = new RegExp(`${san}[+#]? was (?:clearly )?better: (.+?)(?:;|\\.(?:\\s|$))`).exec(t) || new RegExp(`misses ${san}[+#]?, which (.+?)(?:;|\\.(?:\\s|$))`).exec(t);
    return m && m[1].length < 170 ? m[1].replace(/ \([^)]*\)$/, "") : "";
  }
  function better(b, s, z, k) {
    const l = movesOf(name(s), k), a = l[0];
    let from = s, y = a;
    if (!(a && a.i !== z.i && a.c <= 5 && z.c - a.c >= 4)) { const U = urgent(b, isWhite(b[s]), k); if (!U || !U.sure || (U.q === name(s) && idx(U.t) === z.i)) return ""; from = idx(U.q); y = movesOf(U.q, k).find((x) => x.i === idx(U.t)); }
    const S = swing(b, from, y.i), bad = swing(b, s, z.i).bad, keep = bad.filter((x) => x.keep && x.w >= 3.5 && !(x.k.startsWith("self") && from !== s) && !(x.q === from && S.good.length) && !S.bad.some((q) => q.k === x.k)).map((x) => x.keep), san = follow(k, name(from), y)[0]?.san || name(y.i);
    const own = S.good.some((x) => x.k.startsWith("castle")) ? [] : from === s || b[from].toLowerCase() !== "p" ? (b[from].toLowerCase() === "p" ? [] : gains(b, from, y.i).filter((x) => x.w >= 3 && !(/taken for nothing/.test(x.t) && S.good.some((q) => q.k.startsWith("out")))).map((x) => x.t)) : [];
    const M0 = menace(k), B = follow(k, name(from), y), stops = M0 && M0.n >= 8 && P[k] && (P[k].fen.split(" ")[1] === "w") === isWhite(b[s]) && B[1] && bare(B[1].san) !== M0.san && bare(B[1].san).slice(-2) !== M0.san.slice(-2) ? `it answers the threat ${M0.san}` : "", win = prize(B, 0);
    const own0 = told(k, name(from) + name(y.i)), dull = /^it (trades|has \d+ safe|has more)|with one step|no longer block|its own pawns/;
    const r = follow(k, name(s), z)[1], rf = r ? idx(r.uci.slice(0, 2)) : -1, rt = r ? idx(r.uci.slice(2, 4)) : -1, plain = own0 && own0.length < 26;
    const cure = !r || (from === s && rt === z.i) ? "" : y.i === rf && b[rf] ? `it takes the ${NAME[b[rf].toLowerCase()]} on ${name(rf)}, so ${r.san} is no longer possible` : r.took && from === rt ? `the ${NAME[b[from].toLowerCase()]} is no longer there to be taken by ${r.san}` : "";
    const why = own0 && !plain ? [...(stops && !/threat/.test(own0) ? [stops] : []), own0[0].toLowerCase() + own0.slice(1), ...(cure ? [cure] : [])].slice(0, 2) : once([...new Set([cure ? "" : stops, cure, win, b[y.i] && !(cure && y.i === rf) ? `it ${take(b, from, y.i)}` : "", ...S.good.slice(0, 1).map((x) => x.t), ...keep.slice(0, 1), ...own.slice(0, 1)].filter(Boolean))]).slice(0, 2);
    const L = follow(k, name(s), z)[1], busy = b[y.i] && !win && L && !L.took && !/[+#]/.test(L.san) && attackers(play(b, from, y.i), y.i, !isWhite(b[s])).length ? `${side(!isWhite(b[s]))} has to take back first` : "";
    if (busy && !own0) why.splice(1, 1, busy);
    if (why.every((x) => dull.test(x))) { for (let i = why.length - 1; i >= 0; i--) if (!/^it trades/.test(why[i])) why.splice(i, 1); const M = follow(k, name(from), y).map((m) => m.san); if (M.length > 2) why.push(`the line goes ${M.slice(0, 4).join(" ")}`); }
    return `<p class="rv-text"><b>${from === s ? `Better with this ${NAME[b[s].toLowerCase()]}` : "Better"}: <button class="rv-link" data-go="${name(from)}${name(y.i)}">${esc(san)}</button></b>${why.length ? `: ${esc(why.join(", and "))}` : ""}.</p>`;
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
    const last = P[st.k - 1], text = why.length ? `now ${why[0]}` : gone.length ? `before this ${past(gone[0])}` : last.uci.slice(2, 4) === sq ? "it has moved to another square" : /x/.test(last.san) ? (mapNow()?.hang?.[sq] ? "after the trade everything depends on it" : "after the trade the pieces that are left have other jobs") : "the rest of the board changed, not this piece";
    if (mapNow()?.hang?.[sq] && !P[st.k - 1].map?.hang?.[p.sq]) return ` <b>Up from ${p.v.toFixed(1)}</b> with ${esc(last.san)}: from here on the result hangs on it.`;
    return ` <b>${d > 0 ? "Up" : "Down"} from ${p.v.toFixed(1)}</b> with ${esc(last.san)}${text ? `: ${esc(text)}` : ""}.`;
  }
  // the best move of a side, and whether everything else loses something: one urgent thing
  function urgent(b, w, k = st.k) {
    const l = Object.entries(mapAt(k)?.mv || {}).filter(([q]) => b[idx(q)] && isWhite(b[idx(q)]) === w).flatMap(([q, x]) => x.map(([t, c]) => ({ q, t, c }))).sort((x, y) => x.c - y.c);
    if (!l.length) return null;
    const p = b[idx(l[0].q)], pawn = p.toLowerCase() === "p", hit = !!b[idx(l[0].t)];
    return { q: l[0].q, t: l[0].t, san: `${pawn ? (hit ? l[0].q[0] : "") : p.toUpperCase()}${hit ? "x" : ""}${l[0].t}`, sure: l[0].c <= 3, next: l.find((x) => x.c >= 10 || x.q !== l[0].q || x.t !== l[0].t)?.c || 0, only: l.filter((x) => x.c < 15).length <= 2 && l.length > 6 };
  }
  // the reasons for a square, only what is new there and true
  function gains(b, s, i) {
    const x = b.slice(); x[i] = x[s]; x[s] = undefined;
    const pawnHit = attackers(x, i, !isWhite(b[s])).some((q) => x[q].toLowerCase() === "p"), now = attacks(b, s).map(name);
    const back = b[i] && attackers(play(b, s, i), i, !isWhite(b[s])).length > 0;
    return compare(b, s, i).up.filter((z) => z.k !== "cover" && !(z.k.startsWith("path") && +z.k.slice(4) % 8 === s % 8) && !(back && !/^(path|need|stop|help)/.test(z.k)) && !(pawnHit && /pawn can/.test(z.t)) && !(z.k === "king" && (z.t.match(/[a-h][1-8]/g) || []).every((q) => now.includes(q))));
  }
  // the side to move: which men have a move that costs nothing
  function ready(b) {
    const w = turnNow() === "w", men = new Map();
    for (const q of Object.keys(mapNow()?.mv || {})) { const i = idx(q); if (!b[i] || isWhite(b[i]) !== w) continue; const l = movesOf(q).filter((z) => z.c <= 3); if (l.length) men.set(i, l); }
    // "only one" needs a clear margin: the best move of any other man costs half a pawn or more
    const rest = Object.keys(mapNow()?.mv || {}).filter((q) => b[idx(q)] && isWhite(b[idx(q)]) === w && !men.has(idx(q))).map((q) => movesOf(q)[0]?.c ?? 99);
    const only = men.size === 1 && Math.min(99, ...rest) >= 6, near = new Set();
    // one best piece, but another is close behind: that one gets a dot too, with what it costs
    if (men.size === 1 && !only) for (const q of Object.keys(mapNow()?.mv || {})) { const i = idx(q), z = b[i] && isWhite(b[i]) === w && !men.has(i) ? movesOf(q)[0] : null; if (z && z.c <= 5 && near.size < 3) near.add(i); }
    for (const i of near) men.set(i, [movesOf(name(i))[0]]);
    // a quiet position has many such men: the six that matter most (pieces before pawns, then what the move gives up)
    if (men.size > 6) { const rank = ([i, l]) => (b[i].toLowerCase() === "p" ? 100 : 0) + Math.min(...l.map((z) => z.c)); for (const [i] of [...men].sort((x, y) => rank(x) - rank(y)).slice(6)) men.delete(i); }
    return { w, men, only, near, show: men.size > 0 };
  }
  // how a move meets the threat: by check first, by taking the attacker, by guarding the square or by leaving it
  function meets(b, i, z) {
    const M = menace(st.k), l = M && (P[st.k].lines || []).find((x) => x.kind === "threat"), u = l?.moves[0].uci, L = follow(st.k, name(i), z);
    if (!u || M.n < 8 || !L[0] || (L[1] && bare(L[1].san) === M.san)) return "";
    const from = idx(u.slice(0, 2)), to = idx(u.slice(2, 4)), x = L[0].b, w = isWhite(b[i]), chk = /\+/.test(L[0].san) ? "it is check, and " : "";
    if (z.i === from) return `${chk}it takes the ${NAME[b[from].toLowerCase()]} that threatens ${M.san}`;
    if (i === to) return `${chk}it moves away from the threat ${M.san}`;
    if (x[to] && isWhite(x[to]) === w && attacks(x, z.i).includes(to) && !attacks(b, i).includes(to)) return `${chk}it guards ${name(to)} against the threat ${M.san}`;
    return `${chk}it answers the threat ${M.san}`;
  }
  const sanOf = (i, z) => follow(st.k, name(i), z)[0]?.san || name(z.i);
  function readyCard() {
    const map = mapNow();
    if (st.sel || st.line || !st.layers.has("ready") || !map?.mv || (st.puzzle && !st.shown)) return "";
    const b = pieces(fenNow()), R = ready(b), l = [...R.men].map(([i, z]) => ({ i, z, t: b[i].toLowerCase() }));
    if (!l.length) return "";
    const big = l.filter((x) => x.t !== "p"), show = (R.show ? l : big).sort((x, y) => (y.t !== "p") - (x.t !== "p")).slice(0, 6);
    const chk0 = attackers(b, b.indexOf(R.w ? "K" : "k"), !R.w).length > 0;
    const item = (x) => { const u = x.z.map((z) => ({ z, r: prize(follow(st.k, name(x.i), z), 0) || (b[z.i] ? take(b, x.i, z.i) : "") || swing(b, x.i, z.i).good.filter((q) => !chk0 || !q.k.startsWith("open"))[0]?.t || (x.t === "p" ? "" : gains(b, x.i, z.i)[0]?.t) || "" })), top = u.find((q) => q.r) || u[0], met = meets(b, x.i, top.z); if (met) top.r = [b[top.z.i] ? take(b, x.i, top.z.i) : "", met].filter(Boolean).join("; "); if (R.near.has(x.i)) top.r = [top.r, `${(top.z.c / 10).toFixed(1)} less good than the best move`].filter(Boolean).join("; "); return `<li><button class="rv-step" data-sel="${name(x.i)}"><b>${NAME[x.t]} ${name(x.i)}: ${x.z.slice(0, 3).map((z) => esc(sanOf(x.i, z))).join(", ")}${x.z.length > 3 ? "…" : ""}</b>${top.r ? ` <span class="muted">${x.z.length > 1 ? `${esc(sanOf(x.i, top.z))}: ` : ""}${esc(top.r)}</span>` : ""}</button></li>`; };
    const T = team(b, R.w), join = T.goal ? big.filter((x) => !T.goal.by.includes(x.i) && x.t !== "k").map((x) => ({ x, z: x.z.find((z) => attacks(play(b, x.i, z.i), z.i).includes(T.goal.q)) })).filter((x) => x.z).slice(0, 2) : [];
    const chk = attackers(b, b.indexOf(R.w ? "K" : "k"), !R.w).length > 0, head = chk ? `${side(R.w)} is in check. ${l.length === 1 && l[0].z.length === 1 ? "One answer is clearly the best." : "The good answers:"}` : l.length === 1 ? `Only one piece has a good move: the ${NAME[l[0].t]} on ${name(l[0].i)}.` : R.near.size ? `The best move is with the ${NAME[l.find((x) => !R.near.has(x.i)).t]} on ${name(l.find((x) => !R.near.has(x.i)).i)}; ${R.near.size === 1 ? "one other piece is" : "other pieces are"} close behind.` : R.show ? `${l.length} pieces have a move that costs nothing.` : "Most pieces have a good move: nothing is urgent.";
    return `<div class="rv-card rv-ready"><h3>${side(R.w)} to move</h3><p class="rv-text">${head}</p><ul class="rv-list">${show.map(item).join("")}</ul>
      ${T.goal ? `<p class="rv-text"><b>Working together.</b> <button class="rv-link${st.row?.team ? " on" : ""}" data-team="1">${sentence([esc(T.goal.text)])}</button>${join.length ? ` ${join.map(({ x, z }) => `The ${NAME[x.t]} on ${name(x.i)} can join from ${name(z.i)}.`).join(" ")}` : ""}</p>` : ""}
      ${T.home.filter((i) => !R.men.has(i)).length && st.k >= 12 ? `<p class="rv-text"><b>Not playing yet.</b> The ${T.home.filter((i) => !R.men.has(i)).map((i) => `${NAME[b[i].toLowerCase()]} on ${name(i)}`).join(" and the ")}.</p>` : ""}</div>`;
  }
  // a mistake: what the move did to the rest of the board, next to what the better move does
  function changedCard(p) {
    const k = st.k - 1, a = p.alternatives?.[0];
    if (!["inaccuracy", "mistake", "blunder"].includes(p.cls) || !a || a.uci === p.uci || !P[k]?.map?.mv) return "";
    const b = pieces(p.fen), s = idx(p.uci.slice(0, 2)), z = movesOf(p.uci.slice(0, 2), k).find((x) => x.i === idx(p.uci.slice(2, 4)));
    if (!z) return "";
    const said = shortText(p), l = harm(b, s, z, k, p.cls === "blunder" ? 4 : 2).filter((x) => !said.includes(x.t)), Y = swing(b, idx(a.uci.slice(0, 2)), idx(a.uci.slice(2, 4))), B0 = swing(b, s, z.i).bad;
    const plus = [...Y.good.slice(0, 2).map((x) => x.t), ...B0.filter((x) => x.keep && x.w >= 3.5 && !x.k.startsWith("self") && !Y.bad.some((q) => q.k === x.k)).slice(0, 1).map((x) => x.keep)].filter((x) => !said.includes(x));
    if (!l.length && !plus.length) return "";
    return `<div class="rv-card"><h3>What the move changed</h3>${l.length ? `<p class="rv-text"><b>After ${esc(p.san)}</b></p><ul class="rv-steps">${l.map((x) => `<li>${sentence([esc(x.t)])}</li>`).join("")}</ul>` : ""}${plus.length ? `<p class="rv-text"><b>With ${esc(a.san)} instead</b></p><ul class="rv-steps">${[...new Set(plus)].slice(0, 2).map((x) => `<li>${sentence([esc(x)])}</li>`).join("")}</ul>` : ""}</div>`;
  }
  function movePart(b, s, w) {
    if (!mapNow()?.mv) return `<p class="rv-text muted">The squares of this position are being calculated…</p>`;
    const l = movesOf(st.sel), mine = (turnNow() === "w") === w, now = mine ? "" : `, if it were ${side(w)}'s turn`;
    if (!l.length) return `<p class="rv-text">${mine ? (attackers(b, b.indexOf(w ? "K" : "k"), !w).length ? `${side(w)} is in check, and this piece cannot help.` : "It has no legal move now.") : (mapNow()?.mv && Object.keys(mapNow().mv).some((q) => isWhite(b[idx(q)]) === w)) ? "It would have no legal move now." : `${side(!w)} is in check and must answer that first, so the moves of ${side(w)} are not shown.`}</p>`;
    const row = (z, t) => `<li><button class="rv-step${st.at === z.i ? " on" : ""}" data-at="${name(z.i)}"><b>${name(z.i)}</b> ${esc(t)}</button></li>`;
    const chk = attackers(b, b.indexOf(w ? "K" : "k"), !w).length > 0;
    const nice = (z) => { const u = b[z.i] ? null : swing(b, s, z.i).good.filter((x) => !chk || !x.k.startsWith("open"))[0] || (b[s].toLowerCase() === "p" ? null : gains(b, s, z.i)[0]); return b[z.i] ? price(b, s, z) : u ? u.t : "costs nothing"; };
    const good = l.filter((z) => z.c <= 3).slice(0, 3), U = urgent(b, w), better = U && U.sure && U.q !== st.sel ? ` Better first: ${U.san}.` : "";
    if (U && U.only && U.sure && U.q !== st.sel && !good.length) return `<p class="rv-text"><b>One thing is urgent${now}:</b> ${U.san}. Nearly every other move loses something, so this ${NAME[b[s].toLowerCase()]} has to wait.</p>`;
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
    else if (v === undefined) head = opts.look ? "What it is worth is being calculated." : "No number for it here.";
    else {
      title += `: worth ${v.toFixed(1)}${t === "p" && v < 1.5 && pawnWeak(b, s) ? ", weak" : ""}`;
      const own = Object.entries(worth()).filter(([q]) => b[idx(q)] && isWhite(b[idx(q)]) === w && b[idx(q)].toLowerCase() !== "p").map(([q, x]) => ({ q, r: x / NORMAL[b[idx(q)].toLowerCase()] })).sort((x, y) => y.r - x.r);
      const duel = duels(b).find((d) => d.keep === st.sel || d.other === st.sel);
      const gift = (turnNow() === "w") === w ? offer(b, st.sel) : null;
      const place = t === "p" || own.length < 3 ? "" : own[0].q === st.sel && own[0].r >= 1.1 ? ` It does the most of ${side(w)}'s pieces.` : own[own.length - 1].q === st.sel && own[own.length - 1].r <= 0.9 ? ` It does the least of ${side(w)}'s pieces.` : "";
      const hang = map?.hang?.[st.sel], R = { won: "wins", lost: "loses", drawn: "only draws" }, [h1, h2] = (hang || "").split("-");
      head = `A ${NAME[t]} usually counts for ${n}. ${hang ? `<b>This one decides the game:</b> with it ${side(w)} ${h1 === "drawn" ? "holds the draw" : R[h1]}, without it ${side(w)} ${R[h2]}.` : ""}${hang ? "" : `This one does ${v >= n * 1.4 ? "much more" : v >= n * 1.15 ? "more" : v <= n * 0.45 ? "far less" : v <= n * 0.85 ? "less" : "about that"}${v <= 0.1 * n ? ": it is lost, or the game no longer depends on it" : ""}.`}${duel ? ` ${side(w)} ${duel.keep === st.sel ? "does not want" : "wants"} to trade it for the ${NAME[t]} on ${duel.keep === st.sel ? duel.other : duel.keep}: that trade is good for ${side(isWhite(b[idx(duel.other)]))}.` : ""}${gift ? ` Its best job now is to give itself up: ${sanOf(s, gift)} takes the ${NAME[b[gift.i].toLowerCase()]}, and that costs nothing. So it counts for at least what it takes with it.` : ""}${place}${changed(st.sel, v)}`;
    }
    const big = Object.keys(map.v || {}).filter((q) => b[idx(q)] && isWhite(b[idx(q)]) === w && b[idx(q)].toLowerCase() !== "p").length;
    if (t !== "k" && t !== "p" && v >= n * 1.15 && !F.good.length && big <= 3) F.good.push({ t: `it is one of only ${big} piece${big === 1 ? "" : "s"} that ${side(w)} has left` });
    const good = t === "k" ? [] : F.good.slice(0, 3).map((x) => esc(x.t)), bad = t === "k" ? [] : F.bad.filter((x) => x.k !== "few" || !attackers(b, b.indexOf(w ? "K" : "k"), !w).length).slice(0, 3).map((x) => esc(x.t));
    const win = z && z.c <= 3 ? prize(follow(st.k, st.sel, z), 0) : "", chk = attackers(b, b.indexOf(w ? "K" : "k"), !w).length > 0;
    const meet = z && z.c <= 3 && (turnNow() === "w") === w ? menace(st.k) : null, Lz = meet ? follow(st.k, st.sel, z) : [], met = meet && meet.n >= 8 && Lz[1] && bare(Lz[1].san).slice(-2) !== meet.san.slice(-2) ? [{ k: "meet", w: 10, t: meets(b, s, z) || `it answers the threat ${meet.san}` }] : [];
    const up = z ? [...met, ...(win ? [{ k: "win", w: 9, t: win }] : []), ...swing(b, s, z.i).good.filter((x) => (!chk || !x.k.startsWith("open")) && !(x.k.startsWith("save") && taken(follow(st.k, st.sel, z)).includes(x.q))), ...(t === "p" || (t === "k" && Math.abs(z.i - s) === 2) ? [] : gains(b, s, z.i))] : [], ups = once(!z || z.c <= 3 ? up : follow(st.k, st.sel, z)[1]?.uci.slice(2, 4) === name(z.i) ? [] : up.filter((x) => x.w >= (z.c >= 20 ? 4.5 : 3))).slice(0, z && z.c >= 20 ? 1 : 2), bads = z && z.c > 3 ? harm(b, s, z, st.k, z.c >= 20 ? 3 : z.c >= 10 ? 2 : 1) : [];
    const L = z && z.c >= 10 && !bads.length ? follow(st.k, st.sel, z) : [];
    const pt = z ? point(b, s, z, st.k) : null, hitAt = pt?.k === "threat" ? idx(follow(st.k, st.sel, z)[1]?.uci.slice(2, 4) || "a1") : -1;
    // room and squares are side matters when the main point is known
    if (pt) for (let i = bads.length - 1; i >= 0; i--) if (/^(shut|wake|weak|hole)/.test(bads[i].k)) bads.splice(i, 1);
    if (hitAt >= 0) for (let i = bads.length - 1; i >= 0; i--) if (bads[i].k === `left${hitAt}`) bads.splice(i, 1);
    return `<div class="rv-card rv-piece"><h3>${title}</h3>
      ${z ? `<div class="rv-at"><p class="rv-text"><b>To ${name(z.i)}:</b> ${esc(price(b, s, z))}.</p>
        ${ups.length ? `<p class="rv-text"><b>${z.c <= 3 ? "What it does" : "What looks good"}.</b> ${sentence(ups.map((x) => esc(x.t)))}</p>` : ""}
        ${pt ? `<p class="rv-text"><b>${{ threat: "The threat", back: "What it skips", miss: "What it misses", both: "Lost and missed", only: `Only ${pt.best} is good` }[pt.k]}.</b> ${sentence([esc(pt.t)])}</p>` : ""}
        ${bads.length ? `<p class="rv-text"><b>${z.c >= 20 ? "Why it is wrong" : z.c >= 10 ? "What goes wrong" : "The small cost"}.</b> ${sentence(bads.map((x) => esc(x.t)))}</p>` : L.length > 2 && !answer(L) && !pt ? `<p class="rv-text"><b>Not visible at once.</b> The line is ${esc(L.map((m) => m.san).join(" "))}.</p>` : ""}
        ${z.c > 3 ? better(b, s, z, st.k) : ""}${follow(st.k, st.sel, z).length > 1 ? `<button class="btn small secondary" data-a="tryline">▶ Play it on the board</button>` : ""}</div>` : ""}
      ${z ? `<p><button class="rv-link" data-at="${name(z.i)}">◀ All about this ${NAME[t]}</button></p>` : `<p class="rv-text">${head}</p>${mapNow()?.mv?.[st.sel]?.length ? `<p class="rv-text muted">On the board: ✓ costs nothing, −2.0 means that move loses about 2 pawns. Tap a square to hear why.</p>` : ""}`}
      ${!z && good.length ? `<p class="rv-text"><b>What it does.</b> ${sentence(good)}</p>` : ""}
      ${!z && bad.length ? `<p class="rv-text"><b>What holds it back.</b> ${sentence(bad)}</p>` : ""}
      ${z ? "" : movePart(b, s, w)}
      ${z || t === "k" ? "" : careerPart(st.sel)}
      ${z ? "" : `<p class="small muted">${t === "k" ? "" : "The worth is what the position would lose without the piece."}</p>`}
      <button class="btn small secondary" data-a="unsel">✕ Close</button></div>`;
  }
  // all pieces at once, while the numbers are on the board
  function valuesCard() {
    const map = mapNow();
    if (st.sel || !st.layers.has("values") || !map?.v || (st.puzzle && !st.shown)) return "";
    const b = pieces(fenNow()), l = Object.entries(worth()).map(([sq, v]) => ({ sq, v, x: b[idx(sq)] })).filter((z) => z.x && NORMAL[z.x.toLowerCase()]).map((z) => ({ ...z, d: z.v / NORMAL[z.x.toLowerCase()] - 1 }));
    const line = (z, up) => { const F = facts(b, idx(z.sq)), r = (up ? F.good : F.bad)[0]; return `<button class="rv-step" data-sel="${z.sq}"><b>${PIECE[z.x.toLowerCase()]} ${z.sq}: ${z.v.toFixed(1)}</b>${r ? ` <span class="muted">${esc(r.t)}</span>` : ""}</button>`; };
    const pawn = (w) => { const q = Object.entries(worth()).map(([sq, v]) => ({ sq, v })).filter((z) => b[idx(z.sq)] === (w ? "P" : "p") && z.v >= 1.5).sort((x, y) => y.v - x.v)[0]; return q ? `<li>Key pawn <button class="rv-step" data-sel="${q.sq}"><b>${q.sq}: ${q.v.toFixed(1)}</b> <span class="muted">${esc(pawnFacts(b, idx(q.sq)).good[0]?.t || "")}</span></button></li>` : ""; };
    const feeble = (w) => { const q = [...b.keys()].filter((i) => b[i] === (w ? "P" : "p") && (worth()[name(i)] ?? 1) < 1.5).map((i) => ({ i, t: pawnWeak(b, i) })).filter((z) => z.t).slice(0, 3); return q.map((z) => `<li>Weak pawn <button class="rv-step" data-sel="${name(z.i)}"><b>${name(z.i)}</b> <span class="muted">${esc(z.t)}</span></button></li>`).join(""); };
    const king = (w) => { const i = b.indexOf(w ? "K" : "k"), k = kingState(b, i, mateOn(b, i), riskOn(b, i)); return `<li>King <button class="rv-step" data-sel="${name(i)}"><b>${name(i)}: ${KING[k.s][0]}</b> <span class="muted">${esc(k.why[0] || "")}</span></button></li>`; };
    const each = (w) => { const m = l.filter((z) => (z.x === z.x.toUpperCase()) === w).sort((p, q) => q.d - p.d); if (!m.length) return `<ul class="rv-list">${pawn(w)}${feeble(w)}${king(w)}</ul>`;
      const hi = m[0].d >= 0.12 ? `<li><span class="rv-do">Best</span> ${line(m[0], true)}</li>` : "", z = m[m.length - 1], lo = z.d <= -0.12 ? `<li><span class="rv-dont">Worst</span> ${line(z, false)}</li>` : "";
      return `<ul class="rv-list">${hi}${lo || (hi ? "" : "<li>All about normal.</li>")}${pawn(w)}${feeble(w)}${king(w)}</ul>`; };
    const old = st.k ? worth(st.k - 1) : null, mv = P[st.k - 1]?.uci, ch = old ? l.map((z) => { const q = mv.slice(2, 4) === z.sq ? mv.slice(0, 2) : z.sq; return { ...z, c: old[q] === undefined ? 0 : z.v - old[q] }; }).filter((z) => Math.abs(z.c) >= 0.5).sort((p, q) => Math.abs(q.c) - Math.abs(p.c)).slice(0, 3) : [];
    return `<div class="rv-card rv-values"><h3>What the pieces are worth now</h3><div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div>${each(sd === "white")}</div>`).join("")}</div>
      ${ch.length ? `<p class="rv-text"><b>Changed by ${esc(P[st.k - 1].san)}:</b> ${ch.map((z) => `${z.x === z.x.toUpperCase() ? "White" : "Black"}'s ${PIECE[z.x.toLowerCase()]} on ${z.sq} ${signed(z.c)}`).join(", ")}.</p>` : ""}
      <p class="small muted">Tap a piece for its story.</p></div>`;
  }

  // ---------- the big lines at the start of a phase
  function briefCard(c) {
    if (!c) return "";
    const MORE = ["Second target", "Outposts", "Strongest piece", "Weakest piece", "Good trade", "Wants to play"], rows = (sd, more) => (c.sides?.[sd] || []).map((r, i) => MORE.includes(r.k) !== !!more ? "" : `<li><button class="rv-step${st.row === r ? " on" : ""}" data-row="${c.ply}:${sd}:${i}"><b>${esc(r.k)}.</b> ${esc(r.t)}</button></li>`).join("");
    return `<div class="rv-card rv-brief"><h3>${c.title ? esc(c.title) : `The ${c.phase} starts here`}</h3>
      <p class="small muted">${esc(c.start ? c.start[0].toUpperCase() + c.start.slice(1) + "." : "")}</p>
      <p class="rv-text">${esc(c.stand)}</p>
      ${c.sides?.white ? `<div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div><ul class="rv-steps">${rows(sd)}</ul>${rows(sd, true) ? `<details class="rv-part"><summary>More</summary><ul class="rv-steps">${rows(sd, true)}</ul></details>` : ""}</div>`).join("")}</div><p class="small muted">Tap a line to see it on the board, or tap a piece to see its best squares.</p>` : ""}
      ${c.kings ? `<p class="rv-text"><b>The kings.</b> ${esc(c.kings)}</p>` : ""}
      ${c.structure?.text ? `<p class="rv-text"><b>Pawn structure${c.structure.name ? `: ${esc(c.structure.name)}` : ""}.</b> ${esc(c.structure.text)}</p>` : ""}
      ${c.type ? `<p class="rv-text"><b>Type of ending: ${esc(c.type.name)}</b> ${/depends/.test(c.type.result) ? "" : ` (usually: ${esc(String(c.type.result).replace(/^usually /, ""))})`}. ${c.type.stronger === "both sides" ? "For both sides" : `For ${esc(c.type.stronger)}`}: ${esc(c.type.attack)}${c.type.defend ? ` For the defender: ${esc(c.type.defend)}` : ""}</p>` : ""}</div>`;
  }

  // ---------- the coach view: the game phase by phase, good and bad, key moments (with puzzles), lessons
  const patternLine = (z) => (z ? `<p class="rv-text rv-pattern"><span class="rv-tag">Pattern</span> <b>${esc(z.name)}.</b> ${esc(z.text)}${z.learn ? ` <span class="muted">${esc(z.learn)}</span>` : ""}${opts.onPattern ? ` <button class="rv-link" data-pattern="${esc(z.key)}">Your record with this pattern</button>` : ""}</p>` : "");
  const KIND = { missed: "missed chance", drift: "slow drift", decisive: "decisive", good: "good move", plan: "long-term idea", blunder: "blunder", mistake: "mistake", inaccuracy: "inaccuracy" };
  // a part of the start page; on a phone only the first parts are open
  const wide = () => !window.matchMedia || window.matchMedia("(min-width: 861px)").matches;
  const part = (title, html, open = false) => html ? `<details class="rv-part"${open || wide() ? " open" : ""}><summary>${title}</summary>${html}</details>` : "";
  const moments = (main) => { const l = MOM.map((m, i) => [m, i]).filter(([m]) => main === null || !!m.main === main); return l.length ? `<ol class="rv-moments">${l.map(([m, i]) => `<li><button class="rv-step" data-k="${+m.ply - 1}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.side)} · ${esc(KIND[m.kind] || m.kind)}</span><br>${esc(m.text)}${m.critical ? `<br><span class="small"><b>Critical moves:</b> ${esc(m.critical)}.</span>` : ""}</button>${m.puzzle ? ` <button class="btn small secondary" data-a="pz:${i}">Try it</button>` : ""}</li>`).join("")}</ol>` : ""; };
  // the first page, told by a teacher (research/cu/teacher.py): story, three moments in three steps, one aim per side, one habit
  // what players of this level find: one line for the game, and the box behind the label of a move
  function humanLine() {
    const H = opts.human; if (!H) return "";
    if (H.state === "wait") return `<p class="rv-human small muted">You will see it here as soon as the explanations are ready.</p>`;
    if (H.state === "off" && !H.summary().text) return H.asked ? `<p class="rv-human small"><button class="rv-link" data-a="humon">Which mistakes could you have found?</button></p>` : `<p class="rv-human">Which mistakes could you have found, and which are normal to miss at your level? <button class="btn small secondary" data-a="humon">Find out (${H.MB} MB, once)</button> <button class="rv-link small" data-a="humno">Not now</button></p>`;
    if (H.state === "error") return `<p class="rv-human small muted">The estimate of what players of your level find could not be made. <button class="rv-link" data-a="humon">Try again</button></p>`;
    const S = H.summary(); if (S.parts.some((x) => x.key === "unknown") && H.state !== "off") return `<p class="rv-human small muted">Still looking at your mistakes…</p>`; if (!S.text) return H.state === "busy" ? `<p class="rv-human small muted">${H.load < 1 ? `Loading the model of human play: ${Math.round(H.load * 100)}%` : "Looking at what players of your level find…"}</p>` : "";
    const mv = (k, t) => `<button class="rv-link" data-k="${k}">${esc(t)}</button>`, name = (k) => `${P[k].num.replace(/\.+$/, "")}${P[k].color === "w" ? "." : "..."}${P[k].san}`;
    return `<p class="rv-human"><b>${esc(S.lead)}</b> ${S.parts.map((x) => S.n === 1 || !["find", "normal", "hard"].includes(x.key) ? (x.moves.length === 1 ? mv(x.moves[0], x.text) : esc(x.text)) : `${esc(x.text)} (${x.moves.map((k) => mv(k, name(k))).join(", ")})`).join(", ")}.</p>`;
  }
  function humanBox(h) {
    const H = opts.human, me = H.levels[H.side === "w" ? "white" : "black"];
    return `<div class="rv-humbox"><p class="small">${h.more.map(esc).join("<br>")}</p><details class="rv-part"${st.lv ? " open" : ""}><summary>Is your level different?</summary><div class="rv-row"><span class="small">Your level: <b>${Math.round(me.elo)}</b> (Lichess rapid)${me.elo >= 2000 ? ". From 2000 on it is one level" : ""}</span><button class="btn small secondary" data-a="hum-">−100</button><button class="btn small secondary" data-a="hum+">+100</button></div>
      <div class="rv-row"><input type="number" class="rv-humnum" inputmode="numeric" min="100" max="3000" placeholder="or your rating" aria-label="Your rating"><select class="rv-humsys" aria-label="Where"><option value="chesscom rapid">Chess.com rapid</option><option value="chesscom blitz">Chess.com blitz</option><option value="lichess rapid">Lichess rapid</option><option value="lichess blitz">Lichess blitz</option><option value="fide classical">FIDE</option></select><button class="btn small secondary" data-a="humset">Use</button>${H.kept ? "" : `<button class="btn small secondary" data-a="humkeep">Keep this for all my ${esc(H.system.replace("chesscom", "Chess.com").replace("lichess", "Lichess").replace(/^fide.*/, "FIDE"))} games</button>`}</div></details></div>`;
  }
  function teachPart(T) {
    const both = (o, f) => SIDES.map(([sd]) => (o?.[sd] ? `<div><b>${esc(sideName(sd))}</b>${f(o[sd], sd)}</div>` : "")).join("");
    const go = (i, t) => `<button class="rv-link" data-k="${i}">${t}</button>`;
    return `<h4>The story of the game</h4>${T.story.map((x) => `<p class="rv-text">${esc(x)}</p>`).join("")}
      ${T.opening ? `<h4>The opening in this game</h4><p class="rv-text">${esc(T.opening)}</p>` : ""}
      ${T.moments.length ? `<h4>${["", "The moment", "The two moments", "The three moments"][T.moments.length]} that decided it</h4>${T.moments.map((m) => `<div class="rv-three"><p class="rv-text"><button class="rv-step" data-k="${m.idx}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.turn)}</span></button></p>
        ${[["What goes wrong", m.what], ["What happened", m.used], ["Better", m.better]].filter((x) => x[1]).map(([h, t]) => `<p class="rv-text"><b>${h}.</b> ${esc(say(t))}</p>`).join("")}${deeper(P[m.idx])}</div>`).join("")}` : ""}
      ${T.aims?.white || T.aims?.black ? `<h4>What to aim for when the middlegame starts</h4><div class="rv-two">${both(T.aims, (x) => `<p class="rv-text">${esc(say(x.text))} ${go(x.idx, "Show the position")}</p>`)}</div>` : ""}
      ${T.habits?.white || T.habits?.black ? `<h4>Take with you</h4><div class="rv-two">${both(T.habits, (x) => `<p class="rv-text">${esc(x.rule)} <span class="muted">${esc(say(x.here))}</span> ${go(x.idx, "Try it on the board")}</p>`)}</div>` : ""}`;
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
      ${CV0.levels ? `<div class="rv-levels">${Object.keys(LV_NAMES).map((k) => `<button class="btn small ${k === st.level ? "" : "secondary"}" data-a="lv:${k}">${LV_NAMES[k]}</button>`).join("")}</div><p class="small muted">${{ beginner: "Moves in words, short sentences, no long lines.", club: "Moves in chess notation, the main reason and the plan.", advanced: "With the lines, the evaluations and the second choice." }[st.level]} This also changes the comment on every move.</p>` : ""}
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
  const legendHtml = () => `<details class="rv-part rv-legend" open><summary>What do the signs on the board mean?</summary><ul class="rv-list"><li><b>Green arrow:</b> the better move.</li><li><b>Orange dashed arrow:</b> what the opponent threatens.</li><li><b>In a line:</b> the arrow is the move just played, grey for the other side's reply. Red shows what goes wrong or what is attacked.</li><li><b>Blue arrows:</b> the plan, in order 1, 2, 3.</li><li><b>Green dot on a piece:</b> it has a move that costs nothing.</li><li><b>Gold dot:</b> the only piece with a good move.</li><li><b>Numbers on the pieces:</b> what each piece is worth in this position. Green is more than usual, red is less.</li><li><b>Number next to the move:</b> who stands better, in pawns. Plus is for White, minus for Black. Tap it to see it in words.</li></ul></details>`;
  // everything about the move just played (the "Explain" sheet)
  function explainHtml() {
    const now = P[st.k], p = P[st.k - 1];
    const chips = `<div class="rv-card"><b>Show on the board</b>${switches()}</div>`, legend = legendHtml();
    if (!p) return `<div class="rv-card"><p class="rv-text">Each move is played on the board first and explained after it. Blue arrows show what that player wants next. Tap any piece for its story: what it is worth, why, and where it would be worth more or less.</p></div>${openingCard()}${legend}${chips}`;
    const hum = opts.human?.at(st.k - 1, st.level, st.lv) || null, mom = MOM.find((m) => +m.ply === +p.ply), brief = BRIEF[st.k];
    return `
      <div class="rv-card">
        <p class="rv-text">${esc(toYou(say(mom?.text)) || spoken(p, kindOf(p)))}</p>${hum ? `<p class="rv-text rv-humtext"><b>${esc(hum.chip)}.</b> ${esc(hum.text)}</p>${humanBox(hum)}` : ""}${deeper(p)}
        ${p.order ? `<p class="rv-text"><b>Why this order?</b> ${esc(toYou(say(p.order)))}</p>` : ""}
        ${patternLine(p.pattern)}
        ${mom?.critical && st.level !== "beginner" && (!hum || st.full) ? `<p class="rv-text small"><b>Critical moves:</b> ${esc(mom.critical)}.</p>` : ""}
        ${p.easier && !mom?.text.includes(p.easier) ? `<p class="rv-text small">${esc(p.easier)}</p>` : ""}
        ${mom?.ask ? `<p class="rv-rule"><b>Ask yourself:</b> ${esc(mom.ask)}</p>` : ""}
        ${mom?.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
        <button class="btn small secondary" data-a="full">Engine details ${st.full ? "▴" : "▾"}</button>
      </div>${changedCard(p)}${compareCard(p)}${structureNow(p)}${brief ? briefCard(brief) : planNow(p)}${readyCard()}${valuesCard()}${st.full ? engineCard(p) : ""}${now ? "" : endCard()}${legend}${chips}`;
  }
  function sheet() {
    const box = $(".rv-sheet"), was = box.dataset.kind || "";
    box.hidden = !st.sheet; box.dataset.kind = st.sheet || "";
    if (!st.sheet) { $(".rv-panel").innerHTML = ""; return; }
    $(".rv-sheethead b").textContent = st.sheet === "report" ? "Everything in one text" : st.sheet === "piece" ? "This piece" : st.sheet === "show" ? "Show on the board" : "More about this move";
    $(".rv-panel").innerHTML = st.sheet === "report" ? (CV ? coachViewCard() : "") + openingCard() : st.sheet === "piece" ? pieceCard() : st.sheet === "show" ? `<div class="rv-card rv-showcard">${switches()}</div>${legendHtml()}` : explainHtml();
    if (st.sheet === "report") { const w = document.createTreeWalker($(".rv-panel"), 4); while (w.nextNode()) { const t = w.currentNode; if (t.textContent.trim() && !t.parentElement.closest("button.btn")) t.textContent = st.level === "beginner" ? words(toYou(t.textContent)) : toYou(t.textContent); } }
    if (was !== st.sheet) $(".rv-panel").scrollTop = 0;
  }

  // ---------- the walk through the game after the last move: one idea at a time, always with its position on the board
  // a beat: { tab, title, icon, html, cap, k: position, i: the move that is shown, arrows, marks, line, retry, mood, cover, end }
  const plyOf = (n, dots, san) => P.findIndex((p) => p.num.replace(/\s/g, "") === n + dots && bare(p.san) === bare(san));
  const MOVE_RE = /(?<![a-h\d])(\d+)(\.\.\.|\.)\s?((?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O-O|O-O)[+#]?)([?!]*)/g;
  const refs = (t) => [...String(t).matchAll(MOVE_RE)].map((m) => plyOf(m[1], m[2], m[3])).filter((x) => x >= 0);
  // a move of the game inside a text becomes a button with the piece on it: tap it and it is on the board
  const chipText = (san, cap) => { const w = /^[a-h][1-8]/.test(san) ? `pawn to ${san.slice(0, 2)}` : words(san.replace(/=Q/, "")); return cap ? w[0].toUpperCase() + w.slice(1) : w; };
  const rich = (t0, cap = true) => { const t = String(t0).replace(MOVE_RE, (m, n, d, san) => (plyOf(n, d, san) < 0 ? san : m)); let out = "", at = 0; for (const m of String(t).matchAll(MOVE_RE)) { const i = plyOf(m[1], m[2], m[3]); out += esc(words(t.slice(at, m.index))); at = m.index + m[0].length;
    out += i < 0 ? esc(words(m[3])) : `<button class="rv-mchip" data-show="${i}"><img alt="" src="${IMG[pieceOf(P[i])]}">${esc(chipText(m[3], /(^|[.!?] )$/.test(t.slice(0, m.index)) && (m.index || cap)))}</button>`; { const dbl = new RegExp(`^,? takes the \\w+ on ${P[i].uci.slice(2, 4)}\\b`).exec(t.slice(at)); if (dbl && /x/.test(m[3])) at += dbl[0].length; }
    if (/^ (takes|trades|attacks|defends|gives|wins|brings|pins|forks|protects|threatens|covers|puts|opens|loses|allows)\b/.test(t.slice(at))) out += ", which"; } out += esc(words(String(t).slice(at))); return cap && /^([a-z]{2,}|[a-h]-pawn)/.test(out) ? out[0].toUpperCase() + out.slice(1) : out; };
  const pieceOf = (p) => { const x = /^[KQRBN]/.test(p.san) ? p.san[0] : /^O/.test(p.san) ? "K" : "P"; return p.color === "w" ? x : x.toLowerCase(); };
  // the move in words, for who does not read notation
  function inWords(p) {
    const who = YOU && isMine(p) ? "your" : p.color === "w" ? "White's" : "Black's", x = pieceOf(p).toLowerCase(), to = p.uci.slice(2, 4), hit = pieces(p.fen)[idx(to)];
    const what = /^O-O-O/.test(p.san) ? `${who} king castles on the queenside` : /^O-O/.test(p.san) ? `${who} king castles` : `${who} ${NAME[x]} ${hit ? `takes the ${NAME[hit.toLowerCase()]} on ${to}` : /x/.test(p.san) ? `takes a pawn in passing on ${to}` : `goes to ${to}`}`;
    return `Move ${parseInt(p.num, 10)}: ${what}${/=/.test(p.san) ? " and becomes a queen" : ""}${/#/.test(p.san) ? ", checkmate" : /\+/.test(p.san) ? ", check" : ""}`;
  }
  // the coach speaks to you: "Black was better" becomes "you were better" when you are Black
  const ME = mySide === "white" ? "White" : "Black";
  const VERB = { is: "are", was: "were", has: "have", stays: "stay", keeps: "keep", gets: "get", loses: "lose", wins: "win", takes: "take", plays: "play", wants: "want", needs: "need", stands: "stand", threatens: "threaten", does: "do", gives: "give" };
  function toYou(t) {
    if (!YOU || !t) return t || "";
    return String(t).replace(new RegExp(`\\b${ME}'s\\b`, "g"), "your").replace(new RegExp(`\\b${ME} (is|was|has|stays|keeps|gets|loses|wins|takes|plays|wants|needs|stands|threatens|does|gives|had|would|can|could|must|missed|gave|used|found|won|lost|let|made|answered|chose|took|went|resigned|castled|opened|came|got|played|started|will|should|then|now|still|also)\\b`, "g"), (_, v) => `you ${VERB[v] || v}`)
      .replace(new RegExp(`\\b(took|gave|gives|for|For|against|leaves|costs|cost|lets|let|allows|of|with) ${ME}(?=[ .,;:)])(?! (?:pawn|knight|bishop|rook|queen|king|piece))`, "g"), "$1 you").replace(new RegExp(`\\b(you (?!r)[^.;:,]*? and(?: soon)?) (${Object.keys(VERB).join("|")})\\b`, "gi"), (_, a, v) => `${a} ${VERB[v]}`).replace(/(\byou are [^;:,]*? and soon) wins/gi, "$1 win").replace(/(^|[.!?]\s+)(you)/g, (_, a, b) => a + "Y" + b.slice(1));
  }
  // a string of moves means little to most people: say it in words, the board shows it ("Show me")
  const SEQ = "(?:(?:\\d+\\.(?:\\.\\.)?)?(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O-O|O-O)[+#]?)(?: (?:\\d+\\.(?:\\.\\.)?)?(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O-O|O-O)[+#]?)+";
  function checked(t, k) {
    const b = pieces(fenAt(k));
    const shut = (f) => { const x = FILES.indexOf(f), l = [1, 2, 3, 4, 5, 6].map((r) => b[r * 8 + x]); return l.includes("P") && l.includes("p"); };
    return String(t).replace(/\bthe (?:half-)?open ([a-h])-file/g, (m0, f) => (shut(f) ? `the ${f}-file (once its pawns are traded)` : m0)).replace(/the ([a-h])-file \(once its pawns are traded\) and the ([a-h])-file \(once its pawns are traded\) for the rooks/, "the $1-file and the $2-file for the rooks, once their pawns are traded").replace(/(?:,? and |, | with )?(White|Black)'s king without its pawn cover/g, (m0, w) => { const q = b.indexOf(w === "White" ? "K" : "k"), up = w === "White" ? 8 : -8; let n = 0; for (const d of [-1, 0, 1]) for (const r of [1, 2]) { const z = q + d + up * r; if (z >= 0 && z < 64 && Math.abs((z % 8) - (q % 8)) <= 1 && b[z] === (w === "White" ? "P" : "p")) { n++; break; } } return n >= 2 ? "" : m0; })
      .replace(/they block each other/, () => { const q = [...String(t).matchAll(/\b[a-h][1-8]\b/g)].map((x) => idx(x[0])).filter((x) => /p/i.test(b[x] || "")); return q.some((x) => attacks(b, x).some((y) => q.includes(y) && b[y] !== b[x])) ? "they can take each other" : "they block each other"; });
  }
  const lessCode = (t) => String(t).replace(/([KQRBN]x([a-h][1-8]))([+#?!]*), and the answer was (?:[KQRBN]|[a-h])x\2[+#]?/g, "$1$3, and it was taken back").replace(new RegExp(` \\(${SEQ}\\)`, "g"), "").replace(/A locked chain ([a-h]\d)-([a-h]\d) against ([a-h]\d)-([a-h]\d)/g, "The pawns on $1 and $2 are locked against the ones on $3 and $4").replace(new RegExp(`: (?:after ${SEQ}|now \\S+) is a good answer`), "").replace(new RegExp(`: the best line goes ${SEQ}`), "").replace(new RegExp(`: after ${SEQ}\\.$`), ".").replace(new RegExp(`\\b([Aa])fter ${SEQ}(?![\\w-])`, "g"), (_, a) => `${a} few moves later`).replace(new RegExp(`: ${SEQ} wins`), " and soon wins").replace(/[;,]? (?:after \S+ )?a few moves later the king can no longer castle/g, "").replace(/(does nothing against [^,.]+), which trades (?:pawns|pieces)/g, "$1").replace(/ \(missed chance\)/g, "").replace(/: after \S+ and the exchanges that follow, /g, ": in the end ").replace(/,? and it gives the bishop on \S+ a diagonal/, "").replace(/, so the pawn structure is still open/, "").replace("the same set-up against almost everything", "usually with the same set-up").replace(/You started a path of its own/, "You started a path of your own").replace(/: the rook behind the passed pawn/, ": a rook belongs behind the passed pawn").replace(/(^|; )\d\. (?=[KQRBNa-hc])/g, "$1").replace(new RegExp(`^${ME}: `), YOU ? "You: " : `${ME}: `);
  const PN = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight" };
  const PATH = /(?<![\w-])([KQRBN]?)([a-h][1-8])((?:-[a-h][1-8])+)(?![\w-])/g, SAN = /(?<![\w.-])(\.\.\.)?(O-O-O|O-O|[KQRBN][a-h]?[1-8]?(x?)([a-h][1-8])|([a-h])x([a-h][1-8]))(=[QRBN])?([+#]?)(?![\w-])/g;
  const from = (m) => { const z = /^[KQRBN]([a-h]?[1-8]?)x?[a-h][1-8]/.exec(m); return z?.[1] ? (z[1].length > 1 ? ` on ${z[1]}` : /[a-h]/.test(z[1]) ? ` on the ${z[1]}-file` : /^R/.test(m) && !m.endsWith(z[1]) && !/[+#]$/.test(m) ? ` on ${m.slice(-2, -1)}${z[1]}` : ` on rank ${z[1]}`) : ""; };      // two pieces can go there: say which
  const words = (t) => String(t).replace(/chain ([a-h][1-8])-([a-h][1-8])/g, "chain on $1 and $2").replace(PATH, (_, p, a, r) => { const q = r.slice(1).split("-"); return `${p ? PN[p] : "pawn"} from ${a} ${q.length > 1 ? `via ${q.slice(0, -1).join(" and ")} ` : ""}to ${q[q.length - 1]}`; })
    .replace(SAN, (_, d, m, x, to, f, pt, pr) => (m === "O-O-O" ? "castling queenside" : m === "O-O" ? "castling" : f ? `${f}-pawn takes ${pt}` : `${PN[m[0]]}${from(m)} ${x ? "takes" : "to"} ${to}`) + (pr ? " and a new queen" : ""))
    .replace(/\.\.\.([a-h][1-8])/g, "pawn to $1").replace(/\bafter ([a-h][1-8])(?= and| the|,)/g, "after pawn to $1").replace(/break pawn from/g, "pawn break from").replace(/pawn break is pawn/g, "pawn break is the pawn").replace(/(castling(?: queenside)?) castles/g, "$1, which brings the king to safety")
    .replace(/((?:king|queen|rook|bishop|knight|[a-h]-pawn) (?:takes|to) [a-h][1-8]) takes the/g, "$1, which wins the").replace(/(takes [a-h][1-8]) takes it\b/g, "$1 and wins it").replace(/((?:takes|to) [a-h][1-8]) takes (it|back)\b/g, "$1, which takes $2").replace(/(\b[a-h][1-8]) (brings the pawn|prepares)/g, "pawn to $1, which $2").replace(/pawn pawn to/g, "pawn to").replace(/(wins|gives|takes|attacks) the pawn on ([a-h][1-8]) on \2/g, "$1 the pawn on $2").replace(/((?:king|queen|rook|bishop|knight|[a-h]-pawn) (?:takes|to) [a-h][1-8]) (trades|wins|gives|attacks|prepares|brings|defends|pins|forks|protects|threatens|covers|puts|opens|supports|blocks|stops|keeps|frees|makes|pushes)\b/g, "$1, which $2")
    .replace(/allows (king|queen|rook|bishop|knight|[a-h]-pawn) takes/g, "allows the $1 to take").replace(/against (king|queen|rook|bishop|knight|[a-h]-pawn) takes/g, "against the $1 taking").replace(/([.!?] )([a-z]{3,})/g, (_, a, b) => a + b[0].toUpperCase() + b.slice(1));
  function movesIn(t, fen) {                       // the moves a text names, as [from, to], when they can be seen on this board
    const out = [], b = pieces(fen); for (const [, p, a, r] of t.matchAll(PATH)) { let q = a; if (!b[idx(a)] || (p || "P") !== b[idx(a)].toUpperCase()) continue; for (const z of r.slice(1).split("-")) { out.push([q, z]); q = z; } }
    scratch = scratch || new Board(document.createElement("div"), { interactive: false });
    for (const [, , m, , , , , pr, chk] of t.replace(PATH, " ").matchAll(SAN)) for (const turn of ["", "x"]) { const f = fen.split(" "); if (turn) { f[1] = f[1] === "w" ? "b" : "w"; f[3] = "-"; } try { scratch.setFen(f.join(" ")); const z = scratch.chess.move(m + (pr || "")); if (z) { out.push([z.from, z.to]); break; } } catch { /* not possible here */ } }
    for (const [, d, q, q2] of t.matchAll(/(\.\.\.)([a-h][1-8])\b|\b([a-h][1-8])(?= break)/g)) { const f = fen.split(" "); f[1] = d ? "b" : "w"; f[3] = "-"; for (const g of [fen, f.join(" ")]) { if (g.split(" ")[1] !== f[1]) continue; try { scratch.setFen(g); const z = scratch.chess.move(q || q2); if (z) { out.push([z.from, z.to]); break; } } catch { /* not possible here */ } } }
    return out.filter((x, i) => out.findIndex((y) => y[0] === x[0] && y[1] === x[1]) === i).slice(0, 3);
  }
  const fenAt = (k) => P[k]?.fen || data.end_fen || P[N - 1]?.fen_after;
  const seen = (t) => { const plain = String(t).replace(MOVE_RE, " "), m = {}; for (const [, f] of plain.matchAll(/\b([a-h])-file/g)) for (let r = 1; r <= 8; r++) m[f + r] = "file"; if (/first squares?\b/.test(plain)) for (const q of ["b1", "g1", "c1", "f1", "b8", "g8", "c8", "f8"]) m[q] = "home"; for (const [q] of plain.matchAll(/\b[a-h][1-8]\b(?!-)/g)) m[q] = "hl"; if (/\bin the centre\b/i.test(plain) && !Object.keys(m).length) for (const q of ["d4", "e4", "d5", "e5"]) m[q] = "hl"; return Object.keys(m).length ? m : null; };
  const SMALL = window.innerHeight < 700, chunks = (t, max = SMALL ? 105 : 165) => { const out = []; for (const x of sentences(String(t || "").trim()).flatMap((y) => (y.length <= max ? [y] : y.split(/(?<=;)\s+/)))) { const l = out[out.length - 1]; if (l && l.length + x.length < max) out[out.length - 1] = `${l} ${x}`; else out.push(x); } return out.filter(Boolean).map((x) => (/^[a-h][1-8x]/.test(x) ? x : x[0].toUpperCase() + x.slice(1)).replace(/;$/, ".")); };
  const phaseName = (i) => { const m = phaseAt("middlegame"), e = phaseAt("endgame"); return e !== null && i >= e ? "endgame" : m !== null && i >= m ? "middlegame" : "opening"; };
  function phaseMarks() {
    return ["opening", "middlegame", "endgame"].map((ph) => {
      const of = P.map((p, i) => ({ p, i })).filter((x) => phaseName(x.i) === ph); if (!of.length) return null;
      const acc = (c) => { const l = of.filter((x) => x.p.color === c); return l.length ? l.reduce((a, x) => a + Math.max(0, Math.min(100, 103.17 * Math.exp(-0.04354 * (kindOf(x.p) === "best" || x.p.cls === "book" ? 0 : x.p.loss || 0)) - 3.17)), 0) / l.length : null; };
      const from = parseInt(of[0].p.num, 10), to = parseInt(of[of.length - 1].p.num, 10), L = CV?.phases?.find((x) => x.phase === ph), end = L?.lines.find((x) => /^At the end/.test(x)) || "";
      return { ph, from, to, w: acc("w"), b: acc("b"), end: end.replace(/^At the end of the \w+ /, "Afterwards ") };
    }).filter(Boolean);
  }
  const gradeOf = (a) => (a === null ? "" : a >= 96 ? "best" : a >= 90 ? "good" : a >= 82 ? "inaccuracy" : a >= 72 ? "mistake" : "blunder");
  let walkMemo = null;
  function walk() {
    if (walkMemo?.lv === st.level) return walkMemo.b;
    const B = [], T = CV?.teach || {}, ls = CV?.lessons || {}, mg = phaseAt("middlegame"), eg = phaseAt("endgame"), openEnd = mg ?? eg ?? Math.min(N, 16);
    // one beat per idea; n = at most so many beats of this text
    const heard = new Set(), fresh = (tab, t) => (tab === "Lessons" ? t : sentences(t).filter((x) => { const z = x.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); if (z.length > 28 && heard.has(z)) return false; heard.add(z); return true; }).join(" "));
    const add = (tab, title, text0, o = {}) => {
      const text = fresh(tab, lessCode(toYou(checked(text0, o.k ?? (o.i ?? -1) + 1)))).replace(/(\byou are .*? and soon) wins/i, "$1 win"); if (!text) return; if (SMALL && text.length > 130) o = { ...o, whole: false }; let k = o.k ?? null;
      for (const [n, x] of (o.whole ? [text] : chunks(text)).slice(0, o.max || 9).entries()) {
        const tr = /traded on move (\d+)/.exec(x), rt = tr ? P.findIndex((p) => parseInt(p.num, 10) === +tr[1] && /x/.test(p.san)) : -1, r = refs(x).length ? refs(x) : rt >= 0 ? [rt] : [], i = o.fix ? (n ? null : o.i) : o.k === undefined || n || rt >= 0 ? (r.length ? r[0] : n ? null : o.i ?? null) : null; if (i !== null) k = i + 1; else if (k === null) k = tab === "Opening" && B[B.length - 1]?.tab !== tab ? openEnd : B[B.length - 1]?.k ?? 0;
        const plain = x.replace(MOVE_RE, " "), list = [...plain.matchAll(SAN)].length >= 3;
        let marks = o.marks && Object.keys(o.marks).length ? o.marks : seen(x);
        const pp = /passed ([a-h])-pawn/.exec(plain); if (pp && !o.marks) { const w = /White's passed/.test(plain) || (/your passed/i.test(plain) && mySide === "white"), b = pieces(fenAt(k)), q = [...b.keys()].find((z) => b[z] === (w ? "P" : "p") && FILES[z % 8] === pp[1]); if (q !== undefined) marks = { ...(marks || {}), [name(q)]: "hl" }; }
        const kg = /\b(Your|your|White's|Black's|the) king\b/.exec(plain); if (!o.marks && kg && /king (?:is still|to safety|stayed|never castled|should castle|on [a-h][1-8]|gets safe)|king to safety/.test(plain)) { const w = kg[1] === "White's" || (/your/i.test(kg[1]) || kg[1] === "the" ? mySide === "white" : false), q = pieces(fenAt(k)).indexOf(w ? "K" : "k"), sq = (plain.match(/\b[a-h][1-8]\b/g) || []); marks = marks || {}; if (!sq.length) for (const x4 of ["d4", "e4", "d5", "e5"]) delete marks[x4]; marks[name(q)] = "hl"; }
        if (list) { const b = pieces(fenAt(k)); marks = {}; for (const m of plain.matchAll(SAN)) { const q = m[4] || m[6]; if (q && b[idx(q)]?.toUpperCase() === (m[5] ? "P" : m[2][0])) marks[q] = "hl"; } for (const [q] of plain.replace(SAN, " ").matchAll(/\b[a-h][1-8]\b/g)) if (b[idx(q)]) marks[q] = "hl"; }
        if (marks) { const b = pieces(fenAt(k)); marks = Object.fromEntries(Object.entries(marks).filter(([q, v]) => v !== "home" || /[nb]/i.test(b[idx(q)] || "")).map(([q, v]) => [q, v === "home" ? "hl" : v])); }
        const arrows = !n && o.arrows?.length ? o.arrows : (() => { const y = list ? (plain.match(/\b[a-h][1-8] break/g) || []).join(" ") :  plain, miss = /miss|was better|instead|against|allows/.test(y); let l = movesIn(y, fenAt(k)); if (!l.length && i !== null) l = movesIn(y, P[i].fen); return l.map(([a, b]) => ({ from: a, to: b, color: (o.red || /allows|against/.test(y)) && !(YOU && isWhite(pieces(fenAt(k))[idx(a)] || pieces(P[i ?? 0].fen)[idx(a)] || (mySide === "white" ? "p" : "P")) === (mySide === "white")) ? "#c0392b" : miss ? "#0b9e3e" : "#1f6fd1", opacity: 0.85 })); })();
        if (arrows.length && marks) for (const a of arrows) { delete marks[a.from]; if (marks[a.to] === "hl") delete marks[a.to]; }
        B.push({ tab, title, ...o, html: `${n === 0 && o.lead ? `<b>${esc(o.lead)}</b> ` : ""}${rich(n === 0 && /:$/.test(o.lead || "") && /^(?![KQRBN][a-h1-8x]*\d)[A-Z][a-z]/.test(x) && !/^(White|Black)/.test(x) ? x[0].toLowerCase() + x.slice(1) : x, !(n === 0 && /:$/.test(o.lead || "")))}`, i, k, marks: marks && Object.keys(marks).length ? marks : null, arrows });
      }
    };
    const key = new Set((T.moments || []).map((m) => m.idx));
    B.push({ tab: "Overview", title: "How the game went", cover: true, k: 0, html: "" });
    // the story, in the order of the game
    const tidy = (x) => x.replace(/^By move (\d+) (.+?), mainly through (\S+): (.*?)\.$/, (_, n, st0, mv, why) => `Then ${mv}: ${why}. By move ${n} ${st0}.`);
    const story = (T.story?.length ? T.story : CV?.main_story ? sentences(CV.main_story) : []).map(tidy).map((x, n) => ({ x, n, r: refs(x)[0] ?? (n ? null : -1) }));
    for (let n = 1; n < story.length; n++) if (story[n].r === null) story[n].r = /resigned|on the board\.$|lost on time|agreed|stalemate/.test(story[n].x) ? 1e4 : story[n - 1].r;
    const twice = (x) => { const r = refs(x)[0]; return r !== undefined && (key.has(r) || key.has(r - 1)) && /took \w+ from|cost a lot|let the chance slip/.test(x); };
    story.filter((z) => !twice(z.x)).sort((a, b) => a.r - b.r || a.n - b.n).forEach(({ x }, n) => {
      x = key.has(refs(x)[0]) && /^\d+\.+\S+ (?:took|cost|decided)/.test(x) ? x.replace(/: .*$/, ".") : x;
      const r = refs(x), p = r.length ? P[r[0]] : null, an = p && /decided the game/.test(x) ? (p.lines || []).find((l) => l.kind === "refutation")?.moves[1] : null, t = lessCode(x);
      const loserMoves = /resigned/.test(x) && (/White resigned/.test(x) ? "w" : "b") !== P[N - 1].color; if (/resigned\.$/.test(x) && data.end_line?.moves?.[0] && !loserMoves) x += " The arrow shows what was coming.";
      add("The story", "The story", an && /decided the game\.$/.test(t) ? `${t.slice(0, -1)}: the answer is ${an.san}.${(() => { const l = new RegExp(`^After ${SEQ}: (.*)$`).exec((T.moments || []).find((m) => m.idx === r[0])?.what || ""); return l ? ` A few moves later ${l[1]}` : ""; })()}` : x, { whole: x.length < 175, ...(r.length || n ? {} : { k: openEnd }) , ...(/resigned|on the board\.$/.test(x) && !r.length ? { k: N, arrows: data.end_line?.moves?.[0] && !loserMoves ? [{ from: data.end_line.moves[0].uci.slice(0, 2), to: data.end_line.moves[0].uci.slice(2, 4), color: "#c0392b", opacity: 0.85 }] : undefined } : {}) });
    });
    // the opening
    const O = CV?.phases?.find((x) => x.phase === "opening"), oe = (O?.lines || []).filter((x) => /^At the end/.test(x));
    for (const x of (O?.lines || []).filter((x) => !/^At the end|^When the opening ended/.test(x)).slice(0, 1)) add("Opening", "The opening", x, refs(x).length ? { max: 2 } : { k: openEnd, max: 2 });
    const ur = refs((O?.lines || [])[0] || ""), os = sentences((T.opening || "").replace(/ \d+\.+\S+ takes the pawn\.(?=\s|$)/g, "")).filter((x) => !refs(x).some((q) => ur.includes(q) || q > openEnd)).map((x) => (/first unusual move/.test(x) ? x.replace(/; (?:\d+\.+)?((?:[KQRBN][a-h]?x?)?[a-h]?x?[a-h][1-8][+#]?|O-O-O|O-O) (\w+s)\b/, (_, m, v) => `; the usual move is ${/^[a-h][1-8]/.test(m) ? `pawn to ${m}` : m}, which ${v}`).replace(/, which brings no piece out and does nothing in the centre/, "") : x)), group = (x) => (new RegExp(`^${ME}'s first unusual|mistake to remember|^Better was|^${ME}'s usual plan`).test(x) ? 2 : /^\S+ first unusual/.test(x) ? 3 : /in the centre/.test(x) ? 0 : /first squares?|had not castled/.test(x) ? 1 : 3), pick = [0, 1, 2].map((n) => os.filter((x) => group(x) === n));
    for (const l of pick.flatMap((q) => q.flatMap((x) => (/; the usual move is [^;]*which/.test(x) ? [[x.split("; the usual move is")[0] + "."], ["The usual move is" + x.split("; the usual move is")[1], refs(x)[0]]] : null)).some((z) => !z) || !q.length ? [q] : q.flatMap((x) => [[x.split("; the usual move is")[0] + "."], ["The usual move is" + x.split("; the usual move is")[1], refs(x)[0]]]))) if (l.length) { if (typeof l[1] === "number") { add("Opening", "The opening", l[0], { k: l[1], max: 1 }); continue; } const x = l.join(" "); add("Opening", "The opening", x, refs(x).length ? { max: 2 } : { k: openEnd, max: 1 }); }
    const MPL = data.master_plan;                  // what masters did from this position: a page for each side, with their arrows
    if (MPL) {
      const at = Math.min(N - 1, MPL.ply), mine = mySide, who = (sd) => (sd === mine ? (YOU ? "Your plan" : `${ME}'s plan`) : `${sd === "white" ? "White" : "Black"}'s plan`);
      add("Opening", "What masters do here", `${MPL.exact ? "This position" : "This pawn structure"} came up in ${MPL.games.toLocaleString("en")} master games. White scored ${MPL.score}%, so ${MPL.score >= 53 ? "White is the side pressing for more" : MPL.score <= 47 ? "Black is doing the pressing" : "neither side has had much more of it"}.`, { k: at, whole: true });
      for (const sd of mine === "black" ? ["black", "white"] : ["white", "black"]) {
        const rows = MPL[sd] || []; if (!rows.length) continue;
        for (let i = 0; i < rows.length; i += 3) { const part = rows.slice(i, i + 3); add("Opening", who(sd), part.map((r) => r.t).join(" "), { k: at, whole: true, arrows: part.flatMap((r) => r.arrows.map(([a, b]) => ({ from: a, to: b, color: "#1f6fd1", opacity: 0.85 }))), marks: Object.fromEntries(part.flatMap((r) => (r.marks || []).map((q) => [q, "hl"]))) }); }
      }
    }
    const pl = MPL ? null : data.opening_summary?.plans, plans = Array.isArray(pl) ? (pl.length ? [[data.opening_summary.plans_for || "both sides", pl]] : []) : Object.entries(pl || {});
    for (const [who, l] of plans.slice(0, 2)) if (/[a-h][1-8]/.test(l.slice(0, 2).join(" "))) add("Opening", "The usual plan", `${l.slice(0, 2).map((x) => (/^(?![KQRBN][a-h1-8x]*\d|Traxler|Hedgehog|Maroczy|Greek|King's|Queen's)[A-Z][a-z]/.test(x) ? x[0].toLowerCase() + x.slice(1) : x)).join(", or ")}.`, { k: Math.min(openEnd, Math.max(4, data.opening?.theory_until || 6)), max: 1, lead: `What ${who} usually ${/both/.test(who) ? "do" : "does"} in this opening:` });
    const firstPart = story.map((z) => z.x).slice(0, 2).join(" "); for (const x of oe) { const st0 = /the position was about equal|(?:White|Black) was [a-z ]+/.exec(x)?.[0]; if (!st0 || !firstPart.includes(st0)) add("Opening", "After the opening", x, { k: openEnd }); }
    { const f = B.findIndex((x) => x.tab === "Opening"); if (f >= 0) { B.push(...B.splice(f + 1).map((x, n) => [x, n]).sort((x, y) => (x[0].k ?? 0) - (y[0].k ?? 0) || x[1] - y[1]).map((x) => x[0]));
      const name0 = B[f]; if ((name0.i === null || name0.i === undefined) && Number.isInteger(data.opening?.theory_until)) name0.k = Math.min(openEnd, name0.k ?? openEnd, data.opening.theory_until, ...B.slice(f + 1).map((x) => x.k || 99));
      // short remarks about the same position are one page
      for (let n = B.length - 1; n > f + 1; n--) { const a = B[n - 1], b = B[n], plain = (x) => x.k === openEnd && (x.i === null || x.i === undefined) && !x.lead && !x.line; if (!plain(a) || !plain(b) || (a.html + b.html).replace(/<[^>]+>/g, "").length > (SMALL ? 170 : 250)) continue; Object.assign(a, { html: `${a.html} ${b.html}`, title: b.title, marks: a.marks || b.marks ? { ...(a.marks || {}), ...(b.marks || {}) } : null, arrows: [...(a.arrows || []), ...(b.arrows || [])] }); B.splice(n, 1); }
      for (let n = B.length - 1; n > f; n--) if (B[n].tab === "Opening" && /^(?:You|White|Black) had (?:a pawn|pawns) on [^.]*\.$/.test(B[n].html.replace(/<[^>]+>/g, ""))) B.splice(n, 1); } }
    // the moments that decided it
    (T.moments || []).forEach((m, n) => {
      const p = P[m.idx]; if (!p) return; const many = T.moments.length > 1, tab = many ? `Key moment ${n + 1}` : "Key moment", title = tab, rf = (p.lines || []).find((x) => x.kind === "refutation"), an = rf?.moves[1], bl = (p.lines || []).find((x) => x.kind === "best"), me = isMine(p), who = p.color === "w" ? "White" : "Black";
      const late = new RegExp(`^After ${SEQ}: (.*)$`).exec(m.what), what = late && an ? `The answer is ${an.san}. A few moves later ${late[1]}` : m.what;
      add(tab, title, what, { i: m.idx, fix: true, lead: YOU && me ? "Here it goes wrong for you." : `Here ${who} goes wrong.`, red: !/misses/.test(what), whole: what.length < 150, max: 1, arrows: /misses/.test(what) ? undefined : an ? [{ from: an.uci.slice(0, 2), to: an.uci.slice(2, 4), color: YOU && !me ? "#0b9e3e" : "#c0392b", opacity: 0.85 }] : [], line: rf, retry: m.idx + 1, note: m.turn.replace(/^\w+: /, "") });
      if (m.used) {
        const q = P[m.idx + 1], chance = q && /missed it|stronger was this|It was there/.test(m.used), a = q?.alternatives?.[0];
        if (chance && a) { const w = q.color === "w" ? "White" : "Black", it = /^[a-h][1-8]/.test(a.san) ? `pawn to ${a.san.slice(0, 2)}` : words(a.san), late = /(?:It was there|stronger was this): after [^,;]*, (?:\d+\.+)?(\S+) ([^;]*)/.exec(m.used), why = late ? null : (/(?:It was there|stronger was this): (?:\d+\.+)?\S+ ([^;]*)/.exec(m.used) || [])[1];
          const wv = /now \S+ takes the (\w+)|loses a (\w+)|wins an? (\w+)/.exec(m.what), win = wv && `wins a ${wv[1] || wv[2] || wv[3]}`; add(tab, title, `${w} missed the chance: ${it}${win || why ? `, which ${(win || why).replace(/\.$/, "")}` : late ? `; a few moves later ${words(bare(late[1])).replace(/^([a-h][1-8])$/, "pawn to $1")} ${late[2].replace(/\.$/, "")}` : ""}. Instead ${parseInt(q.num, 10)}${q.color === "w" ? "." : "..."}${q.san} was played.`, { k: m.idx + 1, whole: true, lead: "And in the game?", marks: { [a.uci.slice(2, 4)]: "hl" }, line: (q.lines || []).find((x) => x.kind === "best"), retry: m.idx + 2, arrows: [{ from: a.uci.slice(0, 2), to: a.uci.slice(2, 4), color: "#0b9e3e", opacity: 0.95 }, { from: q.uci.slice(0, 2), to: q.uci.slice(2, 4), color: "#6b7280", opacity: 0.75 }] });
        } else add(tab, title, `${m.used.split(/; (?=after|then)/)[0].replace(/\.$/, "")}.`, { i: Math.min(N - 1, m.idx + 1), lead: "And in the game?", line: rf, whole: true });
      }
      if (m.better) { const a = p.alternatives?.[0]?.uci || bl?.moves[0]?.uci; const bs = bl?.moves[0]?.san || p.alternatives?.[0]?.san, late = /^After /.test(m.better) && bs; add(tab, title, m.better, { k: m.idx, whole: true, lead: late ? `${me || !YOU ? "This was better" : `Better for ${who}`}: ${/^[a-h][1-8]/.test(bs) ? `pawn to ${bs.slice(0, 2)}` : words(bare(bs))}.` : me || !YOU ? "This was better:" : `Better for ${who}:`, mood: "happy", line: bl, arrows: a ? [{ from: a.slice(0, 2), to: a.slice(2, 4), color: "#0b9e3e", opacity: 0.95 }] : [], retry: m.idx + 1 }); }
    });
    // middlegame and endgame: what the position asked of both sides, on the board
    const mine = mySide, other = mine === "white" ? "black" : "white", whose = (sd) => (YOU ? (sd === mine ? "Your plan" : "Your opponent's plan") : `${sd === "white" ? "White" : "Black"}'s plan`), poss = (sd) => (YOU && sd === mine ? "your" : sd === "white" ? "White's" : "Black's");
    // "Ra8-c8 (to use the half-open c-file)" as a sentence of the coach, with only its own arrows
    const cap1 = (x) => x[0].toUpperCase() + x.slice(1);
    function steps(tab, sd, r, at, most, goal = "") {
      const t0 = r.t.replace(/\.$/, ""), ag = /^Against ([^:]+): /.exec(t0), used = new Set(), arrows = [], sane = (y) => words(toYou(y.replace(/^after [^:()]+: /, ""))), aft = (y) => { const z = /^after ([^:()]+): /.exec(y || ""); return z ? `after ${words(z[1]).replace(/^([a-h][1-8])/, "pawn to $1")}, ` : ""; };
      const list = t0.replace(/^Against [^:]+: /, "").split(/;\s+(?=\d\. )/).slice(0, most).map((y, n) => {
        const m = /^\d\. (\S+)(?: \((.*)\))?$/.exec(y.trim()); if (!m) return "";
        const pa = /^([KQRBN]?)([a-h][1-8](?:-[a-h][1-8])+)$/.exec(m[1]), sq = pa ? pa[2].split("-") : null, to = (m[1].match(/[a-h][1-8]/g) || []).pop();
        const hit = sq ? sq.slice(1).map((q, i) => [sq[i], q]) : /^O-O/.test(m[1]) ? [sd === "white" ? ["e1", /^O-O-O/.test(m[1]) ? "c1" : "g1"] : ["e8", /^O-O-O/.test(m[1]) ? "c8" : "g8"]] : (r.arrows || []).filter(([a, b]) => b === to && !used.has(a + b)).slice(0, 1);
        for (const [a, b] of hit) { used.add(a + b); arrows.push({ from: a, to: b, color: "#1f6fd1", opacity: 0.85, label: String(n + 1) }); }
        const mv = sq ? `${pa[1] ? PN[pa[1]] : "pawn"} from ${sq[0]} to ${sq[sq.length - 1]}${sq.length > 2 ? `, via ${sq.slice(1, -1).join(" and ")}` : ""}` : /^[a-h][1-8]/.test(m[1]) ? `pawn to ${m[1].slice(0, 2)}` : words(m[1]);
        const say = (ag && aft(m[2]).startsWith(`after ${words(ag[1]).replace(/^([a-h][1-8])/, "pawn to $1")}, `) ? "" : aft(m[2])) + mv; if (m[2] && !sane(m[2])) return cap1(say); return `${cap1(say)}${m[2] ? (/^to /.test(sane(m[2])) ? `, ${sane(m[2])}` : /^(there|where) /.test(m[2]) ? `: ${sane(m[2])}` : `: it ${sane(m[2])}`) : ""}`;
      }).filter(Boolean); if (sd !== mine) for (let n = list.length - 1; n > 0; n--) if (!/[:,]/.test(list[n])) list.splice(n, 1);
      if (!list.length || (list.length === 1 && !goal && !/[:,]/.test(list[0]))) return;
      const foe = sd === "white" ? "Black" : "White", lead = ag ? `If ${YOU && ME === foe ? "you play" : `${foe} plays`} ${words(ag[1]).replace(/^([a-h][1-8])/, "pawn to $1")} first:` : /passed pawn there/.test(goal) && !list.some((x) => /^Pawn/.test(x)) ? "First get ready for it:" : list.length > 1 ? "In this order:" : "First of all:";
      goal = goal.replace(/(?:^Play|play) in the centre: (the (?:half-)?open [a-h]-file) for the rooks/, (z, f) => `${z[0]}lay in the centre: the rooks belong on ${f}`);
      if (sd !== mine && YOU) goal = goal.replace(/^\S+ threat is (.*?), and that wins (.*?)(?: \([^)]*\))?: answer that first\.?$/, (_, a, z) => `You threaten ${a}, which wins ${z}. ${sd === "white" ? "White" : "Black"} has to answer that first.`);
      const page = ({ tab, title: sd === mine ? (YOU ? "Your plan" : `${ME}'s plan`) : `${YOU ? "Your opponent" : foe === "Black" ? "White" : "Black"} wants`, k: at, i: null, html: goal ? `<b>${esc(cap1(words(lessCode(toYou(goal)).replace(/^([a-h][1-8]) /, "pawn to $1 ")).replace(/:? see how .*$/, ".")))}</b> ${esc(lead)}` : esc(lead), list, arrows, marks: null });
      const long = (l) => (goal + lead + l.join("")).length + 12 * l.length;
      if (sd !== mine && list.length > 2 && long(list) > 215) { list.length = 2; page.arrows = arrows.filter((y) => +y.label < 3); }
      const room = SMALL ? 130 : 205; if (sd === mine && list.length > 1 && long(list) > room) {      // the reasons are what it is about: the last step gets a page of its own
        for (let from = 0; from < list.length;) {
          const head = from ? "And after that:" : goal + lead, len = (l) => (head + l.join("")).length + 12 * l.length; let n = list.length; while (n > from + 1 && len(list.slice(from, n)) > room) n--;
          B.push({ ...page, ...(from ? { html: "<b>And after that:</b>", start: from + 1 } : {}), list: list.slice(from, n), arrows: arrows.filter((y) => +y.label > from && +y.label <= n) }); from = n;
        }
      } else B.push(page);
    }
    function wants(tab, sd, r, at, most) {
      const slow = r.t.replace(/^Against [^:]+: /, "").replace(/\(after [^:()]+: /g, "(").split(/(?:Longer plan, when nothing urgent is going on|Later(?:, when nothing urgent is going on)?): /), items = (x) => x.replace(/^First the tactics on the board; then /, "").trim().replace(/\.$/, "").split(/;\s+(?![^()]*\))/).map((y) => y.replace(/^\d\. /, "").trim()).filter(Boolean);
      const l = [...items(slow[0] || "").map((x) => [x, false]), ...(slow[1] ? items(slow[1]).map((x) => [x, true]) : [])].slice(0, most);
      for (const [x, late] of l) { if (/castle/.test(x) && !/[Kk]/.test(pieces(fenAt(at))[sd === "white" ? 4 : 60] || "")) continue;
        const m = /^(.*?)\s*\((.*)\)$/.exec(x), mv = m ? m[1] : x, why = m ? m[2] : "", pa = /^([KQRBN]?)([a-h][1-8](?:-[a-h][1-8])+)$/.exec(mv), sq = pa ? pa[2].split("-") : null;
        const san = /^(?:[KQRBN][a-h]?[1-8]?x?|[a-h]x)?[a-h][1-8](?:=[QRBN])?[+#]?$/.test(mv), say = san ? `${late ? "Later" : "First"} ${/^[a-h][1-8]/.test(mv) ? `pawn to ${mv.slice(0, 2)}` : words(mv)}` : /castle/.test(mv) ? `${late ? "Later" : "First"} ${poss(sd)} king should castle` : sq ? `${poss(sd)} ${pa[1] ? PN[pa[1]] : "pawn"} on ${sq[0]} ${late ? "can later go" : "wants to go"} to ${sq[sq.length - 1]}${sq.length > 2 ? `, via ${sq.slice(1, -1).join(" and ")}` : ""}` : mv;
        const t = `${say[0].toUpperCase()}${say.slice(1)}${why ? (/^to /.test(why) ? `, ${why}` : `: ${why}`) : ""}.`;
        add(tab, whose(sd), t, { k: at, whole: true, arrows: sq ? sq.slice(1).map((q, n) => ({ from: sq[n], to: q, color: "#1f6fd1", opacity: 0.85, label: sq.length > 2 ? String(n + 1) : undefined })) : /castle/.test(mv) ? [sd === "white" ? { from: "e1", to: "g1", color: "#1f6fd1", opacity: 0.85 } : { from: "e8", to: "g8", color: "#1f6fd1", opacity: 0.85 }] : undefined });
      }
    }
    for (const ph of ["middlegame", "endgame"]) {
      const L = CV?.phases?.find((x) => x.phase === ph), C = (data.briefing || []).find((x) => x.phase === ph); if (!L && !C) continue;
      const tab = PHASES[ph], at = C?.ply ?? phaseAt(ph) ?? 0, from0 = B.length;
      if (ph === "endgame" && C) { const b = pieces(fenAt(at)), e = P[at]?.eval || {}, cp = e.mate ? Math.sign(e.mate) * 9999 : e.cp || 0; if (b.includes("Q") && b.includes("q") && e.mate) { const lost = cp > 0 ? "black" : "white", q = b.indexOf(lost === "white" ? "K" : "k"); add(tab, "No real endgame", `There was no real endgame: ${YOU && lost === mine ? "your" : lost === "white" ? "White's" : "Black's"} king on ${name(q)} was being chased with the queens still on the board.`, { k: at, whole: true, marks: { [name(q)]: "hl" } }); continue; } }
      const aimOf = (sd) => { if ((C?.sides?.[sd] || []).some((y) => y.k === "Next moves")) return; const aim = ph === "middlegame" && T.aims?.[sd]; if (aim && (C?.sides?.[sd] || []).some((y) => y.k === "Plan")) return; if (aim) add(tab, whose(sd), sentences(aim.text).filter((x) => !/^First moves|^In the game \S+ came with/.test(x)).join(" ").replace("In the game the king", `In the game ${poss(sd)} king`), { k: aim.idx, max: sd === mine ? 2 : 1 }); };
      aimOf(mine); aimOf(other);
      if (C) { add(tab, ph === "middlegame" && T.aims ? "The pieces meet" : `The ${ph} starts`, [C.stand, C.kings, `${C.stand}${C.kings || ""}`.length < 60 ? sentences(C.structure?.text || "")[0] : ""].filter(Boolean).join(" "), { k: at, max: 1 }); if (C.structure?.text) add(tab, `The pawns${C.structure.name ? `: ${C.structure.name}` : ""}`, `${C.stand}${C.kings || ""}`.length < 60 && sentences(C.structure.text).length > 1 ? sentences(C.structure.text).slice(1).join(" ") : C.structure.text, { k: at, max: 1 }); }
      for (const sd of [mine, other]) {
        const aim = ph === "middlegame" && !(C?.sides?.[sd] || []).some((y) => y.k === "Plan") && T.aims?.[sd], RANK = ["Right now", "Material", "Plan", "Where to play", "Key pawn break", "Next moves", "Watch out"], R = [...(C?.sides?.[sd] || [])].sort((x, y) => (RANK.indexOf(x.k) + 1 || 99) - (RANK.indexOf(y.k) + 1 || 99)), me = sd === mine;
        const get = (k) => R.find((y) => y.k === k), G = get("Plan") || get("Where to play"), first = (r, n = 1) => (r ? sentences(r.t).slice(0, n).join(" ") : "");
        if (get("Next moves")) {                                // the goal, the moves of one line, and what to watch: one page for each side
          const now = get("Right now"), W = get("Watch out"), M = get("Material");
          const goal = now ? first(now) : get("Plan") ? first(G) : G ? first(G).replace(/^(On|In) /, (z) => `Play ${z.toLowerCase()}`) : M ? first(M) : T.aims?.[sd] && ph === "middlegame" ? sentences(T.aims[sd].text).filter((x) => !/^First moves|^In the game/.test(x)).slice(0, 2).join(" ") : "";
          steps(tab, sd, get("Next moves"), at, 3, goal);
          if (me && W && !now) add(tab, "Watch out", W.t.replace(/^Its (own )?/, YOU ? "Your " : `${ME}'s `), { k: at, max: 1 });
          continue;
        }
        for (const r of R) { if (/piece$/.test(r.k)) continue;
          if (r.k === "Next moves") { steps(tab, sd, r, at, me ? 3 : 2, ""); continue; } if (r.k === "Wants to play") { wants(tab, sd, r, at, me ? 2 : 1); continue; } if (/^(Second target|Outposts)$/.test(r.k) || (r.k === "Key pawn break" && /not yet|Not yet|longer plan/.test(r.t) && R.some((y) => y.k === "Plan"))) continue;
          if (!me || (aim && (r.k === "Where to play" || r.k === "Second target" || (r.k === "Key pawn break" && /pawn break/.test(aim.text))))) continue;
          add(tab, r.k === "Watch out" ? "Watch out" : r.k === "Right now" ? "First things first" : whose(sd), (r.k === "Watch out" ? r.t.replace(/^Its (own )?/, YOU ? "Your " : `${ME}'s `) : r.k === "Material" ? r.t[0].toLowerCase() + r.t.slice(1) : r.t).replace(/^([a-h][1-8]): (.)/, (_, q, c) => `${q}. ${c.toUpperCase()}`), { k: at, max: r.k === "Plan" ? 2 : r.k === "Watch out" ? 2 : 1, lead: { "Right now": "Right now:", Material: "The balance:", Plan: "", "Second target": "The second target:", "Watch out": "Take care of this:", "Where to play": "Where to play:", "Key pawn break": "The pawn move to aim for:", Outposts: "A strong square:" }[r.k] ?? `${r.k}:`, arrows: (r.arrows || []).map(([a, b]) => ({ from: a, to: b, color: "#1f6fd1", opacity: 0.85 })), marks: r.marks?.length ? Object.fromEntries(r.marks.map((q) => [q, "hl"])) : undefined }); }
      }
      if (ph === "endgame") for (const t of (CV?.endgame_types || []).slice(0, 1)) { const up = !YOU || t.stronger === ME || /both/.test(t.stronger); add(tab, t.name, up ? t.attack : t.defend || t.attack, { k: Math.max(at, Math.min(N, t.idx + 1)), max: 1, lead: "In an ending like this:" }); }
      const praised = (CV?.aspects?.[mine] || []).flatMap((a) => a.good).join(" ");
      const back = (L?.lines || []).filter((y) => /^What came of it|^Technique/.test(y)).flatMap((y) => { let who = ""; return y.replace(/^What came of it: /, "").replace(/^Technique: /, /missed/.test(y) ? "" : "Well done: ").split(/;\s+|(?<=\.)\s+(?=White:|Black:)/).map((z) => { const w = /^(White|Black): /.exec(z); if (w) who = w[1]; return w || !who ? z : `${who}: ${z}`; }); }).filter((z) => /missed|method|Well done/.test(z) && !refs(z).some((q) => refs(praised).includes(q))).slice(0, 2);
      for (const z0 of back) { let z = z0; const tm = /^(White|Black): the weak (\w+) from (\S+) was traded on move (\d+)/.exec(z), pt = tm && P.find((p) => parseInt(p.num, 10) === +tm[4] && /x/.test(p.san)), got = pt && pieces(pt.fen)[idx(pt.uci.slice(2, 4))]?.toLowerCase(), did = pt && pieceOf(pt).toLowerCase(); if (pt && VAL0[got] - VAL0[did] >= 2 && (pt.color === "w") === (tm[1] === "White")) z = `${tm[1]}: the ${tm[2]} from ${tm[3]} took a ${NAME[got]} on move ${tm[4]}`; const zi = pt ? P.indexOf(pt) : -1; add(tab, `Looking back at the ${ph}`, z.replace(/ came with (\d+)\.+\S+?(?=\.?$)/, " came on move $1").replace(/^(White|Black): (?:the )?/, (_, w) => (YOU && w === ME ? "Your " : `${w}'s `)).replace(/ \(\d+\.+\S+\)/, "").replace(/\.?$/, "."), { max: 1, ...(refs(z).length ? { fix: true, i: refs(z)[0] } : zi >= 0 ? { fix: true, i: zi } : { k: at }) }); }
      B.push(...B.splice(from0).map((x, n) => [x, n]).sort((x, y) => x[0].k - y[0].k || x[1] - y[1]).map((x) => x[0]));
    }
    // strengths and weaknesses of the player; a key moment is not told a third time
    const you = (t, sd) => { t = t.replace(/^(only \w+|neither|none) of the (\d+) (remaining )?minor pieces (was|were)/, (_, n, a, rem, w) => `${n} of ${YOU && sd === mine ? "your" : sd === "white" ? "White's" : "Black's"} ${a} ${rem || ""}minor pieces ${w}`); const x = /^(the|neither|none|no|only|\d)/.test(t) ? t : `${YOU && sd === mine ? "you" : sd === "white" ? "White" : "Black"} ${t}`; return x[0].toUpperCase() + x.slice(1) + (/[.?!]$/.test(x) ? "" : "."); };
    const sds = YOU ? [mine] : [mine, other];
    const spot = (t, sd, part) => { const mv = /around move (\d+)/.exec(t), at = mv ? P.findIndex((p) => parseInt(p.num, 10) === +mv[1]) : -1, k = at >= 0 ? at : part === "Endgame" ? eg ?? openEnd : openEnd, pw = /the pawn to ([a-h])([1-8])/.exec(t), b = pieces(fenAt(k)), from = pw && [...b.keys()].find((q) => b[q] === (sd === "white" ? "P" : "p") && FILES[q % 8] === pw[1]); return { k, ...(pw && from !== undefined ? { arrows: [{ from: name(from), to: pw[1] + pw[2], color: "#1f6fd1", opacity: 0.85 }] } : {}) }; };
    const told2 = new Set();
    for (const sd of sds) for (const a of CV?.aspects?.[sd] || []) for (const t of a.good) { const r = refs(t); if (r.length && r.every((x) => told2.has(x))) continue; r.forEach((x) => told2.add(x)); if (/sound position/.test(t) && oe.length) continue; add("What went well", "What went well", you(t.replace(/ \(\d+\.+\S+\)/, ""), sd), { lead: `${a.part}.`, whole: true, icon: "good", mood: "happy", ...(r.length ? { fix: true, i: r[0] } : spot(t, sd, a.part)) }); }
    const errs = [];
    for (const sd of sds) for (const a of CV?.aspects?.[sd] || []) for (const t of a.bad) { const r = /time/i.test(a.part) ? refs(t).slice(-1) : refs(t); if (!r.length) { errs.push({ loss: 0, go: () => add("To improve", "What can be better", you(t, sd), { lead: `${a.part}.`, whole: true, icon: "inaccuracy", mood: "grave", ...spot(t, sd, a.part) }) }); continue; }
      for (const x of r) { if (key.has(x) || told2.has(x) || (P[x].color === "w") !== (sd === "white")) continue; told2.add(x); const p = P[x], rf = (p.lines || []).find((y) => y.kind === "refutation"), bl = (p.lines || []).find((y) => y.kind === "best"), an = /misses|Better:/.test(shortText(p)) && !rf ? null : rf?.moves[1], u = p.alternatives?.[0]?.uci;
        errs.push({ loss: p.loss || 0, idx: x, go: () => add("To improve", "What can be better", (() => { const same = u && u.slice(0, 2) === p.uci.slice(0, 2), t0 = /time/i.test(a.part) ? you(t.replace(/ \(only [^)]*\)/, ""), sd) : shortText(p).replace(/^\S+ \(missed chance\): /, ""), sa = bare(p.alternatives?.[0]?.san), kept = !same || !/; and it misses /.test(t0), sw = sa && (/^[a-h][1-8]/.test(sa) ? `pawn to ${sa.slice(0, 2)}` : words(sa)); return `${same && !/time/i.test(a.part) && !new RegExp(`^(?:the pawn move )?${(sa || "-").replace(/[.*+?^${}()|[\]\\]/g, "")} was`).test(t0) ? `${YOU ? "You" : p.color === "w" ? "White" : "Black"} played ${/^[a-h][1-8]/.test(p.san) ? `pawn to ${p.san.slice(0, 2)}` : words(bare(p.san))}. ` : ""}${same ? t0.replace(/^It /, "That ").replace(/^[a-z]/, (z) => z.toUpperCase()).replace(/; and it misses .*$/, ".") : t0}${sa && (!kept || !t0.includes(sa)) ? ` Better: ${sw}.` : ""}`; })(), { ...(u && u.slice(0, 2) === p.uci.slice(0, 2) ? { i: null, k: x, icon: kindOf(p) } : { i: x }), fix: true, lead: `${a.part}.`, whole: shortText(p).length < 185, max: 1, mood: "grave", line: rf || bl, retry: x + 1, arrows: [...(u && u.slice(0, 2) === p.uci.slice(0, 2) ? [] : an && !/time/i.test(a.part) && shortText(p).includes(bare(an.san)) ? [{ from: an.uci.slice(0, 2), to: an.uci.slice(2, 4), color: "#c0392b", opacity: 0.85 }] : []), ...(u ? [{ from: u.slice(0, 2), to: u.slice(2, 4), color: "#0b9e3e", opacity: 0.95 }] : []), ...(u && u.slice(0, 2) === p.uci.slice(0, 2) ? [{ from: p.uci.slice(0, 2), to: p.uci.slice(2, 4), color: "#6b7280", opacity: 0.85 }] : [])] }) }); } }
    errs.sort((a, b) => b.loss - a.loss).slice(0, 4).sort((a, b) => (a.idx ?? 0) - (b.idx ?? 0)).forEach((e) => e.go());
    // what to take along: every lesson at another moment
    const had = new Set(), at2 = new Set(), rules = [];
    for (const sd of sds) for (const h of [T.habits?.[sd] && { rule: T.habits[sd].rule, here: T.habits[sd].here, idx: T.habits[sd].idx }, ...(ls[sd] || []).map((x) => ({ rule: x.rule || x.text, here: "", idx: x.moves?.[0] ? x.moves[0] - 1 : null }))].filter(Boolean)) { if (h.idx === null && !/ten seconds/.test(h.rule)) { const c = P.map((p, i) => ({ p, i })).filter((x) => (x.p.color === "w") === (sd === "white") && ["mistake", "blunder", "inaccuracy"].includes(x.p.cls) && !at2.has(x.i)).sort((x, y) => (y.p.loss || 0) - (x.p.loss || 0))[0]; h.idx = c ? c.i : null; }
      if (/king without pawns/.test(h.rule) && h.idx !== null) { const b = pieces(fenAt(h.idx)), w = sd === "white", q = b.indexOf(w ? "k" : "K"); let n = 0; for (const d of [-1, 0, 1]) for (const r of [1, 2]) { const z = q + d + (w ? -8 : 8) * r; if (z >= 0 && z < 64 && Math.abs((z % 8) - (q % 8)) <= 1 && b[z] === (w ? "p" : "P")) { n++; break; } } if (n >= 2) continue; }
      if (had.has(h.rule) || (h.idx !== null && at2.has(h.idx)) || rules.length >= 3) continue; had.add(h.rule); at2.add(h.idx);
      const big = h.rule[0].toUpperCase() + h.rule.slice(1); rules.push(big); const n0 = B.length, rf = h.idx === null ? null : (P[h.idx]?.lines || []).find((x) => x.kind === "refutation"), an = rf?.moves[1]; add("Lessons", `Lesson ${rules.length}`, big, { whole: true, ...(h.idx === null ? { k: openEnd } : { i: h.idx }), mood: "calm", retry: h.idx === null ? undefined : h.idx + 1, icon: "lesson", line: rf || undefined, arrows: an ? [{ from: an.uci.slice(0, 2), to: an.uci.slice(2, 4), color: "#c0392b", opacity: 0.85 }] : [] }); if (h.here && !SMALL) B[n0].html += ` <span class="muted">${rich(sentences(h.here)[0])}</span>`; }
    B.push({ tab: "Lessons", title: "That was the game", end: true, k: N, mood: "happy", html: rules.length ? `Take ${rules.length > 1 ? `these ${rules.length} lessons` : "this lesson"} along to your next game.` : "On to the next game." });
    walkMemo = { lv: st.level, b: B };
    return B;
  }
  const beat = () => (st.tour === null || st.tour === undefined ? null : walk()[Math.min(st.tour, walk().length - 1)]);
  function toTour(n) { const B = walk(); if (B.length < 4) { tip("The story comes as soon as the review is ready."); return; } view("move"); Object.assign(st, { tour: Math.max(0, Math.min(B.length - 1, n)), line: null, row: null, sel: null, at: null, puzzle: null, retry: null, sheet: null }); st.k = beat().k; st.peek = null; render(); }
  function tourBubble(b) {
    const l = walk().filter((x) => x.tab === b.tab), n = l.indexOf(b), p = st.peek !== null && st.peek !== undefined ? P[st.peek] : b.i !== null && b.i !== undefined ? P[b.i] : null;
    const say = b.cover ? esc(coverSay()) : b.html;
    return `<div class="rv-say">${b.icon ? icon(b.icon) : p && !b.cover ? icon(kindOf(p)) : ""}<b class="rv-verdict">${esc(b.title)}</b>${l.length > 1 ? `<span class="rv-count">${n + 1}/${l.length}</span>` : ""}</div>
      ${p ? `<p class="rv-cap">${esc(inWords(p))}${b.note && st.peek === null ? ` · ${esc(b.note)}` : ""}</p>` : !b.cover && !b.end && b.k ? `<p class="rv-cap pos">${b.k < N ? `After ${YOU && isMine(P[b.k - 1]) ? "your" : P[b.k - 1].color === "w" ? "White's" : "Black's"} move ${parseInt(P[b.k - 1].num, 10)}` : "The final position"}</p>` : ""}<p class="rv-text rv-walk">${say}</p>${b.list?.length ? `<ol class="rv-takes"${b.start ? ` start="${b.start}"` : ""}>${b.list.map((x) => `<li>${esc(x)}.</li>`).join("")}</ol>` : ""}${b.line && st.peek === null ? `<button class="btn small secondary rv-showme" data-a="tourline">▶ Show me</button>` : ""}${b.end && opts.addPuzzles && CV?.exercises?.length ? `<p><button class="btn small" data-a="addpz">Practise: add ${CV.exercises.length} positions to my puzzles</button> <span class="small muted" id="rvAdded"></span></p>` : ""}`;
  }
  function coverSay() { const F = phaseMarks(), c = mySide === "white" ? "w" : "b", l = F.filter((x) => x[c] !== null); if (!YOU || l.length < 2) return "Let me take you through the game, step by step. Tap a phase to go straight there."; const best = l.reduce((a, x) => (x[c] > a[c] ? x : a)), low = l.reduce((a, x) => (x[c] < a[c] ? x : a)); return low[c] > 95 ? "You played all phases well. Let me take you through the game, step by step." : best[c] - low[c] < 2 ? "You played every phase about equally well. Let me take you through the game." : `Your best part was the ${best.ph}; the ${low.ph} cost you the most. Let me show you why.`; }
  function coverCard() {
    const cell = (a) => (a === null ? "<td>–</td>" : `<td>${icon(gradeOf(a))}<b>${Math.round(a)}</b></td>`);
    return `<div class="rv-graph"></div><table class="rv-phases"><tr><th></th>${SIDES.map(([c, n]) => `<th><i class="rv-dot ${c}"></i>${YOU && c === mySide ? "You" : esc(H[n] || n)}</th>`).join("")}<th></th></tr>
      ${phaseMarks().map((x) => `<tr data-tab="${PHASES[x.ph]}" tabindex="0"><td><b>${PHASES[x.ph]}</b><small>moves ${x.from}–${x.to}</small></td>${cell(x.w)}${cell(x.b)}<td class="rv-chev">›</td></tr>${x.end ? `<tr class="rv-pend"><td colspan="4">${esc(toYou(x.end))}</td></tr>` : ""}`).join("")}</table><p class="small muted">Accuracy in each phase, out of 100. Tap a phase to go there.</p>`;
  }

  // ---------- what the coach says under its picture
  // what the move gives over the other choice, a few moves deep (cu/compare_lines.py); a tactic the old sentence names stays
  const comment = (p) => {
    const old = shortText(p), v = st.level === "beginner" ? null : p.variation;
    if (!v) return toYou(say(old));
    const bad = ["inaccuracy", "mistake", "blunder"].includes(p.cls);
    const t = bad ? (!v.material && /\b(loses|wins|allows|mate|fork|pin|trap|hang)/i.test(old) ? old : v.text) : v.found ? v.text : old.length < 150 ? `${old} The line: ${v.line}.` : old;
    return toYou(say(t));
  };
  // who is better, followed through the game: 0 equal, 1 better, 2 winning (White +, Black -); a small swing around a border is no change
  let course = null;
  function stage(k) {
    if (!course) {
      const val = (e) => (!e ? 0 : e.mate !== null && e.mate !== undefined ? Math.sign(e.mate || 0) * 1e4 : e.cp || 0), at = (c) => Math.sign(c) * (Math.abs(c) < 90 ? 0 : Math.abs(c) < 350 ? 1 : 2);
      let now = at(val(P[0]?.eval)); course = [now];
      for (const p of P) { const c = val(p.eval_after), n = at(c); if (n !== now && at(c + 30) === n && at(c - 30) === n) now = n; course.push(now); }
    }
    return course[k] ?? 0;
  }
  // how the game stands: only when that changes, or after a mistake to say what it did
  function stands(p, bad) {
    const k = P.indexOf(p), a = stage(k), b = stage(k + 1); if ((p.eval_after?.mate ?? null) === 0 || (a === b && !bad)) return "";
    const who = (x) => { const c = x > 0 ? "White" : "Black"; return !x ? "the position is about equal" : `${c} is ${Math.abs(x) > 1 ? "winning" : "better"}`; };
    const t = a !== b ? `Now ${who(b)}.` : b ? `${who(b).replace(" is ", " is still ")}.` : "The position is still about equal.";
    return toYou(t);
  }
  const sayIt = (san) => { if (st.tour === null) return san; const w = /^[a-h][1-8]/.test(san) ? `pawn to ${san.slice(0, 2)}` : words(san); return w[0].toUpperCase() + w.slice(1); };
  function lineBubble() {
    const L = st.line, cur = st.j ? L.moves[st.j - 1] : null, a = Math.max(0, Math.min(st.j - 2, L.moves.length - 4)), row = L.moves.slice(a, a + 4);
    const why = cur && L.kind === "best" && st.j === 1 ? told(st.k - 1, cur.uci) : "", then = cur && (L.start.split(" ")[1] === "w") === (st.j % 2 === 1) ? "White" : "Black";
    const say = why ? `<b>${esc(sayIt(cur.san))}</b> was better: ${esc(st.tour !== null ? words(why) : why)}.` : cur ? (cur.note ? `<b>${esc(sayIt(cur.san))}</b> ${esc(st.tour !== null && cur.note === "castles" ? "brings the king to safety" : cur.note)}.` : `${st.j === 1 ? then : `Then ${then}`} plays <b>${esc(st.tour !== null ? words(cur.san).replace(/^([a-h][1-8])/, "pawn to $1") : cur.san)}</b>.`) : L.kind === "threat" ? "This is what the opponent would do if your move ignored it." : "Press Next to play it on the board.";
    return `<div class="rv-say"><span class="rv-sign l-${st.j > 1 ? "alt" : L.kind}">${{ best: "★", refutation: "✕", threat: "!", tactic: "!!" }[st.j > 1 ? "" : L.kind] || "→"}</span><b class="rv-verdict">${esc(st.tour !== null ? `${L.kind === "best" ? "The better way" : "What follows"}${st.j > 1 || L.kind === "best" ? `, step ${L.kind === "best" ? st.j : st.j - 1}` : ""}` : st.j > 1 ? `After ${L.moves[0].san}, move ${st.j}` : /^(Better|Why|The|After)/.test(L.name) ? L.name : `${LINE_NAMES[L.kind] || "Line"}: ${L.moves[0]?.san || ""}`)}</b></div>
      <p class="rv-text">${say}</p>
      <div class="rv-lmoves">${a ? "<span>…</span>" : ""}${row.map((m, i) => `<button class="rv-lm${a + i < st.j ? " done" : ""}${a + i === st.j - 1 ? " cur" : ""}" data-j="${a + i + 1}">${st.tour !== null ? `<img alt="${esc(words(m.san))}" src="${IMG[((L.start.split(" ")[1] === "w") === ((a + i) % 2 === 0) ? (x) => x : (x) => x.toLowerCase())(/^[KQRBN]/.test(m.san) ? m.san[0] : /^O/.test(m.san) ? "K" : "P")]}">${/^O-O-O/.test(m.san) ? "long" : /^O/.test(m.san) ? "castles" : m.uci.slice(2, 4)}` : esc(m.san)}</button>`).join("")}${a + 4 < L.moves.length ? "<span>…</span>" : ""}</div>`;
  }
  // a move without a comment of its own: its idea in one sentence
  function quiet(p) {
    const m = /^The idea of [^:]*: ([^;]+?)(?:;|\.\s|\.?$)/.exec(p.idea || ""), t = m?.[1]?.trim();
    if (t && !/next comes/.test(t)) return `${t[0].toUpperCase()}${toYou(say(t.slice(1)))}.`;
    const b = pieces(p.fen), q = b[idx(p.uci.slice(0, 2))]?.toLowerCase(), home = p.uci[1] === (p.color === "w" ? "1" : "8");
    return /[nb]/.test(q) && home ? `Develops the ${PIECE[q]}.` : q === "k" ? "The king looks for a better square." : q === "p" ? "A small pawn move that changes little." : `Looks for a better square for the ${PIECE[q]}.`;
  }
  function spoken(p, kind) {
    const t = comment(p) || quiet(p), top = p.alternatives?.[0]?.san, bad = ["inaccuracy", "mistake", "blunder", "missed"].includes(kind);
    const a = bad && top && top !== p.san && (p.arrows || []).some((x) => x.layer === "best") && !t.includes(top.replace(/[+#]/g, "")) ? `The green arrow shows ${top}, the better move.` : "";
    const told = /\b(?:is|are) (?:then|now|still) |would stay|win away|with it (?:White|Black|you) stays?/i.test(t);
    return [t, a, !told && (t.length < 130 || !bad) ? stands(p, bad) : ""].filter(Boolean).join(" ");
  }
  // the evaluation in words: tap the number
  function standing(e) {
    if (!e) return ""; const m = e.mate, c = m !== null && m !== undefined ? (m === 0 ? 0 : m * 1e4) : e.cp || 0, w = c > 0 ? "White" : "Black", a = Math.abs(c);
    if (m === 0) return "Checkmate"; if (m) return `${w} mates in ${Math.abs(m)}`;
    return a < 30 ? "Equal" : `${w} is ${a < 90 ? "a bit " : a < 250 ? "" : a < 500 ? "much " : "winning"}${a < 500 ? "better" : ""}`;
  }
  function moveBubble() {
    const p = P[st.k - 1], now = P[st.k];
    if (!p) return `<p class="rv-text">${esc(CV?.teach?.opening || (data.opening?.name ? `We start with the ${data.opening.name}.` : "Let's go through the game."))}</p><p class="rv-text muted">Press Next to play the first move.</p>`;
    const kind = kindOf(p), ls = linesNow(), rest = ls.map((l, i) => [l, i]).filter(([l]) => l.kind !== "best");
    const hum = opts.human?.at(st.k - 1, st.level) || null, mom = MOM.find((m) => +m.ply === +p.ply), brief = BRIEF[st.k], plan = p.plan_now;
    return `<div class="rv-say">${icon(kind)}<b class="rv-verdict">${esc(p.san)} ${VERDICT[kind]}</b><button class="rv-evchip" data-a="who" aria-label="${esc(standing(p.eval_after))}">${esc(st.who || (p.eval_after?.mate ?? null) !== null ? standing(p.eval_after).replace(/^(White|Black) mates/, "Mate") : evalStr(p.eval_after))}</button></div>
      <p class="rv-text">${lead(p) ? `<b>${esc(lead(p))}</b> ` : ""}<span class="rv-main-say">${esc(spoken(p, kind))}</span></p>
      ${hum ? `<p class="rv-text rv-extra rv-humtext">${esc(hum.text)}</p>` : ""}
      ${brief ? `<p class="rv-text rv-extra"><b>${brief.title ? esc(brief.title) : `The ${esc(brief.phase)} starts here`}.</b> ${esc(brief.stand || "")}</p>` : plan && !plan.same ? `<p class="rv-text rv-extra" data-plan="1"><i class="rv-sw rv-sw-plan"></i> <b>${esc(plan.side)}'s plan:</b> ${esc(plan.goal)}.</p>` : ""}
      ${p.easier ? `<p class="rv-text rv-extra">${esc(p.easier)}</p>` : ""}${p.pattern?.text && !brief ? `<p class="rv-text rv-extra"><b>${esc(p.pattern.name)}.</b> ${esc(p.pattern.text)}</p>` : ""}
      ${mom?.rule ? `<p class="rv-rule rv-extra"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
      ${rest.length || hum ? `<div class="rv-lines">${hum ? `<button class="rv-hum" data-a="hum">${esc(hum.chip)}</button>` : ""}${rest.map(([l, i]) => `<button class="btn small secondary rv-line l-${l.kind}" data-line="${i}">▶ ${esc(l.name)}</button>`).join("")}</div>` : ""}
      ${now ? "" : `<p class="rv-text"><b>That was the game: ${esc(data.result || "")}.</b></p>`}`;
  }
  function retryBubble() {
    const p = P[st.k - 1], R = st.retry;
    return `<div class="rv-say">${R.done ? icon("best") : ""}<b class="rv-verdict">${R.done ? "Well found!" : `Your turn: a better move for ${p.color === "w" ? "White" : "Black"}`}</b></div>
      <p class="rv-text" id="rvTried">${esc(R.msg || (st.tour !== null ? `In the game ${inWords(p).replace(/^Move \d+: /, "").replace(" goes to", " went to").replace(" takes", " took").replace(" castles", " castled")}. Move a piece on the board to do better.` : `In the game, ${p.san} was played. Move a piece on the board.`))}</p>`;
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
    st.retry = good ? { done: true, fen: board.fen(), last: [from, to], msg: a === top ? `Yes! ${sayIt(m.san)} is the best move here.` : `Good: ${sayIt(m.san)} is about as strong as ${sayIt(top.san)}.` }
      : { msg: bare(m.san) === bare(p.san) ? `${sayIt(m.san)} is what was played in the game. Try another move.` : `${sayIt(m.san)} is not the best here. Try again, or show the answer.` };
    draw(); panel();
  }
  // nobody should have to scroll to hear the coach: what does not fit goes behind "Read on" (the Explain sheet), whole sentences only
  const sentences = (t) => { const out = []; for (const x of t.split(/(?<![a-h1-8][1-8+#O]\?{1,2})(?<=[.!?])\s+(?=[A-Z(])/)) { const l = out[out.length - 1]; if (l && /(^|[\s(])\d+\.$/.test(l)) out[out.length - 1] = `${l} ${x}`; else out.push(x); } return out; };
  function fit(b) {
    const over = () => b.scrollHeight > b.clientHeight + 1, say = b.querySelector(".rv-main-say"), sizes = window.innerHeight < 700 ? [18, 16.5, 15, 14.5, 14] : [20, 18, 17, 16, 15.5, 15];
    if (st.tour !== null && !st.line && !st.retry) sizes.splice(0, 9, ...(window.innerHeight < 700 ? [15.5, 14.5, 14] : [17, 16, 15, 14.5]));
    const T = $(".rv-play .rv-talk"); T.classList.remove("around");
    for (const z of sizes) { b.style.fontSize = z + "px"; if (!over()) return; }
    if (getComputedStyle(T).getPropertyValue("--around").trim() === "1") {   // a phone: he steps back and leaves the words more room
      T.classList.add("around");
      for (const z of sizes.slice(2)) { b.style.fontSize = z + "px"; if (!over()) return; }
    }
    const more = document.createElement("button"); more.className = "rv-link rv-more"; more.textContent = "Read on";
    if (st.tour !== null && !b.querySelector(".rv-main-say")) { const x = b.querySelector(".rv-walk"); if (beat().list) { const l = [...b.querySelectorAll(".rv-takes li")]; for (const y of l.slice(0, -1)) if (over() && l.length > 2) y.textContent = y.textContent.replace(/[:,] (?!pawn|[a-z]+ (?:takes|to|from)\b).*$/, "."); while (over() && l.length > 1) l.pop().remove(); const g = b.querySelector(".rv-walk"), shown = l.length + (beat().start || 1) - 1; if (g && l.length === 1) g.innerHTML = g.innerHTML.replace("In this order:", "First of all:"); if (over() && g) { const h = g.querySelector("b"); if (h) g.replaceChildren(h); } if (over() && g) { g.textContent = `${g.textContent.split(/[:.,] /)[0].replace(/[.:]$/, "")}.`; } const x = beat(); if (x.arrows?.some((y) => +y.label > shown)) { x.arrows = x.arrows.filter((y) => !(+y.label > shown)); draw(); } return; }
      if (x) { more.dataset.a = "report"; const c = b.querySelector(".rv-cap"); if (c && b.querySelector(".rv-mchip")) { c.remove(); if (!over()) return; } x.append(" ", more); while (over() && x.childNodes.length > 2) { const l = more.previousSibling.previousSibling || x.firstChild; if (l === more) break; const w = l.nodeType === 3 ? l.textContent.trimEnd().split(" ") : []; if (w.length > 1) { w.pop(); l.textContent = `${w.join(" ").replace(/[…,;:.]+$/, "")}…`; } else l.remove(); } } return; }
    if (!say) {                                    // a piece: the first parts, the rest in a sheet
      const c = b.querySelector(".rv-card");
      if (!c) {      // before the first move: as many whole sentences as fit, the rest is in the story
        const t = b.querySelector(".rv-text"); if (!t) return; const l = sentences(t.textContent); more.dataset.a = "report"; t.after(more);
        while (over() && l.length > 1) { l.pop(); t.textContent = l.join(" "); } return;
      }
      more.dataset.a = "more"; c.append(more);
      while (over() && c.children.length > 3) c.children[c.children.length - 2].remove();
      const x = c.children[1], w = x.textContent.split(" ");
      if (over()) { x.textContent = w.join(" "); while (over() && w.length > 6) { w.pop(); x.textContent = `${w.join(" ").replace(/[,;:.]$/, "")}…`; } }
      return;
    }
    more.dataset.a = "explain"; const ln = b.querySelector(".rv-lines"); if (ln) ln.append(more); else say.after(" ", more);
    const bt = [...b.querySelectorAll(".rv-line")]; while (over() && bt.length > 1) bt.pop().remove();
    for (const x of [...b.querySelectorAll(".rv-extra")].reverse()) if (over()) { if (x.dataset.plan) st.noPlan = st.k; x.remove(); }
    const all = say.textContent, l = sentences(all);
    while (over() && l.length > 1) { l.pop(); say.textContent = l.join(" "); }
    if ((over() || say.textContent.length < 60) && all.length > say.textContent.length && ln) {      // the words matter more than the button for the line
      ln.querySelectorAll(".rv-line").forEach((x) => x.remove()); if (!ln.querySelector(".rv-hum")) { say.after(" ", more); ln.remove(); }
      l.splice(0, l.length, ...sentences(all)); say.textContent = all; while (over() && l.length > 1) { l.pop(); say.textContent = l.join(" "); }
    }
    const w = say.textContent.split(" "); while (over() && w.length > 6) { w.pop(); say.textContent = `${w.join(" ").replace(/[,;:]$/, "")}…`; }
    if (over() && ln?.isConnected) { say.after(" ", more); if (!ln.querySelector(".rv-hum")) ln.remove(); }
    for (const z of [...sizes].reverse()) { const old = b.style.fontSize; b.style.fontSize = z + "px"; if (over()) { b.style.fontSize = old; break; } }
  }
  function bubble() {
    const b = $(".rv-play .rv-bubble");
    const piece = st.line || st.retry ? "" : pieceCard();
    st.noPlan = null;
    const row = st.row ? `<p class="rv-text"><b>${esc(st.row.k)}.</b> ${esc(st.row.t)}</p>` : "";
    b.innerHTML = st.line ? lineBubble() : st.tour !== null && !st.retry ? tourBubble(beat()) : st.retry ? retryBubble() : st.puzzle && P[st.k] && +st.puzzle.ply === +P[st.k].ply ? puzzleCard(st.puzzle) : piece || row || moveBubble();
    b.scrollTop = 0; if (st.view === "move") fit(b);
  }
  function actions() {
    const b = (a, sign, label, off, wide) => `<button class="rv-act${off ? " off" : ""}${wide ? " wide" : ""}" data-a="${off ? `tip:${off}` : a}" ${off ? 'aria-disabled="true"' : ""}><i>${sign}</i>${label}</button>`;
    const main = (a, label, off) => `<button class="rv-go" data-a="${a}" ${off ? "disabled" : ""}>${label}</button>`;
    const p = P[st.k - 1], L = bestLine(), back = b("prev", "‹", "Back", st.k || st.line ? "" : "This is the start of the game.");
    const z = st.sel && st.at !== null ? movesOf(st.sel).find((x) => x.i === st.at) : null;
    const done = !p ? "First play a move." : kindOf(p) === "best" ? "This was already the best move." : p.cls === "book" ? "This is theory: no better move needed." : "";
    $(".rv-acts").innerHTML = st.line ? b("lexit", "✕", "Close this line", "", true) + back + main("next", "Next in line", st.j >= st.line.moves.length)
      : st.retry ? b("unretry", "✕", st.retry.done ? "Back to the game" : "Stop trying", "", true).replace("wide", st.retry.done ? "wide all" : "wide") + (st.retry.done ? "" : b("hint", "💡", "Hint", L ? "" : "No hint here.")) + main(st.retry.done ? "carryon" : "best", st.retry.done ? "Go on" : "Show answer")
      : st.tour !== null ? b("report", "☰", "All text") + b("tourtry", "↺", "Try it", beat().retry ? "" : "Nothing to try on this page.") + b("tourgame", "♟", "To move", beat().cover || beat().end ? "This page is about the whole game." : "") + b("prev", "‹", "Back") + (beat().end ? main("finish", "Done") : main("next", beat().cover ? "Tell me" : "Next"))
      : st.sel ? b("unsel", "✕", "Close the piece", "", true) + back + (z && follow(st.k, st.sel, z).length > 1 ? main("tryline", "Play it") : main("next", "Next", !P[st.k]))
      : b("explain", "💡", "Explain") + b("best", "★", "Best", done || (L ? "" : "There was no clearly better move.")) + b("retry", "↺", "Retry", done || (p.alternatives?.length ? "" : "There was no clearly better move.")) + back + (P[st.k] ? main("next", st.k ? "Next" : "First move") : main("tour", "The story"));
  }
  let tipT = 0;
  const tip = (t) => { const d = $(".rv-tip"); d.textContent = t; d.hidden = false; clearTimeout(tipT); tipT = setTimeout(() => (d.hidden = true), 2200); };
  function tabs() {
    const app = $(".rv-app"), b = beat(); app.classList.toggle("rv-walking", !!b); app.classList.toggle("rv-oncover", !!b?.cover && !st.line && !st.retry);
    $(".rv-top > b").textContent = b ? "The story" : "Game review"; if (!b) return;
    const all = [...new Set(walk().map((x) => x.tab))]; $(".rv-tabs").innerHTML = all.map((t) => `<button class="rv-tab${t === b.tab ? " cur" : ""}" data-tab="${esc(t)}">${esc(t)}</button>`).join("");
    const c = $(".rv-tab.cur"), box = $(".rv-tabs"); if (c) box.scrollLeft = c.offsetLeft - box.clientWidth / 2 + c.clientWidth / 2;
    $(".rv-prog i").style.width = `${((st.tour + 1) / walk().length) * 100}%`;
    if (b.cover) { $(".rv-cover").innerHTML = coverCard(); graph(".rv-cover .rv-graph"); }
  }
  function panel() { tabs(); const was = st.noPlan; actions(); bubble(); if (st.noPlan !== was) draw(); face(".rv-play .rv-coach", mood()); sheet(); }

  // ---------- navigation
  const view = (v) => { st.view = v; $(".rv-app").dataset.view = v; };
  function render() {
    if (opts.look && !st.line && !mapNow()?.mv) opts.look(st.k);
    draw(); panel();
    el.querySelectorAll(".rv-mv").forEach((b) => b.classList.toggle("cur", +b.dataset.k === st.k - 1 && !st.line));
    const box = $(".rv-moves"), cur = box.querySelector(".rv-mv.cur") || (st.k ? null : box.firstElementChild);
    if (cur) box.scrollLeft = cur.offsetLeft - box.clientWidth / 2 + cur.clientWidth / 2;
  }
  function go(k) { view("move"); Object.assign(st, { k: Math.max(0, Math.min(N, k)), line: null, row: null, sel: null, at: null, puzzle: null, retry: null, sheet: null, tour: null, peek: null }); render(); }
  function openLine(L) { view("move"); st.line = L; st.back = null; st.sel = st.row = st.at = st.retry = st.sheet = null; st.j = L.kind === "refutation" && P[st.k - 1] && L.moves[0]?.uci === P[st.k - 1].uci ? 1 : 0; render(); }
  // a piece or a row of the briefing tapped in a sheet is shown on the board
  const onBoard = () => { view("move"); st.sheet = null; draw(); panel(); };
  function act(a) {
    if (a.startsWith("tip:")) tip(a.slice(4));
    else if (a === "who") { st.who = !st.who; bubble(); }
    else if (a === "more") { st.sheet = "piece"; sheet(); }
    else if (a === "tour") toTour(0);
    else if (a === "finish") { st.tour = null; view("summary"); summary(); }
    else if (a === "tourline") { const b = beat(); if (b.line) { openLine(b.line); st.j = b.line.kind === "refutation" ? Math.min(2, b.line.moves.length) : 1; render(); } }
    else if (a === "tourfirst") toTour(0);
    else if (a === "tourgame") go(st.k);
    else if (a === "tourtry") { st.k = beat().retry; st.retry = {}; render(); }
    else if (st.tour !== null && !st.line && !st.retry && (a === "next" || a === "prev")) { if (a === "prev" && st.peek !== null) toTour(st.tour); else if (a === "prev" && !st.tour) { st.tour = null; view("summary"); summary(); } else toTour(st.tour + (a === "next" ? 1 : -1)); }
    else if (a === "next") { if (st.line) { st.j = Math.min(st.line.moves.length, st.j + 1); render(); } else go(st.k + 1); }
    else if (a === "prev") { if (st.line) { if (st.j === 0) { st.line = null; if (st.back) { Object.assign(st, st.back); st.back = null; } } else st.j--; render(); } else go(st.k - 1); }
    else if (a === "first") go(0);
    else if (a === "last") go(N);
    else if (a === "start") go(0);
    else if (a === "back") { if (st.sheet) act("close"); else if (st.view === "move") { st.line = st.retry = st.sel = st.tour = null; view("summary"); summary(); } else opts.onClose?.(); }
    else if (a === "explain") { st.sheet = "explain"; sheet(); }
    else if (a === "show") { st.sheet = "show"; sheet(); }
    else if (a === "report") { st.sheet = "report"; sheet(); }
    else if (a === "close") { st.sheet = null; sheet(); }
    else if (a === "best") { const L = bestLine(); if (L) { openLine(L); st.j = Math.max(1, st.j); render(); } }
    else if (a === "retry") { st.retry = {}; st.line = st.sel = st.row = st.at = null; render(); }
    else if (a === "hint") { const u = P[st.k - 1].alternatives?.[0]?.uci || bestLine()?.moves[0]?.uci; if (u) { const q = u.slice(0, 2), x = pieces(P[st.k - 1].fen)[idx(q)]; st.retry = { hint: q, msg: `Look at the ${{ p: "pawn", ...PIECE }[x.toLowerCase()]} on ${q}.` }; draw(); panel(); } }
    else if (a === "unretry") { st.retry = null; if (st.tour !== null) toTour(st.tour); else render(); }
    else if (a === "carryon") { if (st.tour !== null) toTour(st.tour + 1); else go(st.k + 1); }
    else if (a === "flip") { st.orient = st.orient === "w" ? "b" : "w"; board.setOrientation(st.orient); render(); }
    else if (a === "tryline") {                    // the move that was tapped and what follows
      const z = movesOf(st.sel).find((x) => x.i === st.at), L = z ? follow(st.k, st.sel, z) : [], back = { sel: st.sel, at: st.at };
      if (L.length) { const f = fenNow().split(" "), w = isWhite(pieces(fenNow())[idx(st.sel)]); if ((f[1] === "w") !== w) { f[1] = w ? "w" : "b"; f[3] = "-"; }
        openLine({ name: `After ${L[0].san}`, kind: z.c > 9 ? "refutation" : "alt", start: f.join(" "), moves: L.map((m) => ({ san: m.san, uci: m.uci, fen: m.fen })) }); st.j = 1; st.back = back; render(); }
    }
    else if (a === "lexit") { st.line = null; if (st.back) { Object.assign(st, st.back); st.back = null; } render(); }
    else if (a === "unsel") { st.sel = st.at = null; render(); }
    else if (a === "full") { st.full = !st.full; store.set("rvFull", st.full ? "1" : "0"); sheet(); }
    else if (a === "addpz") { const n = opts.addPuzzles((CV.exercises || []).map((x) => ({ ...x, game: `${H.White || "?"} - ${H.Black || "?"}`, date: H.Date || "" }))); const t = $("#rvAdded"); if (t) t.textContent = n ? `${n} added: they come back in Train → Puzzles.` : "Already in your puzzles."; }
    else if (a.startsWith("pz:")) { const m = MOM[+a.slice(3)]; go(+m.ply - 1); st.puzzle = m; st.shown = false; render(); }
    else if (a === "pzshow") { st.shown = true; render(); }
    else if (a === "hum") { st.sheet = "explain"; sheet(); }
    else if (a === "humon") { opts.human.start(true); }
    else if (a === "humno") { opts.human.no(); }
    else if (a === "hum-" || a === "hum+") { st.lv = true; opts.human.set(opts.human.shift + (a === "hum+" ? 100 : -100)); }
    else if (a === "humkeep") opts.human.keep();
    else if (a === "humset") { const n = +$(".rv-humnum").value; if (n >= 100 && n <= 3000) { st.lv = true; opts.human.from(n, $(".rv-humsys").value); } else tip("A rating is a number between 100 and 3000."); }
    else if (a.startsWith("lv:")) { setLevel(a.slice(3)); summary(); render(); st.sheet = "report"; sheet(); }
    else if (a === "pzexit") go(st.k + 1);
  }
  el.addEventListener("click", (e) => {
    const s = e.target.closest(".rv-board .sq");
    if (s && st.tour !== null && !st.line) return;
    if (s && !st.retry) {                          // a piece: its map; the same piece or an empty square: close it
      const q = s.dataset.sq, can = st.sel && st.sel !== q && movesOf(st.sel).some((x) => x.i === idx(q)), open = !can && (mapNow()?.v || (opts.look && !st.line)) && pieces(fenNow())[idx(q)] && !(st.puzzle && !st.shown);
      const g = can && !(st.puzzle && !st.shown) ? true : null;
      if (g !== null) { st.at = st.at === idx(q) ? null : idx(q); draw(); panel(); }                 // another square: why it is worth more or less there
      else if (open || st.sel) { st.sel = open && st.sel !== q ? q : null; st.row = st.at = null; draw(); panel(); }
      return;
    }
    const t = e.target.closest("[data-show],[data-tab],[data-pattern],[data-at],[data-go],[data-team],[data-sel],[data-a],[data-line],[data-row],[data-j],[data-k],[data-pos],[data-alt],[data-cmp]");
    if (!t || t.disabled || !el.contains(t) || t.closest(".rv-moves")) return;
    const d = t.dataset;
    if (d.show !== undefined) { if (st.tour !== null) { st.peek = +d.show; st.k = +d.show + 1; st.sheet = null; render(); } else go(+d.show + 1); }
    else if (d.tab) toTour(walk().findIndex((x) => x.tab === d.tab));
    else if (d.pattern) opts.onPattern(d.pattern);
    else if (d.to !== undefined) { go(+d.to); st.sel = pieces(fenNow())[idx(d.at)] ? d.at : null; onBoard(); }  // the piece at another moment
    else if (d.team) { const b = pieces(fenNow()), T = team(b, turnNow() === "w").goal; st.row = st.row?.team || !T ? null : { team: true, k: "Working together", t: T.text, arrows: T.by.map((i) => [name(i), name(T.q)]), marks: [name(T.q)] }; onBoard(); }
    else if (d.go) { st.sel = d.go.slice(0, 2); st.at = idx(d.go.slice(2)); onBoard(); }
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
  el.addEventListener("change", (e) => { const c = e.target.closest("[data-layer]"); if (!c) return; c.checked ? st.layers.add(c.dataset.layer) : st.layers.delete(c.dataset.layer); el.querySelectorAll(`[data-layer="${c.dataset.layer}"]`).forEach((x) => (x.checked = c.checked)); if (["best", "threat", "plan"].includes(c.dataset.layer)) store.set(`rvLayer.${c.dataset.layer}`, c.checked ? "1" : "0"); if (c.dataset.layer === "values") store.set("rvValues", c.checked ? "1" : "0"); if (c.dataset.layer === "ready") store.set("rvReady", c.checked ? "1" : "0"); draw(); bubble(); });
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
  const resized = () => { if (!document.body.contains(el)) window.removeEventListener("resize", resized); else if (st.view === "move") bubble(); };
  window.addEventListener("resize", resized);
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

  // what the background has finished: the worth of the pieces, the squares of some positions
  const patch = (what, ks) => { if (what === "human") { const f = document.activeElement; if (!(f && el.contains(f) && f.matches("input,select")) && !st.line && !st.retry) { if (st.view === "summary") summary(); panel(); } return; } if (what === "values") shown = null; if (!st.line && !st.retry && (what === "values" || ks?.includes(st.k))) { draw(); panel(); } };
  summary(); moves(); render(); view(st.view);
  if (!opts.onClose) $(".rv-app").classList.add("rv-own");
  return { go, act, state: st, patch };
}

// ---------------------------------------------------------------------------------------- the app page
export async function reviewPage(root, { names = [], addPuzzles = null, onPattern = null, device = null, toGames = null } = {}) {
  const mine = names.filter(Boolean).map((x) => String(x).toLowerCase());
  const orient = (d) => d.orientation || (mine.includes(String(d.headers?.Black || "").toLowerCase()) ? "b" : "w");
  root.innerHTML = `<div class="card"><h2>Coach review</h2>
    <p>Every move of a game explained: what was better, why a move fails (step through the punishing line), the threats, and the plans with arrows on the board.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap"><label class="btn secondary" style="cursor:pointer">Open a review file<input type="file" id="rvFile" accept=".json,application/json" hidden></label></div>
    <p style="margin-top:12px">Open a game in <a href="#" id="rvGames">My games</a> and tap <b>Review this game</b>.</p><details class="more"><summary>Other ways</summary><p class="small muted">A review file from a computer (<code>research/scripts/review_game.py</code>) can be opened here too. For a deeper review without a computer: upload the PGN on github.com to the folder <code>games/</code> of this app's repository; a few minutes later it is in the list below.</p></details>
    <div id="rvMine"></div>
    <div id="rvList"></div></div><div id="rvView"></div>`;
  const list = root.querySelector("#rvList"), view = root.querySelector("#rvView");
  let api = null, box = null, key0 = null, off = null, human = null, saved = null;
  const place = (data, resume) => { const d = document.createElement("div"); view.replaceChildren(d); if (key0) { box = document.createElement("p"); box.className = "rv-live small"; } human?.stop(); human = device?.humanFor && key0 ? device.humanFor(key0, data, orient(data), saved, () => { if (api) api.patch("human"); }) : null; api = mount(d, data, { orientation: orient(data), you: !!data.orientation || [data.headers?.White, data.headers?.Black].some((x) => mine.includes(String(x || "").toLowerCase())), onPattern, addPuzzles, resume, human, onClose: close, look: key0 && device?.live?.key === key0 ? device.look : null }); human?.start(); if (box) { d.querySelector(".rv-note").append(box); note(); } };
  // the review is still being made: say what is ready, and put in the rest when it comes
  const note = () => {
    if (!box) return; const L = device.live, J = device.job, mine = L.key === key0, n = mine && L.grid ? device.missing(L.data).length : 0;
    box.hidden = !(mine && (L.data?.draft || n));
    box.innerHTML = mine && L.data?.draft ? (J.state === "busy" ? `<b>First look.</b> The explanations come in ${device.timeText(J.left).replace("about a minute", "about a minute")}. A mark can still change when the moves are checked deeper.` : J.state === "error" ? `<b>First look only.</b> The review stopped: ${esc(J.text)}.` : "<b>First look only.</b> The review was stopped.") : n ? `The squares of ${n} more positions are being calculated; the one you look at goes first.` : "";
  };
  const live = (what, ks) => {
    if (!document.body.contains(view)) { off?.(); unwatch?.(); return; }
    if (!key0 || device.live.key !== key0 || !api) { if (what === "stopped") note(); return; }
    if (what === "text" || what === "first" || what === "grid") { const y = window.scrollY; place(device.live.data, api.state); window.scrollTo(0, y); }
    else if (what === "values" || what === "squares") { api.patch(what, ks); if (what === "squares") human?.update(); }
    note();
  };
  off = device?.follow?.(live) || null; const unwatch = device?.watch?.(() => { if (document.body.contains(view)) note(); else unwatch?.(); });
  // a review fills the screen; "back" (also the phone's own back button) goes sheet -> move -> summary -> list
  // opened straight from a game ({key} in the history): leaving must step past that entry, or it opens again
  let direct = !!device?.open;
  const close = () => { api = null; key0 = box = null; view.replaceChildren(); window.removeEventListener("popstate", pop); const d = direct; direct = false; if (history.state?.rv) history.go(d ? -2 : -1); else if (d) history.back(); };
  const pop = () => { if (!api || !document.body.contains(view)) { window.removeEventListener("popstate", pop); return; } if (api.state.sheet || api.state.view === "move") { history.pushState({ rv: 1 }, ""); api.act("back"); } else close(); };
  const show = (data, key = null) => { key0 = key; box = null; place(data); window.removeEventListener("popstate", pop); if (!history.state?.rv) history.pushState({ rv: 1 }, ""); window.addEventListener("popstate", pop); };
  const toG = root.querySelector("#rvGames"); if (toG) toG.onclick = (e) => { e.preventDefault(); toGames?.(); };
  const mineBox = root.querySelector("#rvMine"), openMine = async (key) => { const d = await device.load(key); saved = device.human ? await device.human.get(key) || { probs: {} } : null; if (d) { show(d, key); device.finish?.(key, d); } };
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
