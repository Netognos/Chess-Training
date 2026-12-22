// Coach review: shows a game reviewed by research/scripts/review_game.py move by move.
// "Next" plays a move first; then the text explains it, on the position it leads to. Arrows: green = what was better,
// orange = what the opponent threatens now, blue = what the player who just moved wants next (reason and goal in the
// card next to it). st.k = number of moves played: P[st.k - 1] is the move being explained, P[st.k] the next one. Every line (better move, why the move fails, the
// plan, the threat) can be stepped through on the board.
//   mount(el, data, opts)   one review (also used by the self-contained .html files)
//   reviewPage(root)        the app page: reviews in reviews/index.json, or open a review file
import { Board } from "./board.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CLS_TEXT = { best: "Best", good: "Good", inaccuracy: "Inaccuracy", mistake: "Mistake", blunder: "Blunder", book: "Theory" };
const LAYERS = [["best", "Better move"], ["threat", "Threat"], ["plan", "Plan (explained below)"], ["opening", "Plans after the opening"], ["steps", "Long-term steps"], ["zones", "Strong / weak zones"]];
const LINE_NAMES = { best: "Better move", refutation: "Why it fails", plan: "The plan", threat: "The threat", alt: "Alternative", tactic: "The tactic" };
const STATUS = { winning: "winning", better: "better", equal: "about equal", worse: "worse", losing: "losing" };

function evalStr(e) {
  if (!e) return "";
  if (e.mate === 0) return "#";
  if (e.mate !== null && e.mate !== undefined) return e.mate > 0 ? `#${e.mate}` : `#-${-e.mate}`;
  return e.cp === null || e.cp === undefined ? "" : (e.cp >= 0 ? "+" : "") + (e.cp / 100).toFixed(1);
}

export function mount(el, data, opts = {}) {
  const P = data.plies || [];
  const N = P.length;
  const H = data.headers || {};
  let full0 = false; try { full0 = localStorage.getItem("rvFull") === "1"; } catch { full0 = false; }
  const st = { k: 0, line: null, j: 0, step: null, layers: new Set(["best", "threat", "plan"]), F: {}, orient: opts.orientation || data.orientation || "w", full: full0, puzzle: null, shown: false };
  const CV0 = data.coach_view || null;
  const LV_NAMES = { beginner: "Beginner (under 1200)", club: "Club (1200–1800)", advanced: "Advanced (1800+)" };
  let lv0 = null; try { lv0 = localStorage.getItem("rvLevel"); } catch { lv0 = null; }
  const mySide = (opts.orientation || data.orientation || "w") === "b" ? "black" : "white";
  st.level = lv0 || CV0?.default_level?.[mySide] || "club";
  let CV = CV0 ? (CV0.levels?.[st.level] || CV0) : null;
  let MOM = CV ? CV.moments || [] : [];
  const setLevel = (lv) => { st.level = lv; CV = CV0.levels?.[lv] || CV0; MOM = CV.moments || []; try { localStorage.setItem("rvLevel", lv); } catch { /* private mode */ } };
  el.classList.add("rv");
  el.innerHTML = `
    <div class="rv-head">
      <div class="rv-players"><b>${esc(H.White || "White")}</b> – <b>${esc(H.Black || "Black")}</b> <span class="rv-res">${esc(data.result || H.Result || "")}</span></div>
      <div class="rv-meta">${esc([H.Event, H.Date].filter((x) => x && x !== "?" && !/\?\?/.test(x)).join(" · "))}</div>
      <div class="rv-sum">${["white", "black"].map((c) => { const s = data.summary?.[c] || {}; return `<span class="rv-side"><i class="rv-dot ${c}"></i>${c === "white" ? "White" : "Black"}: <b>${s.accuracy ?? "–"}%</b> accuracy · <span class="c-inaccuracy">${s.inaccuracies ?? 0} ?!</span> <span class="c-mistake">${s.mistakes ?? 0} ?</span> <span class="c-blunder">${s.blunders ?? 0} ??</span></span>`; }).join("")}</div>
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

  // ---------- evaluation graph
  function graph() {
    const W = 600, Hh = 90;
    const pts = [P.length ? P[0].eval : null, ...P.map((p) => p.eval_after)].map((e, i) => [i, e ? e.wp : 50]);
    const x = (i) => (i / Math.max(1, pts.length - 1)) * W, y = (w) => Hh - (w / 100) * Hh;
    const area = `M0,${Hh} ` + pts.map(([i, w]) => `L${x(i).toFixed(1)},${y(w).toFixed(1)}`).join(" ") + ` L${W},${Hh} Z`;
    const marks = P.map((p, i) => ["mistake", "blunder", "inaccuracy"].includes(p.cls) ? `<circle cx="${x(i + 1).toFixed(1)}" cy="${y(p.eval_after?.wp ?? 50).toFixed(1)}" r="3.2" class="g-${p.cls}"/>` : "").join("");
    const ph = ["middlegame", "endgame"].map((k) => data.phase_start?.[k] ? `<line x1="${x(data.phase_start[k] - 1)}" x2="${x(data.phase_start[k] - 1)}" y1="0" y2="${Hh}" class="g-phase"/><text x="${x(data.phase_start[k] - 1) + 3}" y="11" class="g-ptxt">${k}</text>` : "").join("");
    $(".rv-graph").innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none"><rect width="${W}" height="${Hh}" class="g-bg"/><path d="${area}" class="g-area"/><line x1="0" x2="${W}" y1="${Hh / 2}" y2="${Hh / 2}" class="g-mid"/>${ph}${marks}<line class="g-cur" x1="0" x2="0" y1="0" y2="${Hh}"/></svg>`;
    $(".rv-graph svg").addEventListener("click", (e) => { const r = e.currentTarget.getBoundingClientRect(); go(Math.round(((e.clientX - r.left) / r.width) * N)); });
  }
  function graphCursor() { const c = el.querySelector(".g-cur"); if (c) { const xx = (st.k / Math.max(1, N)) * 600; c.setAttribute("x1", xx); c.setAttribute("x2", xx); } }

  // ---------- move list
  function moves() {
    let h = "";
    P.forEach((p, i) => {
      if (p.color === "w" || i === 0) h += `<span class="rv-num">${p.num.replace("...", "…")}</span>`;
      const missed = p.mark === "missed";
      h += `<button class="rv-mv c-${missed ? "inaccuracy" : p.cls}${p.coach ? " has-coach" : ""}" data-k="${i}" title="${missed ? "Missed chance" : esc(CLS_TEXT[p.cls])}${p.loss ? ` (−${p.loss}%)` : ""}">${esc(p.san)}${missed ? `<sup>○</sup>` : p.symbol ? `<sup>${p.symbol}</sup>` : ""}</button>`;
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
  function draw() {
    if (st.line) {
      const L = st.line, mv = L.moves;
      const fen = st.j === 0 ? L.start : mv[st.j - 1].fen;
      const last = st.j > 0 ? [mv[st.j - 1].uci.slice(0, 2), mv[st.j - 1].uci.slice(2, 4)] : null;
      board.setFen(fen, { last });
      const nx = mv[st.j];
      const cur = st.j ? L.moves[st.j - 1] : null;
      board.setArrows(nx ? [...(cur?.arrows || []), { from: nx.uci.slice(0, 2), to: nx.uci.slice(2, 4), color: L.kind === "refutation" ? "#c0392b" : L.kind === "threat" ? "#e67e22" : L.kind === "plan" ? "#1f6fd1" : L.kind === "tactic" ? "#8e44ad" : "#15781B", opacity: 0.85 }] : cur?.arrows || []);
      board.setMarks(null);
      return;
    }
    const done = P[st.k - 1], now = P[st.k];
    const fen = now ? now.fen : data.end_fen || (done && done.fen_after);
    board.setFen(fen, { last: done ? [done.uci.slice(0, 2), done.uci.slice(2, 4)] : null });
    evalBar(done ? done.eval_after : now?.eval);
    if (st.puzzle && !st.shown) { board.setArrows([]); board.setMarks(null); return; }
    if (st.step !== null && st.F[st.step]) {
      const s = st.F[st.step];
      board.setArrows(s.arrows || []); board.setMarks(s.marks && Object.keys(s.marks).length ? s.marks : null); return;
    }
    const arrows = [];
    if (done && st.layers.has("best")) arrows.push(...(done.arrows || []).filter((a) => a.layer === "best"));
    if (now && st.layers.has("threat")) arrows.push(...(now.arrows || []).filter((a) => a.layer === "threat").map((a) => ({ ...a, dash: true })));
    if (done && done.plan_now && st.layers.has("plan")) for (const x of done.plan_now.steps) arrows.push(...x.arrows);
    const p = now || {};                       // everything below describes the position on the board
    if (st.layers.has("steps")) for (const s of p.steps || []) for (const a of s.arrows || []) arrows.push({ ...a, opacity: 0.55, dash: true });
    if (st.egplan && p.endgame?.plan) for (const sd of ["white", "black"]) for (const a of p.endgame.plan[sd]?.arrows || []) arrows.push({ ...a, color: sd === "white" ? "#2f80ed" : "#16a085", dash: true });
    if (p.opening_plans && data.opening_plans && st.layers.has("opening")) for (const sd of Object.values(data.opening_plans.sides || {})) for (const a of sd.arrows || []) arrows.push(a);
    board.setArrows(arrows);
    const mk = {};
    if (st.layers.has("zones") && p.assess?.marks) Object.assign(mk, p.assess.marks);
    if (st.layers.has("steps") && p.marks) Object.assign(mk, p.marks);
    board.setMarks(Object.keys(mk).length ? mk : null);
  }

  // ---------- the coach view: story, key moments (with puzzles), lessons
  function coachViewCard() {
    const ls = CV.lessons || {};
    const kind = { missed: "missed chance", drift: "slow drift", decisive: "decisive", good: "good move", plan: "long-term idea", blunder: "blunder", mistake: "mistake", inaccuracy: "inaccuracy" };
    const lvBtns = CV0.levels ? `<div class="rv-levels">${Object.keys(LV_NAMES).map((k) => `<button class="btn small ${k === st.level ? "" : "secondary"}" data-a="lv:${k}">${LV_NAMES[k]}</button>`).join("")}</div>` : "";
    return `<div class="rv-card rv-coachview"><h3>Coach view</h3>${lvBtns}
      ${CV.summary ? `<p class="rv-text"><b>${esc(CV.summary)}</b></p>` : ""}
      <ul class="rv-list">${(CV.story || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      ${CV.aspects ? `<h4>What went well, what to improve</h4><div class="rv-two">${["white", "black"].map((sd) => `<div><b>${esc(sd === "white" ? H.White || "White" : H.Black || "Black")}</b>${(CV.aspects[sd] || []).map((x) => `<div class="small"><b>${esc(x.part)}</b><ul class="rv-list">${x.good.map((t) => `<li><span class="rv-do">+</span> ${esc(t)}</li>`).join("")}${x.bad.map((t) => `<li><span class="rv-dont">−</span> ${esc(t)}</li>`).join("")}</ul></div>`).join("")}</div>`).join("")}</div>` : ""}
      ${(CV.plans || []).length ? `<h4>Plans in the quiet parts</h4><ul class="rv-list">${CV.plans.map((w) => `<li><button class="rv-step" data-k="${w.idx}"><b>${esc(w.start)} to ${esc(w.end)}</b>${["white", "black"].map((sd) => w[sd] ? `<br><span class="small"><b>${sd === "white" ? "White" : "Black"}:</b> ${esc(w[sd])}</span>` : "").join("")}</button></li>`).join("")}</ul>` : ""}
      <h4>Key moments</h4><ol class="rv-moments">${MOM.map((m, i) => `<li><button class="rv-step" data-k="${+m.ply - 1}"><b>${esc(m.title)}</b> <span class="small muted">${esc(m.side)} · ${esc(kind[m.kind] || m.kind)}</span><br>${esc(m.text)}${m.critical ? `<br><span class="small"><b>Critical moves:</b> ${esc(m.critical)}.</span>` : ""}</button>${m.puzzle ? ` <button class="btn small secondary" data-a="pz:${i}">Try it as a puzzle</button>` : ""}</li>`).join("")}</ol>
      ${(CV.endgame_types || []).length ? `<h4>Endgame types</h4><ul class="rv-list">${CV.endgame_types.map((t) => `<li><button class="rv-step" data-k="${t.idx}"><b>${esc(t.name)}</b> <span class="small muted">from ${esc(t.move)} · usually ${esc(t.result)}</span><br><span class="small">Plan for ${esc(t.stronger)}: ${esc(t.attack)}${t.defend ? ` Defender: ${esc(t.defend)}` : ""}</span></button></li>`).join("")}</ul>` : ""}
      ${(CV.technique || []).length ? `<h4>Endgame technique</h4><ul class="rv-list">${CV.technique.map((t) => `<li><button class="rv-step" data-k="${t.idx}"><b>${esc(t.text)}</b><br><span class="small muted">${esc(t.tip)}</span></button></li>`).join("")}</ul>` : ""}
      ${(CV.exercises || []).length && opts.addPuzzles ? `<p><button class="btn small" data-a="addpz">Add ${CV.exercises.length} exercise${CV.exercises.length > 1 ? "s" : ""} from this game to my puzzles</button> <span class="small muted" id="rvAdded"></span></p>` : ""}
      <h4>Lessons</h4><div class="rv-two">${["white", "black"].map((sd) => ls[sd]?.length ? `<div><b>${sd === "white" ? esc(H.White || "White") : esc(H.Black || "Black")}</b><ul class="rv-list">${ls[sd].map((x) => `<li><button class="rv-step" data-k="${(x.moves[0] || 1) - 1}">${esc(x.text)}</button></li>`).join("")}</ul></div>` : "").join("")}</div>
      <p class="small muted">Tap a moment to jump to it. ${st.full ? "" : "\"Full analysis\" shows every engine detail."}</p></div>`;
  }

  // ---------- the explanation panel
  // lines about the move just played, and the threat in the position it leads to
  function linesNow() { const d = P[st.k - 1], n = P[st.k]; return [...((d && d.lines) || []).filter((l) => l.kind !== "threat"), ...((n && n.lines) || []).filter((l) => l.kind === "threat")]; }
  // a move without a comment of its own still says what it does
  function shortText(p) { const t = p.short || p.text || ""; return /^[^:]{2,9}\.$/.test(t) && p.plain ? `${p.san}: ${p.plain}.` : t; }
  function planNow(p) {
    const d = p.plan_now;
    if (!d) return "";
    if (d.same) return `<div class="rv-card rv-plannow"><p class="rv-text"><i class="rv-sw rv-sw-plan"></i> <b>${esc(d.side)}'s plan stays the same:</b> ${esc(d.goal)}. Next: ${d.steps.map((x) => `${x.n}. ${esc(x.move)} (${esc(x.why)})`).join("; ")}.</p></div>`;
    return `<div class="rv-card rv-plannow"><h3><i class="rv-sw rv-sw-plan"></i> ${esc(d.side)}'s plan from here</h3>
      <p class="rv-text"><b>Goal:</b> ${esc(d.goal)}.</p>
      <ol class="rv-nm">${d.steps.map((x) => `<li><b>${esc(x.move)}</b> <span class="muted">— ${esc(x.why)}</span></li>`).join("")}</ol>
      <p class="small muted">The blue arrows have the same numbers. Best play for both sides: ${esc(d.line)}</p></div>`;
  }
  function linesButtons() {
    const ls = linesNow();
    if (!ls.length) return "";
    return `<div class="rv-lines">${ls.map((l, i) => `<button class="btn small secondary rv-line l-${l.kind}" data-line="${i}">▶ ${esc(l.name)}</button>`).join("")}</div>`;
  }
  function panel() {
    const pn = $(".rv-panel");
    if (st.line) {
      const L = st.line;
      pn.innerHTML = `<div class="rv-card rv-linecard">
        <div class="rv-lhead"><span class="rv-tag l-${L.kind}">${esc(LINE_NAMES[L.kind] || "Line")}</span> ${esc(L.name)}</div>
        <div class="rv-lmoves">${L.moves.map((m, i) => `<button class="rv-lm${i < st.j ? " done" : ""}${i === st.j - 1 ? " cur" : ""}" data-j="${i + 1}">${esc(m.san)}</button>`).join(" ")}</div>
        ${st.j && L.moves[st.j - 1].note ? `<p class="rv-text"><b>${esc(L.moves[st.j - 1].san)}</b> ${esc(L.moves[st.j - 1].note)}.</p>` : ""}
        <div class="rv-row"><button class="btn small secondary" data-a="lprev">◀ Back</button><button class="btn small" data-a="lnext" ${st.j >= L.moves.length ? "disabled" : ""}>Next move ▶</button><button class="btn small secondary" data-a="lexit">✕ Back to the game</button></div>
        ${L.kind === "threat" ? `<p class="small">The board is the position now, but with the opponent to move: this is what they would do if your move ignored it.</p>` : L.kind === "refutation" ? `<p class="small">First the move played, then the opponent's best answer and how it goes on.</p>` : ""}
        <p class="small muted">One arrow is the next move of the line; red arrows show what the last move attacks. Use ← → to step, Esc to go back.</p></div>`;
      return;
    }
    const now = P[st.k];
    if (st.puzzle && now && +st.puzzle.ply === +now.ply) {
      const pz = st.puzzle.puzzle;
      pn.innerHTML = `<div class="rv-card rv-puzzle"><h3>Puzzle: ${esc(pz.side)} to move</h3>
        <p>Find the best move. <span class="muted">Hint: ${esc(pz.hint || "")}</span></p>
        ${st.shown ? `<p class="rv-text"><b>Answer: ${esc(pz.answer)}</b>. ${esc(st.puzzle.text || "")}</p>${st.puzzle.line ? `<p class="small muted">${esc(st.puzzle.line)}</p>` : ""}${st.puzzle.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(st.puzzle.rule)}</p>` : ""}` : `<button class="btn" data-a="pzshow">Show the answer</button>`}
        <div class="rv-row"><button class="btn small secondary" data-a="pzexit">Back to the review</button></div></div>`;
      return;
    }
    const start = st.k === 0;
    const p = P[Math.max(0, st.k - 1)];        // the move being explained (on the start page: none yet)
    if (!p) { pn.innerHTML = ""; return; }
    const pos = now || {};                     // the position on the board
    const endCard = now ? "" : `<div class="rv-card"><h3>Final position: ${esc(data.result || "")}</h3>
        ${data.key_moments?.length ? `<p>Turning points:</p><div class="rv-keys">${data.key_moments.map((ply) => { const q = P[ply - 1]; return q ? `<button class="btn small secondary" data-k="${ply - 1}">${esc(q.num + q.san + q.symbol)} <span class="muted">−${q.loss}%</span></button>` : ""; }).join("")}</div>` : ""}
        <p class="small muted">Reviewed with Stockfish (${(data.engine?.nodes || 0).toLocaleString()} nodes per position) and the Chess Coach plan layer${data.seconds ? ` in ${data.seconds} s` : ""}.</p></div>`;
    const side = p.color === "w" ? "White" : "Black";
    st.F = {};
    if (st.unfold && pos.assess) pos.assess = { ...pos.assess, same_as: null };
    const os_ = data.opening_summary;
    const openCard = st.k === 0 && os_ ? `<div class="rv-card"><h3>The opening</h3><p>${esc(os_.text)}</p>${os_.plans?.length ? `<p class="small"><b>Typical plans for ${esc(os_.plans_for || "")}:</b></p><ul class="rv-list">${os_.plans.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}${["white", "black"].map((sd) => os_.structure_plans?.[sd]?.length ? `<p class="small"><b>Plans in this structure for ${sd === "white" ? "White" : "Black"}:</b> ${os_.structure_plans[sd].map(esc).join("; ")}</p>` : "").join("")}</div>` : "";
    const ls_ = CV0 ? null : data.lessons;     // one lessons list: the coach view's
    const lessonCard = (st.k === 0 || st.k === N) && ls_ && (ls_.white?.length || ls_.black?.length) ? `<div class="rv-card"><h3>Lessons from this game</h3><div class="rv-two">${["white", "black"].map((sd) => ls_[sd]?.length ? `<div><b>${sd === "white" ? "White" : "Black"}</b><ul class="rv-list">${ls_[sd].map((x) => `<li><button class="rv-step" data-k="${(x.moves[0] || 1) - 1}">${esc(x.text)}</button></li>`).join("")}</ul></div>` : "").join("")}</div></div>` : "";
    const phCard = st.k === 0 && data.phase_story?.length ? `<div class="rv-card"><h3>The game in phases</h3><ul class="rv-list">${data.phase_story.map((x) => `<li><button class="rv-step" data-k="${x.ply - 1}">${esc(x.text)}</button></li>`).join("")}</ul></div>` : "";
    const storyCard = st.k === 0 && data.story?.length ? `<div class="rv-card rv-story"><h3>Turning points of the game</h3><ul class="rv-list">${data.story.map((x) => `<li><button class="rv-step" data-k="${x.ply - 1}">${esc(x.text)}</button></li>`).join("")}</ul><p class="small muted">Tap one to jump to it.</p></div>` : "";
    const fb = (key, obj, label) => { st.F[key] = obj; const has = (obj.arrows && obj.arrows.length) || (obj.marks && Object.keys(obj.marks).length); return has ? `<button class="rv-step${st.step === key ? " on" : ""}" data-step="${key}">${esc(label)}</button>` : `<span class="rv-step plain">${esc(label)}</span>`; };
    const theoryCard = p.cls === "book" && p.theory?.alternatives?.length ? `<p class="small muted">Other master moves here: ${p.theory.alternatives.map((a) => `${esc(a.san)} (${a.games}${a.score != null ? `, ${a.score}%` : ""})`).join(", ")}.</p>` : "";
    const ul = (xs, cls = "rv-list") => xs?.length ? `<ul class="${cls}">${xs.map((x) => `<li>${esc(x[0].toUpperCase() + x.slice(1))}</li>`).join("")}</ul>` : "";
    const assessBlock = (a, sd, extra = "") => !a ? "" : `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${sd === "white" ? "White" : "Black"}</b>${extra}</div>
      <div class="rv-win"><b>Win condition:</b> ${esc(a.win_condition)}.</div>
      ${a.other_ideas?.length ? `<div class="small muted">Also: ${esc(a.other_ideas.join("; "))}.</div>` : ""}
      ${a.strengths?.length ? `<div class="rv-do">Stronger</div>${ul(a.strengths)}` : ""}
      ${a.weaknesses?.length ? `<div class="rv-dont">Weaker</div>${ul(a.weaknesses)}` : ""}
      ${a.how?.length ? `<div class="rv-how">How to play</div>${ul(a.how)}` : ""}
      ${a.avoid?.length ? `<div class="rv-dont">Avoid</div>${ul(a.avoid)}` : ""}</div>`;
    const me = (pos.color || "w") === "w" ? "white" : "black", opp = me === "white" ? "black" : "white";
    const ch = pos.assess && pos.assess.changed;
    const chList = (sd) => ch ? [...ch.new[sd].map((t) => `<li>${esc(t)}</li>`), ...ch.gone[sd].map((t) => `<li class="muted"><s>${esc(t)}</s></li>`)].join("") : "";
    const changedCard = ch && !pos.opening_plans && !st.unfold ? `<div class="rv-card"><h3>How to play: what changed since ${esc(ch.since)}</h3><div class="rv-two">${["white", "black"].map((sd) => chList(sd) ? `<div><b>${sd === "white" ? "White" : "Black"}</b><ul>${chList(sd)}</ul></div>` : "").join("")}</div><button class="btn small secondary" data-a="unfold">Full card</button></div>` : "";
    const cd = pos.card;
    const cardBlock = (sd) => { const x = cd[sd]; return `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${sd === "white" ? "White" : "Black"}</b></div><p><b>Goal:</b> ${esc(x.goal)}</p>${x.plan.length ? `<p class="small"><b>Plan</b> (engine line):</p><ul class="rv-list">${x.plan.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}${x.watch.length ? `<p class="small"><b>Watch out:</b> ${x.watch.map(esc).join("; ")}</p>` : ""}</div>`; };
    const planCard = cd && !pos.opening_plans ? (cd.same_as && !st.unfold ? `<div class="rv-card rv-fold"><b>Plan card:</b> <span class="muted">unchanged since ${esc(cd.same_as)}.</span> <button class="btn small secondary" data-a="unfold">Show</button></div>` : `<div class="rv-card"><h3>How to play this position${cd.after ? ` <span class="muted small">(after ${esc(cd.after)})</span>` : ""}</h3><div class="rv-two">${cardBlock(me)}${cardBlock(opp)}</div>${cd.line ? `<p class="small muted">Engine line: ${esc(cd.line)}</p>` : ""}</div>`) : "";
    const assessCard = planCard ? planCard : changedCard ? changedCard : pos.assess && !pos.opening_plans && pos.assess.same_as ? `<div class="rv-card rv-fold"><b>How to play this position:</b> <span class="muted">unchanged since ${esc(pos.assess.same_as)}.</span> <button class="btn small secondary" data-a="unfold">Show</button></div>` : pos.assess && !pos.opening_plans ? `<div class="rv-card"><h3>How to play this position</h3>${pos.assess.after ? `<p class="small muted">Read after the exchange ${esc(pos.assess.after)}.</p>` : ""}<div class="rv-two">${assessBlock(pos.assess[me], me, " <span class='small muted'>(to move)</span>")}${assessBlock(pos.assess[opp], opp)}</div><p class="small muted">Turn on "Strong / weak zones" to see on the board where each side is stronger (tinted) and the weak pawns (ringed).</p></div>` : "";
    const op = pos.opening_plans && data.opening_plans ? data.opening_plans : null;
    const opCard = op ? `<div class="rv-card rv-opcard"><h3>Plans after the opening${op.name ? `: ${esc(op.name)}` : ""}</h3>
      ${op.structure ? `<p class="small">Pawn structure: <b>${esc(op.structure)}</b>.</p>` : ""}
      <div class="rv-two">${["white", "black"].map((sd) => { const v = op.sides?.[sd]; if (!v) return ""; return `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${sd === "white" ? "White" : "Black"}</b></div>
        ${v.assess ? `<div class="rv-win"><b>Win condition:</b> ${esc(v.assess.win_condition)}.</div>${v.assess.how?.length ? `<div class="rv-how">How to play</div>${ul(v.assess.how)}` : ""}${v.assess.strengths?.length ? `<div class="rv-do">Stronger</div>${ul(v.assess.strengths)}` : ""}${v.assess.weaknesses?.length ? `<div class="rv-dont">Weaker</div>${ul(v.assess.weaknesses)}` : ""}${v.assess.avoid?.length ? `<div class="rv-dont">Avoid</div>${ul(v.assess.avoid)}` : ""}` : ""}
        ${v.next_moves?.length ? `<div class="rv-how">Next moves <span class="rv-sw rv-sw-${sd}"></span></div><ol class="rv-nm">${v.next_moves.map((x) => `<li><b>${esc(x.san)}</b> <span class="muted">— ${esc(x.purpose)}</span></li>`).join("")}</ol>` : v.engine_moves?.length ? `<p class="small">Engine's way: <b>${esc(v.engine_moves.join(", "))}</b></p>` : ""}
        ${v.structure_plans?.length ? `<div class="rv-how">Structure ideas</div>` : ""}
        ${(v.plan || []).map((t) => `<p class="small">${esc(t)}</p>`).join("")}
        ${v.structure_plans?.length ? `<ul class="rv-steps">${v.structure_plans.map((x, i) => `<li>${fb("o" + sd + i, x, x.text)}</li>`).join("")}</ul>` : ""}
        ${(v.steps || []).length ? `<ul class="rv-steps">${v.steps.map((x, i) => `<li>${fb("q" + sd + i, x, x.text[0].toUpperCase() + x.text.slice(1))}</li>`).join("")}</ul>` : ""}
        <button class="btn small secondary rv-line l-plan" data-line="op:${sd}">▶ ${esc(v.line?.name || "Line")}</button></div>`; }).join("")}</div>
      <p class="small muted">Turn on "Plans after the opening" for each side's next moves on the board (blue White, green Black). Tap an idea to show it on the board.</p></div>` : "";
    const eg = pos.endgame;
    const egPlan = eg && eg.plan ? `<div class="rv-card"><h3>Concrete plan (engine line)</h3><p class="small muted">${esc(eg.plan.line)}</p>${["white", "black"].map((sd) => eg.plan[sd]?.text ? `<p>${esc(eg.plan[sd].text)}</p>` : "").join("")}<button class="btn small secondary" data-a="egplan">Show on the board</button></div>` : "";
    const egCard = eg && eg.same_as && !st.unfold ? `<div class="rv-card rv-fold"><b>Endgame ideas:</b> <span class="muted">unchanged since ${esc(eg.same_as)}.</span> <button class="btn small secondary" data-a="unfold">Show</button></div>` : eg && (eg.white?.do?.length || eg.black?.do?.length || eg.white?.dont?.length || eg.black?.dont?.length) ? `<div class="rv-card"><h3>Endgame ideas: ${esc(eg.type)}</h3><div class="rv-two">${["white", "black"].map((sd) => { const v = eg[sd]; if (!v) return ""; return `<div><div class="rv-sidehead"><i class="rv-dot ${sd}"></i><b>${sd === "white" ? "White" : "Black"}</b> <span class="small muted">(${STATUS[v.status] || v.status})</span></div>
        ${v.do.length ? `<div class="rv-do">Do</div><ul class="rv-steps">${v.do.map((x, i) => `<li>${fb("d" + sd + i, x, x.text)}</li>`).join("")}</ul>` : ""}
        ${v.dont.length ? `<div class="rv-dont">Don't</div><ul class="rv-steps">${v.dont.map((x, i) => `<li>${fb("n" + sd + i, x, x.text)}</li>`).join("")}</ul>` : ""}</div>`; }).join("")}</div></div>` : "";
    const cvCard = CV && (start || !now) ? coachViewCard() : "";
    const mom = MOM.find((m) => +m.ply === +p.ply);
    if (start) {
      pn.innerHTML = `<div class="rv-card"><div class="rv-row"><button class="btn" data-a="next">Start with move 1 ▶</button><button class="btn small secondary" data-a="full">${st.full ? "Short view ▴" : "Full analysis ▾"}</button></div>
        <p class="small muted">Each move is played on the board first and explained after it. Blue arrows show what that player wants next; the card gives the reason and the goal.</p></div>${cvCard}${st.full ? `${openCard}${phCard}${storyCard}${lessonCard}` : ""}`;
      return;
    }
    if (!st.full) {
      pn.innerHTML = `
      <div class="rv-card">
        <div class="rv-mhead"><span class="rv-big c-${p.cls}">${esc(p.num.replace("...", "…"))} ${esc(p.san)}${esc(p.mark === "missed" ? "" : p.symbol)}</span>
          <span class="rv-badge b-${p.mark === "missed" ? "inaccuracy" : p.cls}">${p.mark === "missed" ? "Missed chance" : CLS_TEXT[p.cls]}</span><span class="rv-ev">${esc(evalStr(p.eval))} → ${esc(evalStr(p.eval_after))}</span></div>
        <p class="rv-text">${esc(shortText(p))}</p>
        ${mom && mom.critical ? `<p class="rv-text small"><b>Critical moves:</b> ${esc(mom.critical)}.</p>` : ""}
        ${p.easier && !(mom && mom.text.includes(p.easier)) ? `<p class="rv-text small">${esc(p.easier)}</p>` : ""}
        ${mom && mom.ask ? `<p class="rv-rule"><b>Ask yourself:</b> ${esc(mom.ask)}</p>` : ""}
        ${mom && mom.rule ? `<p class="rv-rule"><b>Rule:</b> ${esc(mom.rule)}</p>` : ""}
        ${linesButtons()}
        <div class="rv-row"><button class="btn" data-a="next" ${now ? "" : "disabled"}>Next move ▶</button><button class="btn small secondary" data-a="full">Full analysis ▾</button></div>
      </div>${planNow(p)}${endCard}${cvCard}`;
      return;
    }
    const coach = p.coach || [];
    const lt = coach.find((c) => c.title === "Long-term plan");
    const other = coach.filter((c) => c.title !== "Long-term plan" && c.title !== "The move played");
    pn.innerHTML = `
      <div class="rv-card">
        <div class="rv-mhead"><span class="rv-big c-${p.cls}">${esc(p.num.replace("...", "…"))} ${esc(p.san)}${esc(p.symbol)}</span>
          <span class="rv-badge b-${p.cls}">${CLS_TEXT[p.cls]}</span><span class="rv-ev">${esc(evalStr(p.eval))} → ${esc(evalStr(p.eval_after))}</span></div>
        <div class="rv-sub">played by ${side} · ${esc(p.phase)}${p.loss ? ` · gives away ${p.loss}% winning chances` : ""}</div>
        <p class="rv-text">${esc(p.text)}</p>${theoryCard}
        ${p.why ? `<p class="rv-why">${esc(p.why)}</p>` : ""}
        ${p.idea ? `<p class="rv-why rv-idea">${esc(p.idea)}</p>` : ""}
        ${(() => { const mp = coach.find((c) => c.title === "The move played"); return mp && /hands the opponent|pawn break|strong square|rook to a file|weak pawn|wing|useful trade|passed pawn/.test(mp.text) ? `<p class="rv-text small"><b>Coach:</b> ${esc(mp.text)}</p>` : ""; })()}
        ${linesButtons()}
        <div class="rv-row"><button class="btn" data-a="next" ${now ? "" : "disabled"}>Next move ▶</button><button class="btn small secondary" data-a="full">Short view ▴</button></div>
      </div>
      ${planNow(p)}${endCard}${opCard}${assessCard}${egPlan}${egCard}${cvCard}
      ${pos.steps?.length ? `<div class="rv-card"><h3>Long-term steps for ${pos.color === "w" ? "White" : "Black"}</h3>${pos.steps_after ? `<p class="small muted">Read after the exchanges ${esc(pos.steps_after)}.</p>` : ""}<ol class="rv-steps">${pos.steps.map((s, i) => `<li>${fb("s" + i, s, s.text[0].toUpperCase() + s.text.slice(1))}</li>`).join("")}</ol><p class="small muted">Purple dashed arrows: the route for each step (tap one to see only that step). Turn on "Long-term steps" to see them all.</p></div>`
        : lt ? `<div class="rv-card"><h3>Long-term plan for ${side}</h3><p>${esc(lt.text)}</p></div>` : ""}
      ${other.length ? `<div class="rv-card"><h3>The position</h3>${other.map((c) => `<div class="rv-sec"><b>${esc(c.title)}.</b> ${esc(c.text)}</div>`).join("")}</div>` : ""}
      ${p.alternatives?.length ? `<div class="rv-card"><h3>What the engine considered instead of ${esc(p.san)}</h3><table class="rv-alt">${p.alternatives.map((a, i) => `<tr data-alt="${i}"><td><b>${esc(a.san)}</b></td><td class="rv-ev">${esc(evalStr(a.eval))}</td><td class="small muted">${esc(a.line)}</td></tr>`).join("")}</table></div>` : ""}`;
  }

  // ---------- navigation
  function render() {
    draw(); panel(); graphCursor();
    el.querySelectorAll(".rv-mv").forEach((b) => b.classList.toggle("cur", +b.dataset.k === st.k - 1 && !st.line));
    const cur = el.querySelector(".rv-mv.cur");
    if (cur && opts.scrollMoves !== false) { const box = $(".rv-moves"); const r = cur.offsetTop - box.offsetTop; if (r < box.scrollTop || r > box.scrollTop + box.clientHeight - 30) box.scrollTop = r - 40; }
  }
  function go(k) { st.k = Math.max(0, Math.min(N, k)); st.line = null; st.step = null; st.unfold = false; st.puzzle = null; render(); }
  function openLine(L) { st.line = L; st.j = L.kind === "refutation" && P[st.k - 1] && L.moves[0]?.uci === P[st.k - 1].uci ? 1 : 0; render(); }
  function act(a) {
    if (a === "next") { if (st.line) { st.j = Math.min(st.line.moves.length, st.j + 1); render(); } else go(st.k + 1); }
    else if (a === "prev") { if (st.line) { if (st.j === 0) { st.line = null; render(); } else { st.j--; render(); } } else go(st.k - 1); }
    else if (a === "first") go(0);
    else if (a === "last") go(N);
    else if (a === "flip") { st.orient = st.orient === "w" ? "b" : "w"; board.setOrientation(st.orient); render(); }
    else if (a === "lnext") act("next");
    else if (a === "lprev") act("prev");
    else if (a === "lexit") { st.line = null; render(); }
    else if (a === "unfold") { st.unfold = true; render(); }
    else if (a === "egplan") { st.egplan = !st.egplan; draw(); }
    else if (a === "full") { st.full = !st.full; try { localStorage.setItem("rvFull", st.full ? "1" : "0"); } catch { /* private mode */ } render(); }
    else if (a === "addpz") { const n = opts.addPuzzles((CV.exercises || []).map((x) => ({ ...x, game: `${H.White || "?"} - ${H.Black || "?"}`, date: H.Date || "" }))); const el = $("#rvAdded"); if (el) el.textContent = n ? `${n} added: they come back in Train → Puzzles.` : "Already in your puzzles."; }
    else if (a.startsWith("pz:")) { const m = MOM[+a.slice(3)]; go(+m.ply - 1); st.puzzle = m; st.shown = false; render(); }
    else if (a === "pzshow") { st.shown = true; render(); }
    else if (a.startsWith("lv:")) { setLevel(a.slice(3)); render(); }
    else if (a === "pzexit") { go(st.k + 1); }
  }
  el.addEventListener("click", (e) => {
    const t = e.target.closest("[data-a],[data-line],[data-step],[data-j],[data-k],[data-alt]");
    if (!t || !el.contains(t) || t.closest(".rv-moves")) return;
    const p = P[st.k - 1];
    if (t.dataset.a) act(t.dataset.a);
    else if (t.dataset.line !== undefined) openLine(t.dataset.line.startsWith("op:") ? data.opening_plans.sides[t.dataset.line.slice(3)].line : linesNow()[+t.dataset.line]);
    else if (t.dataset.step !== undefined) { st.step = st.step === t.dataset.step ? null : t.dataset.step; render(); }
    else if (t.dataset.j !== undefined) { st.j = +t.dataset.j; render(); }
    else if (t.dataset.k !== undefined) go(+t.dataset.k + 1);       // a move: play it, then explain it
    else if (t.dataset.alt !== undefined) {
      const a = p.alternatives[+t.dataset.alt];
      openLine({ name: `${a.san}: ${a.line}`, kind: "alt", start: p.fen, moves: a.moves || altMoves(p.fen, a.line) });
    }
  });
  el.querySelectorAll("[data-layer]").forEach((c) => (c.onchange = () => { c.checked ? st.layers.add(c.dataset.layer) : st.layers.delete(c.dataset.layer); draw(); }));
  const key = (e) => {
    if (!document.body.contains(el)) { document.removeEventListener("keydown", key); return; }
    if (e.target.closest && e.target.closest("input,textarea,select")) return;
    if (e.key === "ArrowRight") { act("next"); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { act("prev"); e.preventDefault(); }
    else if (e.key === "Home") act("first");
    else if (e.key === "End") act("last");
    else if (e.key === "Escape" && st.line) act("lexit");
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
