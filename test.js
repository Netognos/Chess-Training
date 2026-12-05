// TEST & PROFILE: adaptive position test (move + why), calculation depth, time, style,
// player type (Lars Bo Hansen model) and a combined player profile.
import { Chess } from "./vendor/chess.js";
import { LineBuilder, sideReport, sideReportHtml, stripHtml, bindStrip, LB_HELP } from "./lines.js";
import { Board } from "./board.js";
import { PLAYER_TYPES, QUESTIONNAIRE, STYLE_OPENINGS } from "./data.js";
import { explainMove, explainHtml } from "./explain.js";
import { aiKey, setAiKey, testKey, rubricFrom, judgeReasoning } from "./ai.js";
import { lineToCp, winPct } from "./engine.js";
import { pvToSan, punishText } from "./analysis.js";
import { runStyle, runDeep, pickExtra, extraBank } from "./testextra.js";
import { STYLES } from "./style.js";

// Engine wrapper that remembers every analysis, so work done in the background while you think is reused when you submit.
function cachedEngine(eng) {
  const memo = new Map();
  return { ready: eng.ready, analyse(fen, o = {}) { const k = `${fen}|${o.movetime || 150}|${o.multipv || 1}|${o.depth || ""}`; if (!memo.has(k)) memo.set(k, eng.analyse(fen, o)); return memo.get(k); } };
}
async function gradeWith(eng, fen, uci, movetime = 700) {
  const [best] = await eng.analyse(fen, { movetime });
  const c = new Chess(fen); const myMv = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  let after;
  let reply = null;
  if (c.isCheckmate()) after = 10000; else if (c.isDraw()) after = 0; else { const [l] = await eng.analyse(c.fen(), { movetime }); after = -lineToCp(l); reply = l?.pv || null; }
  const bcp = lineToCp(best); const drop = Math.max(0, winPct(bcp) - winPct(after));
  return { drop, bestCp: bcp, afterCp: after, bestUci: best?.pv[0], bestLine: pvToSan(fen, best?.pv || [], 8), punish: reply && drop >= 5 ? punishText(c.fen(), reply, myMv) : "" };
}
// How far does the calculation hold up, even when the first move was wrong? After your first move, every reply you
// expected is compared with the opponent's best defence and every follow-up of yours with the best continuation.
async function calcCheck(eng, fen, moves, maxPlies = 16, strict = false) {
  const c = new Chess(fen); let accurate = 0, stop = null; const notBest = [];
  c.move(moves[0].san);
  for (let k = 1; k < Math.min(moves.length, maxPlies); k++) {
    if (c.isGameOver()) break;
    const pos = c.fen(); const u = moves[k];
    const [b] = await eng.analyse(pos, { movetime: 300 });
    if (b?.pv[0] !== u.uci) {
      const g = await gradeWith(eng, pos, u.uci, 300);
      // after a wrong first move the opponent's reply must be the punishing one (or nearly as good)
      if (g.drop >= (k % 2 === 1 ? (strict ? 3 : 5) : 5)) { stop = { ply: k, mine: k % 2 === 0, san: u.san, better: g.bestLine.split(" ")[0] }; break; }
      if (k % 2 === 1) notBest.push({ san: u.san, best: g.bestLine.split(" ")[0] }); // a reply you expected that isn't the opponent's best
    }
    accurate++; c.move(u.san);
  }
  return { accurate, plies: moves.length - 1, stop, notBest };
}

let BANK = null;
async function bank() { if (!BANK) BANK = await import("./testbank.js"); return BANK; }

export const TAC_CATS = ["Attack & mate", "Defence", "Calculation", "Sacrifice", "Quiet moves", "Endgame"];
const TAC_KEY = { "Attack & mate": "mate", Defence: "defence", Calculation: "calculation", Sacrifice: "sacrifice", "Quiet moves": "quiet", Endgame: "endgame" };
export const POS_GROUPS = { initiative: "Initiative", prophylaxis: "Prophylaxis & restriction", coordination: "Coordination & development", space: "Space & centre", structure: "Weaknesses & structure", technique: "Trading & technique", kingsafety: "King safety" };
const MODES = {
  short: { name: "Short test", tac: { "Attack & mate": 1, Defence: 1, Calculation: 1, "Quiet moves": 1 }, pos: { initiative: 1, space: 1 }, style: 0, deep: 0, noQ: true },
  quick: { name: "Standard test", tac: { "Attack & mate": 2, Defence: 2, Calculation: 2, Sacrifice: 1, "Quiet moves": 2, Endgame: 1 }, pos: { initiative: 1, prophylaxis: 1, coordination: 1, space: 1, technique: 1 }, style: 2, deep: 1 },
  full: { name: "Full test", tac: Object.fromEntries(TAC_CATS.map((c) => [c, 4])), pos: Object.fromEntries(Object.keys(POS_GROUPS).map((g) => [g, 2])), style: 5, deep: 2 },
  style: { name: "Style test", tac: {}, pos: {}, style: 10, deep: 0, noQ: true },
  deep: { name: "Deep calculation test", tac: {}, pos: {}, style: 0, deep: 5, noQ: true },
};
const modeSize = (m) => { const M = MODES[m]; const sum = (o) => Object.values(o).reduce((a, b) => a + b, 0); return sum(M.tac) + sum(M.pos) + (M.style || 0) + (M.deep || 0); };
export const EXTRA_CATS = { style: "Style positions", "Deep calculation": "Deep calculation" };
const catLabel = (c) => POS_GROUPS[c] || EXTRA_CATS[c] || c;
const expected = (rItem, rPlayer) => 1 / (1 + Math.pow(10, (rItem - rPlayer) / 400));
const normSan = (s) => (s || "").replace(/[+#!?]/g, "").trim();

// performance rating: R such that sum E = sum score, with a weak prior at `prior`
export function perfRating(items, prior = 1500) {
  const xs = items.map((i) => ({ r: i.rating, s: i.score })).concat([{ r: prior, s: 0.5 }]);
  let lo = 0, hi = 3500;
  for (let k = 0; k < 40; k++) { const mid = (lo + hi) / 2; const e = xs.reduce((a, x) => a + expected(x.r, mid), 0); const s = xs.reduce((a, x) => a + x.s, 0); if (e < s) lo = mid; else hi = mid; }
  return Math.round((lo + hi) / 2);
}
// The rating training is pitched at. From the games (last 10 non-bullet games with a rating, at least 5), unless the
// player chose their own number; with no games: the stated rating, or a beginner level from the profile.
export function ratingInfo(p) {
  const gs = Object.values(p.games || {}).filter((g) => !g.vsComputer).filter((g) => +g.playerElo > 0 && g.tc !== "bullet").sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  const games = gs.length >= 5 ? Math.round(gs.slice(0, 10).reduce((a, g) => a + +g.playerElo, 0) / Math.min(10, gs.length)) : null;
  const stated = +p.rating || (p.level === "new" ? 500 : p.level === "rules" ? 800 : null);
  // a rating the player typed wins until they choose the games' rating (never replaced silently)
  // a beginner stays a beginner when games are imported (they may not even be theirs) until they choose the games' rating
  const beginner = (p.level === "new" || p.level === "rules") && p.ratingPref !== "games";
  const used = beginner ? stated : +p.rating && p.ratingPref !== "games" ? +p.rating : p.ratingPref === "mine" && stated ? stated : games ?? stated ?? 1000;
  return { games, stated, used, differ: games && +p.rating && Math.abs(games - +p.rating) > 200 };
}
export function playerElo(p) { return ratingInfo(p).used; }
function moveCharacter(fen, mv) {
  const c = new Chess(fen); const opp = c.turn() === "w" ? "b" : "w";
  let ek = null; for (const row of c.board()) for (const x of row) if (x && x.type === "k" && x.color === opp) ek = x.square;
  const dist = ek ? Math.max(Math.abs(mv.to.charCodeAt(0) - ek.charCodeAt(0)), Math.abs(+mv.to[1] - +ek[1])) : 9;
  const fwd = c.turn() === "w" ? +mv.to[1] - +mv.from[1] : +mv.from[1] - +mv.to[1];
  if (mv.san.includes("+") || mv.captured || dist <= 2 || (mv.piece === "p" && fwd > 0 && dist <= 3)) return "aggressive";
  if (fwd < 0 || mv.san.startsWith("K") || mv.san.startsWith("O-O")) return "solid";
  return "neutral";
}

// ------------------------------------------------------------------ TEST VIEW
export async function testView(v, C) {
  const p = C.P(); p.tests ||= [];
  const cur = p.tests.find((t) => !t.done);
  if (!cur) {
    const last = p.tests.filter((t) => t.done).slice(-1)[0];
    const newbie = p.level === "new" && !(p.learn && Object.keys(p.learn).filter((k) => k !== "games" && k !== "play").length >= 10);
    const fresh = !newbie && p.level === "new" && ((p.learn?.games || []).filter((g) => g.res === "win" && g.level >= 3).length < 2);
    v.innerHTML = `${fresh ? `<div class="card"><div class="feedback info">You know the rules now. This test is made for players who already win regularly (from about 800): you type lines of moves and the positions get hard quickly. Best first: win a few games against the computer at level 3${(() => { const todo = [["tactics", "Winning pieces"], ["pins", "Pins"], ["backrank", "Back-rank mate"]].filter(([id]) => !(p.learn || {})[id]).map(([, n]) => `"${n}"`); return todo.length ? `, and do the lesson${todo.length > 1 ? "s" : ""} ${todo.join(" and ")}` : ""; })()}. The Short test is fine to try. <button class="btn small" id="toLearn">Play the computer</button></div></div>` : ""}${newbie ? `<div class="card"><div class="feedback warn">This test is for players who know the rules. New to chess? Do the lessons first (Train → Learn); come back here afterwards. <button class="btn small" id="toLearn">Learn the basics</button></div></div>` : ""}<div class="card"><h2>Position test</h2>
      <p>You get positions from real games. Find the best move, and write down <b>why</b>, and which line you calculated. The test adapts to your level, measures how far you calculate and how long you need, and compares that with your rating (${playerElo(p)}).</p>
      <ul class="small"><li><b>Tactical</b> (Lichess puzzles, rated 600-3000): attack & mate, defence, calculation, sacrifices, quiet moves, endgame. If your first move is right, you keep playing the line: that shows how deep you calculated.</li>
      <li><b>Positional</b> (puzzles selected by WGM/WIM players): initiative, prophylaxis, coordination, space, structure, technique, king safety. There is no tactic here; the question is which move fits the position.</li>
      <li><b>Style positions</b>: several good moves of a different kind (attacking, solid, positional, simplifying, book move). No wrong answer: it shows which kind of move you go for.</li>
      <li><b>Deep calculation</b>: long lines where every move, yours and your opponent's, is the only good move. How far can you see?</li>
      <li>Standard and Full tests end with 8 short questions about how you like to play. Together with your games, they give your <b>player type</b>.</li></ul>
      <p class="small muted">Tip: play it like a game. Think, write down your reasoning and the line you calculated, then move. The category stays hidden until you've answered.</p>
      <div class="row"><button class="btn" data-mode="short">Short test (${modeSize("short")} positions, ~10 min)</button><button class="btn secondary" data-mode="quick">Standard test (${modeSize("quick")} positions, ~${Math.round(modeSize("quick") * 1.7 / 5) * 5} min)</button><button class="btn secondary" data-mode="full">Full test (${modeSize("full")} positions, ~${Math.round(modeSize("full") * 1.7 / 5) * 5} min)</button></div>
      <div class="row" style="margin-top:8px"><button class="btn secondary" data-mode="style">Style test (10 positions, ~10 min)</button><button class="btn secondary" data-mode="deep">Deep calculation (5 long lines, ~25 min)</button></div>${playerElo(p) < 1500 ? `<p class="small muted">The deep-calculation lines start at about 1500 level, so below that they are hard on purpose: a stretch, not a measure of your level.</p>` : ""}
      </div>
      ${p.tests.some((t) => t.done) ? `<div class="card"><h2>Your tests</h2><div class="scroll"><table><tr><th>Date</th><th>Test</th><th>Positions</th><th>Test rating</th><th></th></tr>
        ${p.tests.filter((t) => t.done).slice().reverse().map((t) => `<tr><td>${C.esc(t.date)}</td><td>${C.esc(MODES[t.mode]?.name || t.mode)}${t.stopped ? ' <span class="pill">stopped</span>' : ""}</td><td>${t.items.length}</td><td>${t.result && hasRated(t) ? t.result.overall : "–"}</td><td><button class="btn secondary small" data-res="${t.id}">Results</button></td></tr>`).join("")}</table></div></div>` : ""}
      ${aiKey() ? `<div class="card" id="aiCard"></div>` : `<details class="card"><summary><b>Optional: an AI coach that reads your reasoning</b> <span class="small muted">(needs a free Google key; the test works fine without it)</span></summary><div id="aiCard" style="margin-top:8px"></div></details>`}
      <div class="card"><h2>Training modules</h2><p class="small">Practise one category at a time around your level, without a test score. Your results appear in the Log.</p>
      <div class="row">${TAC_CATS.concat(Object.keys(POS_GROUPS)).concat(Object.keys(EXTRA_CATS)).map((c) => `<button class="btn secondary small" data-prac="${C.esc(c)}">${C.esc(catLabel(c))}</button>`).join("")}</div></div>`;
    const tl = v.querySelector("#toLearn"); if (tl) tl.onclick = () => C.go("learn", fresh ? { play: true } : undefined);
    v.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = async () => { await startTest(p, b.dataset.mode, C); C.go("test"); }));
    aiSettings(v.querySelector("#aiCard"));
    v.querySelectorAll("[data-prac]").forEach((b) => (b.onclick = () => C.go("practice", { cat: b.dataset.prac })));
    v.querySelectorAll("[data-res]").forEach((b) => (b.onclick = () => C.go("results", { id: b.dataset.res })));
    return;
  }
  if (cur.items.length < cur.plan.length) {
    v.innerHTML = `<div class="row testbar" style="justify-content:space-between;margin-bottom:12px"><span class="small muted">${C.esc(MODES[cur.mode]?.name || "Test")} · started ${C.esc(cur.date)}</span><button class="btn secondary small" id="stopT">Stop and see results so far</button></div><div id="tItem"></div>`;
    v.querySelector("#stopT").onclick = () => {
      if (!confirm(cur.items.length ? `Stop the test now? The ${cur.items.length} position${cur.items.length > 1 ? "s" : ""} you answered are scored.` : "Stop the test? Nothing has been answered yet, so it will be removed.")) return;
      if (!cur.items.length) { p.tests = p.tests.filter((x) => x !== cur); C.save(); return C.go("test"); }
      cur.plan = cur.plan.slice(0, cur.items.length); cur.done = true; cur.stopped = true; delete cur.pending;
      cur.result = computeResult(p, cur); C.save(); C.logEvent("test", `${MODES[cur.mode]?.name || "Test"} stopped after ${cur.items.length} positions`); C.go("results", { id: cur.id });
    };
    return runItem(v.querySelector("#tItem"), cur, C, { test: true });
  }
  if (cur.items.length >= cur.plan.length) { if (cur.noQ && !cur.done) { cur.done = true; cur.result = computeResult(p, cur); C.save(); C.logEvent("test", `${MODES[cur.mode]?.name || "Test"} finished`); return C.go("results"); } return questionnaireView(v, cur, C); }
}
const hasRated = (t) => t.items.some((i) => i.kind !== "style" && i.rating);

// AI key settings card (used on the test start page, during a test and on the profile page)
export function aiSettings(el) {
  el.innerHTML = `<h2>AI coach (Gemini, free)</h2>
        <p class="small">With an AI key, an AI reads your written reasoning and checks how far you saw: the <b>idea</b> (e.g. the fork), the <b>danger</b> (e.g. capturing straight away loses your queen) and the <b>follow-up & plan</b> (e.g. move the queen first, keep the opponent passive). Rejecting the move for the right reason counts as half right. Stockfish supplies the chess facts; the AI only judges your text.</p>
        <ol class="small"><li>Go to <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey</a> and sign in with a Google account.</li><li>Click <b>Create API key</b> and copy it (free, no credit card needed).</li><li>Paste it here and click Save.</li></ol>
        <div class="row"><input id="aiKey" type="password" class="grow" placeholder="Gemini API key" value="${aiKey() ? "••••••••••••" : ""}"><button class="btn secondary" id="aiSave">Save</button><button class="btn secondary" id="aiTest">Test</button>${aiKey() ? `<button class="btn secondary" id="aiDel">Remove</button>` : ""}</div>
        <div id="aiMsg" class="small" style="margin-top:6px">${aiKey() ? "✓ AI coach is on." : "AI coach is off."}</div>
        <p class="small muted">Your key stays in this browser only (not in backups or on GitHub). Position, moves and your notes are sent to Google Gemini for the assessment. Free tier: a limited number of requests per minute.</p>`;
  const msg = el.querySelector("#aiMsg");
  el.querySelector("#aiSave").onclick = () => { const k = el.querySelector("#aiKey").value.trim(); if (!k || k.startsWith("•")) { msg.textContent = "Paste your Gemini key in the field first."; el.querySelector("#aiKey").focus(); return; } setAiKey(k); msg.textContent = "Saved. Click Test to check it."; };
  el.querySelector("#aiTest").onclick = async () => { msg.textContent = "Testing…"; try { const r = await testKey(); msg.textContent = r.ok ? `✓ Works (model: ${r.model}).` : "Unexpected answer."; } catch (e) { msg.textContent = "✗ " + (e.message || e); } };
  el.querySelector("#aiDel") && (el.querySelector("#aiDel").onclick = () => { setAiKey(""); aiSettings(el); });
}

async function startTest(p, mode, C) {
  const M = MODES[mode];
  const plan = [];
  for (const [c, n] of Object.entries(M.tac)) for (let i = 0; i < n; i++) plan.push({ kind: "tac", cat: c });
  for (const [g, n] of Object.entries(M.pos)) for (let i = 0; i < n; i++) plan.push({ kind: "pos", cat: g });
  // interleave: shuffle, then alternate tac/pos
  const shuffle = (a) => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const tac = shuffle(plan.filter((x) => x.kind === "tac")), pos = shuffle(plan.filter((x) => x.kind === "pos"));
  const mixed = []; while (tac.length || pos.length) { if (tac.length) mixed.push(tac.pop()); if (tac.length) mixed.push(tac.pop()); if (pos.length) mixed.push(pos.pop()); }
  // style and deep positions spread evenly through the test
  const extra = [];
  for (let i = 0; i < (M.style || 0); i++) extra.push({ kind: "style", cat: "style" });
  for (let i = 0; i < (M.deep || 0); i++) extra.push({ kind: "deep", cat: "Deep calculation" });
  shuffle(extra);
  if (!mixed.length) mixed.push(...extra);
  else extra.forEach((x, i) => mixed.splice(Math.round(((i + 1) * (mixed.length + 1)) / (extra.length + 1)), 0, x));
  const elo = playerElo(p);
  p.tests.push({ id: "t" + Date.now().toString(36), date: C.today(), mode, noQ: !!M.noQ, startRating: elo, est: { overall: elo }, plan: mixed, items: [], done: false });
  C.save(); C.logEvent("test", `${M.name} started (start rating ${elo})`);
}

// ids of positions shown in earlier tests (and earlier practice), so a new test brings new positions
function seenBefore(p, cur) { return new Set((p?.tests || []).filter((t) => t !== cur).flatMap((t) => (t.items || []).map((i) => i.id)).concat(p?.seenPos || [])); }
// the position that was on screen when the page was reloaded (so a reload doesn't draw a new one)
async function findItem(kind, id) { const B = await bank(); return (kind === "tac" ? B.TACTICAL : B.POSITIONAL).find((x) => x.id === id) || null; }
async function findExtra(kind, id) { const B = await extraBank(); return (kind === "style" ? B.STYLEPOS : B.DEEP).find((x) => x.id === id) || null; }
// Random pick inside a rating window around the current estimate, never one already used in this test and,
// while there are others, none seen in an earlier test. The window keeps the level measurement sharp; the
// randomness inside it means two tests (or two players) rarely get the same positions.
export function pickFrom(pool, used, avoid, target, win = 150) {
  const fresh = pool.filter((x) => !used.has(x.id));
  const unseen = fresh.filter((x) => !avoid.has(x.id));
  const base = unseen.length >= 3 ? unseen : fresh;
  let cands = base.filter((x) => Math.abs(x.r - target) <= win);
  if (cands.length < 4) cands = base.slice().sort((a, b) => Math.abs(a.r - target) - Math.abs(b.r - target)).slice(0, 8);
  return cands[Math.floor(Math.random() * cands.length)];
}
async function pickItem(cur, slot) {
  const B = await bank();
  const used = new Set(cur.items.map((i) => i.id));
  const target = (cur.est[slot.cat] ?? cur.est.overall) + (slot.kind === "pos" ? -150 : 0) + (Math.random() * 120 - 60);
  const pool = slot.kind === "tac" ? B.TACTICAL.filter((x) => x.c === TAC_KEY[slot.cat] || (x.t || []).includes(TAC_KEY[slot.cat])) : B.POSITIONAL.filter((x) => x.g.includes(slot.cat));
  return pickFrom(pool, used, cur.avoid || new Set(), target);
}

// ---- reading a written line ("Txf7 Kxf7 Dh5+" / "1.Rxf7 Kxf7 2.Qh5+" / UCI), Dutch or English piece letters
export function parseLine(fen, text) {
  const c = new Chess(fen); const moves = [];
  const toks = (text || "").replace(/…/g, "...").replace(/[,;]/g, " ").split(/\s+/).map((t) => t.replace(/^\d+\.(\.\.)?/, "").replace(/[!?]+$/, "")).filter((t) => t && !/^\d+\.*$/.test(t));
  for (const [i, raw] of toks.entries()) {
    let t = raw.replace(/^0-0-0/, "O-O-O").replace(/^0-0/, "O-O").replace(/^([DTLP])/, (m) => ({ D: "Q", T: "R", L: "B", P: "N" }[m])).replace(/=([DTLP])/, (m, x) => "=" + { D: "Q", T: "R", L: "B", P: "N" }[x]);
    let mv = null;
    try { mv = c.move(t, { strict: false }); } catch { mv = null; }
    if (!mv && /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(raw)) { try { mv = c.move({ from: raw.slice(0, 2), to: raw.slice(2, 4), promotion: raw[4] }); } catch { mv = null; } }
    if (!mv) return { moves, error: { index: i, token: raw } };
    moves.push({ san: mv.san, uci: mv.from + mv.to + (mv.promotion || "") });
  }
  return { moves, error: null };
}

// Check a written line against the solution and, where it deviates, with the engine.
// Returns how many of YOUR moves are sound (consecutively from the start), plus notes.
async function gradeLine(C, fen, user, sol, deadline) {
  const pos = new Chess(fen); let own = 0, onSol = true, matchPlies = 0, wrong = false; const notes = [];
  for (let k = 0; k < user.length; k++) {
    const mine = k % 2 === 0, u = user[k];
    if (onSol && k < sol.length && u.uci === sol[k]) {
      pos.move({ from: u.uci.slice(0, 2), to: u.uci.slice(2, 4), promotion: u.uci[4] }); matchPlies++; if (mine) own++;
      if (pos.isCheckmate()) { notes.push(`${u.san}: mate, as in the solution.`); break; }
      continue;
    }
    const before = pos.fen();
    if (mine) {
      const test = new Chess(before); test.move({ from: u.uci.slice(0, 2), to: u.uci.slice(2, 4), promotion: u.uci[4] });
      if (test.isCheckmate()) { own++; notes.push(`${u.san}: also mate. That works too!`); break; }
      const g = await C.gradeMove(before, u.uci, 700);
      // the engine's own choice, as good as it, or still clearly winning: sound
      const keepsWin = g.afterCp >= 300 && g.drop < 15;
      // a mate on the board is the answer: a slower win doesn't count (the win% scale can't tell mate from +8)
      const missMate = g.bestCp >= 9000 && g.bestUci !== u.uci && (10000 - g.bestCp <= 1 || g.afterCp < g.bestCp - 2);
      if (!missMate && (g.bestUci === u.uci || g.drop < 5 || keepsWin)) { own++; onSol = false; notes.push(g.bestUci === u.uci || g.drop < 5 ? `${u.san}: ${matchPlies === k ? "different from the solution, but" : ""} the engine finds it just as good.`.replace(":  the", ": the") : `${u.san}: not the most precise (Stockfish prefers ${g.bestLine.split(" ")[0]}), but you stay clearly winning.`); pos.move(u.san); continue; }
      { const b1 = g.bestLine.split(" ")[0];
        notes.push(/#$/.test(b1) ? `${u.san} misses a checkmate: ${b1} mates at once. Always look at every check first.` : `${u.san} goes wrong here${g.punish ? `: after it, ${g.punish}` : ""}. Better was ${b1} (your move costs ${g.drop.toFixed(0)}% chance to win).`); } wrong = true; break;
    } else {
      const g = await C.gradeMove(before, u.uci, 500);
      if (g.drop >= 10) { notes.push(`You assumed ${u.san} for your opponent, but they have a stronger defence: ${g.bestLine.split(" ")[0]}. Your line stops being reliable here.`); wrong = true; break; }
      onSol = false; notes.push(`${u.san}: a reasonable reply you considered (not the main line, but no blunder).`); pos.move(u.san);
    }
  }
  return { own, matchPlies, notes, onSol, wrong };
}

const KW = {
  mate: ["mat", "mate", "checkmat"], fork: ["vork", "fork", "dubbele aanval", "double attack"], pin: ["pen", "pin", "gepend"], skewer: ["spies", "skewer", "doorschuif"],
  sacrifice: ["offer", "sacrif", "sac "], promotion: ["promo", "dame halen", "promote", "queening"], defence: ["verdedig", "defen", "dreig", "threat", "dek", "cover", "redden"],
  attack: ["koning", "king", "aanval", "attack"], trade: ["ruil", "trade", "exchang", "afruil"], space: ["ruimte", "space", "centrum", "centre", "center"],
  weakness: ["zwak", "weak", "gat", "hole", "voorpost", "outpost", "isol"], prophylaxis: ["profyla", "prophyla", "voorkom", "prevent", "beperk", "restrict"],
  coordination: ["coörd", "coord", "verbeter", "improve", "activ", "slechtste stuk", "worst piece", "ontwikkel", "develop"], endgame: ["eindspel", "endgame", "vrijpion", "passed", "oppositie", "opposition"],
};
const THEME_KW = { mate: ["mate", "attack"], defence: ["defence"], sacrifice: ["sacrifice"], quiet: ["prophylaxis", "coordination"], endgame: ["endgame"], calculation: [], tactics: ["fork", "pin", "skewer"],
  initiative: ["attack", "space"], prophylaxis: ["prophylaxis"], restriction: ["prophylaxis"], coordination: ["coordination"], development: ["coordination"], space: ["space"], centrecontrol: ["space"],
  exploitingweakness: ["weakness"], fixingstructure: ["weakness"], trading: ["trade"], kingsafety: ["defence", "attack"] };
function ideaCheck(text, themes) {
  const t = " " + (text || "").toLowerCase() + " ";
  const said = Object.entries(KW).filter(([, ws]) => ws.some((w) => t.includes(w))).map(([k]) => k);
  const want = [...new Set(themes.flatMap((x) => THEME_KW[x] || []))];
  return { said, want, hit: said.filter((x) => want.includes(x)) };
}

// Runs one position. opts.test → part of a test; otherwise practice (opts.cat, opts.onDone)
async function runItem(v0, cur, C, opts) {
  // fresh container per position: feedback still being prepared for the previous position can't leak into this one
  v0.innerHTML = ""; const v = document.createElement("div"); v0.appendChild(v);
  C.engine().cancel();
  const slot = opts.test ? cur.plan[cur.items.length] : { kind: TAC_CATS.includes(opts.cat) ? "tac" : opts.cat === "style" ? "style" : opts.cat === "Deep calculation" ? "deep" : "pos", cat: opts.cat };
  const est = opts.test ? cur.est : opts.est;
  if (slot.kind === "style" || slot.kind === "deep") {
    const used = new Set((opts.used || cur.items).map((i) => i.id));
    const target = (est?.["Deep calculation"] ?? est?.overall ?? 1800) + (Math.random() * 160 - 80);
    const pend = opts.test && cur.pending?.idx === cur.items.length && cur.pending.kind === slot.kind ? cur.pending.id : null;
    const it = (pend && (await findExtra(slot.kind, pend))) || (await pickExtra(slot.kind, used, target, seenBefore(C.P(), cur)));
    if (it && opts.test) { cur.pending = { idx: cur.items.length, id: it.id, kind: slot.kind, st: cur.pending?.id === it.id ? cur.pending.st || {} : {} }; C.save(); }
    const st = opts.test && it ? cur.pending.st : null;
    if (!it) { v.innerHTML = `<div class="card"><p>No more positions of this kind.</p></div>`; return; }
    window.__ccItem = it;
    const title = opts.test ? `Position ${cur.items.length + 1} of ${cur.plan.length}` : `Practice: ${catLabel(slot.cat)}`;
    const onRecord = (rec) => {
      if (opts.test) {
        cur.items.push(rec);
        if (rec.kind === "deep") { const ce = cur.est["Deep calculation"] ?? cur.est.overall; cur.est["Deep calculation"] = ce + 200 * (rec.score - expected(rec.rating, ce)); }
      } else opts.onDone && opts.onDone(rec);
      C.save();
    };
    const last = opts.test && cur.items.length + 1 >= cur.plan.length;
    const nextLabel = opts.test ? (last ? (cur.noQ ? "See the results" : "To the questionnaire") : "Next position") : "Next";
    const onNext = () => (opts.test ? C.go("test") : runItem(v0, cur, C, opts));
    return (slot.kind === "style" ? runStyle : runDeep)(v, C, { it, title, onRecord, nextLabel, onNext, st });
  }
  const pend = opts.test && cur.pending?.idx === cur.items.length && cur.pending.kind === slot.kind ? cur.pending.id : null;
  const it = (pend && (await findItem(slot.kind, pend))) || (await pickItem({ items: opts.used || cur.items, est, avoid: seenBefore(C.P(), cur) }, slot));
  if (!it) { v.innerHTML = `<div class="card"><p>No more positions in this category.</p></div>`; return; }
  if (opts.test) { cur.pending = { idx: cur.items.length, id: it.id, kind: slot.kind, st: cur.pending?.id === it.id ? cur.pending.st : undefined }; C.save(); }
  window.__ccItem = it;
  const fen = it.fen, stm = fen.split(" ")[1];
  const sol = slot.kind === "tac" ? it.sol.split(" ") : [it.best];
  const solSan = (() => { const c = new Chess(fen); const o = []; for (const u of sol) { try { o.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san); } catch { break; } } return o; })();
  const nMine = Math.ceil(sol.length / 2);
  const themes = (it.c ? [it.c] : []).concat(it.t || it.th || []);
  const taskTxt = "Find the best move. Put it on the board (or type it). If you see a forced line, add the whole line: your moves and your opponent's best replies. Write your idea in a sentence, then press <b>Submit answer</b>. Other candidate moves or defences can go in extra lines; they are checked too.";
  const stripTitle = opts.test ? `Position ${cur.items.length + 1} of ${cur.plan.length}` : `Practice: ${catLabel(opts.cat)}`;
  v.innerHTML = `<div class="two"><div>${stripHtml(C.esc, stripTitle, stm)}<div id="tb"></div><div id="lbox"></div><div class="row" style="margin-top:8px" id="stepBtns"></div></div>
    <div><div class="card"><h2 class="desk-only">${C.esc(stripTitle)}</h2>
      <p class="small muted">Find the best move (and the line, if there is one) and say why. <button class="linkbtn" type="button" id="tInfo2">ⓘ More</button>${opts.test ? "" : ` · rating ≈ ${it.r}`}</p>
      <div class="small" style="margin:6px 0">AI coach: ${aiKey() ? "<b>on</b>" : "<b>off</b>"} · <a href="#" id="aiToggle">${aiKey() ? "settings" : "set up (free)"}</a></div><div id="aiInline" class="card hidden"></div>
      <div id="stage"></div><div id="tfb"></div></div></div></div>`;
  const brd = new Board(v.querySelector("#tb")); brd.setFen(fen); brd.setOrientation(stm); brd.locked = true;
  const infoHtml = `<b>${stm === "w" ? "White" : "Black"} to move.</b><p>${taskTxt}</p>${LB_HELP}`;
  bindStrip(v, brd, slot.kind, infoHtml); v.querySelector("#tInfo2").onclick = () => { brd.showInfo(infoHtml); v.querySelector("#tb").scrollIntoView({ block: "nearest" }); };
  // background: while you think, Stockfish already works out the solution and evaluates the position
  const ceng = cachedEngine(C.engine());
  const rootMs = slot.kind === "pos" ? 1200 : 700;
  const preX = explainMove(ceng, fen, sol[0], "", "", sol).catch(() => null);
  preX.then(() => ceng.analyse(fen, { movetime: rootMs })).catch(() => {});
  let aiPromise = null, calc = null;
  const Cg = { ...C, gradeMove: (f, u, ms) => gradeWith(ceng, f, u, ms) }; window.__ccEng = ceng;
  v.querySelector("#aiToggle").onclick = (e) => { e.preventDefault(); const el = v.querySelector("#aiInline"); el.classList.toggle("hidden"); if (!el.classList.contains("hidden")) aiSettings(el); };
  // a reload (phone switching apps) brings you back to the same point: elapsed time and a half-finished line are kept
  const saved = opts.test && cur.pending && cur.pending.id === it.id ? (cur.pending.st ||= {}) : {};
  let t0 = Date.now() - (saved.elapsed || 0) * 1000, pausedAt = null; let tSubmit = null, finished = false, depthStart = null, depthTotal = 0, stages = 0, allNotes = [], firstMove = null, character = null, ideaTxt = "", lineTxt = "", moveScore = null, lb = null, sideTxt = [], sideHtml = "", sideHold = 0;
  // the clock stops while an explanation is open over the board
  brd.onInfo = (open) => { if (open) pausedAt = Date.now(); else if (pausedAt) { t0 += Date.now() - pausedAt; pausedAt = null; } };
  if (brd.infoEl) pausedAt = Date.now();
  const timer = setInterval(() => { const s = Math.floor(((pausedAt || Date.now()) - t0) / 1000); const el = v.querySelector("#timer"); if (!el) return clearInterval(timer); el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    if (opts.test && !finished && s % 5 === 0 && s !== saved.elapsed) { saved.elapsed = s; C.save(); } }, 500);
  const keep = (pre) => { if (!opts.test) return; Object.assign(saved, { pre, depthStart, depthTotal, stages, ideaTxt, lineTxt, firstMove, notes: allNotes, elapsed: Math.floor((Date.now() - t0) / 1000), tSubmit: tSubmit ? Math.round((tSubmit - t0) / 1000) : null }); C.save(); };
  const scrollFb = () => v.querySelector("#tfb").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });

  const stepper = (lineSan, startFen) => {
    let i = 0; const b = v.querySelector("#stepBtns");
    b.innerHTML = `<button class="btn secondary small" id="sBack">◀</button><button class="btn secondary small" id="sFwd">▶ Play through the solution</button><button class="btn secondary small" id="toBoardIt">Open on Board</button>`;
    const draw = () => { const c = new Chess(startFen); let last = null; for (let k = 0; k < i; k++) { const m = c.move(lineSan[k]); last = [m.from, m.to]; } brd.setFen(c.fen(), { last }); };
    b.querySelector("#sBack").onclick = () => { i = Math.max(0, i - 1); draw(); };
    b.querySelector("#sFwd").onclick = () => { i = Math.min(lineSan.length, i + 1); draw(); };
    b.querySelector("#toBoardIt").onclick = () => C.go("board", { fen });
  };

  const finish = async (note) => {
    if (finished) return; finished = true; clearInterval(timer);
    if (lb) { lb.destroy(); lb = null; v.querySelector("#lbox").innerHTML = ""; } brd.locked = true;
    let base;
    if (slot.kind === "pos") base = moveScore ?? 0;
    else {
      base = depthStart === null ? 0 : depthStart >= nMine ? 1 : Math.min(1, (depthStart + 0.5 * Math.max(0, depthTotal - depthStart)) / nMine);
      // the key (first) move is the hardest part: finding it is worth at least half
      if (depthStart >= 1 && nMine > 1) base = Math.max(base, 0.5 + 0.5 * (depthStart - 1) / (nMine - 1));
    }
    // partial credit for calculation that held up for a while, even if the first move was wrong
    let calcCredit = 0;
    if (calc && calc.accurate >= 2 && base < 0.4) { calcCredit = Math.min(slot.kind === "pos" ? 0.3 : 0.4, (slot.kind === "pos" ? 0.3 : 0.4) * calc.accurate / Math.max(6, sol.length)); base = Math.max(base, calcCredit); }
    v.querySelector("#stage").innerHTML = "";
    const useAI = !!aiKey() && !!(ideaTxt || lineTxt);
    v.querySelector("#tfb").innerHTML = `<div class="feedback info">${C.esc(note)}<br><span class="small">Stockfish is working out why ${C.esc(solSan[0])} is the move${useAI ? ", and the AI coach is reading your reasoning" : ""}…</span></div>`;
    scrollFb();
    // extra lines where your idea holds against another defence: small bonus
    if (sideHold && base > 0) base = Math.min(1, base + Math.min(0.15, 0.05 * sideHold));
    let x = null, ai = null, aiErr = null;
    if (aiPromise) { const r = await aiPromise; x = r.x; ai = r.ai; aiErr = r.aiErr; }
    else { try { x = await explainMove(ceng, fen, sol[0], ideaTxt, lineTxt, sol); } catch (e) { console.warn(e); } }
    let score = base;
    if (ai) { score = 0.5 * base + 0.5 * ai.understanding; if (base < 0.5 && ai.rejected) score = Math.max(score, 0.45); }
    const rec = { id: it.id, kind: slot.kind, cat: slot.cat, rating: it.r, fen, score, moveScore: base, depth: depthStart ?? 0, depthTotal, stages, nMine,
      timeMs: (tSubmit || Date.now()) - t0, totalMs: Date.now() - t0, move: firstMove, character, why: ideaTxt, line: lineTxt, sideLines: sideTxt, plannedMatch: depthStart ?? 0,
      solution: solSan.join(" "), themes, notes: allNotes, url: it.url || (it.c ? `https://lichess.org/training/${it.id}` : ""),
      explain: x ? { saw: x.conceptCheck.filter((c) => c.hit).map((c) => c.label), missed: x.conceptCheck.filter((c) => !c.hit).map((c) => c.label) } : null,
      ai: ai ? { idea: ai.levels.idea.credit, danger: ai.levels.danger.credit, followup: ai.levels.followup.credit, rejected: ai.rejected, feedback: ai.feedback, missed: ai.missed } : null };
    if (opts.test) {
      cur.items.push(rec);
      const K = Math.max(70, 320 / Math.sqrt(cur.items.length));
      cur.est.overall += K * (score - expected(it.r, cur.est.overall));
      const ce = cur.est[slot.cat] ?? cur.est.overall; cur.est[slot.cat] = ce + Math.max(90, 300 / Math.sqrt(cur.items.filter((x2) => x2.cat === slot.cat).length)) * (score - expected(it.r, ce));
    } else opts.onDone && opts.onDone(rec);
    C.save();
    const lvl = (id, label) => { const l = ai.levels[id]; return `<li>${l.credit >= 1 ? "✓" : l.credit > 0 ? "½" : "✗"} <b>${label}</b>${l.evidence && l.evidence !== "-" ? `: <i>"${C.esc(l.evidence)}"</i>` : ""}</li>`; };
    v.querySelector("#tfb").innerHTML = `<div class="feedback ${score >= 0.9 ? "ok" : score > 0 ? "info" : "no"}"><b>${C.esc(note)}</b><br>Solution: <b>${C.esc(solSan.join(" "))}</b>
      <div class="small" style="margin-top:6px">${slot.kind === "tac" ? `<b>Calculated from the start:</b> ${depthStart ?? 0} of ${nMine} of your moves${depthTotal > (depthStart ?? 0) ? ` · <b>with help</b> (after moves had been played): ${depthTotal} of ${nMine}` : ""}<br>` : ""}
      Score for this position: <b>${Math.round(score * 100)}%</b>${ai ? ` (move/line ${Math.round(base * 100)}% + understanding ${Math.round(ai.understanding * 100)}%)` : ""} · time to your answer: ${Math.round(rec.timeMs / 1000)} s · ${C.esc(catLabel(slot.cat))} · rating ≈ ${it.r}</div>
      ${allNotes.length ? `<ul class="small">${allNotes.map((n) => `<li>${C.esc(n)}</li>`).join("")}</ul>` : ""}</div>
      <div class="row" style="margin-top:8px"><button class="btn" id="nextIt0">${opts.test ? (cur.items.length >= cur.plan.length ? (cur.noQ ? "See the results" : "To the questionnaire") : "Next position") : "Next"}</button><span class="small muted">or read the explanation below first</span></div>
      ${ai ? `<div class="card" style="margin-top:10px"><h3 style="margin-top:0">AI coach: how far did you see?</h3><ul class="small">${lvl("idea", "Idea (what the move does)")}${lvl("danger", "Danger (why the obvious follow-up fails / the opponent's defence)")}${lvl("followup", "Follow-up & plan")}</ul>
        ${ai.rejected ? `<p class="small"><b>Half right:</b> you didn't play the move, but you rejected it for the real danger.</p>` : ""}
        <p class="small">${C.esc(ai.feedback)}</p>${ai.missed ? `<p class="small"><b>Most important thing you missed:</b> ${C.esc(ai.missed)}</p>` : ""}</div>`
        : aiErr ? `<div class="feedback no small">AI coach unavailable: ${C.esc(aiErr)}</div>` : !aiKey() && (ideaTxt || lineTxt) ? `<p class="small muted">Tip: add a free Gemini key on the Test start page, and the AI coach will judge your reasoning (idea, danger, follow-up).</p>` : ""}
      ${sideHtml}
      ${explainHtml(x, C.esc)}
      <details class="small muted"><summary>How the score works</summary>Your move/line counts for ${ai ? "half, and the depth of your understanding (idea 35%, danger 35%, follow-up 30%) for the other half" : "100% if you saw the whole line from the start; moves found only after help count for half; finding the key first move is worth at least 50%"}. Positional positions: the best move = 100%, an equally good alternative (less than 4% win chance worse) 70%, playable (less than 10% worse, or less than 15% while you stay clearly better) 40%, otherwise 0. Each extra line where your idea holds against another defence, or that you correctly marked ✗ (rejected), adds 5% (max 15%); a wrong first move with accurate calculation after it can still earn up to 40%.</details>
      <div class="row"><button class="btn" id="nextIt">${opts.test ? (cur.items.length >= cur.plan.length ? (cur.noQ ? "See the results" : "To the questionnaire") : "Next position") : "Next"}</button></div>`;
    stepper(solSan, fen);
    v.querySelector("#nextIt").onclick = () => (opts.test ? C.go("test") : runItem(v0, cur, C, opts));
    v.querySelector("#nextIt0").onclick = () => v.querySelector("#nextIt").click();
  };

  const runCalc = async (moves) => {
    v.querySelector("#tfb").innerHTML = `<div class="feedback info">Checking how far your calculation held up…</div>`;
    try { calc = await calcCheck(ceng, fen, moves, 16, moves[0].uci !== sol[0]); } catch (e) { console.warn(e); return; }
    const mv = (ply) => Math.floor(ply / 2) + 1;
    if (calc.accurate >= 2) allNotes.push(`Your calculation after your first move held up for ${calc.accurate} of ${calc.plies} half-moves: ${calc.notBest?.length ? `your own follow-ups are sound, but your opponent had better than you expected: ${calc.notBest.map((x) => `instead of ${x.san}, ${x.best}`).join("; ")}.` : "the replies you expected are your opponent's best ones, and your own follow-ups are sound."}${calc.stop ? ` It breaks at move ${mv(calc.stop.ply)} of your line: ${calc.stop.mine ? `${calc.stop.san} isn't the best continuation (${calc.stop.better} is)` : `instead of ${calc.stop.san} your opponent has ${calc.stop.better}, which stops your plan`}.` : ""} That earns partial credit.`);
    else if (calc.stop) allNotes.push(calc.stop.mine ? `Already at move ${mv(calc.stop.ply)} of your line, ${calc.stop.san} isn't the best follow-up (${calc.stop.better}).` : `Right after your first move the opponent has ${calc.stop.better} (instead of ${calc.stop.san}), which stops your plan.`);
  };

  // stage: position after `pre` plies of the solution; user writes the rest (the old "checking…" box is cleared in stage())
  const stage = (pre) => {
    if (pre > 0) { const fb = v.querySelector("#tfb"); if (fb) fb.innerHTML = ""; }
    const c = new Chess(fen); let last = null;
    for (const u of sol.slice(0, pre)) { const m = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); last = [m.from, m.to]; }
    const sfen = c.fen(); brd.setFen(sfen, { last }); brd.setOrientation(stm);
    const first = pre === 0;
    v.querySelector("#stage").innerHTML = `${first ? "" : `<div class="feedback info small">Correct so far. Your opponent replied <b>${C.esc(solSan[pre - 1])}</b> (see the board). <b>Continue the line from here.</b> <span class="muted">What you found yourself so far counts fully; the moves you add now count as found "with help" (you've seen the reply).</span></div>`}
      ${first ? `<label class="f" style="margin-top:6px"><b style="color:var(--ink)">Your idea: what's going on and why?</b><textarea id="why" style="min-height:60px" placeholder="E.g. 'The black king has no escape squares, so after Rxf7 there's a back-rank mate'"></textarea></label>` : ""}
      <label class="f" style="margin-top:6px"><b style="color:var(--ink)">${first ? "Your move, or your whole line" : "Continue the line"}</b>
      <input id="line" placeholder="e.g. Nd2, or a line: Rxf7 Kxf7 Qh5+ Kg8" autocomplete="off" autocapitalize="off" spellcheck="false"></label>
      <div id="perr" class="small" style="color:var(--bad);margin-top:4px"></div>
      <div class="row" style="margin-top:8px"><button class="btn" id="submit">Submit answer</button><button class="btn secondary" id="skip">${first ? "I don't know / skip" : "Show solution"}</button></div>`;
    if (!first) setTimeout(() => v.querySelector("#tb")?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 50);
    const inp = v.querySelector("#line");
    if (lb) lb.destroy();
    brd.locked = false;
    lb = new LineBuilder({ board: brd, rootFen: sfen, el: v.querySelector("#lbox"), esc: C.esc, onChange: () => { if (!inp.dataset.manual) inp.value = lb.mainSan(); } });
    inp.oninput = () => { if (inp.value.trim()) inp.dataset.manual = "1"; else delete inp.dataset.manual; };
    inp.onkeydown = (e) => { if (e.key === "Enter") v.querySelector("#submit").click(); };
    v.querySelector("#skip").onclick = () => finish(first ? "Skipped." : `You found ${depthTotal} of ${nMine} moves.`);
    v.querySelector("#submit").onclick = async () => {
      const txt = inp.value.trim();
      if (!txt) { v.querySelector("#perr").textContent = "Write down at least your first move."; return; }
      const parsed = parseLine(sfen, txt);
      if (parsed.error) { v.querySelector("#perr").textContent = `"${parsed.error.token}" (move ${parsed.error.index + 1} of your line) is not a legal move${parsed.error.index ? " after the moves before it" : " in this position"}. Fix it and submit again; this doesn't count as a mistake.`; return; }
      const sides = lb ? lb.sideLines() : [];
      if (sides.length) {
        v.querySelector("#submit").disabled = true; v.querySelector("#tfb").innerHTML = `<div class="feedback info">Stockfish is checking your ${sides.length} extra line${sides.length > 1 ? "s" : ""}…</div>`;
        const mm = lb.mainMoves().length ? lb.mainMoves() : parsed.moves;
        try {
          const rep = await sideReport({ gradeMove: Cg.gradeMove, eng: ceng, root: sfen, main: mm, sides, ms: 400 });
          sideHtml += sideReportHtml(rep, C.esc, sfen, mm);
          for (const it of rep.items) { sideTxt.push(`${it.title}: ${it.text} → ${it.verdict}`); if ((it.holds && it.kind === "defence" && it.mark !== "bad") || (it.mark === "bad" && it.judged)) sideHold++; }
        } catch (err) { console.warn(err); }
        v.querySelector("#submit").disabled = false;
      }
      if (first) {
        tSubmit = Date.now(); ideaTxt = v.querySelector("#why").value; lineTxt = txt; const m0 = new Chess(fen).move(parsed.moves[0].san); firstMove = m0.san; character = moveCharacter(fen, m0);
        startAi();
      }
      else lineTxt += " | " + txt;
      return afterSubmit(parsed, first, pre, sfen);
    };
  };
  // the explanation + AI judge start right away (in parallel with checking your line); they judge what you saw on your own
  const startAi = () => {
        aiPromise = (async () => {
          let x = null, ai = null, aiErr = null;
          try { x = await explainMove(ceng, fen, sol[0], ideaTxt, lineTxt, sol); } catch (e) { console.warn(e); }
          if (aiKey() && (ideaTxt || lineTxt) && x) {
            try {
              ai = await judgeReasoning({ fen, side: stm === "w" ? "White" : "Black", category: catLabel(slot.cat), rating: it.r, solution: solSan.join(" "),
                engineLine: x.facts.find((f) => f.includes("Main line")) || solSan.join(" "), evalText: `${x.san} ${(x.bestCp / 100).toFixed(1)} for the player`,
                alternatives: x.alts.map((a) => `${a.san} ${(a.cp / 100).toFixed(1)}`).join(", ") || "-", rubric: rubricFrom(x, solSan.join(" ")),
                userMove: firstMove, userLine: lineTxt + (sideTxt.length ? " || Other lines the player considered: " + sideTxt.join(" ; ") : ""), userNotes: ideaTxt });
            } catch (e) { aiErr = e.message || String(e); console.warn(e); }
          }
          return { x, ai, aiErr };
        })();
  };
  const afterSubmit = async (parsed, first, pre, sfen) => {
      v.querySelector("#submit").disabled = true; v.querySelector("#tfb").innerHTML = `<div class="feedback info">Stockfish is checking your line…</div>`; scrollFb();
      stages++;
      if (slot.kind === "pos") {
        const u = parsed.moves[0];
        if (u.uci === sol[0]) { moveScore = 1; allNotes.push(`${u.san}: exactly the move chosen by the panel of titled players.`); }
        else { const g = await Cg.gradeMove(fen, u.uci, 1200); const stillBetter = g.afterCp >= 100; moveScore = g.drop < 4 ? 0.7 : g.drop < 10 || (stillBetter && g.drop < 15) ? 0.4 : 0; allNotes.push(g.drop < 4 ? `${u.san}: a good alternative; the engine barely sees a difference (70%).` : moveScore === 0.4 ? `${u.san}: playable, but not the best plan (−${g.drop.toFixed(0)}% win chance, 40%)${g.punish ? `: after it, ${g.punish}` : ""}.` : `${u.san}: not the right idea${g.punish ? `: after it, ${g.punish}` : ""} (−${g.drop.toFixed(0)}% win chance). The engine prefers ${g.bestLine.split(" ")[0]}.`); }
        if (parsed.moves.length > 2) { const gl = await gradeLine(Cg, fen, parsed.moves, sol); if (gl.own > 1) allNotes.push(`Your follow-up holds up for ${gl.own} of your moves.`); }
        if (moveScore < 0.4 && parsed.moves.length > 2) await runCalc(parsed.moves);
        return finish(moveScore >= 1 ? "Correct!" : moveScore > 0 ? "Partly right." : "Not the right move.");
      }
      const gl = await gradeLine(Cg, sfen, parsed.moves, sol.slice(pre));
      allNotes.push(...gl.notes.map((n) => (first ? "" : "(continued) ") + n));
      const gotOwn = gl.own;
      if (first) depthStart = gotOwn;
      depthTotal = Math.min(nMine, Math.ceil(pre / 2) + gotOwn); if (depthStart != null) depthStart = Math.min(depthStart, nMine);
      if (depthTotal >= nMine || (gl.notes.some((n) => n.includes("mate")) && gotOwn > 0)) { depthTotal = Math.max(depthTotal, nMine); if (first) depthStart = nMine; return finish(first ? `Excellent! You saw the whole line (${nMine} move${nMine === 1 ? "" : "s"}) straight away.` : `Solved, after help: ${depthStart} from the start, ${nMine} in total.`); }
      if (gotOwn === 0 && first) { if (parsed.moves.length > 2) await runCalc(parsed.moves); return finish(calc && calc.accurate >= 2 ? "Your first move isn't right, but part of your calculation was." : "Your first move isn't right."); }
      if (!gl.onSol || gotOwn === 0 || gl.wrong) return finish(first ? `Partly: ${gotOwn} of your ${nMine} moves in the solution found.` : `With help you got to ${depthTotal} of your ${nMine} moves.`);
      // continue from the position after the correct moves + the opponent's reply
      keep(pre + gotOwn * 2);
      stage(pre + gotOwn * 2);
  };
  if (saved.pre > 0 && slot.kind === "tac") { // restore a half-finished line after a reload
    ({ depthStart, depthTotal, stages, ideaTxt, lineTxt, firstMove } = saved); allNotes = saved.notes || [];
    if (saved.tSubmit != null) tSubmit = t0 + saved.tSubmit * 1000;
    try { character = moveCharacter(fen, new Chess(fen).move(firstMove)); } catch {}
    startAi(); stage(saved.pre);
  } else stage(0);
}

// ------------------------------------------------------------------ PRACTICE (training modules)
export async function practiceView(v, arg, C) {
  const p = C.P();
  if (!arg?.cat) { // the module list: pick what to train (the Plan shows which ones target your weak points)
    const all = TAC_CATS.concat(Object.keys(POS_GROUPS)).concat(Object.keys(EXTRA_CATS));
    const prog = (c) => { const x = (p.practice || {})[c]; return x ? `${x.solved}/${x.n} solved · level ≈ ${Math.round(x.est)}` : "not started yet"; };
    v.innerHTML = `<div class="card"><h2>Training modules</h2><p class="small muted">Positions at your level, one theme per module; the level adapts as you go. Which ones fit your weak points: <a href="#" id="toPlan">see the Plan</a>.</p>
      ${all.map((c) => `<div class="list-item"><div class="row" style="justify-content:space-between"><span><b>${C.esc(catLabel(c))}</b> <span class="small muted">${prog(c)}</span></span><button class="btn small" data-cat="${C.esc(c)}">Train</button></div></div>`).join("")}</div>`;
    v.querySelectorAll("[data-cat]").forEach((b) => (b.onclick = () => C.go("practice", { cat: b.dataset.cat })));
    v.querySelector("#toPlan").onclick = (e) => { e.preventDefault(); C.go("training"); };
    return;
  }
  const cat = arg.cat;
  const st = (p.practice ||= {})[cat] ||= { est: playerElo(p) - 150, n: 0, solved: 0, used: [] };
  const opts = { cat, est: { overall: st.est }, used: st.used.map((id) => ({ id })),
    onDone: (rec) => { st.n++; if (rec.score >= 0.99) st.solved++; st.used.push(rec.id); st.used = st.used.slice(-300); if (rec.rating) st.est += 120 * (rec.score - expected(rec.rating, st.est)); opts.est.overall = st.est; opts.used = st.used.map((id) => ({ id }));
      C.logEvent("training", `${catLabel(cat)}: ${rec.score >= 0.99 ? "solved" : rec.score > 0 ? "partly" : "missed"} (≈${rec.rating})`); } };
  await runItem(v, null, C, opts);
}

// ------------------------------------------------------------------ QUESTIONNAIRE
function questionnaireView(v, cur, C) {
  cur.q ||= {};
  v.innerHTML = `<div class="card"><h2>Last part: how do you like to play?</h2><p class="small muted">There are no right or wrong answers. Choose what fits you best.</p>
    ${QUESTIONNAIRE.map((q, i) => `<div style="margin:12px 0"><b>${i + 1}. ${C.esc(q.q)}</b>${q.a.map(([t], j) => `<label class="row small" style="margin:4px 0"><input type="radio" name="q${i}" value="${j}" ${cur.q[i] === j ? "checked" : ""}> ${C.esc(t)}</label>`).join("")}</div>`).join("")}
    <button class="btn" id="finishTest">Finish test & see results</button></div>`;
  v.querySelectorAll("input[type=radio]").forEach((r) => (r.onchange = () => { cur.q[+r.name.slice(1)] = +r.value; C.save(); }));
  v.querySelector("#finishTest").onclick = () => {
    if (Object.keys(cur.q).length < QUESTIONNAIRE.length && !confirm("You haven't answered every question. Finish anyway?")) return;
    cur.done = true; cur.result = computeResult(C.P(), cur); C.save();
    C.logEvent("test", `Test finished: overall ${cur.result.overall}, type ${PLAYER_TYPES[cur.result.type].name}`);
    C.go("results");
  };
}

// ------------------------------------------------------------------ RESULT COMPUTATION
export function computeResult(p, t, A = null) {
  const items = t.items, elo = t.startRating;
  const cats = {};
  const rated = items.filter((i) => i.kind !== "style" && i.rating);
  for (const it of rated) (cats[it.cat] ||= []).push(it);
  const R = { elo, overall: perfRating(rated, elo), tactical: perfRating(rated.filter((i) => i.kind === "tac" || i.kind === "deep"), elo), positional: perfRating(items.filter((i) => i.kind === "pos"), elo), cats: {} };
  for (const [c, l] of Object.entries(cats)) R.cats[c] = { rating: perfRating(l, R.overall), n: l.length, score: Math.round(100 * l.reduce((a, x) => a + x.score, 0) / l.length) };
  const long = items.filter((i) => i.kind === "tac" && i.nMine >= 2);
  R.depth = long.length ? { avg: +(long.reduce((a, x) => a + x.depth, 0) / long.length).toFixed(1), avgHelp: +(long.reduce((a, x) => a + (x.depthTotal ?? x.depth), 0) / long.length).toFixed(1), avgNeeded: +(long.reduce((a, x) => a + x.nMine, 0) / long.length).toFixed(1), full: long.filter((x) => x.score >= 0.99).length, n: long.length } : null;
  const sty = items.filter((i) => i.kind === "style");
  R.style = sty.length ? { n: sty.length, ...Object.fromEntries(Object.keys(STYLES).filter((k) => k !== "theory").map((k) => [k, Math.round(100 * sty.filter((x) => x.style === k).length / sty.length)])),
    theory: sty.filter((x) => x.src === "opening").length ? Math.round(100 * sty.filter((x) => x.theory).length / sty.filter((x) => x.src === "opening").length) : null, sound: Math.round(100 * sty.filter((x) => x.sound).length / sty.length) } : null;
  const dp = items.filter((i) => i.kind === "deep");
  R.deep = dp.length ? { n: dp.length, avg: +(dp.reduce((a, x) => a + x.depthPlies, 0) / dp.length).toFixed(1), avgTotal: +(dp.reduce((a, x) => a + x.totalPlies, 0) / dp.length).toFixed(1), full: dp.filter((x) => x.depthPlies >= x.totalPlies).length, best: Math.max(...dp.map((x) => x.depthPlies)) } : null;
  const planned = items.filter((i) => (i.line || "").trim());
  R.planned = planned.length ? { n: planned.length, avgMatch: +(planned.reduce((a, x) => a + x.plannedMatch, 0) / planned.length).toFixed(1) } : null;
  const times = items.filter((i) => i.move).map((i) => i.timeMs / 1000).sort((a, b) => a - b);
  R.time = times.length ? { median: Math.round(times[Math.floor(times.length / 2)]), correct: avg(items.filter((i) => i.score >= 0.99 && i.move).map((i) => i.timeMs / 1000)), wrong: avg(items.filter((i) => i.score < 0.5 && i.move).map((i) => i.timeMs / 1000)) } : null;
  const ai = items.filter((i) => i.ai);
  R.ai = ai.length ? { n: ai.length, idea: Math.round(100 * ai.reduce((a, x) => a + x.ai.idea, 0) / ai.length), danger: Math.round(100 * ai.reduce((a, x) => a + x.ai.danger, 0) / ai.length), followup: Math.round(100 * ai.reduce((a, x) => a + x.ai.followup, 0) / ai.length), rejected: ai.filter((x) => x.ai.rejected).length } : null;
  const ch = items.filter((i) => i.character); const chWrong = items.filter((i) => i.character && i.score < 0.5);
  R.character = { aggressive: pct(ch, "aggressive"), solid: pct(ch, "solid"), wrongAggressive: pct(chWrong, "aggressive"), wrongSolid: pct(chWrong, "solid"), nWrong: chWrong.length };
  // ---- player type scores (0-100 each): test deltas + questionnaire + games
  const cr = (k) => R.cats[k]?.rating ?? R.overall;
  const m = (...ks) => ks.reduce((a, k) => a + cr(k), 0) / ks.length;
  const test = {
    activist: m("Attack & mate", "Sacrifice", "initiative") - m("Defence", "prophylaxis"),
    reflector: m("prophylaxis", "coordination") - m("Calculation"),
    pragmatist: m("Calculation", "Defence") - m("structure", "space"),
    theoretician: m("technique", "structure", "Endgame") - m("initiative", "Sacrifice"),
  };
  const q = { activist: 0, reflector: 0, pragmatist: 0, theoretician: 0 }; const map = { a: "activist", r: "reflector", p: "pragmatist", t: "theoretician" };
  for (const [i, j] of Object.entries(t.q || {})) for (const [k, pts] of Object.entries(QUESTIONNAIRE[i].a[j][1])) q[map[k]] += pts;
  const qTot = Object.values(q).reduce((a, b) => a + b, 0) || 1;
  const aggr = A?.style?.aggression ?? null;
  const scores = {};
  for (const k of Object.keys(q)) scores[k] = 25 + (q[k] / qTot - 0.25) * 120 + Math.max(-15, Math.min(15, test[k] / 20));
  if (aggr !== null) { scores.activist += (aggr - 50) / 5; scores.reflector -= (aggr - 50) / 10; }
  if (R.style && R.style.n >= 3) { scores.activist += (R.style.attack - 25) / 5; scores.reflector += (R.style.solid - 25) / 6; scores.theoretician += ((R.style.positional + R.style.trade) - 35) / 6 + ((R.style.theory ?? 50) - 50) / 10; }
  if (R.character.wrongAggressive > 60) scores.activist += 5; if (R.character.wrongSolid > 60) scores.reflector += 3;
  const tot = Object.values(scores).reduce((a, b) => a + Math.max(1, b), 0);
  R.types = Object.fromEntries(Object.entries(scores).map(([k, x]) => [k, Math.round(100 * Math.max(1, x) / tot)]));
  R.type = Object.entries(R.types).sort((a, b) => b[1] - a[1])[0][0];
  // aggressive (100) vs defensive (0)
  const qa = q.activist / qTot * 100;
  const testA = 50 + Math.max(-25, Math.min(25, (m("Attack & mate", "Sacrifice", "initiative") - m("Defence", "prophylaxis", "kingsafety")) / 12));
  const parts = [qa, testA].concat(aggr !== null ? [aggr] : []).concat(R.character.aggressive ? [R.character.aggressive] : []).concat(R.style && R.style.n >= 3 ? [Math.min(100, R.style.attack * 1.6 + 10)] : []);
  R.aggression = Math.round(parts.reduce((a, b) => a + b, 0) / parts.length);
  return R;
}
const avg = (a) => (a.length ? Math.round(a.reduce((x, y) => x + y, 0) / a.length) : null);
const pct = (a, k) => (a.length ? Math.round(100 * a.filter((x) => x.character === k).length / a.length) : 0);

// ------------------------------------------------------------------ RESULTS
export function resultsView(v, C, arg) {
  const p = C.P(); const done = (p.tests || []).filter((t) => t.done);
  if (!done.length) { v.innerHTML = `<div class="card"><h2>Results</h2><p>You haven't finished a test yet.</p><button class="btn" id="toT">Take the test</button></div>`; v.querySelector("#toT").onclick = () => C.go("test"); return; }
  const t = done.find((x) => x.id === arg?.id) || done[done.length - 1];
  const A = Object.values(p.games || {}).some((g) => !g.vsComputer) ? C.aggregate(Object.values(p.games).filter((g) => !g.vsComputer)) : null;
  const R = t.result = computeResult(p, t, A); C.save();
  const rated = hasRated(t);
  const rows = Object.entries(R.cats).sort((a, b) => a[1].rating - b[1].rating);
  const bar = (val, lo = 600, hi = 2800) => `<div class="bar" style="height:10px"><div style="width:${Math.max(2, Math.min(100, (val - lo) / (hi - lo) * 100))}%"></div></div>`;
  v.innerHTML = `${done.length > 1 ? `<div class="chips">${done.slice().reverse().slice(0, 8).map((x) => `<button class="chip ${x === t ? "on" : ""}" data-tid="${x.id}">${C.esc(x.date)} · ${C.esc(MODES[x.mode]?.name || x.mode)}</button>`).join("")}</div>` : ""}
    <div class="card"><h2>${C.esc(MODES[t.mode]?.name || "Test")}, ${C.esc(t.date)}${t.stopped ? " (stopped early)" : ""}</h2>
    <div class="stats">${rated ? `<div class="stat"><div class="v">${R.overall}</div><div class="l">test rating (rating used for training: ${R.elo})</div></div>
    ${t.items.some((i) => (i.kind === "tac" || i.kind === "deep") && i.rating) ? `<div class="stat"><div class="v">${R.tactical}</div><div class="l">tactical</div></div>` : ""}${t.items.some((i) => i.kind === "pos") ? `<div class="stat"><div class="v">${R.positional}</div><div class="l">positional</div></div>` : ""}` : `<div class="stat"><div class="v">${t.items.length}</div><div class="l">style positions answered</div></div>`}
    ${R.depth ? `<div class="stat"><div class="v">${R.depth.avg}/${R.depth.avgNeeded}</div><div class="l">calculation depth (moves found / needed)</div></div>` : ""}
    ${R.deep ? `<div class="stat"><div class="v">${R.deep.avg}/${R.deep.avgTotal}</div><div class="l">deep lines: half-moves seen / length</div></div>` : ""}
    ${R.time ? `<div class="stat"><div class="v">${R.time.median}s</div><div class="l">median time to first move</div></div>` : ""}</div>
    ${rated ? `<p class="small muted"><b>Test rating</b> = the rating at which your result would be "expected", worked out from the difficulty (rating) of each position and your score on it, the way a performance rating is calculated in a tournament. Test ratings come from the puzzle ratings (Lichess scale) and your scores. Lichess puzzle ratings tend to run somewhat higher than game ratings, and one test of ${t.items.length} positions gives an indication (±150), not an exact number. Compare above all your <b>categories with each other</b>.</p>` : ""}</div>
    ${rows.length ? `<div class="card"><h2>Per category (weakest first)</h2><table>${rows.map(([c, x]) => `<tr><td>${C.esc(catLabel(c))}</td><td style="width:40%">${bar(x.rating)}</td><td>${x.n < 3 ? `<span class="muted">≈${Math.round(x.rating / 50) * 50}</span> <span class="small muted">only ${x.n} position${x.n === 1 ? "" : "s"}: a rough guess (±300)</span>` : `<b>${x.rating}</b> <span class="small muted">${x.rating - R.elo >= 0 ? "+" : ""}${x.rating - R.elo} vs Elo · ${x.n} positions</span>`}</td><td><button class="btn secondary small" data-prac="${C.esc(c)}">Train</button></td></tr>`).join("")}</table></div>` : ""}
    ${R.style ? `<div class="card"><h2>Your style choices (${R.style.n} style positions)</h2><p class="small muted">Positions with several good moves of a different kind: which kind did you choose?</p>
      ${["attack", "solid", "positional", "trade"].map((k) => `<div style="display:grid;grid-template-columns:150px 1fr 42px;gap:8px;align-items:center;margin:6px 0"><b class="small">${STYLES[k].label}</b><div class="bar" style="height:10px"><div style="width:${R.style[k]}%"></div></div><span>${R.style[k]}%</span></div>`).join("")}
      <p class="small">${R.style.theory !== null ? `In opening positions you chose the <b>book move ${R.style.theory}%</b> of the time. ` : ""}${R.style.sound}% of your choices were sound (one of the good moves).
      ${(() => { const srt = ["attack", "solid", "positional", "trade"].sort((x, y) => R.style[y] - R.style[x]), top = srt[0]; return R.style[top] >= 40 && R.style[top] - R.style[srt[1]] >= 15 ? `You clearly prefer <b>${STYLES[top].label.toLowerCase()}</b> moves.` : "Your choices are mixed: no single kind dominates."; })()}</p></div>` : ""}
    ${R.deep ? `<div class="card"><h2>Deep calculation (${R.deep.n} lines)</h2><p class="small">In lines where every move is the only move, you saw on average <b>${R.deep.avg} of ${R.deep.avgTotal}</b> half-moves (your moves and your opponent's only replies). Furthest: ${R.deep.best} half-moves. Whole line seen: ${R.deep.full} of ${R.deep.n}.</p></div>` : ""}
    ${rated ? `<div class="card"><h2>How do you think?</h2><ul class="small">
      ${R.depth ? `<li><b>Calculation depth:</b> on positions with 2+ moves, you saw on average <b>${R.depth.avg} of ${R.depth.avgNeeded}</b> of your moves <b>from the start</b>, and <b>${R.depth.avgHelp}</b> once the first moves had been played for you. ${R.depth.full}/${R.depth.n} completely right from the start. ${R.depth.avgHelp - R.depth.avg >= 0.7 ? "Big gap between 'from the start' and 'with help': you do find the moves, but you don't see them far enough ahead. Train by calculating long puzzles without moving the pieces, and write down the whole line." : R.depth.avg / R.depth.avgNeeded < 0.6 ? "You often stop calculating too early: keep going until the position is quiet (no more checks or captures)." : "You calculate lines through well."}</li>` : ""}

      ${R.time ? `<li><b>Time:</b> median ${R.time.median}s to your first move${R.time.correct ? `; right answers ${R.time.correct}s` : ""}${R.time.wrong ? `, wrong answers ${R.time.wrong}s` : ""}. ${R.time.wrong && R.time.correct && R.time.wrong < R.time.correct * 0.7 ? "Your wrong answers came faster than your right ones: you play too quickly when you think you see it. Do a blunder check!" : ""}</li>` : ""}
      ${R.ai ? `<li><b>Depth of understanding</b> (AI coach, ${R.ai.n} positions): you saw the <b>idea</b> in ${R.ai.idea}%, the <b>danger</b> in ${R.ai.danger}% and the <b>follow-up & plan</b> in ${R.ai.followup}% of positions. ${R.ai.danger < R.ai.idea - 15 ? "You often see the idea but not the danger behind it: before you play, ask what goes wrong after the most obvious follow-up." : R.ai.followup < R.ai.danger - 15 ? "You see the ideas and dangers, but the follow-up plan is the next step: what do you play AFTER the first moves?" : ""}${R.ai.rejected ? ` ${R.ai.rejected}× you rejected the right move for the right reason (half right).` : ""}</li>` : ""}
      <li><b>Character of your moves:</b> ${R.character.aggressive}% aggressive (check, capture, toward the king), ${R.character.solid}% solid. ${R.character.nWrong ? `Of your wrong answers, ${R.character.wrongAggressive}% were aggressive and ${R.character.wrongSolid}% solid.` : ""}</li></ul></div>` : ""}

    <div class="card"><h2>Your answers</h2><p class="small muted" style="margin:0 0 4px">Swipe the table sideways to see score, time and reasoning.</p><div class="scroll"><table style="white-space:nowrap"><tr><th>#</th><th>Category</th><th>Rating</th><th>Your line</th><th>Solution</th><th>Depth</th><th>Score</th><th>Time</th><th>Your reasoning</th></tr>
      ${t.items.map((i, k) => `<tr><td>${k + 1}</td><td class="small">${C.esc(catLabel(i.cat))}</td><td>${i.rating ?? "–"}</td><td class="small">${C.esc(i.line || i.move || "–")}${i.kind === "style" ? ` <span class="muted">(${C.esc(STYLES[i.style]?.label || "")}${i.theory ? ", book" : ""})</span>` : ""}</td><td class="small">${C.esc(i.solution || (i.kind === "style" ? "several good moves" : ""))}</td><td class="small">${i.kind === "tac" ? `${i.depth}${(i.depthTotal ?? i.depth) > i.depth ? `→${i.depthTotal}` : ""}/${i.nMine}` : "–"}</td><td>${Math.round(i.score * 100)}%</td><td>${Math.round(i.timeMs / 1000)}s</td><td class="small">${C.esc(i.why || "")}</td></tr>`).join("")}</table></div>
      <div class="row" style="margin-top:8px"><button class="btn secondary" id="copyT">Copy for Claude (feedback on my reasoning)</button><button class="btn" id="toProf">See my player profile</button></div></div>`;
  v.querySelectorAll("[data-tid]").forEach((b) => (b.onclick = () => C.go("results", { id: b.dataset.tid })));
  v.querySelectorAll("[data-prac]").forEach((b) => (b.onclick = () => C.go("practice", { cat: b.dataset.prac })));
  v.querySelector("#toProf").onclick = () => C.go("profile");
  v.querySelector("#copyT").onclick = () => C.copy(`Chess test. Give feedback on my REASONING per position (not just the move): what did I see right, what did I miss, and what does that say about how I think?\nMy rating: ${R.elo}. Test rating ${R.overall} (tactical ${R.tactical}, positional ${R.positional}).\n\n` +
    t.items.map((i, k) => i.kind === "style" ? `${k + 1}. [Style position] FEN ${i.fen}\n   My move: ${i.move} (${Math.round(i.timeMs / 1000)}s): ${STYLES[i.style]?.label}${i.theory ? ", book move" : ""}, ${i.sound ? "sound" : "not sound"}\n   My reasoning: ${i.why || "-"}` : `${k + 1}. [${catLabel(i.cat)}, ≈${i.rating}] FEN ${i.fen}\n   My move: ${i.move || "-"} (${Math.round(i.timeMs / 1000)}s), solution: ${i.solution}, score ${Math.round(i.score * 100)}%${i.kind === "deep" ? ` (saw ${i.depthPlies} of ${i.totalPlies} half-moves)` : ""}\n   My reasoning: ${i.why || "-"}${i.line ? `\n   My line: ${i.line}` : ""}${i.ai ? `\n   AI coach: idea ${i.ai.idea}, danger ${i.ai.danger}, follow-up ${i.ai.followup}. ${i.ai.feedback}` : i.explain ? `\n   App check: saw ${i.explain.saw.join("; ") || "-"}; missed ${i.explain.missed.join("; ") || "-"}` : ""}`).join("\n"));
}

// ------------------------------------------------------------------ PROFILE
// The player profile combines tests: the regular positions of the latest regular test (quick/full/stopped),
// plus the style and deep positions of all tests, plus the latest questionnaire. A Style or Deep test alone
// therefore never overwrites the profile.
export function profileTest(p) {
  const done = (p.tests || []).filter((t) => t.done);
  if (!done.length) return null;
  // a player type needs a real test: at least 8 positions (a Short test alone is too little)
  const base = done.filter((t) => t.items.filter((i) => i.kind === "tac" || i.kind === "pos").length >= 8).slice(-1)[0];
  const seen = new Set(); const items = [];
  const extra = done.flatMap((t) => t.items.filter((i) => i.kind === "style" || i.kind === "deep")).slice(-40);
  for (const i of (base ? base.items.filter((i) => i.kind === "tac" || i.kind === "pos") : []).concat(extra)) { const k = i.kind + i.id; if (!seen.has(k)) { seen.add(k); items.push(i); } }
  const q = (base?.q && Object.keys(base.q).length ? base.q : done.slice().reverse().find((t) => t.q && Object.keys(t.q).length)?.q) || {};
  if (!items.some((i) => i.kind !== "style") && !Object.keys(q).length) return null; // style positions alone don't make a profile
  const ref = base || done[done.length - 1];
  return { ...ref, items, q, merged: true };
}
export function profileView(v, C) {
  const p = C.P();
  const t = profileTest(p);
  const gs = Object.values(p.games || {}).filter((g) => !g.vsComputer);
  const A = gs.length ? C.aggregate(gs) : null;
  if (!t && !A) { v.innerHTML = `<div class="card"><h2>Player profile</h2><p>Analyse your games (Analyse → Games) and/or take the test first.</p></div><div class="card" id="aiCardP"></div>`; aiSettings(v.querySelector("#aiCardP")); return; }
  const R = t ? computeResult(p, t, A) : null;
  const type = R ? R.type : guessTypeFromGames(A);
  const T = PLAYER_TYPES[type], O = STYLE_OPENINGS[type];
  const S = A?.style;
  const aggr = R ? R.aggression : S?.aggression ?? null;
  const rep = A ? repertoireFromGames(A) : null;
  const weakCats = R ? Object.entries(R.cats).sort((a, b) => a[1].rating - b[1].rating).slice(0, 3).map(([c]) => c) : [];
  v.innerHTML = `<div class="card"><h2>${C.esc(p.name)}: player profile</h2>
    <div class="stats"><div class="stat"><div class="v">${R ? R.elo : playerElo(p)}</div><div class="l">rating used for training${ratingInfo(p).games && ratingInfo(p).games !== playerElo(p) ? ` (your games: ${ratingInfo(p).games})` : ""}</div></div>${R ? `<div class="stat"><div class="v">${R.overall}</div><div class="l">test rating</div></div>` : ""}
    <div class="stat"><div class="v">${C.esc(T.name)}</div><div class="l">dominant player type${R ? "" : " (from games only: the Standard or Full test adds the questionnaire)"}</div></div>
    ${aggr !== null ? `<div class="stat"><div class="v">${aggr}</div><div class="l">aggressive (100) ↔ defensive (0)</div></div>` : ""}</div></div>
    ${R ? `<div class="card"><h2>Player type (Lars Bo Hansen model)</h2><p class="small muted">Everyone has something of all four types; one usually dominates. Based on your test categories${(C.P().tests || []).some((t) => t.q && Object.keys(t.q).length) ? ", the questionnaire" : " (questionnaire not answered)"}${S ? " and your games" : ""}.</p>
      ${Object.entries(R.types).sort((a, b) => b[1] - a[1]).map(([k, x]) => `<div style="display:grid;grid-template-columns:105px 1fr 42px;gap:8px;align-items:center;margin:6px 0"><b>${PLAYER_TYPES[k].name}</b><div class="bar" style="height:10px"><div style="width:${x}%"></div></div><span>${x}%</span></div>`).join("")}</div>` : ""}
    <div class="card"><h2>You as ${C.esc(T.name.toLowerCase())}</h2><p>${C.esc(T.traits)} <span class="small muted">(Like ${C.esc(T.examples)}.)</span></p>
      <h3>Typical strengths of this type</h3><ul class="small">${T.strengths.map((x) => `<li>${C.esc(x)}</li>`).join("")}</ul>
      ${(() => { // check the type's claims against the games and the test
        const warn = [];
        const mv = A ? Object.values(A.phaseMoves || {}).reduce((a, b) => a + b, 0) : 0, b100 = mv ? +(100 * ((A.errorCounts || {}).blunder || 0) / mv).toFixed(1) : 0;
        if (b100 >= 3) warn.push(`your games show many blunders (${b100} per 100 moves), so "few gross blunders" doesn't apply to you yet`);
        if (R?.depth && R.depth.avg < R.depth.avgNeeded * 0.6) warn.push(`in the test you saw ${R.depth.avg} of ${R.depth.avgNeeded} moves of the long lines on average, so calculation depth is a point to work on`);
        return warn.length ? `<p class="small feedback warn">Where your numbers differ: ${C.esc(warn.join("; "))}. The type describes how you like to play, not how well.</p>` : ""; })()}
      <h3>Typical pitfalls</h3><ul class="small">${T.weaknesses.map((x) => `<li>${C.esc(x)}</li>`).join("")}</ul>
      <h3>Work points</h3><ul class="small">${T.work.map((x) => `<li>${C.esc(x)}</li>`).join("")}</ul>
      <div class="row">${[...new Set(T.modules.concat(weakCats))].map((c) => `<button class="btn secondary small" data-prac="${C.esc(c)}">Train: ${C.esc(catLabel(c))}</button>`).join("")}</div></div>
    ${S ? `<div class="card"><h2>Style in your games (${S.games} games)</h2><table class="small">
      <tr><td>Checks / captures / moves near the enemy king</td><td>${S.checksPct}% / ${S.capturesPct}% / ${S.kingZonePct}% of your moves</td></tr>
      <tr><td>Sacrifices (≥2 points, not won straight back)</td><td>${S.sacSound} sound, ${S.sacUnsound} unsound (${S.sacPer10} per 10 games)</td></tr>
      <tr><td>Opposite-side castling</td><td>${S.oppCastlePct}% of games${S.stormPerGame ? `, ${S.stormPerGame} pawn-storm moves per game` : ""}</td></tr>
      <tr><td>Queens traded before move 20</td><td>${S.earlyQueenTradePct}% of games</td></tr>
      <tr><td><b>Move accuracy when you're ahead / equal / behind</b><div class="muted">average per move, so higher than the game accuracy (${A?.cpl?.all?.me?.acc ?? "–"}) on the Report</div></td><td><b>${S.acc.ahead ?? "–"} / ${S.acc.equal ?? "–"} / ${S.acc.behind ?? "–"}</b></td></tr></table>
      <p class="small">${styleComment(S)}</p></div>` : (A ? `<div class="card"><p class="small">Analyse new games (or re-analyse them) for style statistics.</p></div>` : "")}
    <div class="card"><h2>Openings</h2>
      ${rep ? `<h3>What you play now</h3><table class="small">${rep.map((r) => `<tr><td>${C.esc(r.label)}</td><td>${C.esc(r.name)}</td><td>${r.games} game${r.games === 1 ? "" : "s"}, ${r.scorePct}%</td></tr>`).join("")}</table>` : ""}
      ${A && A.hardest.length ? `<h3>Hardest for you (lowest score)</h3><table class="small">${A.hardest.map((o) => `<tr><td>${o.color === "w" ? "as White" : "as Black"}</td><td>${C.esc(openingSide(o.name, o.color))}</td><td>${o.games} games, ${o.scorePct}%${o.wpAfter10 != null ? `, win chance after the opening ${o.wpAfter10}%` : ""}</td></tr>`).join("")}</table>
        <p class="small muted">Win chance after the opening is low? Then study the opening itself. Is it fine? Then the problem is the middlegame plan: study model games in that structure.</p>` : ""}
      <h3>What fits a ${C.esc(T.name.toLowerCase())}</h3>
      <div class="small"><b>White:</b><ul>${O.white.map(([l, w]) => `<li><b>${C.esc(l)}</b>: ${C.esc(w)}</li>`).join("")}</ul><b>Black:</b><ul>${O.black.map(([l, w]) => `<li><b>${C.esc(l)}</b>: ${C.esc(w)}</li>`).join("")}</ul>
      <p><b>Uncomfortable for your type:</b> ${C.esc(O.hard)}</p>
      <p class="muted">Advice: pick an opening that fits your style, but also train the opposite. An activist who only plays sharp lines never learns to defend, and a reflector who avoids sharp positions keeps calculating poorly.</p></div></div>
    <div class="card" id="aiCardP"></div>
    <div class="card"><div class="row"><button class="btn secondary" id="copyProf">Copy profile for Claude (opening & training plan)</button></div></div>`;
  v.querySelectorAll("[data-prac]").forEach((b) => (b.onclick = () => C.go("practice", { cat: b.dataset.prac })));
  aiSettings(v.querySelector("#aiCardP"));
  v.querySelector("#copyProf").onclick = () => C.copy(`My chess profile. Build a concrete opening repertoire (with variations) and a 4-week training plan that fit me.\n\nRating ${R ? R.elo : playerElo(p)}${R ? `, test rating ${R.overall} (tactical ${R.tactical}, positional ${R.positional})` : ""}.\nPlayer type: ${T.name}${R ? ` (${Object.entries(R.types).map(([k, x]) => `${PLAYER_TYPES[k].name} ${x}%`).join(", ")})` : ""}. Aggressive/defensive: ${aggr ?? "?"}/100.\n` +
    (R ? `Categories: ${Object.entries(R.cats).map(([c, x]) => `${catLabel(c)} ${x.rating}`).join(", ")}.\n` : "") + (R?.depth ? `Calculation depth: ${R.depth.avg}/${R.depth.avgNeeded}. Median time ${R.time?.median}s.\n` : "") +
    (S ? `Games: accuracy ahead/equal/behind ${S.acc.ahead}/${S.acc.equal}/${S.acc.behind}; sacrifices ${S.sacPer10}/10 games; opposite-side castling ${S.oppCastlePct}%.\n` : "") +
    (rep ? `Current repertoire: ${rep.map((r) => `${r.label}: ${r.name} (${r.games}x, ${r.scorePct}%)`).join("; ")}.\n` : "") + (A?.hardest?.length ? `Hardest openings: ${A.hardest.map((o) => `${o.color === "w" ? "W" : "B"} ${o.name} (${o.scorePct}%)`).join("; ")}.` : ""));
}

function styleComment(S) {
  const out = [];
  const { ahead, equal, behind } = S.acc;
  if (ahead && behind) {
    // (accuracy by eval isn't used for a verdict: in lost or won positions most moves change the win chance little,
    // so accuracy is inflated there; whether you convert or defend shows in the Report's converted / saved numbers)
  }
  if (S.sacPer10 >= 5) out.push(`You sacrifice often (${S.sacPer10} per 10 games)${S.sacUnsound > S.sacSound ? ", but more often unsoundly than soundly: calculate first, or prepare it with one extra move" : ", and mostly soundly"}.`);
  if (S.earlyQueenTradePct >= 30) out.push("You often trade queens early, which suits a technical style (in your games; your test may show a different preference).");
  if (S.oppCastlePct >= 25) out.push("You often end up with opposite-side castling: sharp races where tempo counts.");
  return out.join(" ") || "No extreme patterns: a fairly balanced style.";
}
function guessTypeFromGames(A) {
  const s = A?.style; if (!s) return "pragmatist";
  if (s.aggression >= 60) return "activist";
  if (s.earlyQueenTradePct >= 30) return "theoretician";
  if ((s.acc.equal ?? 0) >= 90 && s.aggression < 40) return "reflector";
  return "pragmatist";
}
// who chose the opening: "Modern Defense" played with White means you played against it
export function openingSide(name, color) {
  const def = /Defen[cs]e|Counter-?gambit/i.test(name), wsys = /System|Attack|Opening|London|Colle|Trompowsky|Bird|English|R[ée]ti/i.test(name) && !def;
  return (color === "w" && def) || (color === "b" && wsys) ? `against the ${name}` : name;
}
function repertoireFromGames(A) {
  const pick = (c, re) => (A.families || A.openings).filter((o) => o.color === c && !/no name|^\?$/i.test(o.name) && (!re || re.test(o.name))).sort((a, b) => b.games - a.games)[0];
  const out = [];
  const w = pick("w"); if (w) out.push({ label: "Most played as White", name: openingSide(w.name, "w"), games: w.games, scorePct: w.scorePct });
  const be4 = pick("b", /Sicilian|French|Caro|Scandinavian|Pirc|Modern|Alekhine|Italian|Ruy|Spanish|Scotch|Petrov|Petroff|King'?s Pawn|Vienna|Philidor|Four Knights|Owen|Nimzowitsch|^e4/i); if (be4) out.push({ label: "As Black vs 1.e4", name: openingSide(be4.name, "b"), games: be4.games, scorePct: be4.scorePct });
  const bd4 = pick("b", /Queen'?s|Indian|Slav|Gr[uü]nfeld|Dutch|Benoni|Budapest|Catalan|London|Nimzo|Bogo|Trompowsky|Colle|English|Reti|R[ée]ti|^d4|^c4|^Nf3/i); if (bd4) out.push({ label: "As Black vs 1.d4 and others", name: openingSide(bd4.name, "b"), games: bd4.games, scorePct: bd4.scorePct });
  return out.length ? out : null;
}

// Player type + aggression for the rest of the app (home, openings): from the latest test, otherwise from the games.
export function currentStyle(p, C) {
  if (!p) return null;
  const t = profileTest(p);
  const gs = Object.values(p.games || {}).filter((g) => !g.vsComputer);
  const A = gs.length ? C.aggregate(gs) : null;
  if (!t && !A) return null;
  if (!t && gs.length < 50) return null; // a type from games alone needs many games; the test is the better source
  const R = t ? computeResult(p, t, A) : null;
  const type = R ? R.type : guessTypeFromGames(A);
  return { type, typeName: PLAYER_TYPES[type].name, aggression: R ? R.aggression : A?.style?.aggression ?? null, fromTest: !!R, A };
}

// Compact test profile for the compare page: test rating, tactical/positional, player type, per-category ratings
export function testSummary(p, A) {
  const t = profileTest(p); if (!t) return null;
  const R = computeResult(p, t, A);
  return { overall: R.overall, tactical: R.tactical, positional: R.positional, type: PLAYER_TYPES[R.type]?.name || R.type, aggression: R.aggression,
    cats: Object.fromEntries(Object.entries(R.cats).map(([c, x]) => [catLabel(c), x.rating])) };
}
