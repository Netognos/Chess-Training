// Coach review: shows a game reviewed by research/scripts/review_game.py move by move.
// "Next" plays a move first; then the text explains it, on the position it leads to. Arrows: green = what was better,
// orange = what the opponent threatens now, blue = what the player who just moved wants next (reason and goal in the card).
// st.k = number of moves played: P[st.k - 1] is the move being explained, P[st.k] the next one. Where the middlegame and the
// endgame start, a card gives the big lines for both sides. Tapping a piece shows what it is worth here and on every other
// square. Every line (better move, why the move fails, the threat) can be stepped through on the board.
//   mount(el, data, opts)   one review (also used by the self-contained .html files)
//   reviewPage(root)        the app page: reviews in reviews/index.json, or open a review file
import { Board } from "./board.js";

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
        if (g !== null && g > -0.8 && !(i in out)) { out[i] = [...out[a], i]; next.push(i); }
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
  const st = { k: 0, line: null, j: 0, row: null, sel: null, layers: new Set(["best", "threat", "plan"]), orient: opts.orientation || data.orientation || "w", full: store.get("rvFull") === "1", puzzle: null, shown: false };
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
        if (name(i) === sq) { cls = "here"; txt = val ?? ""; }
        else if (g !== null) {
          cls = g >= 0.6 ? "up2" : g >= 0.2 ? "up1" : g > -0.3 ? "eq" : g > -1 ? "dn1" : "dn2";
          txt = val === undefined ? (g > 0 ? "+" : g < 0 ? "−" : "") + Math.abs(g).toFixed(1) : Math.max(0, val + g).toFixed(1);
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
      const b = bestSquares()[0];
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
    const map = mapNow();
    return Object.entries(reach(fenNow(), map, st.sel)).map(([i, path]) => ({ i: +i, path, g: gainOn(map, st.sel, +i) })).filter((x) => x.g >= 0.2)
      .sort((a, b) => b.g - a.g || a.path.length - b.path.length).slice(0, 3);
  }
  function pieceCard() {
    const map = mapNow();
    if (!st.sel || !map?.m?.[st.sel]) return "";
    const t = pieces(fenNow())[idx(st.sel)].toLowerCase(), v = map.v?.[st.sel], n = NORMAL[t], best = bestSquares();
    const num = (g) => v === undefined ? `+${g.toFixed(1)}` : (v + g).toFixed(1);
    return `<div class="rv-card rv-piece"><h3>The ${PIECE[t]} on ${st.sel}${v === undefined ? "" : `: worth ${v.toFixed(1)}`}</h3>
      <p class="rv-text">${v === undefined ? (t === "k" ? "The numbers show how much better or worse (in pawns) the position gets with the king there." : "This piece is pinned: the numbers show what it gains or loses on the squares it can still use.") : `A normal ${PIECE[t]} is worth ${n}. This one does ${v >= n * 1.08 ? "more than most" : v <= n * 0.92 ? "less than it could" : "what you expect of it"}.`}
      ${best.length ? ` Better squares within three moves: ${best.map((x) => `<b>${name(x.i)}</b> (${num(x.g)}, ${["one move", "two moves", "three moves"][x.path.length - 2]}${x.path.length > 2 ? ` via ${x.path.slice(1, -1).map(name).join(", ")}` : ""})`).join(", ")}.` : " It has no better square within three moves."}</p>
      <p class="small muted">Green squares are better for it, red ones worse. Each number is what it would be worth there if it stood there now and the opponent were to move, so a square where it is simply taken scores low.</p>
      <button class="btn small secondary" data-a="unsel">✕ Close</button></div>`;
  }

  // ---------- the big lines at the start of a phase
  function briefCard(c) {
    if (!c) return "";
    const rows = (sd) => (c.sides?.[sd] || []).map((r, i) => `<li><button class="rv-step${st.row === r ? " on" : ""}" data-row="${c.ply}:${sd}:${i}"><b>${esc(r.k)}.</b> ${esc(r.t)}</button></li>`).join("");
    return `<div class="rv-card rv-brief"><h3>The ${c.phase} starts here</h3>
      <p class="small muted">${esc(c.start ? c.start[0].toUpperCase() + c.start.slice(1) + "." : "")}</p>
      <p class="rv-text">${esc(c.stand)}</p>
      ${c.kings ? `<p class="rv-text"><b>The kings.</b> ${esc(c.kings)}</p>` : ""}
      ${c.structure?.text ? `<p class="rv-text"><b>Pawn structure${c.structure.name ? `: ${esc(c.structure.name)}` : ""}.</b> ${esc(c.structure.text)}</p>` : ""}
      ${c.type ? `<p class="rv-text"><b>Type of ending: ${esc(c.type.name)}</b> ${/depends/.test(c.type.result) ? "" : ` (usually: ${esc(String(c.type.result).replace(/^usually /, ""))})`}. ${c.type.stronger === "both sides" ? "For both sides" : `For ${esc(c.type.stronger)}`}: ${esc(c.type.attack)}${c.type.defend ? ` For the defender: ${esc(c.type.defend)}` : ""}</p>` : ""}
      ${c.sides?.white ? `<div class="rv-two">${SIDES.map(([sd, n]) => `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${n}</b></div><ul class="rv-steps">${rows(sd)}</ul></div>`).join("")}</div><p class="small muted">Tap a line to see it on the board, or tap a piece to see its best squares.</p>` : ""}</div>`;
  }

  // ---------- the coach view: the game phase by phase, good and bad, key moments (with puzzles), lessons
  const KIND = { missed: "missed chance", drift: "slow drift", decisive: "decisive", good: "good move", plan: "long-term idea", blunder: "blunder", mistake: "mistake", inaccuracy: "inaccuracy" };
  // a part of the start page; on a phone only the first parts are open
  const wide = () => !window.matchMedia || window.matchMedia("(min-width: 861px)").matches;
  const part = (title, html, open = false) => html ? `<details class="rv-part"${open || wide() ? " open" : ""}><summary>${title}</summary>${html}</details>` : "";
  function coachViewCard() {
    const ls = CV.lessons || {}, ex = CV.exercises || [];
    return `<div class="rv-card rv-coachview"><h3>Coach view</h3>
      ${CV0.levels ? `<div class="rv-levels">${Object.keys(LV_NAMES).map((k) => `<button class="btn small ${k === st.level ? "" : "secondary"}" data-a="lv:${k}">${LV_NAMES[k]}</button>`).join("")}</div>` : ""}
      ${CV.summary ? `<p class="rv-text"><b>${esc(CV.summary)}</b></p>` : ""}
      ${part("The game, phase by phase", CV.phases ? CV.phases.map((p) => `<div class="rv-ph"><button class="rv-step" data-pos="${p.idx}"><b>${esc(p.title)}</b></button>${p.at !== null && BRIEF[p.at]?.sides?.white ? ` <button class="btn small secondary" data-pos="${p.at}">Big lines for both sides</button>` : ""}<ul class="rv-list">${p.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`).join("") : `<ul class="rv-list">${(CV.story || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`, true)}
      ${part(`Key moments (${MOM.length})`, MOM.length ? `<ol class="rv-moments">${MOM.map((m, i) => `<li><button class="rv-step" data-k="${+m.ply - 1}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.side)} · ${esc(KIND[m.kind] || m.kind)}</span><br>${esc(m.text)}${m.critical ? `<br><span class="small"><b>Critical moves:</b> ${esc(m.critical)}.</span>` : ""}</button>${m.puzzle ? ` <button class="btn small secondary" data-a="pz:${i}">Try it</button>` : ""}</li>`).join("")}</ol>` : "")}
      ${part("What went well, what to improve", CV.aspects ? `<div class="rv-two">${SIDES.map(([sd]) => `<div><b>${esc(sideName(sd))}</b>${(CV.aspects[sd] || []).map((x) => `<div class="small"><b>${esc(x.part)}</b><ul class="rv-list">${x.good.map((t) => `<li><span class="rv-do">+</span> ${esc(t)}</li>`).join("")}${x.bad.map((t) => `<li><span class="rv-dont">−</span> ${esc(t)}</li>`).join("")}</ul></div>`).join("")}</div>`).join("")}</div>` : "")}
      ${part("Lessons", SIDES.some(([sd]) => ls[sd]?.length) ? `<div class="rv-two">${SIDES.map(([sd]) => ls[sd]?.length ? `<div><b>${esc(sideName(sd))}</b><ul class="rv-list">${ls[sd].map((x) => `<li>${x.moves?.[0] ? `<button class="rv-step" data-k="${x.moves[0] - 1}">${esc(x.text)}</button>` : esc(x.text)}</li>`).join("")}</ul></div>` : "").join("")}</div>` : "")}
      ${part("The type of ending and its plan", (CV.endgame_types || []).length ? `<ul class="rv-list">${CV.endgame_types.map((t) => `<li><button class="rv-step" data-k="${t.idx}"><b>${esc(t.name)}</b> <span class="small muted">from ${esc(t.move)}${/depends/.test(t.result) ? "" : ` · usually ${esc(t.result)}`}</span><br><span class="small">Plan for ${esc(t.stronger)}: ${esc(t.attack)}${t.defend ? ` Defender: ${esc(t.defend)}` : ""}</span></button></li>`).join("")}</ul>` : "")}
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
  // what the engine saw, for who wants the details
  function engineCard(p) {
    const th = p.cls === "book" && p.theory?.alternatives?.length ? `<p class="small muted">Other master moves here: ${p.theory.alternatives.map((a) => `${esc(a.san)} (${a.games}${a.score != null ? `, ${a.score}%` : ""})`).join(", ")}.</p>` : "";
    return `<div class="rv-card"><h3>Engine details</h3>
        <div class="rv-sub">${p.color === "w" ? "White" : "Black"} · ${esc(p.phase)}${p.loss ? ` · gives away ${p.loss}% winning chances` : ""}</div>
        <p class="rv-text">${esc(p.text)}</p>${th}${p.why ? `<p class="rv-why">${esc(p.why)}</p>` : ""}${p.idea ? `<p class="rv-why rv-idea">${esc(p.idea)}</p>` : ""}
        ${p.alternatives?.length ? `<p class="small"><b>What the engine considered instead of ${esc(p.san)}</b></p><table class="rv-alt">${p.alternatives.map((a, i) => `<tr data-alt="${i}"><td><b>${esc(a.san)}</b></td><td class="rv-ev">${esc(evalStr(a.eval))}</td><td class="small muted">${esc(a.line)}</td></tr>`).join("")}</table>` : ""}</div>`;
  }
  function panel() {
    const pn = $(".rv-panel"), now = P[st.k], p = P[st.k - 1], piece = pieceCard();
    if (st.line) { pn.innerHTML = lineCard(st.line); return; }
    if (st.puzzle && now && +st.puzzle.ply === +now.ply) { pn.innerHTML = puzzleCard(st.puzzle); return; }
    if (!p) {                                      // the start page
      pn.innerHTML = `${piece}<div class="rv-card"><div class="rv-row"><button class="btn" data-a="next" ${N ? "" : "disabled"}>Start with move 1 ▶</button></div>
        <p class="small muted">Each move is played on the board first and explained after it. Blue arrows show what that player wants next; the card gives the reason and the goal. Tap any piece to see what it is worth and where it would stand better.</p></div>${CV ? coachViewCard() : ""}${openingCard()}`;
      return;
    }
    const mom = MOM.find((m) => +m.ply === +p.ply), missed = p.mark === "missed", brief = BRIEF[st.k], ls = linesNow();
    pn.innerHTML = `${piece}
      <div class="rv-card">
        <div class="rv-mhead"><span class="rv-big c-${p.cls}">${esc(p.num.replace("...", "…"))} ${esc(p.san)}${esc(missed ? "" : p.symbol)}</span>
          <span class="rv-badge b-${missed ? "inaccuracy" : p.cls}">${missed ? "Missed chance" : CLS_TEXT[p.cls]}</span><span class="rv-ev">${esc(evalStr(p.eval))} → ${esc(evalStr(p.eval_after))}</span></div>
        <p class="rv-text">${esc(shortText(p))}</p>
        ${mom?.critical ? `<p class="rv-text small"><b>Critical moves:</b> ${esc(mom.critical)}.</p>` : ""}
        ${p.easier && !mom?.text.includes(p.easier) ? `<p class="rv-text small">${esc(p.easier)}</p>` : ""}
        ${mom?.ask ? `<p class="rv-rule"><b>Ask yourself:</b> ${esc(mom.ask)}</p>` : ""}
        ${mom?.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
        ${ls.length ? `<div class="rv-lines">${ls.map((l, i) => `<button class="btn small secondary rv-line l-${l.kind}" data-line="${i}">▶ ${esc(l.name)}</button>`).join("")}</div>` : ""}
        <div class="rv-row"><button class="btn" data-a="next" ${now ? "" : "disabled"}>Next move ▶</button><button class="btn small secondary" data-a="full">Engine details ${st.full ? "▴" : "▾"}</button></div>
      </div>${structureNow(p)}${brief ? briefCard(brief) : planNow(p)}${st.full ? engineCard(p) : ""}${now ? "" : endCard() + (CV ? coachViewCard() : "")}`;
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
  function go(k) { Object.assign(st, { k: Math.max(0, Math.min(N, k)), line: null, row: null, sel: null, puzzle: null }); render(); under(); }
  function openLine(L) { st.line = L; st.sel = st.row = null; st.j = L.kind === "refutation" && P[st.k - 1] && L.moves[0]?.uci === P[st.k - 1].uci ? 1 : 0; render(); under(); }
  function act(a) {
    if (a === "next") { if (st.line) { st.j = Math.min(st.line.moves.length, st.j + 1); render(); } else go(st.k + 1); }
    else if (a === "prev") { if (st.line) { if (st.j === 0) st.line = null; else st.j--; render(); } else go(st.k - 1); }
    else if (a === "first") go(0);
    else if (a === "last") go(N);
    else if (a === "flip") { st.orient = st.orient === "w" ? "b" : "w"; board.setOrientation(st.orient); render(); }
    else if (a === "lexit") { st.line = null; render(); }
    else if (a === "unsel") { st.sel = null; render(); }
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
      if (open || st.sel) { st.sel = open && st.sel !== q ? q : null; st.row = null; draw(); panel(); }
      return;
    }
    const t = e.target.closest("[data-a],[data-line],[data-row],[data-j],[data-k],[data-pos],[data-alt]");
    if (!t || !el.contains(t) || t.closest(".rv-moves")) return;
    const d = t.dataset;
    if (d.a) act(d.a);
    else if (d.line !== undefined) openLine(linesNow()[+d.line]);
    else if (d.row !== undefined) { const [c, sd, i] = d.row.split(":"); const r = BRIEF[c].sides[sd][+i]; st.row = st.row === r ? null : r; st.sel = null; draw(); panel(); }
    else if (d.j !== undefined) { st.j = +d.j; render(); }
    else if (d.pos !== undefined) go(+d.pos);              // a position: nothing is played
    else if (d.k !== undefined) go(+d.k + 1);              // a move: play it, then explain it
    else if (d.alt !== undefined) {
      const p = P[st.k - 1], a = p.alternatives[+d.alt];
      openLine({ name: `${a.san}: ${a.line}`, kind: "alt", start: p.fen, moves: a.moves || altMoves(p.fen, a.line) });
    }
  });
  el.querySelectorAll("[data-layer]").forEach((c) => (c.onchange = () => { c.checked ? st.layers.add(c.dataset.layer) : st.layers.delete(c.dataset.layer); if (c.dataset.layer === "values") store.set("rvValues", c.checked ? "1" : "0"); draw(); }));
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
export async function reviewPage(root, { names = [], addPuzzles = null } = {}) {
  const mine = names.filter(Boolean).map((x) => String(x).toLowerCase());
  const orient = (d) => d.orientation || (mine.includes(String(d.headers?.Black || "").toLowerCase()) ? "b" : "w");
  root.innerHTML = `<div class="card"><h2>Coach review</h2>
    <p>Every move of a game explained: what was better, why a move fails (step through the punishing line), the threats, and the plans with arrows on the board.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap"><label class="btn secondary" style="cursor:pointer">Open a review file<input type="file" id="rvFile" accept=".json,application/json" hidden></label></div>
    <p class="small muted" style="margin-top:8px">Reviews are made on a computer with <code>python research/scripts/review_game.py game.pgn</code> (about a minute per game). Reviews saved in the <code>reviews/</code> folder of the app appear below.</p>
    <div id="rvList"></div></div><div id="rvView"></div>`;
  const list = root.querySelector("#rvList"), view = root.querySelector("#rvView");
  const show = (data) => { root.querySelector(".card").classList.add("rv-collapsed"); view.innerHTML = ""; const d = document.createElement("div"); view.appendChild(d); mount(d, data, { orientation: orient(data), addPuzzles }); d.scrollIntoView({ block: "start" }); };
  root.querySelector("#rvFile").onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { show(JSON.parse(await f.text())); } catch (err) { list.innerHTML = `<p style="color:var(--bad)">This is not a review file (${esc(err.message)}).</p>`; }
  };
  try {
    const r = await fetch("reviews/index.json", { cache: "no-cache" });
    if (!r.ok) throw new Error();
    const idx = await r.json();
    if (!idx.length) throw new Error();
    list.innerHTML = `<table class="rv-index"><tr><th>Game</th><th>Date</th><th>Result</th><th>Accuracy</th></tr>${idx.map((x, i) => `<tr data-i="${i}" tabindex="0"><td><b>${esc(x.white)}</b> – <b>${esc(x.black)}</b><div class="small muted">${esc(x.event || "")}</div></td><td>${esc(x.date || "")}</td><td>${esc(x.result || "")}</td><td class="small">${x.accuracy ? `${x.accuracy.white ?? "–"} / ${x.accuracy.black ?? "–"}` : ""}</td></tr>`).join("")}</table>`;
    list.querySelectorAll("tr[data-i]").forEach((tr) => {
      const open = async () => { const x = idx[+tr.dataset.i]; const rr = await fetch("reviews/" + x.file); show(await rr.json()); };
      tr.onclick = open; tr.onkeydown = (e) => { if (e.key === "Enter") open(); };
    });
  } catch { list.innerHTML = `<p class="small muted">No reviews in the app's reviews/ folder yet.</p>`; }
}
