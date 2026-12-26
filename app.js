import { fetchForm, fromAccount, accountsOf, linked, recentOf, notLoaded, finder, gameTail, lichess, SHOWN } from "./form.js";
import { performance, listOf } from "./myrating.js";
import { reviewPage } from "./review.js";
import { kingSvg } from "./king.js";
import { SECTIONS, TITLES, PARENT, ICONS, tidy, applyTheme, themePref, setThemePref, tile, rowLink, subPage, THEME_ABOUT, kingSays, kingFace } from "./shell.js";
import * as CR from "./coachreview.js";
import { humanOf, wanted as humanWanted, MB as HUMAN_MB } from "./humanview.js";
import { trainOrder, across } from "./human.js";
import { answer as firstLook, nullFen, inCheck } from "./firstlook.js";
import { Chess } from "./vendor/chess.js";
import { Engine, lineToCp, winPct, fmtScore } from "./engine.js";
import { Board } from "./board.js";
import { splitPgn, analyseGame, aggregate, pvToSan, parseGame, gameKey, openingFamily, parseTcList, tcMatches, TC_CATS, fmtTc, ERR_CAUSES, gameTime, playedAt, punishText, plainMistake, plainConcrete, materialSwings, materialWins } from "./analysis.js";
import { diagnose, nextStepsFrom } from "./coach.js";
import { ENDGAMES, REPERTOIRES, TAG_ADVICE } from "./data.js";
import { readPosition } from "./reader.js";
import { probe, testingMove, gradeTB, moveScore } from "./tb.js";
import { instructivePick, pickVaried, givesMaterial, pressurePick, losesSoon, allowsPromotion } from "./defend.js";
import { mountExplorer, lichessToken, setLichessToken } from "./explorer.js";
import { familyTableHtml, bindFamilyTable } from "./openingtable.js";
import { THEMES, themeData, deepDiveHtml, themeOf } from "./deepdive.js";
import { learnView, LESSONS } from "./learn.js";
import { LineBuilder, checkLine, sideReport, sideReportHtml, fmt as fmtLine } from "./lines.js";
import { explainMove, explainHtml } from "./explain.js";
import { testView, resultsView, profileView, practiceView, TAC_CATS, POS_GROUPS, playerElo, ratingInfo, aiSettings, currentStyle, testSummary } from "./test.js";
import { patternsView, profile as patternProfile, waiting as patternsWaiting, focus as patternFocus, daily as patternDaily } from "./patternsview.js";
import { NAMES as PATTERN_NAMES } from "./patterns.js";
import { openingsView, repertoireView } from "./openingsview.js";

// ------------------------------------------------------------------ state
const KEY = "chesscoach.v1";
const INTERVALS = [0, 1, 3, 7, 21, 60];
let S = load();
let engine = null;
const getEngine = () => (engine ||= Engine.browser());
let viewGen = 0; // increases on every navigation; async work checks it before touching the page

// Repairs anything missing or malformed in the stored data, so an old version or a damaged backup never breaks the app.
function obj(x) { return x && typeof x === "object" && !Array.isArray(x) ? x : {}; }
function arr(x) { return Array.isArray(x) ? x : []; }
function normalise(s) {
  if (!s || typeof s !== "object" || Array.isArray(s)) return null;
  const players = {};
  for (const [id, p0] of Object.entries(obj(s.players))) {
    if (!p0 || typeof p0 !== "object") continue;
    const p = { ...p0, id: String(p0.id || id), name: String(p0.name ?? "Player") || "Player" };
    for (const k of ["games", "puzzles", "endgames", "practice", "settings"]) p[k] = obj(p[k]);
    for (const k of ["reports", "customEndgames", "notebook", "log", "nextSteps", "tests"]) p[k] = arr(p[k]);
    // drop damaged entries inside the collections (an entry the pages can't show would break them)
    const isO = (x) => x && typeof x === "object" && !Array.isArray(x);
    const str = (x) => typeof x === "string";
    const keep = (m, ok) => Object.fromEntries(Object.entries(m).filter(([, x]) => isO(x) && ok(x)));
    p.games = keep(p.games, (g) => (g.color === "w" || g.color === "b") && typeof g.score === "number" && Array.isArray(g.errors));
    // games from older versions may lack newer fields: fill them in instead of dropping the game
    for (const g of Object.values(p.games)) { g.errors = g.errors.filter(isO).map((e) => ({ ...e, tags: arr(e.tags) })); g.phaseAcc = obj(g.phaseAcc); g.phaseMoves = obj(g.phaseMoves); if (g.style !== undefined) { g.style = obj(g.style); g.style.acc = obj(g.style.acc); } }
    p.puzzles = keep(p.puzzles, (z) => str(z.fen) && str(z.best));
    for (const z of Object.values(p.puzzles)) z.tags = arr(z.tags);
    p.endgames = keep(p.endgames, () => true);
    p.practice = keep(p.practice, () => true);
    p.reports = p.reports.filter((r) => isO(r) && str(r.date));
    p.customEndgames = p.customEndgames.filter((e) => isO(e) && str(e.fen) && str(e.id));
    p.notebook = p.notebook.filter((n) => isO(n) && str(n.fen)).map((n) => ({ ...n, answers: obj(n.answers), candidates: arr(n.candidates) }));
    p.log = p.log.filter((e) => isO(e) && str(e.text)).map((e) => ({ ...e, date: String(e.date || ""), type: String(e.type || "note") }));
    p.nextSteps = p.nextSteps.filter((s) => isO(s) && str(s.text));
    p.tests = p.tests.filter((t) => isO(t) && Array.isArray(t.items)).map((t) => { const items = t.items.filter(isO); return { ...t, items, plan: Array.isArray(t.plan) ? t.plan : items.map((i) => ({ kind: i.kind || "tac", cat: i.cat || "Calculation" })), est: obj(t.est), q: obj(t.q) }; });
    p.repertoire = { white: "", vsE4: "", vsD4: "", notes: "", ...obj(p.repertoire) };
    p.hours = +p.hours || 4;
    for (const k of ["lichess", "chesscom", "pgnName", "goal", "rating"]) p[k] = p[k] == null ? "" : String(p[k]);
    players[p.id] = p;
  }
  return { version: 1, ...s, players, current: players[s.current] ? s.current : Object.keys(players)[0] || null };
}
function load() {
  const raw = localStorage.getItem(KEY);
  if (raw) {
    try { const s = normalise(JSON.parse(raw)); if (s) return s; } catch {}
    // unreadable data: keep a copy instead of overwriting it silently
    try { localStorage.setItem(KEY + ".broken-" + Date.now(), raw); } catch {}
    setTimeout(() => toast("Your saved data couldn't be read. A copy was kept; restore a backup in Me → Backup and logbook."), 800);
  }
  return { version: 1, current: null, players: {} };
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(S)); }
  catch (e) { toast("Couldn't save (browser storage full?). Make a backup in Log."); console.error(e); }
}
const P = () => S.players[S.current];
const today = () => new Date().toISOString().slice(0, 10);
const addDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), 2600); }
function logEvent(type, text) { const p = P(); if (!p) return; p.log.unshift({ date: new Date().toISOString(), type, text }); save(); }
function newPlayer(d) {
  const id = "p" + Date.now().toString(36);
  S.players[id] = { id, name: d.name, lichess: d.lichess || "", chesscom: d.chesscom || "", pgnName: d.pgnName || "", rating: d.rating || "", goal: d.goal || "", hours: +d.hours || 2, level: d.level || "", tcs: d.tcs || [],
    createdAt: today(), games: {}, reports: [], puzzles: {}, endgames: {}, customEndgames: [], notebook: [], log: [], nextSteps: [], repertoire: { white: "", vsE4: "", vsD4: "", notes: "" }, settings: { movetime: 150 } };
  S.current = id; save(); return id;
}
function srs(item, ok) { setTimeout(() => { const el = document.getElementById("pzCount"); const p = P(); if (el && p && !/positions( in this session)?$/.test(el.textContent)) { const all = Object.values(p.puzzles || {}); el.textContent = `${all.filter((x) => !x.due || x.due <= today()).length} due · ${all.length} total · ${all.filter((x) => (x.box || 0) >= 4).length} known (solved 4 times in a row)`; } }, 0); item.attempts = (item.attempts || 0) + 1; if (ok) { item.successes = (item.successes || 0) + 1; item.box = Math.min((item.box || 0) + 1, 5); } else { item.box = 1; item.fails = (item.fails || 0) + 1; } item.due = addDays(INTERVALS[item.box]); item.last = today(); item.lastOk = ok; }

// ------------------------------------------------------------------ routing
const icon = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k]}</svg>`;
const OC = () => ({ ...C, style: () => currentStyle(P(), C), Board, icon });
const C = { elo: () => playerElo(P()), firstTheme: () => firstTheme(), gen: () => viewGen, P: () => P(), save: () => save(), go: (t, a) => go(t, a), esc, toast, today, logEvent, copy: (t) => copy(t), gradeMove: (...a) => gradeMove(...a), aggregate, engine: () => getEngine(), analysePgn: (pgn, name) => analysePgnNow(pgn, name) };
const views = { trainhub: trainHub, me: mePage, patterns: (v, arg) => patternsView(v, arg, { ...C, elo: () => playerElo(P()), periodGames: () => periodGames(P()), periodBar: () => periodBarHtml(P()), bindPeriod: (v2, a) => bindPeriodBar(v2, P(), "patterns", a), gameTime }), home, account, players: playersView, games, mygames, review: (root, arg) => reviewPage(root, { device: P() ? { list: () => CR.list(P().id), load: CR.load, remove: CR.remove, open: arg?.key, live: CR.live, job: CR.job, look: CR.look, follow: CR.follow, watch: CR.watch, finish: CR.finish, missing: CR.missing, timeText: CR.timeText, human: CR.human, humanFor } : null, toGames: () => go("mygames"), names: [P()?.lichess, P()?.chesscom, P()?.pgnName, P()?.name], addPuzzles: addReviewPuzzles, onPattern: (k) => PATTERN_NAMES[k] && go("patterns", { k }) }), report, compare, weak, training, puzzles, endgames, board, notebook, log,
  openings: (v, arg) => openingsView(v, arg, OC()), repertoire: (v) => repertoireView(v, OC()),
  learn: (v, arg) => learnView(v, arg, C), test: (v) => testView(v, C), results: (v, a) => resultsView(v, C, a), profile: (v) => profileView(v, C), practice: (v, arg) => practiceView(v, arg, C) };
let tab = "home";
const sectionOf = (t) => Object.keys(SECTIONS).find((k) => SECTIONS[k].tabs.some(([x]) => x === t)) || "home";
const lastTab = {};
function renderNav() {
  const sec = sectionOf(tab), S0 = SECTIONS[sec]; lastTab[sec] = tab;
  $("#sections").innerHTML = Object.entries(SECTIONS).map(([k, s]) => `<button data-sec="${k}" class="${k === sec ? "active" : ""}" ${k === sec ? 'aria-current="page"' : ""}>${icon(k)}<span>${s.label}</span></button>`).join("");
  document.querySelectorAll("#sections button").forEach((b) => (b.onclick = () => go(SECTIONS[b.dataset.sec].roots[0][0])));
  // a main page: at most two views next to each other; any other page: a back arrow to where it belongs
  const root = S0.roots.some(([k]) => k === tab), roots = root && S0.roots.length > 1 && P() ? S0.roots : [];
  $("#tabs").innerHTML = roots.map(([k, l]) => `<button data-tab="${k}" class="${k === tab ? "active" : ""}" ${k === tab ? 'aria-current="page"' : ""}>${l}</button>`).join("");
  document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => go(b.dataset.tab)));
  const back = $("#backBtn"), up = prevNav && prevNav.t !== tab && Object.values(SECTIONS).some((x) => x.roots.some(([r]) => r === prevNav.t)) ? prevNav.t : PARENT[tab] || S0.roots[0][0];
  back.hidden = root || !P(); back.onclick = () => go(up); back.setAttribute("aria-label", `Back to ${TITLES[up] || "Home"}`);
  $("#barTitle").textContent = (root && S0.roots.length > 1 ? S0.label : TITLES[tab]) || "Chess Coach"; $("#pageTitle").textContent = $("#barTitle").textContent;
  document.body.dataset.tab = tab; document.body.dataset.sec = sec; document.body.classList.toggle("is-root", root); document.title = `${$("#barTitle").textContent} · Chess Coach`;
  const av = $("#meBtn"), pl = P(); av.hidden = !pl; if (pl) { av.textContent = (pl.name || "?").trim()[0].toUpperCase(); av.title = pl.name; av.onclick = () => go("me"); }
}
window.__ccGo = (t, a) => go(t, a);
window.__ccFetch = (opts) => fetchGames(P(), opts, () => {});
// sticky offsets follow the real height of the top bar and the sub-tabs (the top bar can grow on small phones)
function measureBars() {
  const r = document.documentElement.style;
  r.setProperty("--hdr", $(".topbar").offsetHeight + "px");
  r.setProperty("--sub", ($("#tabs").offsetHeight || 0) + "px");
}
if (window.ResizeObserver) { const ro = new ResizeObserver(measureBars); ro.observe($(".topbar")); ro.observe($("#tabs")); }
window.addEventListener("resize", measureBars);
let prevNav = null, curNav = null;
// a game opened from the list is a page of its own: back returns to the list
const pageKey = (t, arg) => t + (t === "mygames" && arg && (arg.id || arg.game) ? ":game" : "");
// the phone's own back button walks back through the pages (a coach review handles its own steps, see review.js)
let popping = false;
window.addEventListener("popstate", (e) => { if (document.querySelector(".rv-app")) return; const h = e.state; if (!h?.t || !views[h.t] || pageKey(h.t, h.arg) === pageKey(curNav?.t, curNav?.arg) && !h.arg) return; popping = true; go(h.t, h.arg); popping = false; });
function remember(t, arg) { if (popping) return; const st = { t, arg: undefined }; try { st.arg = arg === undefined ? undefined : JSON.parse(JSON.stringify(arg)); } catch { /* not storable */ } try { history.state?.t && pageKey(history.state.t, history.state.arg) !== pageKey(t, arg) ? history.pushState(st, "") : history.replaceState(st, ""); } catch { /* private mode */ } }
function go(t, arg) {
  if (t === "train") t = "trainhub"; remember(t, arg);
  window.__ccFollowDefault = true; // pieces move on the board by default; "pieces stay put" (calculate in your head) is an option
  if (!curNav || pageKey(curNav.t, curNav.arg) !== pageKey(t, arg)) prevNav = curNav; curNav = { t, arg };
  document.querySelectorAll("img.ghost").forEach((x) => x.remove());
  tab = t;
  const v = $("#view"); v.innerHTML = "";
  if (!P() && t !== "home" && t !== "openings" && t !== "review") { tab = "home"; renderNav(); home(v); return renderPicker(); }
  renderNav();
  viewGen++;
  if (engine) engine.cancel(); // drop engine work that belonged to the previous page
  const fail = (e) => {
    console.error(e);
    // never loop: on Home itself, offer a way out instead of another "Back to Home"
    const p = P();
    v.innerHTML = `<div class="card"><h2>Something went wrong</h2><p style="color:var(--bad)">${esc(e.message || e)}</p>
      ${t === "home" && p ? `<p class="small">Part of ${esc(p.name)}'s data seems damaged. Download a backup first, then reset the analysed games and reports (your profile, notes, tests and log are kept).</p>
        <div class="row"><button class="btn secondary" id="errBk">Download backup</button><button class="btn danger" id="errReset">Reset games &amp; reports</button></div>`
      : `<div class="row"><button class="btn" id="errHome">Back to Home</button></div>`}</div>`;
    if ($("#errHome")) $("#errHome").onclick = () => go("home");
    if ($("#errBk")) $("#errBk").onclick = () => download(`chess-coach-backup-${today()}.json`, JSON.stringify(S, null, 1), "application/json");
    if ($("#errReset")) $("#errReset").onclick = () => { if (!confirm(`Remove ${p.name}'s analysed games, reports and puzzles?`)) return; p.games = {}; p.reports = []; p.puzzles = {}; save(); go("home"); };
  };
  // every page renders into its own container: late async work of a previous page writes into a detached node
  const root = document.createElement("div"); v.appendChild(root);
  try { Promise.resolve(views[t](root, arg)).catch(fail); } catch (e) { fail(e); }
  renderPicker(); tidy(root, TITLES[t]); window.scrollTo(0, 0);
}
function renderPicker() {
  const sel = $("#playerSelect");
  const ps = Object.values(S.players);
  sel.innerHTML = ps.map((p) => `<option value="${p.id}" ${p.id === S.current ? "selected" : ""}>${esc(p.name)}</option>`).join("") + `<option value="__new">+ New player</option>` + (ps.length ? `<option value="__manage">Manage / delete players…</option>` : "");
  sel.onchange = () => { if (sel.value === "__manage") { go("players"); } else if (sel.value === "__new") { S.current = null; save(); go("home"); } else { S.current = sel.value; save(); go(tab); } };
}

// ------------------------------------------------------------------ HOME
// the last results, oldest first: from the accounts (refreshed in the background), else from the games in the app
let asking = null;
// asks the accounts for the last results, at most once a minute; everything that shows them is drawn again when something changed
function refreshRecent(p) {
  const key = accountsOf(p); if (asking?.key === key) return asking.job;
  if (!linked(p) || navigator.onLine === false) return Promise.resolve(false);
  if (p.recent?.v === 2 && p.recent.key === key && Date.now() - p.recent.at < 60000) return Promise.resolve(true);
  if (formTry[p.id + key] > Date.now() - 30000) return Promise.resolve(false);
  formTry[p.id + key] = Date.now();
  const job = fetchForm(p).then((list) => {
    if (!list || accountsOf(p) !== key || !S.players[p.id]) return false;
    const was = JSON.stringify(p.recent?.list); p.recent = { v: 2, key, at: Date.now(), list };
    const f = finder(Object.values(p.games)); for (const x of list) { const g = f(x); if (g) g.at = x.t; }      // the exact moment, for the order in the lists
    save(); if (JSON.stringify(list) !== was) redraw(p); return true;
  }).catch(() => false).finally(() => { asking = null; });
  asking = { key, job }; return job;
}
const formTry = {};
function redraw(p) { if (P() === p && !document.querySelector(".rv-app") && (tab === "home" || (tab === "mygames" && !curNav?.arg?.id && document.activeElement?.id !== "gfQ"))) { const y = scrollY; go(tab, curNav?.arg); scrollTo(0, y); } }
function formOf(p, own) {
  refreshRecent(p); const R = recentOf(p).slice(0, SHOWN);
  return (R.length ? R.map((x) => x.s) : own.filter((g) => g.tc !== "bullet").slice(0, SHOWN).map((g) => g.score)).reverse();
}
function home(v) {
  const p = P();
  if (!p) {
    v.innerHTML = `${Object.keys(S.players).length ? "" : `<section class="hero"><div class="hero-king">${kingSvg("white", "wave")}</div><div class="hero-say"><p class="hero-hi">Welcome to Chess Coach</p><p>I look at your own games, find out why you lose, and train exactly that. New to chess? We start with the rules.</p></div></section>`}<div class="card"><h2>${Object.keys(S.players).length ? "New player" : "First, about you"}</h2>
      ${profileForm({})}<div class="row" style="margin-top:12px"><button class="btn" id="create">Create player</button></div></div>
      <div class="card"><h2>How it works</h2><ol>
      <li><b>Learn</b>: new to chess? Short lessons on how the pieces move, check and mate, with exercises, then games against an easy computer.</li>
      <li><b>Games</b>: load your Lichess and/or Chess.com games (bullet, blitz, rapid or slower: you choose) and let Stockfish analyse them.</li>
      <li><b>Test & profile</b> (second part): a test with positions where you give your move and the reason why. It measures calculation depth, time and style, and works out your player type, the openings that fit you and your work points.</li>
      <li><b>Report</b>: your strengths, weaknesses and a weekly training plan.</li>
      <li><b>Puzzles</b>: your own mistakes as puzzles, repeated at spaced intervals.</li>
      <li><b>Endgames</b>: theory positions to know, played out against the engine.</li>
      <li><b>Board</b>: analyse any position, play on against the engine, or copy it to ask Claude about the plan.</li>
      <li><b>Notebook</b>: your own thoughts and candidate moves per position, checked by the engine.</li>
      <li><b>Log</b>: what you've done and the next steps, plus backup and export.</li></ol></div>`;
    bindProfileForm(v);
    $("#create").onclick = () => { const d = readProfile(v); if (!d.name) return toast("Fill in a name"); if (!d.level) return toast("Choose your level");
      if (Object.values(S.players).some((x) => x.name.trim().toLowerCase() === d.name.trim().toLowerCase())) return toast(`There is already a player called ${d.name}: pick another name (e.g. ${d.name} 2)`);
      $("#toast").classList.add("hidden"); newPlayer(d); logEvent("profile", "Player created"); go("home"); autoAt = 0; setTimeout(() => autoLoad(), 1500); };
    return;
  }
  // the pattern to work on, three positions a day; they are not counted again under Puzzles
  const pfRow = realGames(p).length >= 5 && p.level !== "new" ? patternFocus(p, realGames(p), gameTime) : null, pfDone = pfRow ? Object.values(p.puzzles).filter((x) => x.pat === pfRow.k && x.last === today()).length : 0;
  const duePz = Object.values(p.puzzles).filter((x) => (!x.due || x.due <= today()) && !(pfRow && x.pat === pfRow.k)).length;
  const dueEg = endgamesFor(p).filter((e) => { const s = p.endgames[e.id]; return !s || s.due <= today(); }).length;
  // what's left for today: 10 puzzles and 2 endgames a day, minus what you already did today
  const pzDone = Object.values(p.puzzles).filter((x) => x.last === today() && !(pfRow && x.pat === pfRow.k)).length, egDone = Object.values(p.endgames || {}).filter((x) => x.last === today()).length;
  const pzLeft = Math.min(duePz, Math.max(0, 10 - pzDone)), egLeft = Math.min(dueEg, Math.max(0, 2 - egDone));
  const last = p.reports[0];
  const nG = realGames(p).length;
  const tests = (p.tests || []).filter((t) => t.done);
  const st = currentStyle(p, C);
  const stepsDef = p.level === "new" ? [["Profile", !!p.name, "account"], ["Learn the rules", LESSONS.every((l) => (p.learn || {})[l.id]), "learn"], ["Play the computer", ((p.learn || {}).games || []).length > 0, "learn"], ["Take the test", (p.tests || []).some((t) => t.done), "test"]] : [["Profile", !!p.name, "account"], ["Accounts", !!(p.lichess || p.chesscom), "account"], ["Load games", nG > 0, "games"], ["Report", (p.reports || []).length > 0, "report"], ["Training", Object.keys(p.practice || {}).length > 0 || Object.values(p.puzzles).some((x) => x.attempts), "training"], ["Test", tests.length > 0, "test"]];
  const nDone = stepsDef.filter((x) => x[1]).length;
  const R = ratingInfo(p), T = todayTasks(p), next = T.find((t) => !t.done), nextStep = stepsDef.find((x) => !x[1]);
  const hour = new Date().getHours(), hi = hour >= 5 && hour < 12 ? "Good morning" : hour >= 12 && hour < 18 ? "Good afternoon" : "Good evening";
  const gs = realGames(p).sort((a, b) => playedAt(b) - playedAt(a)), mine = linked(p) ? gs.filter((g) => fromAccount(g, p)) : [], own = mine.length ? mine : gs, F10 = formOf(p, own), l10 = own.filter((g) => g.tc !== "bullet").slice(0, 10), acc = l10.map((g) => g.accuracy).filter((x) => x != null);
  const say = !nG && p.level !== "new" ? "Show me your games first. I look for the mistakes that cost you the most, and we train exactly those." : !next ? "You are done for today. Play a game, and I'll look at it with you." : pfRow && next.go === "daily" ? `Your most expensive habit is <b>${esc(PATTERN_NAMES[pfRow.k][0].toLowerCase())}</b>. Let's work on it: ${next.left} short position${next.left === 1 ? "" : "s"}.` : `Next up: <b>${esc(next.title.toLowerCase())}</b>.`;
  const main = !nG && p.level !== "new" ? ["games", "Add my games"] : next ? [next.go, T.some((t) => t.done || t.did) ? "Continue training" : "Start today's training"] : nG ? ["mygames", "Look at my games"] : ["learn:play", "Play the computer"];
  v.innerHTML = `<section class="hero"><div class="hero-king">${kingSvg("white", !nG && p.level !== "new" ? "wave" : !next ? "relax" : T.some((t) => t.done || t.did) ? "fist" : hour >= 5 && hour < 11 ? "coffee" : "explain")}</div><div class="hero-say"><p class="hero-hi">${hi}, ${esc(p.name)}</p><p>${say}</p><button class="btn big" data-go="${main[0]}">${main[1]}</button></div></section>
    <section class="card"><div class="card-head"><h2>Today</h2><span class="muted">${T.filter((t) => t.done).length} of ${T.length} done</span></div><div class="tasks">${T.map(taskRow).join("")}</div></section>
    ${F10.length ? `<section class="card form-card"><div class="card-head"><h2>Your form</h2><button class="linkbtn" data-go="report">Insights ›</button></div>
      <div class="kpis"><div><b>${R.used}</b><span>rating</span></div>${R.blitz ? `<div><b>${R.blitz}</b><span>blitz</span></div>` : ""}<div><b>${acc.length ? Math.round(acc.reduce((a, b) => a + b, 0) / acc.length) : "–"}</b><span>accuracy</span></div><div><b>${Math.round((100 * F10.reduce((a, s) => a + s, 0)) / F10.length)}%</b><span>score</span></div></div>
      <div class="wdots" role="img" aria-label="Your last ${F10.length} games, oldest first: ${F10.map((s) => (s === 1 ? "won" : s === 0 ? "lost" : "draw")).join(", ")}">${F10.map((s) => `<i class="${s === 1 ? "w" : s === 0 ? "l" : "d"}">${s === 1 ? "W" : s === 0 ? "L" : "D"}</i>`).join("")}</div><div class="wends"><span>oldest</span><span>latest</span></div>${accLine(l10)}</section>` : ""}
    ${nG || waiting(p).length ? `<section class="card"><div class="card-head"><h2>Latest games</h2><button class="linkbtn" data-go="mygames">All games ›</button></div><div class="glist">${withWaiting(gs, waiting(p)).slice(0, 3).map((g) => gameRow(g, p)).join("")}</div></section>` : ""}
    ${nextStep && nG + (p.level === "new" ? 1 : 0) >= 0 ? `<section class="card setup"><div class="card-head"><h2>Set up your coach</h2><span class="muted">${nDone} of ${stepsDef.length}</span></div><div class="bar"><div style="width:${(100 * nDone) / stepsDef.length}%"></div></div><button class="rowlink" data-go="${nextStep[2]}"><span><b>${{ Accounts: "Connect Lichess or Chess.com", "Load games": "Add your games", Report: "Look at your insights", Training: "Do your first training", Test: "Take the thinking test" }[nextStep[0]] || nextStep[0]}</b><small>Next step</small></span><i>›</i></button>${stepsDef.length > nDone + 1 ? `<p class="small muted later">After that: ${stepsDef.filter((s) => !s[1] && s !== nextStep).map((s) => ({ Accounts: "connect your accounts", "Load games": "add games", Report: "insights", Training: "first training", Test: "thinking test" }[s[0]] || String(s[0]).toLowerCase())).join(", ")}</p>` : ""}</section>` : ""}`;
  bindWaiting(v); bindGo(v); v.querySelectorAll("[data-gid]").forEach((b) => (b.onclick = () => go("mygames", { id: b.dataset.gid })));
}
// the work of today, the same on Home and in Train: {title, sub, left, did, done, go, ic}
function todayTasks(p) {
  const nG = realGames(p).length, out = [], beg = p.level === "new";
  const pf = nG >= 5 && !beg ? patternFocus(p, realGames(p), gameTime) : null, pfDone = pf ? Object.values(p.puzzles).filter((x) => x.pat === pf.k && x.last === today()).length : 0;
  const pz = Object.values(p.puzzles).filter((x) => !(pf && x.pat === pf.k)), due = pz.filter((x) => !x.due || x.due <= today()).length, pzDone = pz.filter((x) => x.last === today()).length, pzLeft = Math.min(due, Math.max(0, 10 - pzDone));
  const eg = endgamesFor(p).filter((e) => { const s = p.endgames[e.id]; return !s || s.due <= today(); }).length, egDone = Object.values(p.endgames || {}).filter((x) => x.last === today()).length, egLeft = Math.min(eg, Math.max(0, 2 - egDone));
  const nx = LESSONS.find((l) => !(p.learn || {})[l.id]);
  if (beg || (nx && LESSONS.some((l) => (p.learn || {})[l.id]))) out.push(nx ? { title: "Learn the basics", sub: `Lesson ${LESSONS.indexOf(nx) + 1} of ${LESSONS.length}: ${nx.title}`, go: "learn:" + nx.id, ic: "learn", left: 1 } : { title: "Play the computer", sub: `Level ${p.learn?.play?.level || 1}`, go: "learn:play", ic: "play", left: 1 });
  if (pf) out.push({ title: `Pattern: ${PATTERN_NAMES[pf.k][0].toLowerCase()}`, sub: pfDone >= 3 ? "Done for today" : `${3 - pfDone} position${pfDone === 2 ? "" : "s"} from your games`, go: pfDone >= 3 ? "patterns" : "daily", ic: "patterns", left: Math.max(0, 3 - pfDone), did: pfDone, done: pfDone >= 3 });
  if (nG || pz.length) out.push({ title: "Puzzles from your games", sub: pzLeft ? `${pzLeft} mistake${pzLeft === 1 ? "" : "s"} of your own to fix` : "Nothing left for today", go: "puzzles", ic: "puzzle", left: pzLeft, did: pzDone, done: !pzLeft });
  if (!beg || LESSONS.every((l) => (p.learn || {})[l.id])) out.push({ title: "Endgames", sub: egLeft ? `${egLeft} to play out against the computer` : "Done for today", go: "endgames", ic: "king", left: egLeft, did: egDone, done: !egLeft });
  return out;
}
const taskRow = (t) => `<button class="task ${t.done ? "done" : ""}" data-go="${t.go}"><span class="tic">${t.done ? "✓" : icon(t.ic)}</span><span><b>${esc(t.title)}</b><small>${esc(t.sub)}</small></span><i>›</i></button>`;
function bindGo(v) {
  const p = P();
  v.querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => { const [t, a] = b.dataset.go.split(":");
    if (t === "daily") { const pf = patternFocus(p, realGames(p), gameTime), n = Object.values(p.puzzles).filter((x) => x.pat === pf.k && x.last === today()).length, list = patternDaily(p, pf, today(), 3 - n); save(); go(list.length ? "puzzles" : "patterns", list.length ? { pattern: pf.k, list, daily: true } : { k: pf.k }); return; }
    go(t, t === "learn" && a ? (a === "play" ? { play: true } : { lesson: a }) : undefined); }));
}
// accuracy of the last games as a small line, oldest left, newest right
function accLine(l10) {
  const L = l10.filter((g) => g.accuracy != null).slice().reverse(); if (L.length < 4) return "";
  const v = L.map((g) => g.accuracy), lo = Math.min(...v), hi = Math.max(...v), W = 320, H = 54, x = (i) => 6 + (i * (W - 12)) / (v.length - 1), y = (a) => (hi === lo ? H / 2 : 6 + ((hi - a) * (H - 12)) / (hi - lo));
  return `<div class="accline"><div><span>Accuracy, last ${v.length} analysed games</span></div><div class="axy"><span>${Math.round(hi)}</span><span>${Math.round(lo)}</span></div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Accuracy of your last ${v.length} games, oldest first: ${v.map((a) => Math.round(a)).join(", ")}"><polyline points="${v.map((a, i) => `${x(i).toFixed(1)},${y(a).toFixed(1)}`).join(" ")}"/>${v.map((a, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(a).toFixed(1)}" r="${i === v.length - 1 ? 5 : 3}"${i === v.length - 1 ? ' class="now"' : ""}><title>${Math.round(a)}</title></circle>`).join("")}</svg></div>`;
}
// one game in a list: result, opponent, what was played, accuracy
// results from the accounts whose game is not in the app yet: they stand in the list at their own place, so it always matches "Your form"
const putAside = (p, x) => (p.skipGames || []).some((k) => gameTail(k) === gameTail(x.site));
const waiting = (p) => { const top = new Set(recentOf(p).slice(0, SHOWN)); return notLoaded(p).filter((x) => x.t >= (p.auto?.from || 0) && (top.has(x) || x.t > Date.now() - 91 * 86400000)); };
const withWaiting = (gs, w) => (w.length ? gs.concat(w.map((x) => ({ wait: x, at: x.t }))).sort((a, b) => playedAt(b) - playedAt(a)) : gs);
const nofilter = (F) => ![F.op, F.tc, F.color, F.res, F.q].some(Boolean);
function waitRow(x, p) {
  const res = x.s === 1 ? "won" : x.s === 0 ? "lost" : "draw", off = putAside(p, x), why = off ? "too short to analyse" : p.autoLoad === false ? "not loaded: tap to analyse" : running ? "being analysed…" : "new: tap to analyse";
  return `<button class="grow" data-wait="${esc(x.site)}"><span class="gres ${res}">${{ won: "Won", lost: "Lost", draw: "Draw" }[res]}</span><span class="gmain"><b><i class="pc ${x.c}"></i>${esc(x.opp)}</b> <span class="muted">${esc(x.o || "")}</span><small>${esc(TC_LABEL[x.tc] || "")}</small><small class="muted">${new Date(x.t).toLocaleDateString(undefined, { day: "numeric", month: "short" })} · ${why}</small></span><span class="gnum"><b>–</b><small>accuracy</small></span></button>`;
}
function bindWaiting(v) {
  v.querySelectorAll("[data-wait]").forEach((b) => (b.onclick = () => { const p = P(), x = recentOf(p).find((y) => y.site === b.dataset.wait); if (x && putAside(p, x)) return toast("This game has too few moves to analyse"); if (running) return toast("The coach is looking at your new games"); if (navigator.onLine === false) return toast("You are offline"); if (loadQueue()) return toast("Finish or cancel the paused analysis first"); toast("Loading this game…"); autoLoad(true, true); }));
}
function gameRow(g, p, on) {
  if (g.wait) return waitRow(g.wait, p);
  const opp = g.color === "w" ? g.black : g.white, n = (l) => g.errors.filter((x) => x.label === l).length, res = g.score === 1 ? "won" : g.score === 0 ? "lost" : "draw", t = gameTime(g);
  const err = [[n("blunder"), "blunder"], [n("mistake"), "mistake"]].filter(([k]) => k).map(([k, w]) => `${k} ${w}${k === 1 ? "" : "s"}`).join(", ") || "no big mistakes";
  return `<button class="grow ${on ? "on" : ""}" data-gid="${esc(g.id)}"><span class="gres ${res}">${{ won: "Won", lost: "Lost", draw: "Draw" }[res]}</span><span class="gmain"><b><i class="pc ${g.color}"></i>${esc(opp || "?")}</b> <span class="muted">${esc(g.opponentElo || "")}</span><small>${esc((g.opening || "Unknown opening").split(":")[0])}</small><small class="muted">${t === null ? "" : new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short", timeZone: "UTC" }) + " · "}${g.vsComputer ? "practice · " : ""}${err}</small></span><span class="gnum"><b>${p.level === "new" ? begErrs(g).length : g.accuracy == null ? "–" : Math.round(g.accuracy)}</b><small>${p.level === "new" ? "to learn" : "accuracy"}</small></span></button>`;
}
// ------------------------------------------------------------------ TRAIN and ME: the start pages of these sections
function trainHub(v) {
  const p = P(), T = todayTasks(p), beg = p.level === "new", nx = LESSONS.filter((l) => (p.learn || {})[l.id]).length, due = Object.values(p.puzzles).filter((x) => !x.due || x.due <= today()).length;
  const learn = tile("learn", "learn", "Lessons", nx ? `${nx} of ${LESSONS.length} done` : "The rules, step by step"), adv = [
    tile("puzzles", "puzzle", "Puzzles", due ? `${due} from your games` : "Your own mistakes"), tile("patterns", "patterns", "Patterns", "Habits behind mistakes"), tile("endgames", "king", "Endgames", "Play out key positions"), tile("practice", "train", "Themes", "Attack, defence, plans…")];
  v.innerHTML = `<section class="card"><div class="card-head"><h2>Today</h2><span class="muted">${T.filter((t) => t.done).length} of ${T.length} done</span></div><div class="tasks">${T.map(taskRow).join("")}</div></section>
    <h2 class="group">Practise</h2><div class="tiles">${beg ? learn + adv.join("") : adv.join("") + learn}${tile("training", "plan", "Training plan", "What to do each week")}</div>
    <h2 class="group">Think for yourself</h2><div class="tiles">${tile("test", "test", "Thinking test", "How do you think?")}${tile("board", "board", "Analysis board", "Try any position")}${tile("notebook", "notebook", "Notebook", "Your saved positions")}</div>`;
  bindGo(v);
}
function mePage(v) {
  const p = P(), R = ratingInfo(p), st = currentStyle(p, C), others = Object.values(S.players), th = themePref();
  v.innerHTML = `<section class="mehead"><div class="hero-king">${kingSvg("white", "love")}</div><div><h2>${esc(p.name)}</h2><p class="muted">${[p.level === "new" && !R.games ? "Beginner" : "", st ? esc(st.typeName) : ""].filter(Boolean).join(" · ")}</p></div></section>
    ${p.level === "new" && !R.games ? "" : `<section class="card"><h2>Your rating</h2><div class="kpis"><div><b>${R.used}</b><span>${R.games ? `last ${R.n} rapid and classical games` : "starting rating"}</span></div><div><b>${R.blitz ?? "–"}</b><span>${R.blitz ? `last ${R.blitzN} blitz games` : "blitz, from 10 games"}</span></div></div><details class="how"><summary>How this works</summary><p>${R.games ? "" : "From 10 rapid or classical games on, your results set this rating. Until then it is the one from your profile. "}It looks at who you played and how you scored in your last 30 games. Every site and speed is put on the same scale, so it can differ from the number on Lichess or Chess.com. The training uses the rapid and classical rating. Bullet games are analysed, but don't count.</p></details></section>`}
    <section class="card list">${rowLink("account", "Profile and accounts", [p.lichess && "Lichess", p.chesscom && "Chess.com"].filter(Boolean).join(" and ") || "No account connected yet")}${rowLink("profile", "My playing style", st ? st.typeName : "Found from your games and the test")}${rowLink("results", "Test results", `${(p.tests || []).filter((t) => t.done).length || "No"} test${(p.tests || []).filter((t) => t.done).length === 1 ? "" : "s"} done`)}${rowLink("log", "Backup and logbook", "Save your data or move it to another device")}</section>
    <section class="card"><h2>Appearance</h2><div class="seg" role="group" aria-label="Appearance">${[["auto", "Automatic"], ["light", "Light"], ["dark", "Dark"]].map(([k, l]) => `<button data-theme="${k}" class="${th === k ? "active" : ""}" aria-pressed="${th === k}">${l}</button>`).join("")}</div></section>
    <section class="card"><div class="card-head"><h2>Players</h2><button class="linkbtn" data-go="players">Manage ›</button></div><div class="plist">${others.map((x) => `<button class="pbtn ${x.id === p.id ? "on" : ""}" data-pl="${x.id}"><span class="av">${esc((x.name || "?")[0].toUpperCase())}</span>${esc(x.name)}${x.id === p.id ? "<small>active</small>" : ""}</button>`).join("")}<button class="pbtn" data-pl=""><span class="av">+</span>New player</button></div></section>
    <p class="about">Chess Coach ${esc($("#appVer").textContent)}. Everything stays in this browser. Analysis by <a href="https://github.com/official-stockfish/Stockfish" target="_blank" rel="noopener">Stockfish 19</a> (GPLv3), font Archivo (OFL).</p>`;
  bindGo(v);
  v.querySelectorAll("[data-theme]").forEach((b) => (b.onclick = () => { setThemePref(b.dataset.theme); applyTheme(); go("me"); }));
  v.querySelectorAll("[data-pl]").forEach((b) => (b.onclick = () => { S.current = b.dataset.pl || null; save(); go("home"); }));
}
function account(v) {
  const p = P();
  v.innerHTML = `<div class="card"><h2>${esc(p.name)}</h2><p class="small muted">The usernames let the app download your games. Your rating sets the level of puzzles, test positions and endgames. It comes from your last 30 rapid and classical games; the starting rating below only counts until there are 10.</p>${profileForm(p)}
      <div class="row" style="margin-top:14px"><button class="btn" id="saveP">Save profile</button></div></div>
    <div class="card" id="aiCardA"></div>
    <div class="card"><h2>Lichess token (opening book statistics)</h2><p class="small muted">The opening book works without it. With a free personal Lichess token it also shows how often each move is played and how it scores, in master games and in Lichess games of 1800+ players. Create one (no permissions needed) at <a href="https://lichess.org/account/oauth/token/create?description=Chess%20Coach%20explorer" target="_blank" rel="noopener">lichess.org → API access tokens</a> and paste it here. It stays in this browser only and is not included in backups.</p>
      <div class="row"><input id="lit" class="grow" placeholder="${lichessToken() ? "•••••••• (saved)" : "lip_…"}" autocomplete="off"><button class="btn" id="litSave">Save</button>${lichessToken() ? '<button class="btn secondary" id="litDel">Remove</button>' : ""}</div><div id="litMsg" class="small" style="margin-top:6px"></div></div>
    <div class="card"><h2>Delete player</h2><p class="small muted">Removes ${esc(p.name)} and all games, puzzles, tests and notes from this browser. Make a backup first (Me → Backup and logbook).</p><button class="btn danger" id="delP">Delete ${esc(p.name)}</button></div>`;
  aiSettings(v.querySelector("#aiCardA")); bindProfileForm(v);
  $("#litSave").onclick = () => { const t = $("#lit").value.trim(); if (!t) { $("#litMsg").textContent = "Paste your Lichess token in the field first."; return; } setLichessToken(t); toast("Lichess token saved"); go("account"); };
  if ($("#litDel")) $("#litDel").onclick = () => { setLichessToken(""); toast("Lichess token removed"); go("account"); };
  $("#saveP").onclick = () => { const d = readProfile(v); if (!d.name) return toast("Fill in a name"); Object.assign(p, d); save(); renderPicker(); v.querySelector("h2").textContent = p.name; toast("Profile saved"); autoAt = 0; setTimeout(() => autoLoad(), 500); };
  $("#delP").onclick = () => { if (deletePlayer(p.id)) go("home"); };
}
function deletePlayer(id) {
  const p = S.players[id]; if (!p) return false;
  if (!confirm(`Delete ${p.name}${Object.values(S.players).filter((x) => x.name === p.name).length > 1 ? ` (${Object.keys(p.games || {}).length} games)` : ""} and all their games, puzzles, tests, lesson progress and notes? This can't be undone.`)) return false;
  const q = loadQueue(); if (q?.player === id) { if (running) running.stop = true; saveQueue(null); $("#jobBar").classList.add("hidden"); }
  delete S.players[id]; if (S.current === id) S.current = Object.keys(S.players)[0] || null; save();
  toast(`${p.name} deleted`); return true;
}
function playersView(v) {
  const ps = Object.values(S.players);
  if (!ps.length) { go("home"); return; }
  v.innerHTML = `<div class="card"><p class="small muted" style="margin-top:0">Everyone saved in this browser. Deleting a player removes their games, puzzles, tests and notes. Want to keep a copy? Make a backup first (Me → Backup and logbook).</p>
    <div class="plist">${ps.map((x) => `<div class="prow" style="display:flex;align-items:center;gap:10px;padding:10px 0;border-top:1px solid var(--line, #ddd)">
      <div style="flex:1;min-width:0"><b>${esc(x.name)}</b>${x.id === S.current ? ` <span class="small muted">(active)</span>` : ""}<div class="small muted">${Object.values(x.games || {}).filter((g) => !g.vsComputer).length} game${Object.values(x.games || {}).filter((g) => !g.vsComputer).length === 1 ? "" : "s"}${x.lichess ? " · Lichess " + esc(x.lichess) : ""}${x.chesscom ? " · Chess.com " + esc(x.chesscom) : ""}</div></div>
      ${x.id === S.current ? "" : `<button class="btn secondary small" data-sw="${x.id}">Switch to</button>`}
      <button class="btn danger small" data-del="${x.id}">Delete</button></div>`).join("")}</div>
    <p style="margin-top:12px"><button class="btn secondary" id="plNew">+ New player</button></p></div>`;
  v.querySelectorAll("[data-sw]").forEach((b) => b.onclick = () => { S.current = b.dataset.sw; save(); go("home"); });
  v.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { if (deletePlayer(b.dataset.del)) go(Object.keys(S.players).length ? "players" : "home"); });
  $("#plNew").onclick = () => { S.current = null; save(); go("home"); };
}
const LEVELS = [["new", "I'm new to chess (I want to learn the rules)"], ["rules", "I know the rules, but have no rating"], ["rated", "I have a rating (online or club)"]];
function profileForm(p) {
  const f = (id, label, val, type = "text", ph = "") => `<label class="f">${label}<input id="pf_${id}" type="${type}" value="${esc(val ?? "")}" placeholder="${ph}"></label>`;
  const lvl = p.level || (p.rating ? "rated" : "");
  const tcs = p.tcs || [];
  return `<div class="form">${f("name", "Name", p.name)}
    <label class="f">Your level<select id="pf_level"><option value="" ${lvl ? "" : "selected"} disabled>Choose…</option>${LEVELS.map(([k, l]) => `<option value="${k}" ${lvl === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <span id="pf_ratingWrap" class="${lvl === "rated" ? "" : "hidden"}">${f("rating", "Starting rating (a guess is fine)", p.rating, "number", "e.g. 950")}</span></div>
    <div id="pf_more" class="${lvl === "new" ? "hidden" : ""}"><div class="f" style="margin-top:10px"><span>What do you play? <span class="muted small">(used when loading your games)</span></span><div class="tcpick row" style="gap:6px;flex-wrap:wrap;margin-top:4px">${["bullet", "blitz", "rapid", "classical", "correspondence"].map((c) => `<label class="chip"><input type="checkbox" data-pftc="${c}" ${tcs.includes(c) ? "checked" : ""}> ${TC_LABEL[c]}</label>`).join("")}</div></div>
    <div class="form" style="margin-top:10px">${f("lichess", "Lichess username", p.lichess, "text", "optional")}${f("chesscom", "Chess.com username", p.chesscom, "text", "optional")}</div>
    </div><details style="margin-top:10px"><summary class="small"><b>More</b>: over-the-board games, goal, time per week</summary><div class="form" style="margin-top:8px">
    ${f("pgnName", "Your name in club or tournament games", p.pgnName, "text", "e.g. De Wilde, Sam")}${f("hours", "Hours per week for chess", p.hours ?? 2, "number")}
    ${f("goal", "Goal", p.goal, "text", "e.g. 1600 rapid by the summer")}</div></details>`;
}
function bindProfileForm(v) { const l = $("#pf_level", v); if (l) l.onchange = () => { $("#pf_ratingWrap", v).classList.toggle("hidden", l.value !== "rated"); $("#pf_more", v).classList.toggle("hidden", l.value === "new"); }; }
function readProfile(v) { const g = (id) => ($("#pf_" + id, v)?.value || "").trim(); const level = g("level");
  return { name: g("name"), level, lichess: g("lichess"), chesscom: g("chesscom"), pgnName: g("pgnName"), rating: level === "rated" && +g("rating") >= 100 && +g("rating") <= 3400 ? String(Math.round(+g("rating"))) : "" /* a typo like 5 would make every level wrong */, hours: +g("hours") || 2, goal: g("goal"),
    tcs: [...v.querySelectorAll("[data-pftc]")].filter((x) => x.checked).map((x) => x.dataset.pftc) }; }
function nextStepsHtml(p) {
  if (!p.nextSteps.length) return `<p class="muted">Steps appear automatically after an analysis. You can also add your own.</p>${addStepHtml()}`;
  return p.nextSteps.map((s, i) => `<label class="row" style="margin:4px 0"><input type="checkbox" data-step="${i}" ${s.done ? "checked" : ""}><span style="flex:1;${s.done ? "text-decoration:line-through;opacity:.6" : ""}">${esc(s.text)}</span></label>`).join("") + addStepHtml();
}
const addStepHtml = () => `<div class="row" style="margin-top:8px"><input class="grow" id="newStep" placeholder="Add a step…"><button class="btn secondary" id="addStep">Add</button><button class="btn secondary" id="clearSteps">Clear completed</button></div>`;
function bindNextSteps(v, p) {
  v.querySelectorAll("[data-step]").forEach((c) => (c.onchange = () => { const s = p.nextSteps[+c.dataset.step]; s.done = c.checked; if (c.checked) logEvent("step", "Done: " + s.text); save(); go(tab); }));
  $("#addStep", v).onclick = () => { const t = $("#newStep", v).value.trim(); if (!t) { toast("Type a step first"); $("#newStep", v).focus(); return; } p.nextSteps.push({ text: t, done: false }); save(); go(tab); };
  $("#clearSteps", v).onclick = () => { p.nextSteps = p.nextSteps.filter((s) => !s.done); save(); go(tab); };
}

// ------------------------------------------------------------------ GAMES
let running = null;
const IOKEY = "chesscoach.importOpts";
// time per position → typical depth reached by Stockfish 19 lite on a laptop, and the rough playing strength of
// Stockfish at that depth (published depth-vs-Elo tests; a phone reaches 1-2 plies less)
// target depth → rough playing strength of Stockfish at that depth (published depth-vs-Elo tests). The depth is
// reached on every device; a phone just needs more time for it.
const SPEEDS = [[12, "Quick · depth 12 · ≈2400 Elo"], [14, "Fast · depth 14 · ≈2500 Elo"], [16, "Normal · depth 16 · ≈2650 Elo"], [18, "Deep · depth 18 · ≈2750 Elo"], [20, "Very deep · depth 20 · ≈2900 Elo"], [22, "Maximum · depth 22 · ≈3000 Elo"]];
const TC_LABEL = { bullet: "Bullet", blitz: "Blitz", rapid: "Rapid", classical: "Classical", correspondence: "Correspondence" };
function importOpts() { const pt = P()?.tcs;
  try { const o = JSON.parse(localStorage.getItem(IOKEY)); if (o && Array.isArray(o.cats) && (!pt || !pt.length || o.player === P()?.id)) return o; } catch {}
  return { cats: pt && pt.length ? pt : ["blitz", "rapid", "classical"], exact: "" }; }
function readTcFilter(v) {
  const cats = [...v.querySelectorAll("[data-tc]")].filter((x) => x.checked).map((x) => x.dataset.tc);
  const exact = $("#tcExact", v).value.trim();
  const specific = exact ? parseTcList(exact) : [];
  return { cats, exact, specific };
}
function games(v) {
  const p = P();
  const IO = importOpts();
  const list = Object.values(p.games).sort((a, b) => playedAt(b) - playedAt(a));
  v.innerHTML = `<div class="card"><h2>Where are your games?</h2>
    <div class="form">
      <div class="srcs">${[["srcL", "Lichess", p.lichess], ["srcC", "Chess.com", p.chesscom]].map(([id, n, u]) => `<label class="src ${u ? "" : "off"}"><input type="checkbox" id="${id}" ${u ? "checked" : "disabled"}><span><b>${n}</b><small>${u ? esc(u) : "Not connected yet"}</small></span>${u ? "" : `<button class="btn small secondary" type="button" data-conn>Connect</button>`}</label>`).join("")}<label class="src"><input type="checkbox" id="srcP"><span><b>A game file</b><small>From any site or club</small></span></label></div>
      <label class="f">Period<select id="months"><option value="1">Last month</option><option value="3" selected>Last 3 months</option><option value="6">Last 6 months</option><option value="12">Last 12 months</option></select></label>
    </div><details class="more"><summary>More options</summary><div class="form"><label class="f">Max. number of games<input id="num" type="number" value="${IO.num || ""}" min="1" placeholder="All games in the period"></label>
      <label class="f">Analysis depth<select id="speed">${SPEEDS.map(([d, l]) => `<option value="${d}" ${d === (IO.depth || 16) ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
      <label class="f" style="margin-top:10px">Only these exact time controls<input id="tcExact" value="${esc(IO.exact || "")}" placeholder="e.g. 3+0, 10+5 (minutes + increment)"></label>
      <label class="small" style="margin-top:10px;display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="reanalyse" style="margin-top:2px;flex:0 0 auto"><span>Analyse games again that are already here</span></label><div class="tcpick" style="margin-top:10px"><div class="small"><b>Time controls</b></div>
      <div class="row" style="gap:6px;margin-top:4px;flex-wrap:wrap">${TC_CATS.map((c) => `<label class="chip"><input type="checkbox" data-tc="${c}" ${IO.cats.includes(c) ? "checked" : ""}> ${TC_LABEL[c]}</label>`).join("")}</div>
      <div class="small muted" id="tcHint"></div></div></details>
    <div id="pgnBox" class="hidden" style="margin-top:10px"><textarea id="pgnText" placeholder="Paste the text of a game here"></textarea>
      <div class="row" style="margin-top:6px"><input type="file" id="pgnFile" accept=".pgn,.txt"><label class="f" style="flex-direction:row;align-items:center;gap:6px">Your name in that file <input id="pgnName" value="${esc(p.pgnName || p.lichess || p.chesscom || "")}"></label></div></div>
<div class="row" style="margin-top:16px"><button class="btn big" id="go">Get my games</button></div><p class="small muted" id="goHint" style="margin:8px 0 0">Tick one of the three above first.</p>
    <div id="prog" class="hidden" style="margin-top:12px"><div class="small" id="progText"></div><div class="bar" style="margin-top:6px"><div id="progBar"></div></div>
      <div class="row hidden" id="progBtns" style="gap:8px;margin-top:8px"><button class="btn secondary small" id="progPause">Pause</button><button class="btn secondary small" id="progCancel">Cancel analysis</button></div></div>
    <details class="small" style="margin-top:10px"><summary><b>Help</b></summary>    <p class="small muted"><b>On your phone:</b> keep the app open. The screen stays on during the analysis (it won't lock by itself). If it does lock or the app closes, the analysis picks up where it stopped as soon as you open the app again. For many games, a computer is faster.</p>
    <p class="small muted">Categories follow Lichess: base time + 40 × increment under 3 min is bullet, under 8 min blitz, under 25 min rapid, longer is classical. The same rule is used for Chess.com games, so 10+0 is rapid on both sites. Exact time controls override the categories. Already-analysed games are skipped, so you can safely stop and continue later. Lichess games with a server analysis go much faster. <b>Analysis depth</b>: how many half-moves Stockfish looks ahead in every position. It reaches that depth on any device; a phone simply takes longer. Elo = roughly how strong Stockfish plays at that depth, so how far above your level the judge is. Normal (16) is plenty for club games; each step of 2 deeper takes about 2-3× as long. The first moves of a game (theory) and positions that are already won or lost are searched 6 half-moves less deep. Leave "Max. number of games" empty to load every game in the period.</p></details></div>
    ${linked(p) ? `<label class="card autocard"><input type="checkbox" id="autoL" ${p.autoLoad === false ? "" : "checked"}><span><b>Load new games by itself</b><small>When you open the app, new games from your accounts are added and analysed in the background.</small></span></label>` : ""}
    <div class="card"><h2>${list.length} game${list.length === 1 ? "" : "s"} analysed</h2>${list.length ? `
    <div class="row" style="margin-top:10px;gap:8px"><button class="btn" id="toMy">Open My games</button></div><p style="margin:22px 0 0"><button class="linkbtn danger" id="clearG">Delete all games</button></p>` : `<p class="muted">No games yet.</p>`}</div>`;
  const srcP = $("#srcP");
  v.querySelectorAll("[data-conn]").forEach((b) => (b.onclick = (e) => { e.preventDefault(); go("account"); }));
  srcP.onchange = () => $("#pgnBox").classList.toggle("hidden", !srcP.checked);
  srcP.onchange();
  const canGo = () => { $("#go").disabled = !["#srcL", "#srcC", "#srcP"].some((q) => $(q).checked); $("#goHint").hidden = !$("#go").disabled; }; ["#srcL", "#srcC", "#srcP"].forEach((q) => $(q).addEventListener("change", canGo)); canGo();
  $("#pgnFile").onchange = async (e) => { const f = e.target.files[0]; if (f) $("#pgnText").value = await f.text(); };
  const hint = () => { const f = readTcFilter(v); const h = $("#tcHint", v);
    h.style.color = f.specific === null ? "var(--bad)" : "";
    h.textContent = f.specific === null ? "Couldn't read that list. Write it like 3+0, 5+3, 15+10." : f.specific.length ? `Only ${f.specific.map(([b, i]) => fmtTc(b + "+" + i)).join(", ")} (the boxes above are ignored).` : f.cats.length ? `Loading ${f.cats.map((c) => TC_LABEL[c].toLowerCase()).join(", ")} games.` : "Tick at least one time control.";
    v.querySelectorAll("[data-tc]").forEach((x) => (x.closest(".chip").style.opacity = f.specific && f.specific.length ? ".45" : "")); };
  v.querySelectorAll("[data-tc]").forEach((x) => (x.onchange = hint)); $("#tcExact", v).oninput = hint; hint();
  if ($("#autoL")) $("#autoL").onchange = (e) => { p.autoLoad = e.target.checked; if (p.autoLoad && p.auto) { delete p.auto.hold; delete p.auto.from; p.auto.full = false; } save(); if (p.autoLoad) autoLoad(true); };
  $("#go").onclick = () => runImport(v); if (running) syncProgBtns();
  const pq = loadQueue();
  if (running) { $("#prog").classList.remove("hidden"); }
  else if (pq && pq.items?.length) { $("#prog").classList.remove("hidden"); $("#progText").innerHTML = `Paused analysis: ${pq.items.length} game${pq.items.length === 1 ? "" : "s"} left. <a href="#" id="resumeQ">Continue</a> · <a href="#" id="dropQ">Cancel</a>`;
    $("#resumeQ").onclick = (e) => { e.preventDefault(); processQueue(pq); }; $("#dropQ").onclick = (e) => { e.preventDefault(); saveQueue(null); $("#jobBar").classList.add("hidden"); go("games"); }; }
  if ($("#toMy")) $("#toMy").onclick = () => go("mygames");
  if ($("#clearG")) $("#clearG").onclick = () => { if (confirm("Delete all analysed games for this player? (Puzzles and log are kept.)")) { p.games = {}; p.auto = { ...(p.auto || {}), from: Date.now() }; save(); go("games"); } };
}

function mostFrequentName(pgns) { const c = {}; for (const x of pgns) for (const t of ["White", "Black"]) { const m = new RegExp(`\\[${t} "([^"]+)"`).exec(x); if (m) c[m[1]] = (c[m[1]] || 0) + 1; } return Object.entries(c).sort((a, b) => b[1] - a[1])[0]?.[0] || ""; }
const tcEstimate = (tc) => { const m = /^(\d+)(?:\+(\d+))?$/.exec(tc || ""); return m ? +m[1] + 40 * +(m[2] || 0) : null; };
// which Lichess perf types can contain these exact time controls
const lichessCatsFor = (spec) => [...new Set(spec.map(([b, i]) => { const e = b + 40 * i; return e < 180 ? "bullet" : e < 480 ? "blitz" : e < 1500 ? "rapid" : "classical"; }))];
async function fetchGames(p, opts, status) {
  const out = [];
  const since = Date.now() - opts.months * 30.4 * 86400000;
  const failed = []; // one site failing must not stop the others (or the pasted PGN)
  const site = async (label, fn) => { try { await fn(); } catch (e) { failed.push(`${label}: ${e instanceof TypeError || /fetch/i.test(e.message || "") ? "the site couldn't be reached (no internet, or the site is down)" : e.message}`); } };
  if (opts.lichess && p.lichess) await site("Lichess", async () => {
    status("Fetching games from Lichess…");
    const cats = opts.tf.specific.length ? lichessCatsFor(opts.tf.specific) : opts.tf.cats;
    const perf = [...new Set(cats.flatMap((c) => c === "bullet" ? ["ultraBullet", "bullet"] : [c]))].join(",");
    const q = new URLSearchParams({ ...(isFinite(opts.num) ? { max: opts.num * (opts.tf.specific.length ? 4 : 2) } : {}), since: Math.floor(since), clocks: "true", evals: "true", opening: "true", perfType: perf });
    const r = await lichess(`https://lichess.org/api/games/user/${encodeURIComponent(p.lichess)}?${q}`, "application/x-chess-pgn");
    if (!r.ok) throw new Error(`Lichess answered ${r.status}. Is the username correct?`);
    for (const pgn of splitPgn(r.text)) {
      const tc = (/\[TimeControl "([^"]+)"/.exec(pgn) || [])[1] || "-";
      if (!tcMatches(tc, "lichess", opts.tf)) continue;
      out.push({ pgn, name: p.lichess, src: "lichess" });
    }
  });
  if (opts.chesscom && p.chesscom) await site("Chess.com", async () => {
    status("Fetching games from Chess.com…");
    const u = p.chesscom.toLowerCase();
    const r = await fetch(`https://api.chess.com/pub/player/${encodeURIComponent(u)}/games/archives`);
    if (!r.ok) throw new Error(`Chess.com answered ${r.status}. Is the username correct?`);
    const sinceD = new Date(since); const cut = sinceD.getFullYear() * 12 + sinceD.getMonth();
    const arch = ((await r.json()).archives || []).filter((a) => { const m = /(\d{4})\/(\d{2})$/.exec(a); return m && +m[1] * 12 + (+m[2] - 1) >= cut; });
    for (let i = arch.length - 1; i >= 0; i--) {
      status(`Fetching games from Chess.com… (${arch[i].slice(-7)})`);
      const mr = await fetch(arch[i]);
      if (!mr.ok) throw new Error(`Chess.com answered ${mr.status} for ${arch[i].slice(-7)}. Try again later, or choose a shorter period.`);
      let m; try { m = await mr.json(); } catch { throw new Error(`Chess.com sent an unreadable answer for ${arch[i].slice(-7)}. Try again later.`); }
      for (const g of (m.games || []).reverse()) {
        if (g.rules !== "chess" || !g.pgn) continue;
        if ((g.end_time || 0) * 1000 < since) continue;
        if (!tcMatches(g.time_class === "daily" ? "-" : g.time_control, "chess.com", opts.tf)) continue;
        out.push({ pgn: g.pgn, name: p.chesscom, src: "chess.com" });
      }
    }
  });
  if (opts.pgn) {
    const pgns = splitPgn($("#pgnText").value);
    let name = $("#pgnName").value.trim();
    if (!name && pgns.length) name = mostFrequentName(pgns);
    if (name) { p.pgnName = name; save(); }
    // the time-control choice also applies to pasted games that say their time control (club games often don't)
    // and so does the period, for games that have a date
    let skippedTc = 0, skippedDate = 0;
    for (const pgn of pgns) {
      const tc = (/\[TimeControl "([^"]+)"/.exec(pgn) || [])[1]; if (tc && tc !== "?" && !tcMatches(tc, "pgn", opts.tf)) { skippedTc++; continue; }
      const d = ((/\[UTCDate "([^"]+)"/.exec(pgn) || /\[Date "([^"]+)"/.exec(pgn) || [])[1] || "").replace(/\./g, "-"); const t = /^\d{4}-\d{2}-\d{2}$/.test(d) ? Date.parse(d) : NaN;
      if (since && isFinite(t) && t < since - 86400000) { skippedDate++; continue; }
      out.push({ pgn, name, src: "pgn" });
    }
    if (skippedTc || skippedDate) { lastSkipNote = `Left out of the pasted games: ${[skippedTc ? `${skippedTc} with another time control than the ones you ticked` : "", skippedDate ? `${skippedDate} older than the period you chose` : ""].filter(Boolean).join(", ")}.`; toast(lastSkipNote); }
  }
  if (failed.length && !out.length) throw new Error(failed.join(" · "));
  opts.failed = failed.length;
  if (failed.length && !opts.quiet) toast(`Couldn't reach ${failed.map((f) => f.split(":")[0]).join(" and ")}; loading the other games.`);
  // newest first, capped
  const dateOf = (x) => ((/\[UTCDate "([^"]+)"/.exec(x.pgn) || /\[Date "([^"]+)"/.exec(x.pgn) || [])[1] || "");
  out.sort((a, b) => dateOf(b).localeCompare(dateOf(a)));
  return out.slice(0, opts.num);
}

// ---- analysis job: a persisted queue, so it can resume after the phone locks or kills the app
const QKEY = "chesscoach.queue";
const loadQueue = () => { try { return JSON.parse(localStorage.getItem(QKEY)); } catch { return null; } };
function saveQueue(q) { try { if (q) localStorage.setItem(QKEY, JSON.stringify(q)); else localStorage.removeItem(QKEY); return true; } catch { return false; } }
let wakeLock = null;
async function keepAwake(on) {
  try {
    if (on && "wakeLock" in navigator && document.visibilityState === "visible" && !wakeLock) { wakeLock = await navigator.wakeLock.request("screen"); wakeLock.addEventListener("release", () => (wakeLock = null)); }
    if (!on && wakeLock) { await wakeLock.release(); wakeLock = null; }
  } catch (e) { console.warn("Wake lock", e); }
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && running && !running.auto) keepAwake(true); });
function jobUI(text, pct) {
  const b = $("#jobBar"); b.classList.remove("hidden"); b.classList.toggle("ongames", tab === "games" && !!$("#progText")); // the Games page has its own bar
  $("#jobText").textContent = text; if (pct !== undefined) $("#jobFill").style.width = pct.toFixed(1) + "%";
  const t = $("#progText"); if (t) { $("#prog").classList.remove("hidden"); t.textContent = text; if (pct !== undefined) $("#progBar").style.width = pct.toFixed(1) + "%"; }
  syncProgBtns();
}
// the Games page has its own Pause / Cancel next to the progress bar (same actions as the bar at the top)
function syncProgBtns() {
  const w = $("#progBtns"); if (!w) return;
  const on = !$("#jobCancel").classList.contains("hidden");
  w.classList.toggle("hidden", !on);
  $("#progPause").textContent = $("#jobStop").textContent; $("#progPause").classList.toggle("hidden", $("#jobStop").classList.contains("hidden"));
  $("#progPause").onclick = () => $("#jobStop").click(); $("#progCancel").onclick = () => $("#jobCancel").click();
}
// q given = paused job: keep the bar with a Resume button
function jobDone(text, q = null) {
  $("#jobBar").classList.remove("hidden");
  $("#jobText").textContent = text;
  const b = $("#jobStop"); b.textContent = "Resume"; b.classList.toggle("hidden", !q); $("#jobCancel").classList.toggle("hidden", !q);
  const t = $("#progText"); if (t) t.textContent = text;
  syncProgBtns();
  if (!q) setTimeout(() => { if (!running) $("#jobBar").classList.add("hidden"); }, 6000);
}

// analyse one game right away (a game against the computer) and open it in My games
async function analysePgnNow(pgn, name) {
  if (running) return toast("An analysis is already running; try again when it's done");
  const p = P(); const id = gameKey(pgn);
  if (p.games[id]) return go("mygames", { id });
  const q = { player: p.id, items: [{ pgn, name, src: "pgn" }], total: 1, done: 0, added: 0, skipped: 0, depth: 14, src: "computer game", started: new Date().toISOString() };
  saveQueue(q); toast("Analysing your game…");
  await processQueue(q);
  if (P().games[id]) go("mygames", { id }); else toast("That game couldn't be analysed");
}
async function runImport(v) {
  const p = P();
  if (running) return toast("An analysis is already running");
  const tf = readTcFilter(v);
  if (tf.specific === null) return toast("Couldn't read the exact time controls. Write them like 3+0, 5+3.");
  if (!tf.specific.length && !tf.cats.length) return toast("Tick at least one time control.");
  try { localStorage.setItem(IOKEY, JSON.stringify({ player: P().id, cats: tf.cats, exact: tf.exact, depth: +$("#speed").value, num: +$("#num").value > 0 ? +$("#num").value : null })); } catch {}
  const opts = { lichess: $("#srcL").checked, chesscom: $("#srcC").checked, pgn: $("#srcP").checked, months: +$("#months").value, tf, num: +$("#num").value > 0 ? +$("#num").value : Infinity };
  const depth = +$("#speed").value;
  const re = $("#reanalyse").checked;
  const src = [opts.lichess && "Lichess", opts.chesscom && "Chess.com", opts.pgn && "PGN"].filter(Boolean).join(" + ");
  $("#prog").classList.remove("hidden"); $("#go").disabled = true;
  try {
    if (!opts.lichess && !opts.chesscom && !opts.pgn) throw new Error("Choose at least one source.");
    const list = await fetchGames(p, opts, (t) => ($("#progText").textContent = t));
    if (!list.length) throw new Error("No games found for this period and these time controls.");
    const items = list.filter((x) => re || !p.games[gameKey(x.pgn)]);
    if (!items.length) { $("#progText").textContent = `${list.length} games found, all already analysed.`; return; }
    const q = { player: p.id, items, total: items.length, done: 0, added: 0, skipped: 0, depth, src, started: new Date().toISOString() };
    if (!saveQueue(q)) toast("Couldn't save the queue (storage full): this analysis can't resume if the app gets closed.");
    $("#progText").textContent = `${list.length} games found, ${items.length} to analyse with ${engineCount()} engines in parallel. Estimated time: ~${Math.max(1, Math.round((items.length * 70 * 0.2 * Math.pow(2, (depth - 16) / 1.5)) / 60 / engineCount()))} min on a laptop, 2-3× longer on a phone (the bar shows the real time left once the first games are done).`;
    processQueue(q);
  } catch (e) {
    console.warn(e);
    const msg = e instanceof TypeError ? "Couldn't reach Lichess / Chess.com. Check your internet connection." : e.message || String(e);
    $("#progText").innerHTML = `<span style="color:var(--bad)">${esc(msg)}</span> · If downloading doesn't work, export the PGN from the website and paste it under 'PGN'.`;
  } finally { const g = $("#go"); if (g) g.disabled = false; }
}

// Several Stockfish workers in parallel (one game each): ~N× faster on multi-core devices.
const pool = [];
const evalCache = new Map(); // positions already analysed (e.g. shared opening moves), across games and engines
function engineCount() {
  const cores = navigator.hardwareConcurrency || 2;
  const mobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  return Math.max(1, Math.min(mobile ? 3 : 6, cores - 1));
}
function enginePool(n) { while (pool.length < n) pool.push(Engine.browser()); return pool.slice(0, n); }

async function processQueue(q) {
  if (running) return;
  const p = S.players[q.player];
  if (!p) { saveQueue(null); return; }
  let onCancel; const cancelled = new Promise((r) => (onCancel = r));
  const R = (running = { auto: !!q.auto, stop: false, cancel: () => { R.stop = true; R.cancelled = true; onCancel(); } }); q.paused = false; saveQueue(q);
  $("#jobStop").textContent = "Pause"; $("#jobStop").classList.remove("hidden"); $("#jobCancel").classList.remove("hidden");
  if (!q.auto) await keepAwake(true);
  const n = Math.min(q.auto ? Math.max(1, Math.floor(engineCount() / 2)) : engineCount(), q.items.length);      // by itself: half of the engines, the app stays quick
  jobUI(`Starting ${n} Stockfish engine${n > 1 ? "s" : ""}… (${q.items.length} games to go)`);
  const engines = enginePool(n);
  const book = await import("./book.js").then((m) => m.BOOK).catch(() => null);
  const t0 = Date.now(), doneAtStart = q.done;
  const progress = {}; const depths = [];
  const show = () => {
    const partial = Object.values(progress).reduce((a, x) => a + x, 0);
    const doneNow = q.done - doneAtStart, el = (Date.now() - t0) / 1000;
    const eta = doneNow ? Math.round(el / doneNow * q.items.length / 60) : null;
    const dep = depths.length ? Math.round(depths.reduce((a, b) => a + b, 0) / depths.length) : null;
    jobUI(q.auto ? `Analysing your new games: ${q.done} of ${q.total} done${eta === null ? "" : eta < 1 ? " · less than a minute left" : ` · ~${eta} min left`}` : `Analysing ${p.name}: ${q.done} of ${q.total} games done · ${n} engine${n > 1 ? "s" : ""}${dep ? ` · depth ${q.depth && dep < q.depth - 1 ? `≈${dep} (target ${q.depth}: some positions hit the 15 s limit)` : `≈${dep}`}` : ""}${eta !== null ? (eta < 1 ? " · less than a minute left" : ` · ~${eta} min left`) : ""}${wakeLock ? " · screen stays on" : ""}`, 100 * (q.done + partial) / q.total);
  };
  const inflight = new Set();
  const worker = async (eng, wi) => {
    await eng.ready;
    while (!R.stop) {
      const it = q.items.find((x) => !inflight.has(x)); if (!it) break;
      inflight.add(it);
      let r;
      try { r = await analyseGame(eng, it.pgn, it.name, { movetime: q.movetime, depth: q.depth || null, cache: evalCache, book }, (k, m) => { progress[wi] = k / m; show(); }); }
      catch (e) { console.warn("Game failed", e); r = { skipped: "unreadable" }; }
      progress[wi] = 0;
      if (R.cancelled) return;
      q.items.splice(q.items.indexOf(it), 1); inflight.delete(it); q.done++;
      if (r.skipped) { q.skipped++; q.why = { ...q.why, [r.skipped]: (q.why?.[r.skipped] || 0) + 1 }; const k = gameKey(it.pgn), n = ((p.tries ||= {})[k] || 0) + 1; if (r.skipped === "unreadable" && n < 3) p.tries[k] = n; else { delete p.tries[k]; p.skipGames = [...(p.skipGames || []), k].slice(-300); } save(); }
      else { const link = (/\[Link "([^"]+)"/.exec(it.pgn) || [])[1]; if (link) { r.site = link; r.id = link; } if (q.src === "computer game") r.vsComputer = true; /* practice game: replay + puzzles, but kept out of the stats */ const x = recentOf(p).find((y) => gameTail(y.site) === gameTail(r.id)); if (x) r.at = x.t; if (p.tries) delete p.tries[r.id]; p.games[r.id] = r; q.added++; if (r.depth) depths.push(r.depth); save(); }
      saveQueue(q); show();
    }
  };
  try {
    await Promise.race([Promise.all(engines.map((e, i) => worker(e, i))), cancelled]);
    if (R.cancelled) { // stop at once: kill the engines mid-game, keep what was finished, drop the rest
      for (const e of pool) e.terminate(); pool.length = 0;
      saveQueue(null);
      if (q.added && S.players[q.player]) buildReport(p);
      jobDone(`Analysis cancelled. ${q.added} game${q.added === 1 ? "" : "s"} finished and kept, ${q.items.length} not analysed.`);
      if (q.added) logEvent("analysis", `Analysis cancelled after ${q.added} game${q.added === 1 ? "" : "s"} (${q.src}).`);
      if (tab === "games" || tab === "report") go(tab);
      return;
    }
    if (R.stop && q.items.length) { // paused with games still to do (pausing during the last game just finishes)
      if (!S.players[q.player]) { saveQueue(null); jobDone("Analysis stopped."); return; }
      q.paused = true; q.secs = (q.secs || 0) + (Date.now() - t0) / 1000; saveQueue(q);
      if (q.added) buildReport(p);
      jobDone(`Paused: ${q.items.length} game${q.items.length === 1 ? "" : "s"} left.`, q);
      return;
    }
    saveQueue(null);
    if (q.auto) {
      for (const e of pool) e.terminate(); pool.length = 0;
      jobDone(q.added ? `${q.added} new game${q.added === 1 ? "" : "s"} analysed.` : "No new games to analyse.");
      if (q.added) { buildReport(p); logEvent("analysis", `${q.added} new game${q.added === 1 ? "" : "s"} loaded by itself. Total ${Object.keys(p.games).length}.`); redraw(p); }
      return;
    }
    for (const e of pool) e.terminate(); pool.length = 0; // free the extra workers
    const secs = Math.round((Date.now() - t0) / 1000 + (q.secs || 0));
    jobDone(`Done: ${q.added} game${q.added === 1 ? "" : "s"} analysed in ${secs < 60 ? secs + " s" : "~" + Math.round(secs / 60) + " min"}${q.skipped ? `, ${q.skipped} skipped (${Object.entries(q.why || {}).map(([k, n]) => `${n} ${{ "too short": "under 5 moves", "player not in game": "where your name isn't a player", variant: "a chess variant", unreadable: "that could not be read" }[k] || k}`).join(", ") || "see the list"})` : ""}.${lastSkipNote ? " " + lastSkipNote : ""}`); lastSkipNote = "";
    if (q.added) { buildReport(p); logEvent("analysis", `${q.added} game${q.added === 1 ? "" : "s"} analysed (${q.src}). Total ${Object.keys(p.games).length}.`); toast("Analysis done. See Report."); if (S.current === p.id && tab === "games") setTimeout(() => go("report"), 900); }
  } finally { running = null; keepAwake(false); }
}
// New games come in by themselves: when the app opens or comes back to the front, it asks the linked accounts what is new
// and analyses it in the background. The first time the last 3 months, newest first, at most AUTO_MAX at a time; the next visit goes on.
const AUTO_MAX = 40, AUTO_EVERY = 60000;
let autoAt = 0, autoBusy = false;
async function autoLoad(force = false, asked = false) {
  const p = P();
  if (!p || !linked(p) || (p.autoLoad === false && !asked) || running || autoBusy || loadQueue() || navigator.onLine === false || document.visibilityState === "hidden") return;
  if (!force && Date.now() - autoAt < AUTO_EVERY) return;
  if (p.auto?.hold === today() && !force) return;      // cancelled today: not again today
  // games that could not be read were put aside for good before v1.2: fetch them once more
  if (p.skipFix !== 2) { p.skipFix = 2; if (p.skipGames?.length) { p.skipGames = []; p.auto = null; } save(); }
  autoAt = Date.now(); autoBusy = true;
  const work = async () => {
    const IO = importOpts(), key = accountsOf(p), full = p.auto?.key === key && p.auto.full, now = Date.now();
    // the last results say which games are missing; when none is, there is nothing to fetch
    const sure = await refreshRecent(p), miss = waiting(p).filter((x) => !putAside(p, x)), bullet = IO.cats.includes("bullet");
    if (sure && full && !miss.length && !(bullet && now - p.auto.at > 300000)) { p.auto.at = now; save(); return; }
    const since = Math.min(full ? p.auto.at - 7 * 86400000 : now - 91 * 86400000, ...miss.map((x) => x.t - 2 * 86400000)), from = p.auto?.from || 0;
    const opts = { quiet: true, lichess: !!p.lichess, chesscom: !!p.chesscom, pgn: false, months: (now - Math.max(since, from)) / (30.4 * 86400000), tf: { cats: [...new Set([...IO.cats, "blitz", "rapid", "classical"])], exact: "", specific: [] }, num: Infinity };      // the same speeds as "Your form", whatever was ticked for the last import
    const list = await fetchGames(p, opts, () => {}), skip = new Set(p.skipGames || []);
    // a game pasted from a file earlier has another key: same players, same moves
    const tag = (pgn, k) => (new RegExp(`\\[${k} "([^"]*)"`).exec(pgn) || [])[1] || "", who = (w, b) => `${w}|${b}`.toLowerCase(), have = {};
    for (const g of Object.values(p.games)) if (g.san) (have[who(g.white, g.black)] ||= []).push(g.san.join(" "));
    const known = (pgn) => { const L = have[who(tag(pgn, "White"), tag(pgn, "Black"))]; if (!L) return false; try { return L.includes(parseGame(pgn).moves.map((m) => m.san).join(" ")); } catch { return false; } };
    const fresh = list.filter((x) => { const k = gameKey(x.pgn); return !p.games[k] && !skip.has(k) && !known(x.pgn); });
    if (running || !S.players[p.id] || (p.autoLoad === false && !asked) || accountsOf(p) !== key) return;
    // "full": everything up to now is in; only then the next visit may look at the last days alone
    if (!opts.failed) p.auto = { key, at: full || fresh.length <= AUTO_MAX ? now : p.auto?.at || 0, full: fresh.length <= AUTO_MAX, from }; save();
    if (!fresh.length) return;
    const items = fresh.slice(0, AUTO_MAX), q = { auto: true, player: p.id, items, total: items.length, done: 0, added: 0, skipped: 0, depth: IO.depth || 16, src: "new games", started: new Date().toISOString() };
    saveQueue(q); await processQueue(q);
  };
  try { if (navigator.locks) await navigator.locks.request("chesscoach-auto", { ifAvailable: true }, (l) => (l ? work() : null)); else await work(); }
  catch (e) { console.warn("New games", e); } finally { autoBusy = false; }
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") autoLoad(); });
window.addEventListener("online", () => autoLoad());
function resumeBanner() {
  const q = loadQueue();
  if (!q || running) return;
  if (!S.players[q.player] || !q.items?.length) { saveQueue(null); return; }
  if (q.paused) { jobDone(`Analysis paused for ${S.players[q.player].name}: ${q.items.length} of ${q.total} games left.`, q); return; }
  jobUI(`Analysis interrupted for ${S.players[q.player].name}: ${q.items.length} of ${q.total} games left. Resuming…`, 100 * q.done / q.total);
  setTimeout(() => processQueue(q), 1500);
}

function buildReport(p) {
  const A = aggregate(realGames(p));
  const D = diagnose(A, p);
  // seed puzzles from critical positions
  for (const e of A.critical) {
    if ((p.level === "new" || p.level === "rules") && !plainConcrete(e)) continue; // beginners: only puzzles with a reason they can see
    // key includes the position: games without a unique Site header ("?") no longer overwrite each other
    const key = `${e.game}#${e.ply}#${e.fen.split(" ").slice(0, 2).join(" ")}`;
    if (!p.puzzles[key] && !Object.values(p.puzzles).some((x) => x.fen === e.fen && x.played === e.played)) p.puzzles[key] = { key, fen: e.fen, played: e.played, best: e.best, bestLine: e.bestLine, game: e.game, moveNo: e.moveNo, color: e.color, phase: e.phase, tags: e.tags, evalBefore: e.evalBefore, drop: e.drop, box: 0, due: today() };
  }
  const summary = { games: A.games, scorePct: A.scorePct, phaseAcc: A.phaseAcc, per100: A.seriousPer100, topTags: Object.keys(A.tags).slice(0, 3) };
  p.reports.unshift({ date: today(), summary });
  p.reports = p.reports.slice(0, 30);
  p.nextSteps = nextStepsFrom(D).map((t) => ({ text: t, done: false, auto: true })).concat(p.nextSteps.filter((s) => !s.done && !s.auto)).slice(0, 8);
  save();
}

// ------------------------------------------------------------------ REPORT
function report(v) {
  const p = P();
  const gsAll = realGames(p);
  const gs = periodGames(p);
  if (gsAll.length && !gs.length) { v.innerHTML = `<div class="card"><h2>Report</h2>${periodBarHtml(p)}<p>No analysed games in this period. Choose a longer period.</p></div>`; bindPeriodBar(v, p, "report"); return; }
  if (!gs.length) { v.innerHTML = `<div class="card"><h2>Report</h2><p>No analysed games yet.</p><button class="btn" id="g">Import games</button></div>`; $("#g").onclick = () => go("games"); return; }
  p.settings ||= {};
  const tcs = TC_CATS.filter((c) => gs.some((g) => g.tc === c)).concat(gs.some((g) => !TC_CATS.includes(g.tc)) ? ["unknown"] : []);
  let sel = (p.settings.repTc || []).filter((c) => tcs.includes(c));
  const use = sel.length ? gs.filter((g) => sel.includes(TC_CATS.includes(g.tc) ? g.tc : "unknown")) : gs;
  const A = aggregate(use), D = diagnose(A, p);
  const C = A.cpl, E = A.errorCounts || {}, myMoves = Object.values(A.phaseMoves || {}).reduce((a, b) => a + b, 0);
  const gAcc = use.map((g) => g.accuracy).filter((x) => x != null), oAcc = use.map((g) => g.oppAccuracy).filter((x) => x != null);
  const accAll = gAcc.length ? +(gAcc.reduce((a, b) => a + b, 0) / gAcc.length).toFixed(1) : null, accOpp = oAcc.length ? +(oAcc.reduce((a, b) => a + b, 0) / oAcc.length).toFixed(1) : null;
  const per100 = (k) => (myMoves ? ` <span class="muted">(${(100 * (E[k] || 0) / myMoves).toFixed(1)}/100 moves)</span>` : "");
  const hist = p.reports.slice(0, 6);
  // the statistics are for players who want them: open by default only on a wide screen for stronger players
  const moreOpen = p.settings.repMore ?? (innerWidth > 900 && p.level !== "new" && p.level !== "rules" && playerElo(p) >= 1500);
  const beginner = p.level === "new" || p.level === "rules";
  const tcBar = tcs.length > 1 ? `<div class="chips" id="repTc"><button class="chip ${sel.length ? "" : "on"}" data-rtc="">All (${gs.length})</button>${tcs.map((c) => `<button class="chip ${sel.includes(c) ? "on" : ""}" data-rtc="${c}">${TC_LABEL[c] || "Unknown"} (${gs.filter((g) => (TC_CATS.includes(g.tc) ? g.tc : "unknown") === c).length})</button>`).join("")}</div>` : "";
  v.innerHTML = `<div class="toolbar">${periodBarHtml(p)}</div>${tcBar}
  ${summaryHtml(A, D, p, use, sel)}
  <section class="card"><div class="kpis"><div><b>${Math.round(A.scorePct)}%</b><span>score</span></div><div><b>${accAll == null ? "–" : Math.round(accAll)}</b><span>accuracy</span></div><div><b>${E.blunder ? (E.blunder / A.games).toFixed(1) : 0}</b><span>blunders<br>a game</span></div></div></section>
  <div class="tiles three">${tile("weak", "weak", "Weak points", "What costs you most")}${tile("patterns", "patterns", "Patterns", "Habits behind it")}${tile("compare", "compare", "Compare", "Then and now")}</div>
  ${beginner && A.games < 20 ? `<div class="card"><h2>Points to work on</h2><p>While you are learning, the same three things decide almost every game:</p><ol>
    <li><b>Don't leave pieces where they can be taken for free.</b> Before every move: after this, can my opponent take something?</li>
    <li><b>Take what is free.</b> Before every move: can I take something, and is it protected?</li>
    <li><b>Look for checks.</b> Sometimes a check is checkmate, for you or for your opponent.</li></ol>
    <p class="small">Practise them in Train → Lessons (the lessons and playing the computer) and Train → Themes (Attack &amp; mate, Defence). Deeper advice about plans and openings appears here after about 20 games.</p></div>` : `<details class="more fold"><summary>All points to work on</summary><div class="card">${D.weaknesses.length ? D.weaknesses.map((w) => `<div class="list-item weak"><b>${esc(w.title)}</b><span class="small">${esc(w.evidence)}</span>
     ${w.drills ? `<ul class="small">${w.drills.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>` : ""}${w.links && w.links.length ? `<div class="small">${w.links.map(([t, u]) => `<a href="${u}" target="_blank" rel="noopener">${esc(t)}</a>`).join(" · ")}</div>` : ""}${ddTheme(w.key) ? `<div style="margin-top:6px"><button class="btn secondary small" data-ddtheme="${ddTheme(w.key)}">In depth: your positions, principles, books & videos</button></div>` : ""}</div>`).join("") : `<p class="muted">Too few games for a firm pattern yet (${A.games} analysed; from about 10 games the weak points here become reliable). What stands out so far: <a href="#" data-go="weak">Weak points</a>.</p>`}</div></details>`}
  <button class="foldrow" id="repMoreBtn" aria-expanded="${moreOpen}">All statistics</button>
  <div id="repMore" class="${moreOpen ? "" : "hidden"}">
  <div class="card"><h2>Overview: ${A.games} game${A.games === 1 ? "" : "s"}${sel.length ? ` <span class="muted small">(${sel.map((c) => (TC_LABEL[c] || "unknown").toLowerCase()).join(" + ")})</span>` : ""}</h2><div class="stats">
    <div class="stat"><div class="v">${A.scorePct}%</div><div class="l">score · won ${np(A.wins, A.games)} · drawn ${np(A.draws, A.games)} · lost ${np(A.losses, A.games)}</div></div>
    <div class="stat"><div class="v">${accAll ?? "–"}</div><div class="l">accuracy (average per game)${accOpp != null ? ` · opponents ${accOpp}` : ""}</div></div>
    <div class="stat"><div class="v">${C?.all?.me ? rng(C.all.me.acpl, C.all.me.lo, C.all.me.hi, C.all.me.games) : "–"}</div><div class="l">average centipawn loss${C?.all?.opp ? ` · opponents ${C.all.opp.acpl}` : " (re-analyse to see it)"}</div></div>
    <div class="stat"><div class="v">${E.blunder || 0}</div><div class="l">blunders${per100("blunder")} · mistakes ${E.mistake || 0}${per100("mistake")} · inaccuracies ${E.inaccuracy || 0}${per100("inaccuracy")}</div></div>
    <div class="stat"><div class="v">${A.conversion.chances ? Math.round(100 * A.conversion.won / A.conversion.chances) + "%" : "–"}</div><div class="l">winning positions converted: ${A.conversion.won} of ${A.conversion.chances}</div></div>
    <div class="stat"><div class="v">${A.resilience.lost ? Math.round(100 * A.resilience.saved / A.resilience.lost) + "%" : "–"}</div><div class="l">lost positions saved: ${A.resilience.saved} of ${A.resilience.lost}</div></div>
  </div>
  <details class="small" style="margin-top:8px"><summary><b>What do these numbers mean?</b></summary>
  <ul>
    <li><b>Score</b> = your points as a percentage: a win is 1 point, a draw ½, a loss 0, divided by the number of games. So it's not a win/loss ratio: draws count for half. 50% means you score as much as your opponents, which is normal when the matchmaking puts you against equally rated players.</li>
    <li><b>Accuracy</b> (0-100) = how close your moves are to Stockfish's best move, with the same formula as Lichess. Accuracy follows the win chance, so small inaccuracies in a balanced position cost more than in a position that's already won. Over a whole game, 90+ is very good; club players in rapid are often between 70 and 85. The phase table uses the plain average per move, which is always higher; the game accuracy weighs the critical moments more, like Lichess.</li>
    <li><b>Centipawn loss (CPL)</b> = how much worse than the engine's best move your move was, in hundredths of a pawn, averaged over your moves (evaluations capped at ±10 pawns, like Lichess). Club players are often around 40-80, masters under 25. The small range next to it is the 95% interval: the fewer games, the wider.</li>
    <li><b>Blunder / mistake / inaccuracy</b>: a move that costs at least 15% / 10% / 5% win chance (Lichess thresholds). Shown as a count and per 100 of your own moves.</li>
    <li><b>Converted / saved</b>: games where your win chance went above 85% (or below 15%), and how they ended.</li>
    <li><b>Analysis depth</b>: ${A.depth ? `Stockfish 19 (lite) looked on average <b>${A.depth} half-moves</b> deep per position` : "unknown for older games"}${A.serverAnalysed ? `; ${A.serverAnalysed} games reused the Lichess server analysis` : ""}. Depth 14-16 reliably finds mistakes and blunders at club level, and depth 18+ is roughly what Lichess uses for a quick server analysis.</li>
  </ul></details></div>
  ${timelineHtml(use)}
  ${phasesHtml(A.phases, A.games, C)}
  ${errMatrixHtml(A)}
  <div class="card"><h2>Strengths</h2>${D.strengths.map((s) => `<div class="list-item strong"><b>${esc(s.title)}</b><span class="small">${esc(s.evidence)}</span></div>`).join("")}</div>
  <div class="card"><h2>Training plan: ${p.hours} h per week <span class="muted small">(about ${Math.max(10, Math.round(((p.hours || 2) * 60) / 7 / 5) * 5)} min a day, the same time as Today on Home; change it in Profile)</span></h2>
    <p class="small muted">Based on GM Kuljasevic's study split (tactics 25 · endgames 25 · middlegame 20 · general 20 · openings 10), shifted toward your weak points. Change your hours per week under Me → Profile.</p>
    ${D.plan.weekly.map((w) => `<div class="list-item ${w.weak ? "weak" : ""}"><b>${esc(w.what)} · ${w.mins} min/week${D.plan.split[w.what] !== undefined ? ` (${Math.round(100 * w.mins / Math.max(1, D.plan.weekly.reduce((a, x) => a + x.mins, 0)))}%)` : ""}${w.weak ? ' <span class="pill mistake">focus</span>' : ""}</b><span class="small">${esc(w.how)}</span></div>`).join("")}</div>
  <div class="card"><h2>Openings</h2><p class="small muted" style="margin-top:-6px">Grouped by opening family. Tap a family to see the variations you actually played.</p>${familyTableHtml(A.families, esc, { tid: "rep" })}
    <p class="small muted">Win chance after the opening below 45%? Then the opening isn't working for you. A low score while the win chance is fine means the problem comes later in the game.</p></div>
  <div class="card"><h2>Repertoire</h2>${repertoireHtml(p, A)}</div>
  <div class="card"><h2>Endgames reached</h2><table><tr><th>Type</th><th>Games</th><th>Score</th><th>Accuracy</th></tr>
    ${Object.entries(A.endgames).map(([t, e]) => `<tr><td>${esc(t)}</td><td>${e.games}</td><td>${e.scorePct}%</td><td>${e.acc}</td></tr>`).join("") || "<tr><td colspan=4 class='muted'>No endgames reached yet</td></tr>"}</table><p class="small muted">Classified by the material left when the endgame starts; an endgame can count under one type only.</p></div>
  ${hist.length > 1 ? `<div class="card"><h2>Progress</h2><div class="scroll"><table><tr><th>Date</th><th>Games</th><th>Score</th><th>Opening</th><th>Middlegame</th><th>Endgame</th><th>Top error</th></tr>
    ${hist.map((h) => `<tr><td>${h.date}</td><td>${h.summary.games}</td><td>${h.summary.scorePct}%</td>${["opening", "middlegame", "endgame"].map((x) => `<td>${h.summary.phaseAcc[x] ?? "–"} / ${h.summary.per100[x] ?? "–"}</td>`).join("")}<td class="small">${esc(h.summary.topTags[0] || "")}</td></tr>`).join("")}</table></div><p class="small muted">Per phase: accuracy / errors per 100 moves.</p></div>` : ""}
  </div>`;
  bindGo(v); bindRepertoire(v, p); bindFamilyTable(v); bindPeriodBar(v, p, "report");
  // tap a chart point: show its value under the charts (phones have no hover)
  v.querySelectorAll(".spark .hit").forEach((c) => (c.onclick = () => { const t = $("#sparkTip", v); if (t) t.textContent = c.querySelector("title")?.textContent || ""; }));
  $("#repMoreBtn", v).onclick = () => { p.settings.repMore = !moreOpen; save(); const y = scrollY; go("report"); scrollTo(0, y); };
  v.querySelectorAll("[data-sumgo]").forEach((b) => (b.onclick = () => go(b.dataset.sumgo, JSON.parse(b.dataset.sumarg || "null") || undefined)));
  // a mistake opens in its own game (replay at that move) when the game is stored, else on the board
  v.querySelectorAll("[data-errfen]").forEach((b) => (b.onclick = (ev) => { ev.preventDefault(); const fen = b.dataset.errfen;
    const g = Object.values(p.games).find((x) => x.san && x.errors.some((e) => e.fen === fen)); const e = g && g.errors.find((x) => x.fen === fen);
    if (g) go("mygames", { id: g.id, ply: e.ply ?? (e.moveNo - 1) * 2 + (g.color === "w" ? 0 : 1) }); else go("board", { fen }); }));
  v.querySelectorAll("[data-ddtheme]").forEach((b) => (b.onclick = () => go("weak", { theme: b.dataset.ddtheme })));
  $("#toWeak", v) && ($("#toWeak", v).onclick = (e) => { e.preventDefault(); go("weak"); });
  v.querySelectorAll(".insh [data-go], a[data-go=\"weak\"]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); go(a.dataset.go); }));
  v.querySelectorAll("[data-rtc]").forEach((b) => (b.onclick = () => { const c = b.dataset.rtc;
    p.settings.repTc = !c ? [] : sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c]; save(); go("report"); }));
}
function repertoireHtml(p, A) {
  const r = p.repertoire;
  const sug = suggestStyle(A);
  return `<div class="form">
    <label class="f">As White<input id="rp_white" value="${esc(r.white)}" placeholder="e.g. 1.e4, Italian"></label>
    <label class="f">Against 1.e4<input id="rp_vsE4" value="${esc(r.vsE4)}" placeholder="e.g. Caro-Kann"></label>
    <label class="f">Against 1.d4 / other<input id="rp_vsD4" value="${esc(r.vsD4)}" placeholder="e.g. QGD"></label></div>
    <label class="f" style="margin-top:8px">Notes / key lines<textarea id="rp_notes" placeholder="Main ideas, plans, lines to remember…">${esc(r.notes)}</textarea></label>
    <div class="row" style="margin-top:8px"><button class="btn secondary" id="rpSave">Save repertoire</button></div>
    <h3>Starter repertoires</h3><p class="small muted">Only if you're starting from scratch or want to switch: a repertoire you know well is usually worth more than a new one. ${esc(sug.reason)} For openings that fit your player type, see Openings and Me → My playing style.</p>
    ${REPERTOIRES.map((x, i) => `<div class="list-item ${x.style === sug.style ? "strong" : ""}"><b>${esc(x.style)}${x.style === sug.style ? " · fits your mistakes" : ""}</b>
      <span class="small">White: ${esc(x.white)} · vs 1.e4: ${esc(x.vsE4)} · vs 1.d4: ${esc(x.vsD4)}</span><div class="small muted">${esc(x.why)}</div>
      <button class="btn secondary small" data-rep="${i}" style="margin-top:6px">Use this</button></div>`).join("")}`;
}
function suggestStyle(A) {
  const t = A.tags || {}, tot = Object.values(t).reduce((a, b) => a + b, 0) || 1;
  const tactical = ((t["hung material / allowed tactic"] || 0) + (t["missed tactic / forcing move"] || 0) + (t["allowed mate"] || 0)) / tot;
  if (tactical >= 0.5) return { style: "Solid / positional", reason: "Many of your errors are tactical (missed or allowed tactics). A solid repertoire with recognisable structures gives you calmer positions while you train tactics." };
  if ((A.phaseAcc.middlegame || 0) >= 85 && (t["positional / planning"] || 0) / tot < 0.3) return { style: "Sharp / tactical", reason: "Your middlegame is accurate and you make few positional errors, so you can handle sharp, unbalanced positions." };
  return { style: "Classical / all-round", reason: "A classical repertoire teaches the most important principles and suits an all-round profile." };
}
function bindRepertoire(v, p) {
  $("#rpSave", v).onclick = () => { p.repertoire = { white: $("#rp_white").value, vsE4: $("#rp_vsE4").value, vsD4: $("#rp_vsD4").value, notes: $("#rp_notes").value }; save(); logEvent("repertoire", "Repertoire updated"); toast("Saved"); };
  v.querySelectorAll("[data-rep]").forEach((b) => (b.onclick = () => { const x = REPERTOIRES[+b.dataset.rep]; $("#rp_white").value = x.white; $("#rp_vsE4").value = x.vsE4; $("#rp_vsD4").value = x.vsD4; toast("Filled in. Click 'Save repertoire'."); }));
}
async function copy(text) { try { await navigator.clipboard.writeText(text); toast("Copied"); } catch { prompt("Copy this text:", text); } }

// ------------------------------------------------------------------ TRAINING (step 6)
const MODULE_MAP = {
  "missed tactic / forcing move": ["Attack & mate", "Sacrifice", "Calculation"],
  "hung material / allowed tactic": ["Defence", "Quiet moves"],
  "allowed mate": ["Defence", "kingsafety"],
  "positional / planning": ["coordination", "prophylaxis", "space", "structure"],
  "endgame technique": ["Endgame", "technique"],
  "threw away winning position": ["technique", "prophylaxis"],
  "missed mate": ["Attack & mate"],
};
const MOD_LABEL = (c) => POS_GROUPS[c] || (c === "style" ? "Style positions" : c);
// the theme that fits your costliest kind of mistake
function firstTheme() { const p = P(), gs = periodGames(p); if (p.level === "new" || !gs.length) return "Attack & mate"; for (const t of Object.keys(aggregate(gs).tags)) if (MODULE_MAP[t]?.length) return MODULE_MAP[t][0]; return "Attack & mate"; }
function training(v) {
  const p = P();
  const gs = periodGames(p);
  const A = gs.length ? aggregate(gs) : null, D = A ? diagnose(A, p) : null;
  const rec = [], why = {};
  if (A) {
    for (const t of Object.keys(A.tags)) for (const m of MODULE_MAP[t] || []) if (!rec.includes(m)) { rec.push(m); why[m] = `your games show ${t} errors`; }
    const worst = Object.keys(A.seriousPer100).sort((a, b) => A.seriousPer100[b] - A.seriousPer100[a])[0];
    if (worst === "endgame" && !rec.includes("Endgame")) rec.unshift("Endgame");
  }
  const lastTest = (p.tests || []).filter((t) => t.done && Object.keys(t.result?.cats || {}).length).slice(-1)[0];
  if (p.level === "new") rec.splice(0, rec.length, "Attack & mate", "Defence", "Endgame"); // beginners: mates, not losing pieces, the basic endgames
  else if (!rec.length) rec.push("Attack & mate", "Calculation", "Defence"); // no data yet: the basics that decide most games
  if (lastTest?.result) Object.entries(lastTest.result.cats).sort((a, b) => a[1].rating - b[1].rating).slice(0, 3).forEach(([c]) => { if (!rec.includes(c)) rec.unshift(c); });
  const all = TAC_CATS.concat(Object.keys(POS_GROUPS)).concat(["style", "Deep calculation"]);
  const prog = (c) => { const x = (p.practice || {})[c]; return x ? `${x.solved}/${x.n} solved · level ≈ ${Math.round(x.est)}` : "not started yet"; };
  const duePz = Object.values(p.puzzles).filter((x) => !x.due || x.due <= today()).length;
  v.innerHTML = `<div class="card"><h2>Your training</h2>
    <p class="small">${A || lastTest ? `Based on ${A ? `your ${A.games} analysed game${A.games === 1 ? "" : "s"} (${esc(periodLabel(periodOf(p)).toLowerCase())})` : "your test"}${A && lastTest ? " and your last test" : ""}. Every day: the daily routine below. With extra time: the modules, top first (they target your weak points).` : `No games or test yet, so these are the basics that decide most games. Add your games (Games → Add games) and this plan adapts to your own mistakes.`}</p>
    ${p.level === "new" ? (LESSONS.every((l) => (p.learn || {})[l.id]) ? `<div class="feedback info small" style="margin:8px 0">You know the rules now. Next: <b>play the computer</b> a few times a week (go up a level after a win) and do the <b>Attack &amp; mate</b> module below: it starts at your level. <a href="#" data-go="learn">Play the computer</a></div>` : `<div class="feedback info small" style="margin:8px 0">New to chess? Start with <a href="#" data-go="learn"><b>Learn the basics</b></a>: the rules, with exercises.</div>`) : ""}
    ${rec.length ? (() => { const WHY = { "hung material / allowed tactic errors": "You leave pieces unprotected", "missed tactic / forcing move errors": "You miss chances to win something", "allowed mate errors": "You allow mates", "endgame technique errors": "You let good endgames slip", "positional / planning errors": "Your pieces lack a plan", "threw away winning position errors": "You let wins slip away", "missed mate errors": "You miss mates" };
      const gr = new Map(); rec.slice(0, 6).forEach((c) => { const w = why[c] ? why[c].replace(/^your games show /, "") : ""; const k = WHY[w] || (w ? w[0].toUpperCase() + w.slice(1) : "Start here"); gr.set(k, [...(gr.get(k) || []), c]); });
      return [...gr].map(([k, cs]) => `<h3>${esc(k)}</h3>${cs.map((c) => `<div class="list-item"><div class="row nw" style="justify-content:space-between"><span><b>${esc(MOD_LABEL(c))}</b> <span class="small muted">${[THEME_ABOUT[c], (p.practice || {})[c] ? prog(c) : ""].filter(Boolean).join(" · ")}</span></span><button class="btn small ${c === rec[0] ? "" : "secondary"}" data-prac="${esc(c)}">Train</button></div></div>`).join("")}`).join(""); })() : `<p class="muted small">Analyse games or take the test first.</p>`}
    <details class="more"><summary>Daily routine (about ${Math.max(10, Math.round(((p.hours || 2) * 60) / 7 / 5) * 5)} min a day)</summary><ol class="small">${dailyItems(p, topTheme(p)).map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
    <p class="small muted">The same plan is on Today on Home (with buttons) and in Insights. More time? Do 10 positions a day from the first module below.</p></details>
    ${D ? `<h3>Weekly schedule</h3>${D.plan.weekly.map((w) => `<div class="list-item ${w.weak ? "weak" : ""}"><b>${esc(w.what)} · ${w.mins} min/week</b><span class="small">${esc(w.how)}</span></div>`).join("")}` : ""}</div>
    <div class="card"><h2>All modules</h2><div class="scroll"><table>${all.map((c) => `<tr><td>${esc(MOD_LABEL(c))}</td><td class="small muted">${TAC_CATS.includes(c) || c === "Deep calculation" ? "tactical" : c === "style" ? "style" : "positional"}</td><td class="small">${prog(c)}</td><td><button class="btn secondary small" data-prac="${esc(c)}">Train</button></td></tr>`).join("")}</table></div></div>`;
  v.querySelectorAll("[data-prac]").forEach((b) => (b.onclick = () => go("practice", { cat: b.dataset.prac })));
  v.querySelectorAll("[data-go]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); go(a.dataset.go); }));
}

let lastSkipNote = "";
// ------------------------------------------------------------------ WEAK POINTS IN DEPTH
// which deep-dive theme a point from the diagnosis belongs to
function ddTheme(key = "") {
  const m = /^err-(opening|middlegame|endgame)-(\w+)$/.exec(key);
  if (m) return m[2] === "positional" && m[1] === "opening" ? "opening" : m[2];
  if (/^phase-endgame/.test(key)) return "technique";
  if (/^phase-opening|^op-/.test(key)) return "opening";
  if (/missed tactic|hung|mate/.test(key)) return "tactical";
  if (/time/.test(key)) return "time";
  if (/positional/.test(key)) return "positional";
  if (/endgame/.test(key)) return "technique";
  return null;
}
function weak(v, arg) {
  const p = P();
  if (!realGames(p).length) { v.innerHTML = `<div class="card"><h2>Weak points in depth</h2><p>Analyse your games first (Games → Add games): this page is built from your own mistakes.</p><button class="btn" id="g">Load games</button></div>`; $("#g").onclick = () => go("games"); return; }
  const pg = periodGames(p);
  const ranked = Object.keys(THEMES).map((k) => ({ k, ...themeData(p, k, pg) })).sort((a, b) => b.lost - a.lost);
  p.settings ||= {};
  const key = (arg && arg.theme) || p.settings.weakTheme || ranked.find((r) => r.errs.length)?.k || "tactical";
  const elo = playerElo(p);
  const begNote = (p.level === "new" || p.level === "rules") && realGames(p).length < 20 ? `<div class="feedback info" style="margin-bottom:12px"><b>Still learning the game?</b> ${Object.keys(p.games).length} game${Object.keys(p.games).length === 1 ? "" : "s"} is too few to draw conclusions, and much below is advice for club players. For now: don't leave pieces unprotected, take what is free, and look for checks. Practise in Train → Lessons and by playing the computer.</div>` : "";
  const top0 = ranked[0];
  v.innerHTML = `${begNote}${top0?.n ? kingSays(`<p>Start with <b>${top0.k === "tactical" ? "tactics you miss or allow" : esc(THEMES[top0.k].title.toLowerCase())}</b>. Nothing costs you more points.</p>`, "think") : ""}${ranked.filter((r) => r.n).length < 2 ? periodBarHtml(p) : `<div class="card"><div class="cardhead"><h2>What to train first</h2><a href="#" id="toPat">Patterns ›</a></div><p class="small muted" style="margin-top:-6px">Your mistakes and blunders, grouped by what went wrong, from most to least costly. Tap one to see the patterns in your games, your own positions, the principles to follow and where to learn more.</p>${periodBarHtml(p)}
    <div class="ddrank">${ranked.filter((r) => r.n || r.k === key).map((r, i) => `<button class="ddr ${r.k === key ? "on" : ""}" data-theme="${r.k}"><span class="ddn">${i + 1}</span><span><b>${esc(THEMES[r.k].title)}</b><br><span class="small">${r.k === "time" && !r.n && !realGames(p).some((g) => (g.errors || []).some((e) => e.clock != null)) ? "no clock data" : `${r.n} error${r.n === 1 ? "" : "s"} `}</span><span class="cost"><i style="width:${Math.max(4, Math.round(100 * (r.lost || 0) / (ranked[0].lost || 1)))}%"></i></span></span></button>`).join("")}</div>
    <p class="small muted">"Points a game" = the win chance (in %) your own errors of that kind cost you per game (your opponents' errors not subtracted). Start at the top: that's where the most points are.</p></div>`}
    <div id="ddbody">${deepDiveHtml(p, key, esc, elo, pg)}</div>`;
  bindPeriodBar(v, p, "weak", arg);
  if ($("#toPat", v)) $("#toPat", v).onclick = (e) => { e.preventDefault(); go("patterns"); };
  v.querySelectorAll("[data-theme]").forEach((b) => (b.onclick = () => { p.settings.weakTheme = b.dataset.theme; save(); go("weak", { theme: b.dataset.theme }); }));
  v.querySelectorAll("[data-ddfen]").forEach((b) => (b.onclick = () => go("board", { fen: b.dataset.ddfen })));
  v.querySelectorAll("[data-ddgo]").forEach((b) => (b.onclick = () => { const a = JSON.parse(b.dataset.ddarg || "null"); go(b.dataset.ddgo, a || undefined); }));
}

// ------------------------------------------------------------------ PUZZLES
// exercises from a coach review (missed tactics, key moments, endgame technique) into the spaced-repetition puzzles
// what players of this level find (humanview.js), for one stored review; the labels of the own mistakes also order the training
function humanFor(key, data, side, saved, change) {
  const p = P(), gid = key.slice(key.indexOf("|") + 1), H = humanOf(data, { side, saved, game: p?.games?.[gid], profile: p, change, always: (sys) => p?.humanShift?.[sys] || 0, setAlways: (sys, n) => { if (p) { p.humanShift = { ...(typeof p.humanShift === "object" ? p.humanShift : {}), [sys]: n }; save(); } }, keep: (x) => CR.human.set(key, x), judged: (list) => humanJudged(p, gid, list) });
  H.MB = HUMAN_MB; Object.defineProperty(H, "asked", { get: () => humanWanted.get() === "0" });
  return H;
}
function humanJudged(p, gid, list) {
  if (!p) return;
  if (!list.length) { if (p.human?.[gid]) { delete p.human[gid]; save(); } return; }
  const by = Object.fromEntries(list.map((x) => [x.fen, x]));
  (p.human ||= {})[gid] = { n: list.length, find: list.filter((x) => x.key === "find").length, at: p.games?.[gid]?.date || p.human[gid]?.at || today() };
  for (const z of Object.values(p.puzzles)) { const x = by[z.fen]; if (x) z.hum = { key: x.key, F: x.F, up: x.up, loss: x.loss }; }
  (p.humanFen ||= {}); for (const x of list) p.humanFen[x.fen] = { key: x.key, F: x.F, up: x.up, loss: x.loss };
  for (const x of list) if (x.after) { const key = "hr:" + x.after.fen, on = x.after.on && !(x.F >= 0.6); if (!on) { if (p.puzzles[key] && !p.puzzles[key].attempts) delete p.puzzles[key]; } else if (!p.puzzles[key]) p.puzzles[key] = { key, fen: x.after.fen, played: "?", best: x.after.answer, bestLine: x.after.line, game: "coach review", moveNo: +x.after.fen.split(" ")[5], color: x.after.fen.split(" ")[1], phase: "review", tags: ["refutation"], spot: x.after.played, hum: { key: "hard", F: x.F, loss: x.loss, own: x.fen }, evalBefore: x.after.before, drop: 0, hint: "Few opponents at your level find this.", why: "", rule: "", box: 0, due: today() }; }
  const ks = Object.keys(p.humanFen); for (const k of ks.slice(0, Math.max(0, ks.length - 600))) delete p.humanFen[k];
  save();
}
function addReviewPuzzles(list) {
  const p = P(); if (!p) return 0; let n = 0;
  for (const x of list || []) {
    if (!x.fen || !x.answer) continue;
    const key = "rv:" + x.fen;
    if (p.puzzles[key] || Object.values(p.puzzles).some((z) => z.fen === x.fen && z.best === x.answer)) continue;
    let line = x.answer; try { const c = new Chess(x.fen); c.move(x.answer); line = x.line || x.answer; } catch { continue; }
    p.puzzles[key] = { key, fen: x.fen, played: "?", best: x.answer, bestLine: line, game: x.game || "coach review", moveNo: +x.fen.split(" ")[5], color: x.fen.split(" ")[1], phase: x.tag === "endgame technique" ? "endgame" : "review", tags: [x.tag || "review"], evalBefore: 0, drop: 0, hint: x.hint || "", why: x.why || "", rule: x.rule || "", box: 0, due: today(), ...(p.humanFen?.[x.fen] ? { hum: p.humanFen[x.fen] } : {}) };
    n++;
  }
  if (n) save();
  return n;
}

// first the mistakes that players of this level avoid, last what is above the level (human.js, trainOrder); later: only what can wait
function inOrder(p, list, later = false) {
  const punish = new Set(Object.values(p.puzzles).filter((z) => z.spot && z.hum?.own).map((z) => z.hum.own)), seen = {}; for (const z of Object.values(p.puzzles)) if (z.pat) (seen[z.pat] ||= new Set()).add(z.game);
  return trainOrder(list.map((z) => ({ ...(z.hum || {}), loss: z.hum?.loss ?? z.drop ?? 0, fails: z.fails || 0, seen: seen[z.pat]?.size || 0, due: z.last ? z.due : null, z })))
    .filter((x) => !!(x.later || x.task === "refute") === !!later && !(x.task === "refute" && !x.z.spot && !x.z.last && punish.has(x.z.fen))).map((x) => x.z);      // the punishment replaces the own move
}

// what the reviews said about the own mistakes, over the games, and what waits for later
function humanCard(p, later, on, hide) {
  if (hide) return "";
  const gs = Object.values(p.human || {}).sort((a, b) => (a.at < b.at ? 1 : -1)).slice(0, 20), t = across(gs.length, gs.reduce((s, g) => s + g.n, 0), gs.reduce((s, g) => s + g.find, 0));
  if (!t && !later && !on) return "";
  return `<div class="card"><h2>${on ? "For later" : "What to train first"}</h2>${t ? `<p>${esc(t)}</p>` : ""}${on ? `<p class="small">These are above your level now: mistakes that most players around your rating make too, and punishments that few of them find.</p><button class="btn small secondary" id="pzLater">Back to the first ones</button>` : later ? `<p class="small">First the mistakes you could have avoided. ${later} ${later === 1 ? "position" : "positions"} above your level can wait.</p><button class="btn small secondary" id="pzLater">Train those now</button>` : ""}</div>`;
}

// before the move: what is loose, what is the threat? The player answers in his head, one tap shows the answer and marks the pieces
function askFirst(cur, brd) {
  const box = document.createElement("div"); box.className = "feedback info small pfirst";
  box.innerHTML = `<b>First look:</b> what is in danger, and what does the other side threaten? <button class="btn small secondary">Check yourself</button>`;
  $("#pfb").append(box);
  box.querySelector("button").onclick = async (e) => {
    e.target.disabled = true; let t = null;
    if (!inCheck(cur.fen)) try { const f = nullFen(cur.fen), c = new Chess(f), [[now], [z]] = await Promise.all([analyseMemo(cur.fen, { movetime: 900 }), analyseMemo(f, { movetime: 500 })]);
      if (z?.pv?.[0]) { const m = c.move({ from: z.pv[0].slice(0, 2), to: z.pv[0].slice(2, 4), promotion: z.pv[0][4] }); t = { san: m.san, mate: z.mate != null && z.mate > 0, gain: lineToCp(z) < 80 ? 0 : (lineToCp(z) + lineToCp(now)) / 100 }; }
    } catch { /* in check: the turn cannot be passed on */ }
    if (!box.isConnected) return;
    const a = firstLook(cur.fen, t); box.innerHTML = `<b>First look.</b> ${a.text.map(esc).join(" ")}`; brd.setMarks(a.marks);
  };
}

function puzzles(v, arg) {
  const p = P();
  // from "Weak points": only the positions of one kind of error (all of them, not only the ones due)
  // from "Patterns": one pattern (or "*": all of them, the name is told afterwards); list: positions from other games
  const pat = arg && arg.pattern, pats = pat && pat.includes(",") ? pat.split(",") : null;
  const PNAME = pats ? `your top ${pats.length} patterns, mixed` : pat && pat !== "*" ? PATTERN_NAMES[pat]?.[0] : "all your patterns, mixed";
  const flt = pat ? (x) => x.pat && (pat === "*" || (pats ? pats.includes(x.pat) : x.pat === pat)) : arg && (arg.cause || arg.phase) ? (x) => (arg.cause ? themeOf(x) === arg.cause || (arg.cause === "positional" && themeOf(x) === "opening") : true) && (arg.phase ? x.phase === arg.phase : true) : null;
  const all = (arg && arg.list) || Object.values(p.puzzles).filter((x) => !flt || flt(x));
  const ready = (x) => !x.due || x.due <= today();
  const due = pat ? (all.some(ready) ? all.filter(ready) : all.slice()).sort((a, b) => (a.box || 0) - (b.box || 0) || (b.drop || 0) - (a.drop || 0)) : (flt ? all : inOrder(p, all.filter((x) => !x.due || x.due <= today()), arg?.later));
  const later = pat || flt ? 0 : inOrder(p, all.filter((x) => !x.due || x.due <= today()), true).length;
  if (!all.length && flt) { v.innerHTML = `<div class="card"><h2>Puzzles from your own games</h2><p>None of your saved puzzles is of this kind yet. Your biggest mistakes become puzzles each time a report is made.</p><button class="btn" id="g">Show all puzzles</button></div>`; $("#g").onclick = () => go("puzzles"); return; }
  if (!all.length) { v.innerHTML = `<div class="card"><h2>Puzzles from your own games</h2><p>Analyse games first: your biggest mistakes become puzzles here.</p><button class="btn" id="g">Import games</button></div>`; $("#g").onclick = () => go("games"); return; }
  const known = all.filter((x) => (x.box || 0) >= 4).length;
  v.innerHTML = `<div class="two"><div><div id="pinfo" class="ptask"></div><div id="pb"></div><div id="plb"></div><div class="row pbtns" style="margin-top:8px"><button class="btn" id="pCheck">Check my move</button><button class="btn secondary" id="hint">Hint</button><button class="btn secondary" id="show">Solution</button><button class="btn secondary" id="next">Next</button></div>
    <div id="pfb"></div>
    <details class="pmore"><summary>More help</summary><div class="row" style="margin-top:8px"><button class="btn secondary" id="pRead">Read the position</button><button class="btn secondary" id="pSheet">Checklist</button><button class="btn secondary" id="pWhy">Explain the solution</button><button class="btn secondary" id="explore">Open on Board</button></div></details>
    <div id="pWhyOut"></div>
    <div class="card hidden" id="pReadOut" style="margin-top:12px"></div><div class="card hidden" id="pSheetOut" style="margin-top:12px"></div></div>
    <div><div class="card"><h2>${arg && arg.list ? "Positions from other games" : "Your mistakes as puzzles"}</h2>${flt ? `<div class="feedback info small">Only ${pat ? `<b>${esc(PNAME)}</b>${arg.daily ? ", your portion for today" : arg.list ? ", in positions from other players" : ""}` : arg.cause ? esc(THEMES[arg.cause]?.title.toLowerCase() || arg.cause) : esc(arg.phase) + " mistakes"}. <a href="#" id="pzAll">Show all puzzles</a></div>` : ""}<div class="small muted" id="pzCount">${pat ? `${due.length} position${due.length === 1 ? "" : "s"} in this session` : flt ? `${all.length} positions` : `${due.length} due · ${all.length} total · ${known} known (solved 4 times in a row)${due.length > 10 ? " · Home plans 10 a day; the rest wait their turn" : ""}`}</div>
    ${humanCard(p, later, arg?.later, !!flt)}
    <details class="how"><summary>How this works</summary><p>${arg && arg.list ? "These positions come from other players' games (Lichess puzzles) with the same pattern as your mistakes." : "Every position comes from your own game, at the moment you went wrong."} Put your move <b>and the line you expect</b> on the board: the pieces stay where they are, every move is written down. A move for the other side starts an extra line (another defence or another idea). Press <b>Check my move</b> and Stockfish judges your main line (★) and the extra lines. Find the best move. Get it right and you'll see it again after 1, 3, 7, 21 and 60 days. Get it wrong and it comes back tomorrow. Ask yourself first: <b>what does my opponent threaten, and what checks, captures and threats do I have?</b></p></details></div></div></div>`;
  if ($("#pzLater")) $("#pzLater").onclick = () => go("puzzles", arg?.later ? undefined : { later: true });
  const brd = new Board($("#pb"), { orientation: "w" });
  let testing = null, cur = null, idx = 0, solved = false, tries = 0, lb = null;
  const lock = () => { if (lb) { lb.destroy(); lb = null; $("#plb").innerHTML = ""; } brd.locked = true; $("#pCheck").disabled = true; };
  const show = () => {
    cur = due[idx]; solved = false; tries = 0; $("#pfb").innerHTML = cur?.hint ? `<div class="small muted">Hint: ${esc(cur.hint)}</div>` : "";
    if (!cur) { $("#pinfo").innerHTML = `<div class="feedback ok">${pat ? "That was this session. Well done! What you missed comes back tomorrow; what counts is your next games." : "No more puzzles due today. Well done! Come back tomorrow, or practise endgames."}</div>`; lock(); return; }
    brd.locked = false; brd.setFen(cur.fen); brd.setOrientation(cur.fen.split(" ")[1]); if (idx > 0) { const pi = $("#pinfo"); if (pi && pi.getBoundingClientRect().top < 0) pi.scrollIntoView({ block: "start", behavior: "smooth" }); }
    if (lb) lb.destroy();
    lb = new LineBuilder({ board: brd, rootFen: cur.fen, el: $("#plb"), esc }); $("#pCheck").disabled = false;
    // think-time: let the engine already evaluate the position and the best move
    getEngine().cancel();
    analyseMemo(cur.fen, { movetime: 900 }).then(([b]) => { if (b?.pv[0]) { const c = new Chess(cur.fen); try { c.move({ from: b.pv[0].slice(0, 2), to: b.pv[0].slice(2, 4), promotion: b.pv[0][4] }); if (!c.isGameOver()) analyseMemo(c.fen(), { movetime: 900 }); } catch {} } });
    // the answer that was stored came from a quick analysis: test it once, and take the engine's move when it does not hold up
    testing = null;
    if (cur.pat && !cur.bank && !cur.sure) { const it = cur; testing = (async () => { try {
      const t = new Chess(it.fen), m = t.move(it.best), g = await gradeMove(it.fen, m.from + m.to + (m.promotion || ""));
      if (g.drop >= 5 && g.bestLine) { it.best = g.bestLine.split(" ")[0]; it.bestLine = g.bestLine; it.ptext = ""; }
      it.sure = true; save();
    } catch (e) { console.warn(e); } })(); }
    const side = cur.fen.split(" ")[1] === "w" ? "White" : "Black";
    const ev = cur.evalBefore, evTxt = Math.abs(ev) >= 90 ? (ev > 0 ? "you have a forced mate" : "you are getting mated") : Math.abs(ev) < 0.7 ? `about equal` : p.level === "new" ? (ev >= 3 ? "you are clearly winning" : ev > 0 ? "you are a bit better" : ev <= -3 ? "you are clearly losing" : "you are a bit worse") : `you are ${ev > 0 ? "better" : "worse"} (Stockfish ${ev > 0 ? "+" : ""}${ev})`;
    $("#pinfo").innerHTML = `${kingFace()}<b>${side === "White" ? "White" : "Black"}: ${cur.spot ? `${esc(cur.spot)} was a mistake. How do you punish it?` : cur.bank ? "find the winning move" : "find a better move"}</b> <span class="small muted">${cur.bank ? `From another game (Lichess puzzle, rated ${cur.r}).` : String(cur.key || "").startsWith("rv:") ? `From the coach review of ${esc(cur.game || "a game")}, move ${cur.moveNo}.` : cur.spot ? `Move ${cur.moveNo} of your game, seen from the other side.` : `Move ${cur.moveNo} of your game, ${evTxt}.`}</span><br><span class="small muted">${cur.bank ? "" : cur.spot ? "You made this mistake: see what your opponent could do, and you will not allow it again." : String(cur.key || "").startsWith("rv:") ? "" : cur.played === "?" ? "Your own position." : `In the game you played <b>${esc(cur.played)}</b>${cur.game && cur.game.startsWith("http") ? ` · <a href="${esc(cur.game)}" target="_blank" rel="noopener">game</a>` : ""}.`}</span>`;
    if (!cur.bank) askFirst(cur, brd);
    $("#pReadOut").classList.add("hidden"); $("#pSheetOut").classList.add("hidden"); $("#pWhyOut").innerHTML = "";
  };
  $("#pCheck").onclick = async () => {
    if (!cur || solved || !lb) return;
    const main = lb.lines[lb.main];
    if (!main || !main.moves.length) { $("#pfb").innerHTML = `<div class="feedback info">Put at least your first move on the board.</div>`; return; }
    const btn = $("#pCheck"); btn.disabled = true; tries++;
    $("#pfb").innerHTML = `<div class="feedback info">Stockfish is checking your lines…</div>`;
    const first = main.moves[0];
    const g = await gradeMove(cur.fen, first.uci);
    const ok = g.drop < 5 || first.san === cur.best;
    let lineHtml = "";
    if (main.moves.length >= 2) {
      const r = await checkLine(gradeMove, cur.fen, main.moves, { ms: 400, maxPlies: 8 });
      lineHtml += `<p class="small" style="margin-top:6px"><b>Your main line</b> ${esc(fmtLine(cur.fen, main.moves))}: ${r.stopped !== null ? "breaks down" : r.holds ? "holds up ✓" : "partly OK"}<br>${esc(r.notes.join(" · "))}</p>`;
    }
    const sides = lb.sideLines();
    if (ok && (sides.length || main.moves.length)) { // extra lines only matter once the first move is right
      try { const rep = await sideReport({ gradeMove, eng: getEngine(), root: cur.fen, main: main.moves, sides, ms: 400 }); lineHtml += sideReportHtml(rep, esc, cur.fen, main.moves); } catch (e) { console.warn(e); }
    }
    if (ok) {
      solved = true; srs(cur, tries === 1);
      $("#pfb").innerHTML = `<div class="feedback ok"><b>${esc(first.san)}: correct!</b> ${tries > 1 ? "(on attempt " + tries + ")" : ""}${p.level === "new" ? "" : `<br><span class="small">${g.bestLine.split(" ")[0] === first.san ? `Engine line: ${esc(g.bestLine)}` : `Just as good. Stockfish's own first choice: ${esc(g.bestLine)}`}</span>`}${lineHtml}</div>${p.level === "new" ? "" : tagHelp(cur)}`;
      logEvent("puzzle", `Puzzle (move ${cur.moveNo}) ${tries === 1 ? "solved" : "solved on attempt " + tries}`); lock();
    } else {
      $("#pfb").innerHTML = `<div class="feedback no"><b>${esc(first.san)}</b> isn't it (you lose ${g.drop.toFixed(0)}% win chance: ${esc(g.verdict)}). ${tries < 2 ? "Change your lines and check again." : "Look at the solution."}${lineHtml}</div>`;
      if (tries >= 2) { srs(cur, false); solved = true; logEvent("puzzle", `Puzzle (move ${cur.moveNo}) not solved`); lock(); } else btn.disabled = false;
    }
    if (solved && cur.bank && !cur.lastOk && !p.puzzles[cur.key]) p.puzzles[cur.key] = cur;      // not solved: it comes back like your own
    save();
  };
  $("#hint").onclick = async () => { if (!cur) return; await testing; const m = new Chess(cur.fen).move(cur.best); $("#pfb").innerHTML = `<div class="feedback info">Hint: look at your ${pieceName(m.piece)} on ${m.from}${m.captured ? " (it can capture something)" : ""}${m.san.includes("+") ? ", with check" : ""}.</div>`; };
  $("#show").onclick = async () => { if (!cur) return; if (testing) { $("#pfb").innerHTML = `<div class="feedback info">Stockfish checks the solution…</div>`; const w = cur; await testing; if (cur !== w) return; } const m = new Chess(cur.fen).move(cur.best); lock(); brd.setFen(cur.fen); brd.setArrows([{ from: m.from, to: m.to }]); if (!solved) { srs(cur, false); save(); solved = true; } $("#pfb").innerHTML = `<div class="feedback info">Solution: <b>${esc(cur.best)}</b>, line ${esc(cur.bestLine)}</div>${tagHelp(cur)}`; brd.locked = true; };
  $("#explore").onclick = () => cur && go("board", { fen: cur.fen });
  $("#next").onclick = () => { idx++; show(); };
  const pa = $("#pzAll"); if (pa) pa.onclick = (e) => { e.preventDefault(); go("puzzles"); };
  $("#pWhy").onclick = async () => {
    if (!cur) return; const out = $("#pWhyOut"); const m = new Chess(cur.fen).move(cur.best);
    out.innerHTML = `<div class="feedback info small">Stockfish is working out why ${esc(cur.best)} is the move…</div>`;
    const sheet = $("#pSheetOut"); const notes = sheet && !sheet.classList.contains("hidden") ? [...sheet.querySelectorAll("textarea, input")].map((x) => x.value).join(" ") : "";
    try { out.innerHTML = explainHtml(await explainMove(getEngine(), cur.fen, m.from + m.to + (m.promotion || ""), notes, "", (() => { const t = new Chess(cur.fen); const u = []; for (const x of (cur.bestLine || "").split(" ").filter(Boolean)) { try { const y = t.move(x); u.push(y.from + y.to + (y.promotion || "")); } catch { break; } } return u.length ? u : null; })()), esc); } catch (e) { out.innerHTML = ""; console.warn(e); }
    if (!solved) { srs(cur, false); save(); solved = true; lock(); }
  };
  $("#pRead").onclick = () => { if (!cur) return; const o = $("#pReadOut"); o.classList.toggle("hidden"); if (!o.classList.contains("hidden")) o.innerHTML = `<h2>Read the position</h2>` + readerHtml(cur.fen); };
  $("#pSheet").onclick = () => { if (!cur) return; const o = $("#pSheetOut"); o.classList.toggle("hidden"); if (!o.classList.contains("hidden")) thinkSheet(o, () => cur.fen, { source: "puzzle", title: `Puzzle: move ${cur.moveNo}${cur.game ? " (" + cur.game.split("/").pop() + ")" : ""}` }); };
  show();
}
function tagHelp(pz) { const n = pz.pat && PATTERN_NAMES[pz.pat], pt = n ? `<div class="small" style="margin-top:6px"><span class="pill">Pattern</span> <b>${esc(n[0])}.</b> ${esc(pz.ptext || "")} <span class="muted">${esc(n[1])}</span></div>` : ""; if (n) return pt; const rv = pz.why || pz.rule ? `<div class="small" style="margin-top:6px">${pz.why ? esc(pz.why) : ""}${pz.rule ? `<br><b>Rule:</b> ${esc(pz.rule)}` : ""}</div>` : ""; return rv + tagHelp0(pz); }
function tagHelp0(pz) { const t = (pz.tags || []).filter((x) => TAG_ADVICE[x]); return t.length ? `<div class="small" style="margin-top:6px">Type of mistake: ${t.map((x) => `<span class="pill">${esc(x)}</span>`).join(" ")}<br><span class="muted">${esc(TAG_ADVICE[t[0]].why)}</span></div>` : ""; }
const pieceName = (p) => ({ p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" }[p]);

// Remembers analyses (per engine generation, so cancelled work is never reused), so positions that were
// looked at in the background while you think don't have to be analysed again.
const memo = new Map();
function analyseMemo(fen, opts) {
  const eng = getEngine(); const k = `${eng.gen}|${fen}|${opts.movetime}|${opts.multipv || 1}`;
  if (!memo.has(k)) { if (memo.size > 300) memo.clear(); memo.set(k, eng.analyse(fen, opts)); }
  return memo.get(k);
}
async function gradeMove(fen, uci, movetime = 900) {
  const eng = { analyse: analyseMemo };
  const [best] = await eng.analyse(fen, { movetime });
  const c = new Chess(fen); const myMv = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  let after, reply = null;
  if (c.isCheckmate()) after = 10000; else if (c.isDraw()) after = 0; else { const [l] = await eng.analyse(c.fen(), { movetime }); after = -lineToCp(l); reply = l?.pv || null; }
  const bcp = lineToCp(best);
  const drop = Math.max(0, winPct(bcp) - winPct(after));
  const verdict = drop < 2 ? "best" : drop < 5 ? "good" : drop < 10 ? "inaccuracy" : drop < 15 ? "mistake" : "blunder";
  return { drop, verdict, bestCp: bcp, afterCp: after, bestUci: best?.pv[0], bestLine: pvToSan(fen, best?.pv || [], 8), punish: reply ? punishText(c.fen(), reply, myMv) : "" };
}

// ------------------------------------------------------------------ ENDGAMES
const allEndgames = (p) => ENDGAMES.concat((p.customEndgames || []).map((c) => ({ r: 0, opp: "", hint: "", ...c })));
// the endgames that fit the player: from about 400 below their rating (own positions always), unless "show easier" is on
// ... and not far above it (a 500 player doesn't need the Lucena yet), unless "show all" is on
const endgamesFor = (p) => { const elo = playerElo(p); return allEndgames(p).filter((e) => p.settings.egEasy || !e.r || e.level === "Own position" || (e.r <= Math.max(elo + 600, 1200) && (e.r >= elo - 400 || ((p.endgames || {})[e.id]?.box || 0) < 4))).sort((a, b) => (a.r || 9999) - (b.r || 9999)); };
function endgames(v, arg) {
  const p = P();
  const list = endgamesFor(p);
  const hidden = allEndgames(p).length - list.length;
  v.innerHTML = `<div class="two"><div><div id="eb"></div>
      <div id="estat" class="small" style="margin-top:6px;min-height:1.3em"></div>
      <div class="row pbtns" style="margin-top:8px"><button class="btn" id="nextEg">Next endgame</button><button class="btn secondary" id="hint">Hint</button><button class="btn secondary" id="reset">Restart</button><button class="btn secondary" id="toBoard">Analyse</button></div></div>
    <div><div class="card" id="epanel"></div>
      <div class="card"><h2>Positions for your level</h2><p class="small muted">Chosen for a rating of about ${playerElo(p)}.${hidden ? ` ${hidden} position${hidden > 1 ? "s" : ""} far above your level, or easier ones you already know, ${hidden > 1 ? "are" : "is"} hidden.` : ""} <label class="row small" style="display:inline-flex;margin-left:6px"><input type="checkbox" id="egEasy" ${p.settings.egEasy ? "checked" : ""}> show all positions</label></p>
      <div class="scroll"><table><tr><th>Position</th><th>Level</th><th>Status</th></tr>
      ${list.map((e) => { const s = p.endgames[e.id]; const st = !s ? "new" : (s.box || 0) >= 4 ? "known" : "learning"; const due = !s || s.due <= today();
        return `<tr><td><a href="#" data-eg="${e.id}">${esc(e.theme)}</a><div class="small muted">${esc(e.level || "")}</div></td><td class="small">${e.r ? "≈" + e.r : "own"}</td><td><span class="pill ${st === "known" ? "good" : st === "learning" ? "inaccuracy" : ""}">${st}</span>${due && s ? ' <span class="pill mistake">review</span>' : ""}</td></tr>`; }).join("")}</table></div>
      <p class="small muted">Positions with up to 7 pieces are played with the Lichess tablebases: perfect play, and the computer picks the move that is hardest for you. Add your own positions from the Board ("Add as endgame drill").</p></div></div></div>`;
  $("#egEasy").onchange = (e) => { p.settings.egEasy = e.target.checked; save(); go("endgames", { id: cur?.id }); };
  const brd = new Board($("#eb")); window.__ccEgFen = () => brd.fen(); // test hook
  let cur = null, moves = 0, over = false, attempt = 0, hints = 0, prevMate = null, posSeen = {};
  const panel = $("#epanel");
  // on a phone the feedback is below the fold: mirror it in one line right under the board
  new MutationObserver(() => { const f = $("#efb"); const s = $("#estat"); if (f && s) { const t = f.textContent.trim(); s.textContent = t.length > 160 ? t.slice(0, 157) + "… (more below)" : t; s.style.fontWeight = f.querySelector(".ok,.no") ? "600" : ""; } }).observe(panel, { childList: true, subtree: true, characterData: true });
  const start = async (e) => {
    attempt++; getEngine().cancel(); // a Restart drops whatever the engine was still doing for the old attempt
    cur = e; moves = 0; over = false; hints = 0; prevMate = null; posSeen = {};
    brd.setFen(e.fen); brd.setOrientation(e.side); brd.locked = true; brd.setArrows([]);
    const goalTxt = e.goal === "win" ? `Win with ${e.side === "w" ? "White" : "Black"}${e.limit ? ` within ${e.limit} moves` : ""}` : `Hold the draw with ${e.side === "w" ? "White" : "Black"}`;
    { const b0 = brd.el.parentElement; let h = b0.querySelector(".taskline"); if (!h) { h = document.createElement("div"); h.className = "taskline"; b0.prepend(h); } h.innerHTML = `${kingFace()}<b>${goalTxt}</b><span>${esc(e.theme)}</span>`; }
    panel.innerHTML = `<h2>${esc(e.theme)}</h2><div class="small muted">${esc(e.level || "")}${e.r ? ` · ≈${e.r}` : ""}</div>
      <p><b>Task:</b> ${goalTxt}.</p>${e.opp ? `<p class="small"><b>What the computer tries:</b> ${esc(e.opp)}</p>` : ""}
      ${e.question ? `<div id="q"><p><b>First, a question:</b> ${esc(e.question.prompt)}</p><div class="row">${e.question.options.map((o) => `<button class="btn secondary" data-a="${esc(o)}">${esc(o)}</button>`).join("")}</div></div>` : ""}
      <div id="efb"></div><div id="hintBox"></div><div id="src" class="small muted"></div>`;
    panel.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => {
      const ok = b.dataset.a === e.question.answer;
      $("#q").innerHTML = `<div class="feedback ${ok ? "ok" : "no"}">${ok ? "Correct" : "Not quite"}: ${esc(e.question.answer)}. ${esc(e.idea)}</div>`;
      begin();
    }));
    probe(e.fen).then((t) => { if (cur === e && $("#src")) $("#src").textContent = t ? (t.local ? "Perfect play: built-in endgame database (king and pawn against king), also offline." : t.saved ? "Perfect play: Lichess tablebase (saved on this device, so it also works offline)." : "Perfect play: Lichess tablebase. Positions you play are saved, so later they also work offline.") : (new Chess(e.fen).board().flat().filter(Boolean).length > 7 ? "Played by Stockfish (the endgame database covers up to 7 pieces; this position starts with more)." : navigator.onLine ? "Played by Stockfish: the Lichess tablebase can't be reached right now, so play isn't always perfect. Positions you played online before are saved and stay perfect." : "Played by Stockfish (you're offline and this position hasn't been saved yet: play it once online for perfect play)."); });
    { const f = e.fen.split(" "); f[1] = f[1] === "w" ? "b" : "w"; f[3] = "-"; let bad = false; try { bad = new Chess(f.join(" ")).inCheck(); } catch { bad = false; }
      if (bad) { over = true; $("#efb").innerHTML = `<div class="feedback no">Not a legal position: the side that is not to move is in check (its king could simply be taken). Change it on the Board.</div>`; return; } }
    { const c0 = new Chess(e.fen); if (c0.isGameOver()) { over = true; $("#efb").innerHTML = `<div class="feedback no">This position is already over (${c0.isCheckmate() ? "checkmate" : c0.isStalemate() ? "stalemate: the side to move has no legal move" : "a draw"}), so there is nothing to play. Pick another one.</div>`; return; } }
    if (e.question) $("#efb").innerHTML = `<div class="feedback info small">Answer the question first; then you can move.</div>`;
    if (!e.question) begin();
  };
  const begin = async () => {
    const my = attempt;
    if (brd.chess.turn() !== cur.side) { brd.locked = true; $("#efb").innerHTML = `<div class="feedback info">The computer moves first…</div>`; await engineReply(); if (my !== attempt) return; }
    if (!over) $("#efb").innerHTML = `<div class="feedback info">Your move.</div>`;
    brd.locked = over;
  };
  // the computer's move: tablebase (most testing move) when possible, otherwise Stockfish
  const engineReply = async () => {
    const my = attempt; const fen = brd.fen();
    const seenKeys = new Set(Object.keys(posSeen));
    const t = await testingMove(fen, { seen: seenKeys });
    if (my !== attempt || brd.fen() !== fen) return;
    if (t) brd.play(t.move.uci);
    else {
      const ls = await getEngine().analyse(fen, { movetime: 900, multipv: 10 }); if (my !== attempt || brd.fen() !== fen) return;
      const sc = (l) => l.mate != null ? (l.mate > 0 ? 100000 - l.mate : -100000 - l.mate) : l.cp;
      const lost = ls.length && sc(ls[0]) <= -250;
      // lost anyway: the principled defence that lets you show the technique (defend.js), not the engine's sidestep
      // tolerance: about as strong as the best (mate 2 moves later, or 0.3 pawns), so repeating the exercise varies the defence
      const near = (l) => l.pv[0] && (ls[0].mate != null ? (l.mate != null && Math.sign(l.mate) === Math.sign(ls[0].mate) && Math.abs(l.mate - ls[0].mate) <= 2) : l.mate == null && sc(ls[0]) - sc(l) <= 30);
      const u = lost ? instructivePick(fen, ls.filter((l) => l.pv[0] && sc(l) <= -250).map((l) => ({ uci: l.pv[0], len: l.mate != null ? -1000 + Math.abs(l.mate) : l.cp / 15 })) /* longer resistance = bigger; mate lines below any cp line */, { tol: 2 })
        : (() => {
          const ok = ls.filter(near).map((l) => l.pv[0]);
          // a drawn position (all ~0.00): practical winning tries instead of aimless moves; otherwise the strong moves, never dropping material
          if (Math.abs(sc(ls[0])) < 60 && cur.goal === "draw") { const us = ls.filter((l) => l.pv[0] && sc(ls[0]) - sc(l) <= 60).map((l) => l.pv[0]); const safe = us.filter((x) => !losesSoon(fen, x) && !allowsPromotion(fen, x)); return pressurePick(fen, safe.length ? safe : us, Math.random, seenKeys); }
          const safe = ok.filter((u) => !givesMaterial(fen, u)); return pickVaried(safe.length ? safe : ok); })();
      if (u) brd.play(u);
    }
    { const k = brd.fen().split(" ").slice(0, 4).join(" "); posSeen[k] = (posSeen[k] || 0) + 1; } // so the computer can avoid repeating
    if (!checkEnd()) coreReached(false);
  };
  const finish = (ok, msg) => {
    over = true; brd.locked = true;
    const clean = ok && hints < 2;
    const s = (p.endgames[cur.id] ||= {}); srs(s, clean); save();
    { const a = document.querySelector(`[data-eg="${cur.id}"]`); const pill = a && a.closest("tr")?.querySelector(".pill"); if (pill) { const known = (s.box || 0) >= 4; pill.textContent = known ? "known" : "learning"; pill.className = `pill ${known ? "good" : "inaccuracy"}`; } }
    logEvent("endgame", `${cur.theme}: ${ok ? "succeeded" : "failed"}${ok && hints ? ` (with ${hints} hint${hints > 1 ? "s" : ""})` : ""} (${moves} move${moves === 1 ? "" : "s"})`);
    $("#efb").innerHTML = `<div class="feedback ${ok ? "ok" : "no"}"><b>${ok ? "Well done!" : "Not this time."}</b> ${esc(msg)}${ok && hints >= 2 ? " (You used hints, so it comes back sooner.)" : ""}${ok ? "" : "<br>" + esc(cur.idea)}</div>`;
    $("#hintBox").innerHTML = "";
  };
  const checkEnd = () => {
    const c = brd.chess;
    if (c.isCheckmate()) { const youWon = c.turn() !== cur.side; finish(youWon && cur.goal === "win", youWon ? "Checkmate!" : "You were mated."); return true; }
    if (c.isDraw()) { const why = c.isStalemate() ? "stalemate: the king has no legal move but isn't in check" : c.isThreefoldRepetition() ? "the same position came up three times" : c.isInsufficientMaterial() ? "there isn't enough material left to mate" : "50 moves without a capture or a pawn move";
      finish(cur.goal === "draw", cur.goal === "draw" ? `Draw: held (${why}).` : `It's a draw: ${why}. The position was winning.${c.isStalemate() ? (() => { const last = c.history({ verbose: true }).at(-1); return ` Your last move${last ? ` (${last.san})` : ""} took the king's last free square. Before each move, check that the other king still has a square to go to.`; })() : c.isThreefoldRepetition() ? " Make progress each move: take squares away from the king, step by step." : ""}`); return true; }
    return false;
  };
  // the point of the exercise is reached: stop there instead of playing on to mate
  // (a pawn exercise ends when the pawn is won/queened; a "win the material" one when the defender has only the king left)
  const countPieces = (fen, col) => fen.split(" ")[0].split("").filter((x) => /[nbrq]/i.test(x) && (col === "w" ? x === x.toUpperCase() : x === x.toLowerCase())).length;
  const coreReached = (mine) => {
    if (over) return false;
    const c = brd.chess, me = cur.side, them = me === "w" ? "b" : "w";
    if (cur.goal === "draw") {
      // holding a pawn ending / fortress: once the attacker's last pawn is gone (and nothing else wins), the draw is in
      const pawns = (fen, col) => fen.split(" ")[0].split("").filter((x) => x === (col === "w" ? "P" : "p")).length;
      // only when nothing can be taken back or won right away (…Rxa8 with Rxa8 coming is NOT a draw)
      const quiet = !c.moves({ verbose: true }).some((x) => x.captured);
      const qn = (fen, col) => fen.split(" ")[0].split("").filter((x) => x === (col === "w" ? "Q" : "q")).length;
      if (mine && quiet && qn(c.fen(), me) > qn(cur.fen, me) && countPieces(c.fen(), them) <= countPieces(c.fen(), me)) { finish(true, "You promoted as well: the draw is safe."); return true; }
      if (mine && quiet && pawns(cur.fen, them) > 0 && pawns(c.fen(), them) === 0 && countPieces(c.fen(), them) <= countPieces(c.fen(), me) + 1) { finish(true, "Their last pawn is gone: nothing left to win with. Draw held."); return true; }
      return false;
    }
    if (cur.goal !== "win") return false;
    const count = (fen, col) => fen.split(" ")[0].split("").filter((x) => /[a-z]/i.test(x) && (col === "w" ? x === x.toUpperCase() : x === x.toLowerCase()) && !/k/i.test(x)).length;
    const startThem = count(cur.fen, them), nowThem = count(c.fen(), them);
    if (startThem > 0 && nowThem === 0 && count(c.fen(), me) > 0 && !c.isDraw() && !c.isInsufficientMaterial() && !(mine && c.moves({ verbose: true }).some((x) => x.captured))) {
      finish(true, "Your opponent has only the king left: the position is won. That was the hard part; the mate itself is in the basic endgames."); return true; }
    return false;
  };
  // hint 1: the idea · hint 2: which piece · hint 3: the move itself
  $("#hint").onclick = async () => {
    if (!cur || over) return;
    if ($("#q") && $("#q").querySelector("[data-a]")) { $("#hintBox").innerHTML = `<div class="feedback info small">Answer the question first: the hints are for the moves after it.</div>`; return; }
    hints++;
    const box = $("#hintBox");
    if (hints === 1) {
      const txt = `${cur.idea} ${cur.hint || ""}`; const gl = [];
      if (/opposition/i.test(txt)) gl.push("<b>Opposition</b>: the kings face each other with one square between them; the side that has to move must give way.");
      if (/waiting move|tempo/i.test(txt)) gl.push("<b>Waiting move</b>: a move that changes nothing important, so that your opponent has to move and give way.");
      if (/key square/i.test(txt)) gl.push("<b>Key squares</b>: if your king reaches one of them, the pawn queens whatever the other side does.");
      box.innerHTML = `<div class="feedback info small"><b>Idea:</b> ${esc(cur.idea)}${cur.hint ? `<br><b>Hint:</b> ${esc(cur.hint)}` : ""}${gl.length ? `<br><span class="muted">${gl.join("<br>")}</span>` : ""}</div>`; return; }
    if (brd.chess.turn() !== cur.side) return;
    box.innerHTML = `<div class="feedback info small">Looking…</div>`;
    const fen = brd.fen(); const t = await probe(fen);
    let uci = null;
    if (t?.moves?.length) { const best = Math.max(...t.moves.map(moveScore)); uci = t.moves.find((m) => moveScore(m) === best).uci; }
    else { const [l] = await getEngine().analyse(fen, { movetime: 800 }); uci = l?.pv[0] || null; }
    if (!uci || brd.fen() !== fen) { box.innerHTML = ""; return; }
    const pc = brd.chess.get(uci.slice(0, 2)); const names = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
    if (hints === 2) box.innerHTML = `<div class="feedback info small"><b>Hint 2:</b> move your <b>${names[pc?.type] || "piece"}</b> (on ${uci.slice(0, 2)}).</div>`;
    else { box.innerHTML = `<div class="feedback info small"><b>Hint 3:</b> the arrow shows a move that keeps the ${cur.goal === "win" ? "win" : "draw"}.</div>`; brd.setArrows([{ from: uci.slice(0, 2), to: uci.slice(2, 4) }]); }
  };
  brd.onIllegal = (from, to, pc) => { if (over || !cur || pc.color !== cur.side) return; const c = brd.chess; $("#efb").innerHTML = `<div class="feedback info small">${c.inCheck() ? "You're in check: that move doesn't get your king out of it." : pc.type === "k" && Math.max(Math.abs(from.charCodeAt(0) - to.charCodeAt(0)), Math.abs(+from[1] - +to[1])) > 1 ? "A king moves only one square at a time." : pc.type === "k" ? `Your king can't go to ${to}: it would be in check there (or next to the other king).` : "That move isn't possible here."}</div>`; };
  brd.onMove = async (mv, before) => { if ($("#hintBox") && hints >= 2) $("#hintBox").innerHTML = "";
    if (!cur || over) return;
    const my = attempt;
    brd.locked = true; moves++; brd.setArrows([]);
    if (checkEnd()) return;
    const uci = mv.from + mv.to + (mv.promotion || "");
    $("#efb").innerHTML = `<div class="feedback info">…</div>`;
    const tg = await gradeTB(before, uci);
    if (my !== attempt) return;
    let note = "";
    if (tg) {
      if (!tg.ok) { finish(false, `${mv.san} throws away the ${tg.before} (after it the position is a ${tg.after === "loss" ? "loss" : tg.after} for you). Moves that kept it: ${tg.good.slice(0, 5).join(", ")}.`); brd.setArrows([{ from: tg.bestUci.slice(0, 2), to: tg.bestUci.slice(2, 4) }]); return; }
      note = "✓ keeps the " + tg.before;
      const pieceCount = brd.fen().split(" ")[0].replace(/[^a-zA-Z]/g, "").length;
      if (cur.goal === "win" && mv.promotion) { finish(true, "Promoted, and the tablebase says it's winning. That's the technique of this endgame: the rest is routine."); return; }
      // won and simplified to a basic mate (K+Q/K+R vs K) for a player above that level: done
      if (cur.goal === "win" && tg.before === "win" && pieceCount <= 3 && !/p/i.test(brd.fen().split(" ")[0]) && (cur.r || 0) >= 1200 && !brd.chess.isCheckmate()) { finish(true, "You reached a basic won ending (king and major piece against the king)."); return; }
    } else if (cur.grade !== "theory") {
      const g = await gradeMove(before, uci, 500);
      if (my !== attempt) return;
      const yourCp = g.afterCp;
      if (cur.goal === "win" && g.bestCp > 300 && yourCp < 150) { const why = (() => { const t = new Chess(brd.fen()); const cap = t.moves({ verbose: true }).find((x) => x.to === mv.to && x.captured); if (cap) return ` The ${({ k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" })[cap.piece]} can simply take it: ${cap.san}.`; if (t.isStalemate()) return " That's stalemate."; return ""; })();
        finish(false, `${mv.san} lets the win slip.${why} Best was ${g.bestLine.split(" ")[0]}.`); brd.setArrows([{ from: g.bestUci.slice(0, 2), to: g.bestUci.slice(2, 4) }]); return; }
      if (cur.goal === "draw" && yourCp < -300 && g.bestCp > -150) { finish(false, `${mv.san} loses (${g.verdict}). Best was ${g.bestLine.split(" ")[0]}.`); brd.setArrows([{ from: g.bestUci.slice(0, 2), to: g.bestUci.slice(2, 4) }]); return; }
      if (cur.goal === "win" && mv.promotion && yourCp > 300) { finish(true, `Promoted, and the position is winning (Stockfish: +${(yourCp / 100).toFixed(1)} pawns for you). That's the technique of this endgame: the rest is routine.`); return; }
      // judged by the goal, not by engine noise: in a won (or held) position any move that keeps it is fine
      const forced = new Chess(before).moves().length === 1;
      note = forced ? "✓ the only move" : cur.goal === "win" && yourCp >= 300 ? "✓ keeps the win" : cur.goal === "draw" && yourCp >= -100 ? "✓ keeps the draw" : g.verdict === "best" || g.verdict === "good" ? "✓ good move" : g.verdict;
      if (cur.goal === "win" && yourCp > 9900) { const n = 10000 - yourCp; note = prevMate != null && n > prevMate + 1 ? `still winning, but not closer to mate (mate in ${n} with best play)` : `✓ closer: mate in ${n} with best play`; prevMate = n; }
    }
    if (coreReached(true)) return;
    // warn before a draw by repetition
    { const key = brd.fen().split(" ").slice(0, 4).join(" "); const seen = (posSeen[key] = (posSeen[key] || 0) + 1);
      if (cur.goal === "win" && seen === 2) note += " · careful: this position has now appeared twice; a third time is a draw"; }
    if (cur.goal === "draw" && moves >= 20) { finish(true, "20 moves held. The draw is safe."); return; }
    if (cur.goal === "win" && !cur.limit && moves >= 60) { finish(false, "60 moves and still no win: the position stays winning, but look for the faster plan (see the idea)."); return; }
    if (cur.limit && moves >= cur.limit) { finish(false, `${cur.limit} moves without mate.`); return; }
    $("#efb").innerHTML = `<div class="feedback info">Move ${moves}${note ? ` · ${esc(note)}` : ""}. The computer is thinking…</div>`;
    await engineReply();
    if (my !== attempt) return;
    if (!over) { brd.locked = false; $("#efb").innerHTML = `<div class="feedback info">Move ${moves}${note ? ` · ${esc(note)}` : ""}. Your move.</div>`; }
  };
  $("#reset").onclick = () => cur && start(cur);
  $("#nextEg").onclick = () => { const i = list.indexOf(cur); const nxt = list.slice(i + 1).find((e) => { const s = p.endgames[e.id]; return !s || s.due <= today(); }) || list[(i + 1) % list.length]; start(nxt); window.scrollTo(0, 0); };
  $("#toBoard").onclick = () => go("board", { fen: brd.fen() });
  v.querySelectorAll("[data-eg]").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); start(list.find((x) => x.id === a.dataset.eg)); window.scrollTo(0, 0); }));
  const due = (e) => { const s = p.endgames[e.id]; return !s || s.due <= today(); };
  const first = (arg && list.find((x) => x.id === arg.id)) || list.find((e) => due(e) && (!e.r || e.r >= playerElo(p) - 400)) || list.find(due) || list[0];
  if (first) start(first); else panel.innerHTML = `<p class="muted">No positions to show.</p>`;
}

// ------------------------------------------------------------------ phases and transitions (report)
const PH_NAME = { opening: "Opening", middlegame: "Middlegame", endgame: "Endgame" };
const sgn = (x, d = 1) => (x > 0 ? "+" : x < 0 ? "−" : "±") + Math.abs(x).toFixed(d);
const np = (n, tot) => `${n}${tot ? ` <span class="muted">(${Math.round((100 * n) / tot)}%)</span>` : ""}`;
const rng = (x, lo, hi, n, unit = "") => `${x}${unit}${lo != null && hi != null && isFinite(lo) && isFinite(hi) ? ` <span class="rng" title="95% range">${lo}–${hi}${unit}</span>` : ""}${n != null && n < 10 ? ` <span class="pill few" title="Fewer than 10 games: the range shows how much this can still move">few games</span>` : ""}`;
function phasesHtml(F, total, C) {
  if (!F) return `<div class="card"><h2>How your games go</h2><p class="muted">None of these games has the phase data yet. Re-analyse them (Games → tick "Re-analyse games that are already loaded") to see where you gain and lose.</p></div>`;
  const P = F.phase, fl = F.flow, K = F.contrib, n = F.games;
  const leak = F.verdict && F.verdict !== "relative" ? F.weakest : null;
  const box = (k) => { const c = K[k], x = P[k];
    return `<div class="phase ${k === leak ? "leak" : k === F.strongest && K[k].avg > 0 ? "gainer" : ""}"><div class="pn">${PH_NAME[k]}</div>
      <div class="pv">${sgn(c.avg)}</div><div class="small rng">${c.lo !== null ? `likely between ${sgn(c.lo)} and ${sgn(c.hi)}` : "range needs 2+ games"}</div>
      <div class="small muted">reached in ${np(x.games, n)} games${x.games ? `; in those games ${sgn(x.avg)} each` : ""}</div>
      ${x.games ? `<div class="small">lost ≥ 10 points in ${np(Math.round((x.lost10 * x.games) / 100), x.games)} · gained ≥ 10 in ${np(Math.round((x.won10 * x.games) / 100), x.games)}</div>` : ""}</div>`; };
  const W = F.weakest ? K[F.weakest] : null;
  const verdict = !W ? `<p class="small muted">At least 3 games per phase are needed before naming your weakest phase.</p>`
    : F.verdict === "relative" ? `<p><b>You don't lose win chance in any phase on balance.</b> Your smallest edge is in the ${F.weakest} (${sgn(W.avg)} per game)${F.strongest ? `, the biggest in the ${F.strongest} (${sgn(K[F.strongest].avg)})` : ""}. Together they make up your score: ${F.start}% ${["opening", "middlegame", "endgame"].map((k) => `${K[k].avg < 0 ? "−" : "+"} ${Math.abs(K[k].avg)}`).join(" ")} = ${fl.result}%.</p>`
    : `<p><b>You leave the most in the ${F.weakest}</b>: ${sgn(W.avg)} points of win chance per game${F.verdict === "likely" ? " (the 95% range still crosses zero, so it isn't certain yet)" : ""}${F.strongest ? `; ${K[F.strongest].avg > 0 ? "you gain most" : "you lose least"} in the ${F.strongest} (${sgn(K[F.strongest].avg)})` : ""}. ${PH_TIP[F.weakest]}</p>`;
  const L = { better: "Better (≥ +1)", equal: "Equal (−1 … +1)", worse: "Worse (≤ −1)" };
  const cnt = (o, k) => Math.round((o[k] * o.n) / 100);
  const outRow = (label, o) => (o ? `<tr><td>${label}</td><td>${o.n}</td><td>${np(cnt(o, "win"), o.n)}</td><td>${np(cnt(o, "draw"), o.n)}</td><td>${np(cnt(o, "loss"), o.n)}</td><td><b>${o.score}%</b></td></tr>` : `<tr><td>${label}</td><td>0</td><td colspan="4" class="muted">no games</td></tr>`);
  const tm = F.T.openToMid, E = F.ended;
  const accRow = (k) => { const m = C?.[k]?.me, o = C?.[k]?.opp; if (!m) return `<tr><td>${PH_NAME[k] || "Whole game"}</td><td colspan="6" class="muted">${k === "all" ? "no data" : "not reached"}</td></tr>`;
    return `<tr${k === "all" ? ' class="tot"' : ""}><td>${PH_NAME[k] || "Whole game"}</td><td><b>${rng(m.acpl, m.lo, m.hi, m.games)}</b></td><td>${o ? rng(o.acpl, o.lo, o.hi) : "–"}</td><td>${m.acc}</td><td>${o ? o.acc : "–"}</td><td>${m.blunders + m.mistakes} <span class="muted">(${m.per100}/100)</span></td><td>${o ? `${o.blunders + o.mistakes} <span class="muted">(${o.per100}/100)</span>` : "–"}</td></tr>`; };
  return `<div class="card"><h2>How your games go</h2>
    <p class="small muted" style="margin-top:-6px">${n} of ${total} game${total === 1 ? "" : "s"}, split into phases the way Lichess does it. The numbers are points of win chance: you start a game at about ${F.start}%, and your score is where you end up. Each phase shows how much it adds or takes away, averaged over ${n === 1 ? "that game" : `all ${n} games`}, so the three add up to your score.</p>
    ${total > n ? `<div class="feedback warn small">${total - n} older game${total - n === 1 ? " has" : "s have"} no phase data yet and ${total - n === 1 ? "is" : "are"} left out here. Re-analyse: Games → tick "Re-analyse games that are already loaded" → Load &amp; analyse.</div>` : ""}
    <div class="phases flow"><div class="phase end"><div class="pn">Start</div><div class="pv">${F.start}<small>%</small></div><div class="small muted">win chance at move 1</div></div>
      ${["opening", "middlegame", "endgame"].map((k) => `<div class="arrow" aria-hidden="true">+</div>${box(k)}`).join("")}
      <div class="arrow" aria-hidden="true">=</div><div class="phase end"><div class="pn">Score</div><div class="pv">${fl.result}<small>%</small></div><div class="small muted">your result</div></div></div>
    ${verdict}
    <h3>Timeline of a typical game</h3>
    <div class="timeline">
      <div><b>Opening</b> → move ${fl.midMove ?? "–"}<div class="small muted">${E.opening ? `${np(E.opening, n)} games already ended here` : "no game ended here"}</div></div>
      <div><b>Middlegame</b>${fl.midMove ? ` from move ${fl.midMove}` : ""}${fl.endMove ? ` → ${fl.endMove}` : ""}<div class="small muted">${fl.afterOpening !== null ? `in the games that got this far you come out of the opening at ${fl.afterOpening}% win chance (${sgn(fl.cpAfterOpening, 2)} pawns) · ` : ""}${np(E.middlegame, n)} games ended here</div></div>
      <div><b>Endgame</b>${fl.endMove ? ` from move ${fl.endMove}` : ""}<div class="small muted">${fl.afterMiddlegame !== null ? `reached in ${np(E.endgame, n)} games, entering at ${fl.afterMiddlegame}% win chance (${sgn(fl.cpAfterMiddlegame, 2)} pawns)` : "no game reached an endgame"}</div></div></div>
    <h3>You against your opponents, per phase</h3>
    ${C ? `<div class="scroll"><table class="acctable"><tr><th>Phase</th><th>Your loss per move (CPL)</th><th>Opponents'</th><th>Your accuracy*</th><th>Opponents'</th><th>Your mistakes + blunders</th><th>Opponents'</th></tr>${["opening", "middlegame", "endgame", "all"].map(accRow).join("")}</table></div>
      <p class="small muted">* Accuracy per phase is the plain average per move; the "Whole game" row is the game accuracy (Lichess formula), the same number as in the overview. CPL = average centipawn loss per move (lower is better). The small range is the 95% interval: with few games it is wide, and two numbers whose ranges overlap aren't really different. Everyone makes the most errors in the middlegame, so compare yourself with your opponents in the same phase, not one phase with another.${C.games < n ? ` Based on ${C.games} game${C.games === 1 ? "" : "s"}: re-analyse the others to include them.` : ""}</p>`
      : `<p class="small muted">Re-analyse your games to compare your centipawn loss and errors with your opponents', phase by phase.</p>`}
    <h3>From the opening to the result</h3>
    <p class="small muted">Each row is a group of games, sorted by how you stood the moment the opening ended (Stockfish: <b>better</b> = at least a pawn up, <b>equal</b> = between a pawn down and a pawn up, <b>worse</b> = at least a pawn down). Follow the row to the right to see how those same games stood when the endgame began, and how they ended.</p>
    ${pathTable(F, n)}
    <h3>Entering the endgame → result</h3>
    <p class="small muted">Only the games that reached an endgame, grouped by how you stood when it began.</p>
    <div class="scroll"><table><tr><th>Entering the endgame</th><th>Games</th><th>Won</th><th>Draw</th><th>Lost</th><th>Score</th></tr>${["better", "equal", "worse"].map((k) => outRow(L[k], F.T.middlegame[k])).join("")}</table></div>
    <details class="small" style="margin-top:8px"><summary><b>How is this worked out?</b></summary><ul>
      <li><b>Phases</b> follow the Lichess rules (its "Divider"): the middlegame starts at the first position with at most 10 pieces other than kings and pawns, or with fewer than 4 pieces left on a player's back rank, or where white and black pieces are clearly mixed. The endgame starts when at most 6 pieces other than kings and pawns are left. Chess.com doesn't publish its rules.</li>
      <li><b>Win chance</b> uses the Lichess formula on the Stockfish evaluation, from your point of view. A phase's number is the win chance at its end minus the one at its start; the end of the game counts as your result (100 win, 50 draw, 0 loss), so a loss on time or a resignation counts too. A game that never reaches a phase adds 0 for it, which is why the phases add up to your score.</li>
      <li><b>Why this, and not the number of blunders?</b> Win chance is shared: what you lose, your opponent gains. So a phase where you lose points is a phase where your opponents outplay you. The middlegame has the most blunders for every player because it is the longest and hardest phase; that alone isn't a weakness.</li>
      <li><b>Better / equal / worse</b>: at least one pawn up (+1.0), between −1 and +1, or at least one pawn down, according to Stockfish at the moment the phase changes. So "equal out of the opening, worse when the endgame began" means you lost the thread in the middlegame.</li>
      <li><b>95% range</b>: if you played many more games like these, the true average would lie in this range 95% of the time. With fewer than 10 games it is shown with a "few games" label.</li></ul></details></div>`;
}
// "In short": the answer to "why do I lose and what do I do" in a few lines, before any statistics
const DAILY = {
  tactical: ["10 min: your own mistakes as puzzles", "5 min: Lichess puzzles of one theme (forks, pins…)", "In every game: before each move, look at all checks, captures and threats, for both sides"],
  positional: ["10 min: your own positional mistakes as puzzles", "Watch one game explained move by move (see Weak points → Learn more)", "In every game: when nothing is forcing, improve your worst piece"],
  opening: ["10 min: look up the line where you went wrong in your most played opening", "Play the opening against the computer a few times", "In every game: develop, castle, then attack"],
  technique: ["10 min: one endgame from Train → Endgames", "Learn one key endgame position a week", "In every endgame: bring your king forward first"],
  time: ["Play a few games with increment (e.g. 3+2 or 10+5) instead of no increment", "10 min: easy puzzles fast (Lichess Puzzle Storm) to decide simple moves quicker", "In every game: check your clock at moves 10, 20 and 30"],
};

// one daily plan, the same on Home, the Report and the Plan
function topTheme(p) { const pg = periodGames(p); const top = Object.keys(THEMES).map((k) => ({ k, ...themeData(p, k, pg) })).sort((a, b) => b.lost - a.lost)[0]; return top && top.errs.length ? top.k : null; }
function dailyItems(p, theme) {
  if (p?.level === "new" || p?.level === "rules") return ["Play one game against the computer (Train → Lessons → Play); after two wins, go one level up", "After each game: Look at my mistakes", LESSONS.every((l) => (p.learn || {})[l.id]) ? "2 endgames from Train → Endgames (queen or rook against a lone king)" : "One lesson from Train → Lessons that you haven't done yet"];
  const due = Object.values(p?.puzzles || {}).filter((x) => !x.due || x.due <= today()).length;
  const T = DAILY[theme] || DAILY.tactical;
  return [`Today on Home: ${due ? `${Math.min(due, 10)} puzzle${Math.min(due, 10) === 1 ? "" : "s"} from your own games and ` : ""}2 endgames`, T[1], T[2]];
}
// "Did I improve?": the same answer on the Report and on Compare
function earlierPeriods(perNow) {
  const day = 86400000, iso = (t) => new Date(t).toISOString().slice(0, 10);
  if (perNow.kind === "all") return { a: { kind: "180" }, b: { kind: "custom", from: iso(Date.now() - 360 * day), to: iso(Date.now() - 181 * day) }, label: "last 6 months vs the 6 months before" };
  if (perNow.kind !== "custom") { const d = +perNow.kind; return { a: perNow, b: { kind: "custom", from: iso(Date.now() - 2 * d * day), to: iso(Date.now() - d * day - day) }, label: "this period vs the period before" }; }
  if (!perNow.from) return null; const f = Date.parse(perNow.from), t = perNow.to ? Date.parse(perNow.to) : Date.now(), len = t - f + day;
  return { a: perNow, b: { kind: "custom", from: iso(f - len), to: iso(f - day) }, label: "this period vs the period before" };
}
function selfVerdict(ga, gb, A, B, small) {
  const moves = (X) => Object.values(X.phaseMoves || {}).reduce((x, y) => x + y, 0);
  const per = (X, k) => { const n = moves(X); return n ? +((100 * ((X.errorCounts || {})[k] || 0)) / n).toFixed(1) : null; };
  const avgElo = (gs) => performance(gs)?.rating ?? null;
  const acc = (X) => X.cpl?.all?.me?.acc ?? null;
  const d = (a, b, hi, thr) => (a == null || b == null || Math.abs(a - b) < thr ? 0 : (a > b) === hi ? 1 : -1);
  // thresholds are set so that ordinary game-to-game noise doesn't count as a change
  const items = [["rating", avgElo(ga), avgElo(gb), true, 60, ""], ["score", A.scorePct, B.scorePct, true, 8, "%"], ["accuracy", acc(A), acc(B), true, 2.5, ""], ["blunders per 100 moves", per(A, "blunder"), per(B, "blunder"), false, 1, ""]];
  const up = items.filter((x) => d(x[1], x[2], x[3], x[4]) > 0), dn = items.filter((x) => d(x[1], x[2], x[3], x[4]) < 0);
  const f = (x) => `${x[0]} ${x[2]}${x[5]} → ${x[1]}${x[5]}`;
  const playUp = up.filter((x) => x[0] !== "rating"), playDn = dn.filter((x) => x[0] !== "rating");
  // one measure alone is not enough to call it: at least two must agree (and none point the other way)
  let head = playUp.length >= 2 && !playDn.length ? "Yes, you improved" : playDn.length >= 2 && !playUp.length ? "Not yet: these games went less well" : playUp.length && playDn.length ? "Mixed" : playUp.length || playDn.length ? `About the same (only ${(playUp[0] || playDn[0])[0]} changed clearly)` : "About the same";
  if (head === "About the same" && up.length && !dn.length) head = "Your rating went up, your play about the same";
  if (head === "About the same" && dn.length && !up.length) head = "Your rating went down, your play about the same";
  if (small && (playUp.length >= 2 || playDn.length >= 2) && !(playUp.length && playDn.length)) head = playUp.length ? "Probably better, but few games" : "Probably less well, but few games";
  const cls = small ? "info" : playUp.length >= 2 && !playDn.length ? "ok" : playDn.length >= 2 && !playUp.length ? "warn" : "info";
  // game accuracy and loss per move can move in different directions
  const accNote = dn.some((x) => x[0] === "accuracy") && up.some((x) => x[0] !== "rating") ? " (Accuracy can drop while other numbers improve: game accuracy punishes a few very bad moves harder than the average does.)" : "";
  const body = `${up.length ? `Better: ${up.map(f).join(", ")}. ` : ""}${dn.length ? `Worse: ${dn.map(f).join(", ")}. ` : ""}${!up.length && !dn.length ? "Rating, score, accuracy and blunders hardly changed. " : ""}${accNote}${small ? ` With ${A.games} vs ${B.games} games, changes like these can still be chance; you need about 10 games in each period.` : ""}`;
  return { head, cls, body, html: `<div class="feedback ${cls}"><b>${head}.</b> ${body}</div>` };
}
function summaryHtml(A, D, p, games, tcSel = []) {
  const mins = Math.max(10, Math.round(((p?.hours || 2) * 60) / 7 / 5) * 5);
  const M = A.errMatrix; if (!M) return "";
  const tot = Object.values(M).flatMap((cs) => Object.values(cs)).reduce((a, x) => a + x.n, 0);
  const cells = Object.entries(M).flatMap(([ph, cs]) => Object.entries(cs).map(([c, x]) => ({ ph, c, ...x }))).filter((x) => x.n).sort((a, b) => b.perGame - a.perGame).slice(0, 2);
  const CN = { tactical: "Tactics you miss or allow", positional: "Positional mistakes (plans, piece placement, pawn moves)", technique: "Endgame technique", time: "Mistakes in time trouble" };
  const theme = (p && topTheme(p)) || (cells[0] ? (cells[0].c === "positional" && cells[0].ph === "opening" ? "opening" : cells[0].c) : null);
  const bc = A.byColor || {};
  const col = bc.w && bc.b && bc.w.games >= 4 && bc.b.games >= 4 && Math.abs(bc.w.scorePct - bc.b.scorePct) >= 20 ? ` As White ${bc.w.scorePct}%, as Black ${bc.b.scorePct}%.` : "";
  const res = `You scored <b>${A.scorePct}%</b> in ${A.games} game${A.games === 1 ? "" : "s"}: ${A.wins} won, ${A.draws} drawn, ${A.losses} lost.${col}`;
  const F = A.phases;
  const bal = F && F.verdict === "relative" ? `<p class="small">Your opponents make even more mistakes than you, so you come out ahead in every phase. The points below are still the ones <b>you</b> give away, and the quickest to win back.</p>`
    : F && F.weakest && F.verdict !== "relative" ? `<p class="small">On balance you lose the most in the <b>${F.weakest}</b>.</p>` : "";
  const imp = (() => { if (!p) return ""; const E = earlierPeriods(periodOf(p)); if (!E) return "";
    // the same time controls as the chips above the Report
    const all = realGames(p).filter((g) => !tcSel.length || tcSel.includes(TC_CATS.includes(g.tc) ? g.tc : "unknown"));
    const ga = all.filter((g) => inPeriod(g, E.a)), gb = all.filter((g) => inPeriod(g, E.b));
    if (ga.length < 3 || gb.length < 3) return "";
    const V = selfVerdict(ga, gb, aggregate(ga), aggregate(gb), ga.length < 10 || gb.length < 10);
    return `<p><b>Am I improving?</b> <span class="muted small">(${E.label})</span> ${V.head}. ${V.body} <a href="#" data-go="compare">Details in Compare</a></p>`; })();
  const say = !cells.length ? `<p>${res}</p><p>No mistakes or blunders in these games. Well done.</p>`
    : `<p>Most points slip away in the <b>${cells[0].ph}</b>: ${CN[cells[0].c].charAt(0).toLowerCase() + CN[cells[0].c].slice(1)}. That is ${cells[0].n} of your ${tot} mistakes.</p>`;
  return `${kingSays(`${say}${theme ? `<button class="btn" data-sumgo="puzzles" data-sumarg='${JSON.stringify(theme === "opening" ? { phase: "opening" } : { cause: theme })}'>Train my mistakes</button>` : ""}${cells[0]?.ex[0] ? ` <button class="btn secondary" data-errfen="${esc(cells[0].ex[0].fen)}">Show me one</button>` : ""}`, A.scorePct >= 60 ? "clap" : "laptop")}${imp ? `<div class="card insh">${imp}</div>` : ""}`;
}
function errMatrixHtml(A) {
  const M = A.errMatrix; if (!M) return "";
  const causes = Object.keys(ERR_CAUSES), phs = ["opening", "middlegame", "endgame"];
  const all = phs.flatMap((ph) => causes.map((c) => M[ph][c]));
  const tot = all.reduce((a, x) => a + x.n, 0);
  if (!tot) return `<div class="card"><h2>What went wrong</h2><p class="muted">No mistakes or blunders in these games.</p></div>`;
  const max = Math.max(...all.map((x) => x.perGame));
  const colTot = (c) => phs.reduce((a, ph) => a + M[ph][c].n, 0), colLost = (c) => +phs.reduce((a, ph) => a + M[ph][c].perGame, 0).toFixed(1);
  const cell = (x) => (x.n ? `<td class="${x.perGame === max ? "errmax" : ""}"><b>${x.n}</b>${x.blunders ? ` <span class="muted small">(${x.blunders} bl.)</span>` : ""}<div class="small">−${x.perGame || "<1"} a game</div></td>` : `<td class="muted">–</td>`);
  const ex = phs.flatMap((ph) => causes.flatMap((c) => M[ph][c].ex.map((e) => ({ ...e, ph, c })))).sort((a, b) => b.drop - a.drop).slice(0, 8);
  return `<div class="card"><h2>What went wrong</h2>
    <p class="small muted" style="margin-top:-6px">${tot === 1 ? "The 1 mistake or blunder" : `All ${tot} mistakes and blunders`}, by phase and by cause. This is shown even for phases you win on balance: your opponents erring more doesn't make your own errors free. "Points a game" = the win chance (in %) these errors cost per game. These are only <b>your</b> errors; your opponents' errors give points back, so a phase can be close to zero overall while your own errors in it still cost a lot.</p>
    <div class="scroll"><table class="errtable"><tr><th>Phase</th>${causes.map((c) => `<th>${ERR_CAUSES[c]}</th>`).join("")}</tr>
      ${phs.map((ph) => `<tr><td>${PH_NAME[ph]}</td>${causes.map((c) => cell(M[ph][c])).join("")}</tr>`).join("")}
      <tr class="tot"><td>Total</td>${causes.map((c) => (colTot(c) ? `<td>${np(colTot(c), tot)}<div class="small">−${colLost(c) || "<1"} a game</div></td>` : `<td class="muted">–</td>`)).join("")}</tr></table></div>
    <h3>Your costliest errors</h3>
    ${ex.map((e) => `<div class="list-item weak errrow"><div><b>Move ${e.moveNo}: ${esc(e.played)}</b>${e.best ? ` <span class="muted">best was</span> <b>${esc(e.best)}</b>` : ""} <span class="pill ${e.label}">${e.label} −${Math.round(e.drop)}%</span>
      <div class="small muted">${PH_NAME[e.ph]} · ${ERR_CAUSES[e.c]}${e.opening ? ` · ${esc(e.opening)}` : ""}${e.game && /^https?:/.test(e.game) ? ` · <a href="${esc(e.game)}" target="_blank" rel="noopener">game</a>` : ""}</div></div>
      <button class="btn secondary small" data-errfen="${esc(e.fen)}">Open on board</button></div>`).join("")}
    <details class="small" style="margin-top:8px"><summary><b>How is the cause decided?</b></summary><ul>
      <li><b>Time trouble</b>: you had less than 10% of your starting time (or under 30 s) left when you made the move. Comes first: under the clock, the cause is the clock.</li>
      <li><b>Tactical</b>: the engine's best move was a check, capture or promotion you didn't play, you missed a mate, or your move let the opponent win material or mate.</li>
      <li><b>Endgame technique</b>: an error in the endgame that isn't tactical.</li>
      <li><b>Positional / planning</b>: everything else: a wrong plan, a bad piece placement or pawn move, a wrong exchange.</li></ul>
      <p>All tags (one error can have several): ${Object.entries(A.tags).map(([t, n]) => `${esc(t)} ${n}`).join(" · ") || "none"}.</p></details></div>`;
}
// one row per "how you came out of the opening", followed through to the endgame and the result, as counts
function pathTable(F, total) {
  const T = F.T.paths; if (!T) return "";
  const W = { better: "better", equal: "equal", worse: "worse" };
  const extra = F.ended?.opening || 0;
  const c = (x, n) => (x ? np(x, n) : `<span class="muted">0</span>`);
  const rows = ["better", "equal", "worse"].map((k) => { const r = T[k];
    if (!r.n) return `<tr><td><b>${cap1(W[k])}</b></td><td>0</td><td colspan="8" class="muted">no games</td></tr>`;
    return `<tr><td><b>${cap1(W[k])}</b></td><td>${np(r.n, total)}</td>
      <td class="pth-b">${c(r.end.better, r.n)}</td><td class="pth-e">${c(r.end.equal, r.n)}</td><td class="pth-w">${c(r.end.worse, r.n)}</td><td class="muted">${r.end.none}</td>
      <td>${c(r.res.win, r.n)}</td><td>${c(r.res.draw, r.n)}</td><td>${c(r.res.loss, r.n)}</td><td><b>${r.score}%</b></td></tr>`; }).join("");
  const say = ["better", "equal", "worse"].filter((k) => T[k].n).map((k) => { const r = T[k], e = r.end;
    const reached = r.n - e.none;
    return `<li><b>${cap1(W[k])} out of the opening</b> in ${r.n} game${r.n === 1 ? "" : "s"}. ${reached ? `When the endgame began you were better in ${e.better}, equal in ${e.equal} and worse in ${e.worse}` : "None of them reached an endgame"}${reached && e.none ? `; ${e.none} ended before the endgame` : ""}. Result: won ${r.res.win}, drew ${r.res.draw}, lost ${r.res.loss} (score ${r.score}%).</li>`; }).join("");
  return `<div class="scroll"><table class="pathtable"><tr><th rowspan="2">Out of the opening</th><th rowspan="2">Games</th><th colspan="4" class="grp">How you stood when the endgame began</th><th colspan="4" class="grp">Final result</th></tr>
      <tr><th>Better</th><th>Equal</th><th>Worse</th><th>No endgame</th><th>Won</th><th>Draw</th><th>Lost</th><th>Score</th></tr>${rows}</table></div>
    <ul class="small pathsay">${say}</ul>${extra ? `<p class="small muted">${extra} game${extra === 1 ? "" : "s"} ended while still in the opening and ${extra === 1 ? "isn't" : "aren't"} in this table.</p>` : ""}`;
}
const cap1 = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const PH_TIP = { opening: "Look at your openings (Openings → My repertoire) and the first critical decisions after theory.", middlegame: "Calculation, plans and tactics: puzzles from your games and the thinking test target exactly this.", endgame: "Technique and theory: train the endgames for your level (Train → Endgames)." };

// ------------------------------------------------------------------ PERIOD (which games count)
// One period per player, used by Report, My games, Compare and Weak points. Loading games for "3 months" only
// decides what is fetched; games analysed earlier stay stored, and this filter decides which ones count.
const PERIODS = [["all", "All time"], ["30", "Last 30 days"], ["90", "Last 3 months"], ["180", "Last 6 months"], ["365", "Last 12 months"], ["custom", "From … to …"]];
function periodOf(p) { return (p.settings && p.settings.period) || { kind: "all" }; }
function inPeriod(g, per) {
  if (!per || per.kind === "all") return true;
  const t = gameTime(g); if (t === null) return false;
  if (per.kind === "custom") { const f = per.from ? Date.parse(per.from) : -Infinity, to = per.to ? Date.parse(per.to) + 86400000 : Infinity; return t >= f && t < to; }
  return t >= Date.now() - +per.kind * 86400000;
}
function periodGames(p, per = periodOf(p)) { return realGames(p).filter((g) => inPeriod(g, per)); }
// your real games: practice games against this app's computer are kept out of every statistic
function realGames(p) { return Object.values(p.games || {}).filter((g) => !g.vsComputer); }
function periodLabel(per) { if (per.kind === "custom") return `${per.from || "start"} to ${per.to || "today"}`; return (PERIODS.find(([k]) => k === per.kind) || PERIODS[0])[1]; }
function periodBarHtml(p) {
  const per = periodOf(p), all = realGames(p), n = periodGames(p).length, unknown = all.filter((g) => gameTime(g) === null).length;
  return `<div class="perbar"><label class="f" style="margin:0"><span class="pl">Period</span><select id="perSel" aria-label="Period">${PERIODS.map(([k, l]) => `<option value="${k}" ${k === per.kind ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <span class="perdates ${per.kind === "custom" ? "" : "hidden"}"><label class="f" style="margin:0">From<input type="date" id="perFrom" value="${esc(per.from || "")}"></label><label class="f" style="margin:0">To<input type="date" id="perTo" value="${esc(per.to || "")}"></label></span>
    <span class="small muted">${n} of ${all.length} analysed game${all.length === 1 ? "" : "s"}${per.kind !== "all" && unknown ? ` · ${unknown} without a date are only in "All time"` : ""}${per.kind !== "all" ? " · this period also applies to Report, My games, Weak points and Plan" : ""}</span></div>`;
}
function bindPeriodBar(v, p, tabName, arg) {
  const s = $("#perSel", v); if (!s) return;
  const set = (per) => { p.settings ||= {}; p.settings.period = per; save(); go(tabName, arg); };
  s.onchange = () => { const k = s.value; if (k === "custom") { $(".perdates", v).classList.remove("hidden"); const per = { kind: "custom", from: $("#perFrom", v).value || null, to: $("#perTo", v).value || null }; p.settings.period = per; save(); return; } set({ kind: k }); };
  const dates = () => set({ kind: "custom", from: $("#perFrom", v).value || null, to: $("#perTo", v).value || null });
  $("#perFrom", v).onchange = dates; $("#perTo", v).onchange = dates;
}

// ------------------------------------------------------------------ TIMELINE (stats over time)
function timelineData(games) {
  const gs = games.map((g) => [gameTime(g), g]).filter(([t]) => t !== null).sort((a, b) => a[0] - b[0]);
  if (gs.length < 2) return null;
  const span = gs[gs.length - 1][0] - gs[0][0];
  const weekly = span < 100 * 86400000;
  const key = (t) => { const d = new Date(t); if (!weekly) return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`; const m = new Date(t - ((d.getUTCDay() + 6) % 7) * 86400000); return m.toISOString().slice(0, 10); };
  const B = new Map();
  for (const [t, g] of gs) { const k = key(t); if (!B.has(k)) B.set(k, []); B.get(k).push(g); }
  const avg = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
  const upto = [], rows = [...B.entries()].map(([k, list]) => {
    const moves = list.reduce((a, g) => a + Object.values(g.phaseMoves || {}).reduce((x, y) => x + y, 0), 0);
    const pst = list.filter((g) => g.pst?.me).map((g) => Object.values(g.pst.me).reduce((a, r) => [a[0] + r[0], a[1] + r[1]], [0, 0])).reduce((a, r) => [a[0] + r[0], a[1] + r[1]], [0, 0]);
    const bl = list.reduce((a, g) => a + g.errors.filter((e) => e.label === "blunder").length, 0);
    for (const g of list) upto.push(g); const elo = list.some((g) => listOf(g) === "slow") ? performance(upto)?.rating ?? null : null;      // the rating as it stood then: the last 30 games up to here
    const label = weekly ? `week of ${new Date(k).toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : new Date(k + "-01T00:00:00Z").toLocaleDateString(undefined, { month: "short", year: "numeric", timeZone: "UTC" });
    return { k, label, n: list.length, score: Math.round(100 * avg(list.map((g) => g.score))), acc: (() => { const xs = list.filter((g) => g.accuracy != null).map((g) => [g.accuracy, Math.max(1, Object.values(g.phaseMoves || {}).reduce((x, y) => x + y, 0))]); const n = xs.reduce((a, x) => a + x[1], 0); return n ? xs.reduce((a, x) => a + x[0] * x[1], 0) / n : null; })(), /* weighted by moves: one short game does not swing the month */ cpl: pst[0] ? pst[1] / pst[0] : null, bl100: moves ? (100 * bl) / moves : null, elo };
  });
  return { weekly, rows };
}
// one trend rule for the sentence and the charts: first half of the period vs second half, weighted by games,
// and a change only counts when it is bigger than a fixed amount per measure
function trendOf(rows, f, up, thr) {
  const w = (a) => { const xs = a.filter((r) => f(r) != null && isFinite(f(r))); const n = xs.reduce((s, r) => s + r.n, 0); return n ? xs.reduce((s, r) => s + f(r) * r.n, 0) / n : null; };
  const mid = Math.floor(rows.length / 2), a = w(rows.slice(0, mid)), b = w(rows.slice(rows.length - mid));
  const n = rows.reduce((s, r) => s + (f(r) != null ? r.n : 0), 0);
  if (a == null || b == null) return { state: "few", a, b, n };
  const diff = b - a;
  return { a, b, n, diff, state: n < 10 ? "few" : Math.abs(diff) < thr ? "same" : (diff > 0) === up ? "better" : "worse" };
}
const TRENDS = { elo: [(r) => r.elo, true, 40, 0, ""], score: [(r) => r.score, true, 8, 0, "%"], acc: [(r) => r.acc, true, 1.5, 1, ""], cpl: [(r) => r.cpl, false, 5, 0, ""], bl100: [(r) => r.bl100, false, 0.5, 1, ""] };
function sparkHtml(rows, f, { title, unit = "", digits = 0, better = "up", key = null }) {
  const pts = rows.map((r, i) => [i, f(r), r]).filter(([, y]) => y !== null && y !== undefined && isFinite(y));
  if (pts.length < 2) return "";
  const W = 320, H = 120, L = 34, R = 10, T = 12, Bm = 22;
  let lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
  if (hi - lo < 1e-9) { lo -= 1; hi += 1; } const pad = (hi - lo) * 0.12; lo -= pad; hi += pad;
  const X = (i) => L + (rows.length === 1 ? 0 : (i * (W - L - R)) / (rows.length - 1)), Y = (y) => T + (1 - (y - lo) / (hi - lo)) * (H - T - Bm);
  const fmt = (y) => (+y).toFixed(digits) + unit;
  const d = pts.map(([i, y], k) => `${k ? "L" : "M"}${X(i).toFixed(1)},${Y(y).toFixed(1)}`).join(" ");
  const TR = TRENDS[key], tr = trendOf(rows, TR[0], TR[1], TR[2]);
  const first = tr.a ?? pts[0][1], last = tr.b ?? pts[pts.length - 1][1], steady = tr.state === "few" || tr.state === "same", good = tr.state === "better", nGames = tr.n;
  const ticks = [lo + pad, hi - pad];
  return `<figure class="spark"><figcaption><b>${esc(title)}</b> <span class="small ${steady ? "muted" : good ? "up" : "down"}" title="Average of the first half of the period vs the second half">${fmt(first)} → ${fmt(last)}${steady ? (nGames < 10 ? " · too few games for a trend" : " · no clear change") : ""}</span></figcaption>
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)} over time, from ${fmt(first)} to ${fmt(last)}">
      ${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" class="grid"/><text x="${L - 4}" y="${Y(t) + 3}" class="ax" text-anchor="end">${fmt(t)}</text>`).join("")}
      <text x="${L}" y="${H - 6}" class="ax">${esc(rows[0].label)}</text><text x="${W - R}" y="${H - 6}" class="ax" text-anchor="end">${esc(rows[rows.length - 1].label)}</text>
      <path d="${d}" class="ln"/>
      ${pts.map(([i, y, r]) => `<g class="pt"><circle cx="${X(i)}" cy="${Y(y)}" r="4"/><circle cx="${X(i)}" cy="${Y(y)}" r="12" class="hit"><title>${esc(r.label)}: ${fmt(y)} (${r.n} game${r.n === 1 ? "" : "s"})</title></circle></g>`).join("")}
    </svg></figure>`;
}
function improvingSentence(rows) {
  const n = rows.reduce((s, r) => s + r.n, 0); if (n < 10 || rows.length < 2) return `Not enough games yet to tell (${n}): you need about 10 or more in the period.`;
  const NAME = { elo: "rating", score: "score", acc: "accuracy", cpl: "centipawn loss", bl100: "blunders per 100 moves" };
  const good = [], bad = [];
  for (const [k, [f, up, thr, d, u]] of Object.entries(TRENDS)) { const t = trendOf(rows, f, up, thr); if (t.state === "better") good.push(`${NAME[k]} ${t.a.toFixed(d)}${u} → ${t.b.toFixed(d)}${u}`); else if (t.state === "worse") bad.push(`${NAME[k]} ${t.a.toFixed(d)}${u} → ${t.b.toFixed(d)}${u}`); }
  if (!good.length && !bad.length) return "<b>About the same:</b> no clear change between the first and the second half of the period.";
  const verdict = good.length && !bad.length ? "<b>Yes, you're improving.</b>" : bad.length && !good.length ? "<b>Not yet: you're doing a bit worse.</b>" : "<b>Mixed:</b> some things got better, others worse.";
  return `${verdict} Second half of the period compared with the first: ${good.length ? `better ${good.join(", ")}` : ""}${good.length && bad.length ? "; " : ""}${bad.length ? `worse ${bad.join(", ")}` : ""}.`;
}
function timelineHtml(games) {
  const D = timelineData(games);
  if (!D) return `<div class="card"><h2>Progress over time</h2><p class="muted small">Needs games from at least two different ${"periods"} with a date. Load games over a longer period to see your progress.</p></div>`;
  if (D.rows.length < 2) return `<div class="card"><h2>Progress over time</h2><p class="muted small">All these games are from the same ${D.weekly ? "week" : "month"}. Choose a longer period to see a trend.</p></div>`;
  const r = D.rows;
  return `<div class="card"><h2>Progress over time</h2><p class="small muted">Month by month. The verdict "Am I improving?" is at the top of the Report (and in Compare); the arrows on each chart only say whether that one number moved clearly inside this period.</p><p class="small muted">Per ${D.weekly ? "week" : "month"}, ${r.length} points. The numbers next to each title compare the first half of the period with the second half. Hover or tap a point for its value and number of games; points with few games jump around more.</p>
    <div class="sparks">${[
      sparkHtml(r, (x) => x.elo, { title: "Rating (rapid and classical)", key: "elo" }),
      sparkHtml(r, (x) => x.score, { title: "Score", unit: "%", key: "score" }),
      sparkHtml(r, (x) => x.acc, { title: "Accuracy", digits: 1, key: "acc" }),
      sparkHtml(r, (x) => x.cpl, { title: "Average loss per move, centipawns (lower is better)", key: "cpl" }),
      sparkHtml(r, (x) => x.bl100, { title: "Blunders per 100 moves (lower is better)", digits: 1, key: "bl100" }),
    ].join("")}</div>
    <div class="small" id="sparkTip" aria-live="polite"></div>
    <details class="small"><summary>Show as a table</summary><div class="scroll"><table><tr><th>${D.weekly ? "Week" : "Month"}</th><th>Games</th><th>Rating</th><th>Score</th><th>Accuracy</th><th>CPL</th><th>Blunders/100</th></tr>
      ${r.map((x) => `<tr><td>${esc(x.label)}</td><td>${x.n}</td><td>${x.elo ? Math.round(x.elo) : "–"}</td><td>${x.score}%</td><td>${x.acc != null ? x.acc.toFixed(1) : "–"}</td><td>${x.cpl != null ? Math.round(x.cpl) : "–"}</td><td>${x.bl100 != null ? x.bl100.toFixed(1) : "–"}</td></tr>`).join("")}</table></div></details></div>`;
}

// ------------------------------------------------------------------ MY GAMES (archive of analysed games)
function mygames(v, arg) {
  const p = P(); p.settings ||= {};
  const F = (p.settings.gf ||= { tc: "", color: "", res: "", q: "" }), all = realGames(p);
  const per = periodOf(p);
  let list = periodGames(p, per).filter((g) => (!F.tc || g.tc === F.tc) && (!F.color || g.color === F.color) && (!F.res || (F.res === "win" ? g.score === 1 : F.res === "loss" ? g.score === 0 : g.score === 0.5)));
  // every opening in these games, most played first; the other filters keep working on it
  const ops = {}; for (const g of list) { const o = openingFamily(g.opening); ops[o] = (ops[o] || 0) + 1; }
  if (F.op) { ops[F.op] ||= 0; list = list.filter((g) => openingFamily(g.opening) === F.op); }
  if (F.q) { const q = F.q.toLowerCase(); list = list.filter((g) => [g.white, g.black, g.opening, g.date].join(" ").toLowerCase().includes(q)); }
  list.sort((a, b) => playedAt(b) - playedAt(a));
  const wait = nofilter(F) && !(arg && arg.id) ? waiting(p).filter((x) => inPeriod({ date: new Date(x.t).toISOString().slice(0, 10) }, per)) : [], rows = withWaiting(list, wait);
  const sel = arg && arg.id && p.games[arg.id];
  const tcs = [...new Set(realGames(p).map((g) => g.tc).filter(Boolean))];
  const dt = (g) => (gameTime(g) === null ? "date unknown" : new Date(gameTime(g)).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }));
  const resW = (g) => (g.score === 1 ? "Won" : g.score === 0 ? "Lost" : "Draw");
  const nf = [F.op, F.tc, F.color, F.res, F.q].filter(Boolean).length;
  const count = `<p class="gcount"><b>${all.length}</b> game${all.length === 1 ? "" : "s"} loaded${list.length !== all.length ? `, <b>${list.length}</b> shown` : ""}</p>`;
  v.innerHTML = sel ? gameDetailHtml(sel, dt, resW) : `<div class="toolbar">${periodBarHtml(p)}<button class="btn" id="addGames">+ Add games</button></div>${all.length ? count : ""}
    <details class="filters" ${nf ? "open" : ""}><summary>Filter and search${nf ? ` <span class="pill">${nf}</span>` : ""}</summary><div class="gfilt">
      <label class="f wide">Opening<select id="gfOp"><option value="">All openings</option>${Object.entries(ops).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([o, n]) => `<option value="${esc(o)}" ${F.op === o ? "selected" : ""}>${esc(o)} (${n})</option>`).join("")}</select></label>
      <label class="f">Time control<select id="gfTc"><option value="">All</option>${tcs.map((c) => `<option value="${c}" ${F.tc === c ? "selected" : ""}>${esc(TC_LABEL[c] || c)}</option>`).join("")}</select></label>
      <label class="f">Colour<select id="gfCol"><option value="">Both</option><option value="w" ${F.color === "w" ? "selected" : ""}>White</option><option value="b" ${F.color === "b" ? "selected" : ""}>Black</option></select></label>
      <label class="f">Result<select id="gfRes"><option value="">All</option><option value="win" ${F.res === "win" ? "selected" : ""}>Won</option><option value="draw" ${F.res === "draw" ? "selected" : ""}>Draw</option><option value="loss" ${F.res === "loss" ? "selected" : ""}>Lost</option></select></label>
      <label class="f wide">Search<input id="gfQ" value="${esc(F.q)}" placeholder="Opponent or opening"></label>${nf ? `<button class="btn secondary wide" id="gfClear">Clear filters</button>` : ""}</div></details>
    ${rows.length ? `<section class="card glist">${rows.map((g) => gameRow(g, p)).join("")}</section>` : `<section class="card empty"><h2>${realGames(p).length ? "No games match" : "No games yet"}</h2><p>${realGames(p).length ? "Choose a longer period or fewer filters." : "Add your games from Lichess, Chess.com or a file. The coach goes through every move."}</p></section>`}
    <button class="rowlink card" id="toReviews"><span><b>Saved coach reviews</b><small>Open a review again</small></span><i>›</i></button>`;
  if (sel) { subPage("Game", () => go(["home", "report"].includes(prevNav?.t) ? prevNav.t : "mygames")); bindGameDetail(v, sel, arg?.ply ?? (p.level === "new" ? begErrs(sel).sort((a, b) => (a.ply ?? 0) - (b.ply ?? 0))[0]?.ply : undefined)); return; }
  $("#addGames", v).onclick = () => go("games"); $("#toReviews", v).onclick = () => go("review");
  bindPeriodBar(v, p, "mygames"); bindWaiting(v);
  const setF = (k, val) => { F[k] = val; save(); go("mygames"); };
  $("#gfOp", v).onchange = (e) => setF("op", e.target.value); if ($("#gfClear", v)) $("#gfClear", v).onclick = () => { p.settings.gf = { op: "", tc: "", color: "", res: "", q: "" }; save(); go("mygames"); };
  $("#gfTc", v).onchange = (e) => setF("tc", e.target.value); $("#gfCol", v).onchange = (e) => setF("color", e.target.value); $("#gfRes", v).onchange = (e) => setF("res", e.target.value);
  let qt; $("#gfQ", v).oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { F.q = e.target.value; save(); go("mygames"); setTimeout(() => { const i = $("#gfQ"); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }); }, 400); };
  v.querySelectorAll("[data-gid]").forEach((b) => (b.onclick = () => { go("mygames", { id: b.dataset.gid }); window.scrollTo({ top: 0 }); }));
  const firstErr = sel && p.level === "new" && arg?.ply == null ? begErrs(sel).sort((a, b) => (a.ply ?? 0) - (b.ply ?? 0))[0] : null;
  if (sel) bindGameDetail(v, sel, arg?.ply ?? (firstErr ? firstErr.ply : undefined));
}
function gameDetailHtml(g, dt, resW) {
  const opp = g.color === "w" ? g.black : g.white;
  const beg = P().level === "new";
  const ser0 = g.errors.filter((e) => e.label !== "inaccuracy");
  // beginners: only the mistakes with a reason they can see (a piece lost, a mate allowed or missed)
  const ser = beg ? begErrs(g) : ser0;
  const good = beg ? materialWins(g) : [];
  const PN = { n: "knight", b: "bishop", r: "rook", q: "queen" };
  const R0 = resW(g), n = (l) => g.errors.filter((x) => x.label === l).length;
  return `<div class="gdetail"><div class="gtop"><section class="card ghead"><span class="gres ${R0.toLowerCase()}">${R0}</span><div><h2>${esc(opp || "?")}</h2><p class="small muted">${dt(g)} · you played ${g.color === "w" ? "White" : "Black"} · ${esc(g.opening || "")}${g.termination && !/^normal$/i.test(g.termination) ? ` · ${esc(g.termination)}` : ""}${g.site && /^https?:/.test(g.site) ? ` · <a href="${esc(g.site)}" target="_blank" rel="noopener">open on the site</a>` : ""}</p></div><button id="gdClose" hidden></button>
    ${beg ? "" : `<div class="kpis"><div><b>${g.accuracy == null ? "–" : Math.round(g.accuracy)}</b><span>accuracy</span></div><div><b>${n("mistake")}</b><span>mistake${n("mistake") === 1 ? "" : "s"}</span></div><div><b>${n("blunder")}</b><span>blunder${n("blunder") === 1 ? "" : "s"}</span></div></div>`}</section>
    ${g.san && !beg ? `<section class="card coachbox"><div class="hero-king">${kingSvg("white", "teach")}</div><div id="gdCoach" class="cr-box"></div></section>` : ""}</div>
    <section class="card">    ${beg ? `${good.length ? `<p class="feedback ok">Good: you won ${good.map((x) => `a ${PN[x]}`).join(", ")}${/[#]$/.test(g.san[g.san.length - 1] || "") && g.score === 1 ? ", and you gave checkmate" : ""}.</p>` : ""}<p>${ser.length ? `You made <b>${ser.length} mistake${ser.length === 1 ? "" : "s"}</b> you can learn from (a piece you lost or could have won, or a checkmate). The board starts at the first one: read what happened, then press ▶ to see the game go on.` : "No mistakes where you lost or missed a piece. Well played!"}${ser0.length > ser.length ? ` <span class="muted">Stockfish would also have played ${ser0.length - ser.length} other move${ser0.length - ser.length === 1 ? "" : "s"} differently; that's for later, once you know the basics.</span>` : ""}</p>` : ""}
    ${g.san ? `<div class="gd2"><div><div id="gdBoard"></div><div class="row" style="gap:6px;margin-top:6px"><button class="btn secondary small" id="gdStart">⏮</button><button class="btn secondary small" id="gdBack">◀</button><button class="btn secondary small" id="gdFwd">▶</button><button class="btn secondary small" id="gdEnd">⏭</button><button class="btn small" id="gdNextErr" title="Jump to your next mistake (key N)">Next mistake</button><button class="btn secondary small" id="gdBoardOpen">Open on Board</button></div><div id="gdNote" class="small" style="margin-top:8px"></div></div>
      <div><div class="small muted" style="display:flex;justify-content:space-between"><span>▲ better for you</span><span>▼ better for your opponent</span></div><div id="gdGraph" class="evgraph" title="Evaluation through the game; tap to jump"></div><div class="legend">Tap a move or the graph.<br><b style="color:var(--bad)">Red</b> big mistake, <b style="color:var(--warn,#b5651d)">orange</b> mistake, <span style="text-decoration:underline dotted">dotted</span> small slip</div><div class="gdmoves" id="gdMoves"></div></div></div>`
      : `<p class="small muted">The full move list is kept for games analysed from v33 on. For this game, open the mistakes below.</p>`}
    ${ser.length ? `<h3>Mistakes and blunders</h3>${ser.map((e) => `<div class="list-item weak errrow"><div><b>Move ${e.moveNo}: ${esc(e.played)}</b> ${e.best ? `<span class="muted">best was</span> <b>${esc(e.best)}</b>` : ""} ${P().level === "new" ? `<div class="small">${esc(plainMistake(e))}</div>` : `<span class="pill ${e.label}">${e.label} −${Math.round(e.drop)}%</span><div class="small muted">${esc(PH_NAME[e.phase] || e.phase || "")}${(e.tags || []).length ? ` · ${esc(e.tags.join(", "))}` : ""}</div>`}</div><button class="btn secondary small" data-errfen="${esc(e.fen)}">${g.san ? "Show" : "Open on board"}</button></div>`).join("")}` : `<p class="small">${beg ? "No pieces lost in this game." : "No mistakes or blunders in this game."}</p>`}</section></div>`;
}
// the evaluation through the game from the player's side (+ = good for you), with your mistakes as dots
// beginners: the mistakes they can see (engine errors with a concrete reason + every piece really lost)
function begErrs(g) {
  const plyOf = (e) => e.ply ?? (e.moveNo - 1) * 2 + (g.color === "w" ? 0 : 1);
  // concrete reason, or a really big blunder (−30% or more) even when the reason is deeper than piece counting
  const a = (g.errors || []).filter((e) => e.label !== "inaccuracy" && (plainConcrete(e) || (e.label === "blunder" && (e.drop || 0) >= 30)));
  const have = new Set(a.map(plyOf));
  return a.concat(materialSwings(g).filter((e) => !have.has(e.ply)).map((e) => ({ ...e, moveNo: Math.floor(e.ply / 2) + 1 }))).sort((x, y) => plyOf(x) - plyOf(y));
}
function evalGraphSvg(ev, color, errAt) {
  const W = 300, H = 70, n = ev.length, s = color === "w" ? 1 : -1;
  const y = (cp) => { const w = 2 / (1 + Math.exp(-0.00368208 * s * cp)) - 1; return (H / 2) * (1 - w); };
  const x = (k) => (k / Math.max(1, n - 1)) * W;
  const pts = ev.map((cp, k) => `${x(k).toFixed(1)},${y(cp).toFixed(1)}`).join(" ");
  const dots = Object.entries(errAt).filter(([, e]) => e.label !== "inaccuracy").map(([k, e]) => `<circle cx="${x(+k + 1)}" cy="${y(ev[+k + 1] ?? 0)}" r="3" class="${e.label}"><title>${e.played}: ${e.label}</title></circle>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Evaluation graph"><rect x="0" y="0" width="${W}" height="${H / 2}" class="up"/><line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" class="mid"/><polyline points="${pts}" class="evl"/>${dots}<g class="curline"><line x1="0" x2="0" y1="0" y2="${H}"/></g></svg>`;
}
function bindGameDetail(v, g, startPly) {
  let errRef = [];
  $("#gdClose", v).onclick = () => go("mygames");
  if (!g.san) v.querySelectorAll("[data-errfen]").forEach((b) => (b.onclick = () => go("board", { fen: b.dataset.errfen })));
  if (!g.san) return;
  if ($("#gdCoach", v)) CR.box($("#gdCoach", v), P().id, g, { open: (key) => go("review", { key }) });
  const brd = new Board($("#gdBoard", v), { interactive: false }); brd.setOrientation(g.color);
  const fens = [new Chess().fen()], lasts = [null]; const c = new Chess();
  for (const s of g.san) { try { const m = c.move(s); fens.push(c.fen()); lasts.push([m.from, m.to]); } catch { break; } }
  const errAt = {}; for (const e of P().level === "new" ? (g.errors || []).filter((x) => x.label === "inaccuracy").concat(begErrs(g)) : g.errors) { const ply = e.ply ?? (e.moveNo - 1) * 2 + (g.color === "w" ? 0 : 1); errAt[ply] = e; }
  let i = startPly != null ? Math.min(startPly, fens.length - 1) : 0;
  const box = $("#gdMoves", v);
  box.innerHTML = g.san.map((s, k) => `${k % 2 === 0 ? `<span class="mn">${k / 2 + 1}</span>` : ""}<button class="mv ${errAt[k] ? errAt[k].label : ""}" data-ply="${k + 1}">${esc(s)}</button>`).join(" ");
  const graph = $("#gdGraph", v);
  if (graph && g.ev) graph.innerHTML = evalGraphSvg(g.ev, g.color, errAt);
  const show = () => { brd.setFen(fens[i], { last: lasts[i] }); { const nb = $("#gdNextErr", v); if (nb && errRef.length) { const k = errRef.indexOf(i); nb.textContent = k >= 0 ? `Next mistake (${k + 1} of ${errRef.length})` : `Next mistake (${errRef.length})`; } } box.querySelectorAll(".mv").forEach((b) => b.classList.toggle("cur", +b.dataset.ply === i));
    const nextErr = errAt[i]; // at the position before your mistake: show the better move as an arrow
    if (nextErr && nextErr.best) { try { const mm = new Chess(fens[i]).move(nextErr.best); brd.setArrows([{ from: mm.from, to: mm.to }]); } catch {} }
    graph?.querySelector(".curline")?.setAttribute("transform", `translate(${(i / Math.max(1, fens.length - 1)) * 300},0)`);
    const mine = g.ev && g.ev[i] != null ? (g.color === "w" ? g.ev[i] : -g.ev[i]) : null;
    const evTxt = mine != null ? `<div class="small muted">Position now: ${Math.abs(mine) >= 1500 ? (mine > 0 ? "you are winning" : "your opponent is winning") : (Math.abs(mine) < 70 ? "about equal" : mine > 0 ? "better for you" : "better for your opponent")}${nextErr && nextErr.best ? ` · here you played <b>${esc(nextErr.played)}</b>; the arrow shows <b>${esc(nextErr.best)}</b>` : ""}</div>` : "";
    const e = errAt[i - 1];
    if (P().level === "new") { const nx = errAt[i]; $("#gdNote", v).innerHTML = nx && nx.label !== "inaccuracy" && plainConcrete(nx) ? `<div class="feedback warn"><b>Here you played ${esc(nx.played)}.</b> ${esc(plainMistake(nx))}${nx.best ? ` A better move was <b>${esc(nx.best)}</b> (the arrow).` : ""}</div>` : e && e.label !== "inaccuracy" && plainConcrete(e) ? `<div class="feedback warn">${esc(plainMistake(e))}</div>` : ""; return; }
    $("#gdNote", v).innerHTML = evTxt + (e ? `<div class="feedback ${e.label === "inaccuracy" ? "info" : "warn"}"><b>${esc(e.played)}</b> was ${e.label === "inaccuracy" ? "an" : "a"} ${e.label} (−${Math.round(e.drop)}% win chance). ${plainConcrete(e) ? esc(plainMistake(e)) + " " : ""}Better was <b>${esc(e.best || "?")}</b>${e.bestLine ? `: ${esc(e.bestLine)}` : ""}.</div>` : ""); };
  box.querySelectorAll(".mv").forEach((b) => (b.onclick = () => { i = +b.dataset.ply; show(); }));
  { // the PGN of this game, e.g. to upload it for a coach review
    const row = $("#gdStart", v).parentElement, b = document.createElement("button"); b.className = "btn secondary small"; b.textContent = "Copy this game"; b.title = "for a coach review (Games → Saved coach reviews explains how)";
    b.onclick = () => { const mv = (g.san || []).map((s, k) => (k % 2 ? "" : `${k / 2 + 1}. `) + s).join(" ");
      copy(`[Event "${g.event || "Game"}"]\n[Date "${(g.date || "").replace(/-/g, ".")}"]\n[White "${g.white || "?"}"]\n[Black "${g.black || "?"}"]\n[Result "${g.result || "*"}"]\n\n${mv} ${g.result || "*"}\n`); };
    row.appendChild(b); }
  $("#gdStart", v).onclick = () => { i = 0; show(); }; $("#gdEnd", v).onclick = () => { i = fens.length - 1; show(); };
  const errPlies = Object.keys(errAt).map(Number).filter((k) => errAt[k].label !== "inaccuracy" && (P().level !== "new" || plainConcrete(errAt[k]))).sort((a, b) => a - b);
  const nextErr = () => { const k = errPlies.find((x) => x > i) ?? errPlies[0]; if (k != null) { if (k <= i) toast("Back to your first mistake"); i = k; show(); $("#gdBoard", v).scrollIntoView({ block: "nearest", behavior: "smooth" }); } };
  errRef = errPlies;
  const nb = $("#gdNextErr", v); if (nb) { if (!errPlies.length) nb.remove(); else { nb.onclick = nextErr; show(); } }
  $("#gdBack", v).onclick = () => { i = Math.max(0, i - 1); show(); }; $("#gdFwd", v).onclick = () => { i = Math.min(fens.length - 1, i + 1); show(); };
  $("#gdBoardOpen", v).onclick = () => go("board", { fen: fens[i], orient: g.color, note: `From your game vs ${(g.color === "w" ? g.black : g.white) || "?"}, after move ${Math.ceil(i / 2)}` });
  if (graph) graph.onclick = (ev) => { const r = graph.getBoundingClientRect(); i = Math.max(0, Math.min(fens.length - 1, Math.round(((ev.clientX - r.left) / r.width) * (fens.length - 1)))); show(); };
  // arrow keys step through the game (desktop)
  const key = (ev) => { if (!document.body.contains(box)) return removeEventListener("keydown", key); if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "")) return;
    if (ev.key === "ArrowRight") { i = Math.min(fens.length - 1, i + 1); show(); ev.preventDefault(); } else if (ev.key === "ArrowLeft") { i = Math.max(0, i - 1); show(); ev.preventDefault(); } else if (ev.key === "n" || ev.key === "N") { nextErr(); ev.preventDefault(); } };
  addEventListener("keydown", key);
  // the mistakes listed below the replay jump to that moment of the game
  v.querySelectorAll(".gdetail [data-errfen]").forEach((b) => (b.onclick = () => { const k = fens.findIndex((f) => f.split(" ").slice(0, 4).join(" ") === b.dataset.errfen.split(" ").slice(0, 4).join(" ")); if (k >= 0) { i = k; show(); $("#gdBoard", v).scrollIntoView({ block: "nearest", behavior: "smooth" }); } else go("board", { fen: b.dataset.errfen }); }));
  show();
}

// ------------------------------------------------------------------ COMPARE
let cmpExtern = null; // players read from a backup file (kept in memory only, never saved)
function compare(v) {
  const me = P(); me.settings ||= {};
  // yourself in an earlier period: the same length just before the chosen period, or all your games
  const perNow = periodOf(me);
  const prevPer = (() => { if (perNow.kind === "all") return null; if (perNow.kind !== "custom") { const d = +perNow.kind; return { kind: "custom", from: new Date(Date.now() - 2 * d * 86400000).toISOString().slice(0, 10), to: new Date(Date.now() - d * 86400000 - 86400000).toISOString().slice(0, 10) }; }
    if (!perNow.from) return null; const f = Date.parse(perNow.from), t = perNow.to ? Date.parse(perNow.to) : Date.now(), len = t - f + 86400000; return { kind: "custom", from: new Date(f - len).toISOString().slice(0, 10), to: new Date(f - 86400000).toISOString().slice(0, 10) }; })();
  const last6 = { kind: "180" }, before6 = { kind: "custom", from: new Date(Date.now() - 360 * 86400000).toISOString().slice(0, 10), to: new Date(Date.now() - 181 * 86400000).toISOString().slice(0, 10) };
  const selfOpts = [perNow.kind === "all" ? { key: "self:6v6", name: "Me: last 6 vs previous 6 months", p: me, perA: last6, per: before6 } : null, prevPer ? { key: "self:prev", name: `Myself, the period before (${prevPer.from} to ${prevPer.to})`, p: me, per: prevPer } : null, perNow.kind !== "all" ? { key: "self:all", name: "Myself, all my games", p: me, per: { kind: "all" } } : null].filter(Boolean);
  const others = selfOpts.concat(Object.values(S.players).filter((x) => x.id !== me.id).map((x) => ({ key: "p:" + x.id, name: x.name, p: x })))
    .concat(cmpExtern ? Object.values(cmpExtern.players).map((x) => ({ key: "f:" + x.id, name: `${x.name} (from ${cmpExtern.file})`, p: x })) : []);
  const pick = others.find((o) => o.key === me.settings.cmpWith) || others[0] || null;
  const tcSel = me.settings.cmpTc || "";
  const pickHtml = `<div class="row" style="gap:10px;align-items:flex-end;flex-wrap:wrap">
      <label class="f">Compare ${esc(me.name)} with<select id="cmpWho">${others.length ? others.map((o) => `<option value="${esc(o.key)}" ${pick && o.key === pick.key ? "selected" : ""}>${esc(o.name)}</option>`).join("") : `<option value="">(no other player yet)</option>`}</select></label>
      <details class="more" style="flex-basis:100%"><summary>More options</summary><div class="row" style="gap:12px;align-items:flex-end"><label class="f">Time controls<select id="cmpTc"><option value="">All</option>${TC_CATS.map((c) => `<option value="${c}" ${c === tcSel ? "selected" : ""}>${TC_LABEL[c]}</option>`).join("")}</select></label>
      <label class="btn secondary" style="cursor:pointer">Open a friend's backup file<input type="file" id="cmpFile" accept=".json" class="visually-hidden"></label></div>${periodBarHtml(me)}</details></div>
    <p class="small muted">To see whether you improved, compare yourself with an earlier period: "the period before" uses the same length of time just before the period below (with "All time", the last 6 months against the 6 months before). To compare with a friend, a coach or a stronger player: add them as a player (player menu at the top → "+ New player"), fill in their Lichess or Chess.com name and load their games. Or load a backup file they sent you (Me → Backup and logbook); it is only read here, not saved.</p>`;
  if (!pick) { v.innerHTML = `<div class="card"><h2>Who to compare</h2>${pickHtml}</div>`; bindCompare(v, me); return; }
  const other = pick.p;
  const cmpPer = periodOf(me);
  const sel = (p) => realGames(p).filter((g) => (!tcSel || g.tc === tcSel) && inPeriod(g, cmpPer));
  const ga = pick.perA ? Object.values(me.games || {}).filter((g) => (!tcSel || g.tc === tcSel) && inPeriod(g, pick.perA)) : sel(me), gb = pick.per ? Object.values(me.games || {}).filter((g) => (!tcSel || g.tc === tcSel) && inPeriod(g, pick.per)) : sel(other);
  const colA = pick.perA ? "Last 6 months" : pick.per ? `${me.name}: ${periodLabel(perNow).toLowerCase()}` : me.name, colB = pick.perA ? "The 6 months before" : pick.per ? (pick.key === "self:prev" ? "the period before" : "all games") : other.name;
  const A = ga.length ? aggregate(ga) : null, B = gb.length ? aggregate(gb) : null;
  const TA = testSummary(me, A), TB = testSummary(other, B);
  // one row: label, value for each side, which direction is better ("hi" / "lo" / null), optional ranges for overlap
  const rows = [];
  const add = (label, a, b, better = null, fmt = (x) => x, ra = null, rb = null) => rows.push({ label, a, b, better, fmt, ra, rb });
  const sec = (label) => rows.push({ sec: label });
  const myMoves = (X) => Object.values(X.phaseMoves || {}).reduce((a, b) => a + b, 0);
  // the same number as the Report: the average of the game accuracies
  const accAll = (X) => X.cpl?.all?.me?.acc ?? null;
  const per = (X, k) => { const n = myMoves(X); return n ? +((100 * ((X.errorCounts || {})[k] || 0)) / n).toFixed(1) : null; };
  const g = (X, f) => { try { const r = X ? f(X) : null; return r === undefined ? null : r; } catch { return null; } };
  sec("Results");
  add("Games", g(A, (X) => X.games), g(B, (X) => X.games));
  add("Score", g(A, (X) => X.scorePct), g(B, (X) => X.scorePct), "hi", (x) => x + "%");
  add("Won / drawn / lost", g(A, (X) => `${X.wins} / ${X.draws} / ${X.losses}`), g(B, (X) => `${X.wins} / ${X.draws} / ${X.losses}`));
  const avgElo = (gs) => performance(gs)?.rating ?? null;
  if (pick.per) add("Rating (rapid and classical)", avgElo(ga), avgElo(gb), "hi"); else add("Rating", g(A, () => playerElo(me)), g(B, () => playerElo(other)), "hi");
  sec("Quality of moves");
  add("Accuracy", g(A, accAll), g(B, accAll), "hi");
  add("Loss per move (lower is better)", g(A, (X) => X.cpl.all.me.acpl), g(B, (X) => X.cpl.all.me.acpl), "lo", (x) => x, g(A, (X) => [X.cpl.all.me.lo, X.cpl.all.me.hi]), g(B, (X) => [X.cpl.all.me.lo, X.cpl.all.me.hi]));
  add("Blunders per 100 moves", g(A, (X) => per(X, "blunder")), g(B, (X) => per(X, "blunder")), "lo");
  add("Mistakes per 100 moves", g(A, (X) => per(X, "mistake")), g(B, (X) => per(X, "mistake")), "lo");
  add("Winning positions converted", g(A, (X) => (X.conversion.chances ? Math.round((100 * X.conversion.won) / X.conversion.chances) : null)), g(B, (X) => (X.conversion.chances ? Math.round((100 * X.conversion.won) / X.conversion.chances) : null)), "hi", (x) => x + "%");
  add("Lost positions saved", g(A, (X) => (X.resilience.lost ? Math.round((100 * X.resilience.saved) / X.resilience.lost) : null)), g(B, (X) => (X.resilience.lost ? Math.round((100 * X.resilience.saved) / X.resilience.lost) : null)), "hi", (x) => x + "%");
  sec("Phases (win-chance points per game, over all games)");
  for (const k of ["opening", "middlegame", "endgame"]) add(PH_NAME[k], g(A, (X) => X.phases.contrib[k].avg), g(B, (X) => X.phases.contrib[k].avg), "hi", (x) => sgn(x), g(A, (X) => [X.phases.contrib[k].lo, X.phases.contrib[k].hi]), g(B, (X) => [X.phases.contrib[k].lo, X.phases.contrib[k].hi]));
  for (const k of ["opening", "middlegame", "endgame"]) add(`${PH_NAME[k]}: loss per move`, g(A, (X) => X.cpl[k].me.acpl), g(B, (X) => X.cpl[k].me.acpl), "lo", (x) => x, g(A, (X) => [X.cpl[k].me.lo, X.cpl[k].me.hi]), g(B, (X) => [X.cpl[k].me.lo, X.cpl[k].me.hi]));
  add("Endgame reached", g(A, (X) => X.phases.flow.reachedEnd), g(B, (X) => X.phases.flow.reachedEnd), null, (x) => x + "% of games");
  { // how often each pattern is behind a mistake; only when most games have been read (Train, Patterns)
    const prof = (gs) => { const n = gs.reduce((a, q) => a + (q.errors || []).filter((e) => e.label === "mistake" || e.label === "blunder").length, 0); return gs.length && patternsWaiting(gs).length <= 0.2 * n ? patternProfile(gs, gameTime) : null; };
    const pa = A && prof(ga), pb = B && prof(gb);
    if (pa || pb) {
      sec("Patterns behind the mistakes (times per 10 games)");
      const cost = {}; for (const X of [pa, pb]) for (const r of X?.rows || []) cost[r.k] = (cost[r.k] || 0) + r.lost;
      const get = (X, k) => { if (!X) return [null, null]; const n = X.rows.find((r) => r.k === k)?.n || 0, f = 10 / X.games; return [+(n * f).toFixed(1), [+(Math.max(0, n - 1.96 * Math.sqrt(Math.max(1, n))) * f).toFixed(1), +((n + 1.96 * Math.sqrt(Math.max(1, n))) * f).toFixed(1)]]; };
      for (const k of Object.keys(cost).sort((x, y) => cost[y] - cost[x]).slice(0, 7)) { const [x, ra] = get(pa, k), [y, rb] = get(pb, k); add(PATTERN_NAMES[k][0], x, y, "lo", (z) => z, ra, rb); }
      if (!pa || !pb) add("Not read yet: open Insights → Patterns for this player once", pa ? "" : "–", pb ? "" : "–");
    }
  }
  sec("Style");
  add("Calm (0) ↔ sharp (100)", g(A, (X) => X.style.aggression), g(B, (X) => X.style.aggression));
  add("Checks / captures", g(A, (X) => `${X.style.checksPct}% / ${X.style.capturesPct}%`), g(B, (X) => `${X.style.checksPct}% / ${X.style.capturesPct}%`));
  add("Sacrifices per 10 games", g(A, (X) => X.style.sacPer10), g(B, (X) => X.style.sacPer10));
  add("Average game length", g(A, (X) => X.style.avgLength), g(B, (X) => X.style.avgLength), null, (x) => x + " moves");
  sec("Openings (most played family)");
  for (const c of ["w", "b"]) { const top = (X) => { const f = X.families.find((f) => f.color === c); return f ? `${f.name} · ${f.games}× · ${f.scorePct}%` : null; };
    add(c === "w" ? "As White" : "As Black", g(A, top), g(B, top)); }
  if (!pick.per && (TA || TB)) {
    sec("Thinking test");
    add("Test rating", TA?.overall ?? null, TB?.overall ?? null, "hi");
    add("Tactical / positional", TA ? `${TA.tactical ?? "–"} / ${TA.positional ?? "–"}` : null, TB ? `${TB.tactical ?? "–"} / ${TB.positional ?? "–"}` : null);
    add("Player type", TA?.type ?? null, TB?.type ?? null);
  }
  const small = (A?.games || 0) < 10 || (B?.games || 0) < 10;
  const fin = (R) => R && R.every((z) => z != null && isFinite(z));
  const overlap = (r) => small || ((r.ra || r.rb) && (!fin(r.ra) || !fin(r.rb) || (r.ra[0] <= r.rb[1] && r.rb[0] <= r.ra[1])));
  const cell = (r, side) => { const x = side === "a" ? r.a : r.b, y = side === "a" ? r.b : r.a;
    if (x === null || x === undefined) return `<td class="muted">–</td>`;
    const win = r.better && typeof x === "number" && typeof y === "number" && x !== y && (r.better === "hi" ? x > y : x < y);
    const R = side === "a" ? r.ra : r.rb;
    return `<td class="${win ? (overlap(r) ? "cmp-tie" : "cmp-win") : ""}">${esc(String(r.fmt(x)))}${R && R.every((z) => z != null && isFinite(z)) ? ` <span class="rng">${r.fmt(R[0])} to ${r.fmt(R[1])}</span>` : ""}</td>`; };
  // yourself then vs now: one plain sentence first
  const shown = rows.filter((r) => r.sec || r.a != null || r.b != null).filter((r, i, L) => !r.sec || (L[i + 1] && !L[i + 1].sec));
  const verdict = pick.per && A && B ? selfVerdict(ga, gb, A, B, small).html : "";
  v.innerHTML = `${verdict}
    <div class="card">${A && !B ? `<p class="feedback info" style="margin-top:0">${pick.per ? "There are no games in the earlier period yet, so there is nothing to compare with. This is where you stand now." : `${esc(other.name)} has no analysed games yet.`}</p>` : ""}${A && !B ? `<div class="kpis"><div><b>${Math.round(A.scorePct)}%</b><span>score</span></div><div><b>${accAll(A) == null ? "–" : Math.round(accAll(A))}</b><span>accuracy</span></div><div><b>${((A.errorCounts?.blunder || 0) / A.games).toFixed(1)}</b><span>blunders<br>a game</span></div></div><details class="more"><summary>All numbers</summary>` : ""}<div class="scroll"><table class="cmptable${B || TB ? "" : " solo"}"><tr><th></th><th>${esc(colA)}</th><th>${esc(colB)}</th></tr>
      ${shown.map((r) => (r.sec ? `<tr class="sec"><td colspan="3">${esc(r.sec)}</td></tr>` : `<tr><td>${esc(r.label)}</td>${cell(r, "a")}${cell(r, "b")}</tr>`)).join("")}</table></div>
      <p class="small muted"><span class="cmp-win">Green</span> = clearly better. <span class="cmp-tie">Light green</span> = better, but the 95% ranges overlap (or one player has fewer than 10 games), so it may be chance. Loss per move is in hundredths of a pawn. Phases need games analysed with this version${!A || !B ? "; a player without analysed games shows dashes" : ""}. Ratings from different sites (Lichess vs Chess.com) aren't directly comparable.</p>${A && !B ? "</details>" : ""}</div><div class="card"><h2>Who to compare</h2>${pickHtml}</div>`;
  bindCompare(v, me);
}
function bindCompare(v, me) {
  bindPeriodBar(v, me, "compare");
  $("#cmpWho", v).onchange = (e) => { me.settings.cmpWith = e.target.value; save(); go("compare"); };
  $("#cmpTc", v).onchange = (e) => { me.settings.cmpTc = e.target.value; save(); go("compare"); };
  $("#cmpFile", v).onchange = async (e) => { const f = e.target.files[0]; if (!f) return;
    try { const d = normalise(JSON.parse(await f.text())); if (!d || !Object.keys(d.players).length) throw 0;
      cmpExtern = { file: f.name, players: d.players }; me.settings.cmpWith = "f:" + Object.keys(d.players)[0]; save(); go("compare"); toast(`Read ${Object.keys(d.players).length} player${Object.keys(d.players).length === 1 ? "" : "s"} from the file`); }
    catch { toast("That file isn't a Chess Coach backup"); } };
}

// ------------------------------------------------------------------ BOARD (analysis)
function board(v, arg) {
  const p = P(); p.settings ||= {};
  v.innerHTML = `<div class="two"><div><div class="taskline"><b>Move a piece to start</b></div><div id="ab"></div>
    <div class="row" style="margin-top:8px"><button class="btn secondary" id="undo">↶ Undo</button><button class="btn secondary" id="flip">⇅ Flip</button><button class="btn secondary" id="startpos">Start position</button><button class="btn secondary" id="clear">Empty board</button></div>
</div>
    <div><div class="card"><h2>Analysis</h2>
      <div class="row" style="margin-top:10px"><label class="row small"><input type="checkbox" id="auto" ${p.settings.autoEngine ? "checked" : ""}> Show engine</label><label class="row small"><input type="checkbox" id="vs"> Engine plays the other side</label><label class="row small"><input type="checkbox" id="bookT" ${p.settings.book || arg?.book ? "checked" : ""}> Opening book</label></div>
      <div class="lines" id="lines" style="margin-top:8px"></div><div class="small muted" id="moves" style="margin-top:8px"></div><details class="more"><summary>Set up a position</summary><label class="f">FEN<input id="fen"></label><div class="row" style="margin-top:8px"><button class="btn secondary" id="load">Load FEN</button><button class="btn secondary" id="pgnLoad">Load PGN…</button></div></details></div>
      <div class="card ${p.settings.book || arg?.book ? "" : "hidden"}" id="bookCard"><h2>Opening book</h2><div id="ex"></div></div>
      <div class="card" id="sheet"></div>
      <div class="card"><h2>Read the position</h2><p class="small muted">Material, loose pieces, threats, kings, pawns and activity, plus what that means for the plan. Fill in the Checklist first, then compare.</p>
      <button class="btn secondary" id="readBtn">Read the position</button><div id="readOut" style="margin-top:8px"></div>${evalGuideHtml()}</div>
      <div class="card"><h2>Next</h2><div class="row"><button class="btn secondary" id="claude">Copy for Claude (plan question)</button><button class="btn secondary" id="addPz">Add as puzzle</button><button class="btn secondary" id="addEg">Add as endgame drill</button></div><div id="egForm" class="hidden" style="margin-top:10px"><div class="form"><label class="f">Name<input id="egName" placeholder="e.g. Rook endgame vs Jan"></label><label class="f">Task for the side to move<select id="egGoal"><option value="win">Win</option><option value="draw">Hold the draw</option></select></label></div><div class="row" style="margin-top:8px"><button class="btn" id="egSave">Add to Endgames</button></div></div>
      <p class="small muted">"Copy for Claude" copies the position, your moves and the engine lines as a question, ready to paste into a chat with Claude.</p></div></div></div>`;
  const brd = new Board($("#ab"));
  const hist = [];
  let lastLines = [], lastLinesFen = null;
  const startFen = arg?.fen || new Chess().fen();
  brd.setFen(startFen); brd.setOrientation(arg?.orient || startFen.split(" ")[1]);
  thinkSheet($("#sheet"), () => brd.fen(), { note: arg?.note || null, source: "board" });
  // opened from another page with a position: a way back to it
  if (arg?.fen && prevNav && prevNav.t !== "board") { const b = document.createElement("button"); b.className = "btn secondary small"; b.style.marginBottom = "8px"; b.textContent = `← Back to ${TITLES[prevNav.t] || prevNav.t}`; const back = prevNav; b.onclick = () => go(back.t, back.arg); v.prepend(b); }
  let readOpen = false;
  const drawRead = () => { if (readOpen) $("#readOut").innerHTML = readerHtml(brd.fen()); };
  $("#readBtn").onclick = () => { readOpen = !readOpen; $("#readBtn").textContent = readOpen ? "Hide reading" : "Read the position"; $("#readOut").innerHTML = readOpen ? readerHtml(brd.fen()) : ""; };
  let token = 0, ex = null;
  const showBook = () => {
    const on = $("#bookT").checked; $("#bookCard").classList.toggle("hidden", !on);
    if (on && !ex) ex = mountExplorer($("#ex"), { getFen: () => brd.fen(), p, esc, go, onMove: (uci) => { const before = brd.fen(); const r = brd.play(uci); if (r) brd.onMove(r, before); } });
    else if (on) ex.refresh();
  };
  const refresh = async () => {
    $("#fen").value = brd.fen();
    if (ex && $("#bookT").checked) ex.refresh();
    $("#moves").textContent = hist.length ? "Moves: " + hist.map((h) => h.san).join(" ") : "";
    const c = brd.chess;
    drawRead();
    if (c.isGameOver()) { $("#lines").innerHTML = `<div>${c.isCheckmate() ? "Checkmate" : "Draw"}</div>`; return; }
    if (!$("#auto").checked) { $("#lines").innerHTML = `<div class="muted small">Engine hidden. Think first, then tick "Show engine".</div>`; brd.setArrows([]); return; }
    const my = ++token; $("#lines").innerHTML = `<div class="muted">Thinking…</div>`;
    const fen = brd.fen();
    getEngine().cancel("lines"); // only the current position matters (other engine work keeps going)
    const res = await getEngine().analyse(fen, { movetime: 1200, multipv: 3, tag: "lines" });
    if (my !== token) return;
    lastLines = res; lastLinesFen = fen;
    const black = fen.split(" ")[1] === "b";
    $("#lines").innerHTML = res.map((l) => `<div><b>${fmtScore(l, black)}</b> ${esc(pvToSan(fen, l.pv, 10))}</div>`).join("") + `<div class="muted small">Eval from White's point of view · depth ${res[0]?.depth || "?"}</div>`;
    if (res[0]?.pv[0]) brd.setArrows([{ from: res[0].pv[0].slice(0, 2), to: res[0].pv[0].slice(2, 4) }]);
  };
  brd.onMove = async (mv, before) => {
    hist.push({ san: mv.san, before });
    if ($("#vs").checked && !brd.chess.isGameOver()) {
      brd.locked = true;
      const fenNow = brd.fen();
      getEngine().cancel("reply");
      const [l] = await getEngine().analyse(fenNow, { movetime: 700, tag: "reply" });
      if (brd.fen() !== fenNow) { brd.locked = false; return; } // the position changed meanwhile (undo / new position)
      if (l?.pv[0]) { const b = brd.fen(); const r = brd.play(l.pv[0]); if (r) hist.push({ san: r.san, before: b, engine: true }); }
      brd.locked = false;
    }
    refresh();
  };
  // undo takes back the engine's reply too, so it's your turn again
  $("#undo").onclick = () => { let h = hist.pop(); if (h?.engine && hist.length) h = hist.pop(); if (h) { getEngine().cancel("lines"); getEngine().cancel("reply"); brd.setFen(h.before); brd.locked = false; refresh(); } };
  $("#flip").onclick = () => brd.flip();
  $("#startpos").onclick = () => { hist.length = 0; brd.setFen(new Chess().fen()); refresh(); };
  $("#clear").onclick = () => { $("#fen").value = ""; $("#fen").focus(); };
  $("#load").onclick = () => { try { const f = $("#fen").value.trim(); new Chess(f); hist.length = 0; brd.setFen(f); brd.setOrientation(f.split(" ")[1]); refresh(); } catch (e) { toast("Invalid FEN"); } };
  $("#pgnLoad").onclick = () => { const t = prompt("Paste a PGN (one game):"); if (!t) return; try { const g = parseGame(t); hist.length = 0; brd.setFen(g.fens[g.fens.length - 1]); g.moves.forEach((m, i) => hist.push({ san: m.san, before: g.fens[i] })); refresh(); } catch { toast("Couldn't read the PGN"); } };
  $("#auto").onchange = () => { p.settings.autoEngine = $("#auto").checked; save(); refresh(); };
  $("#bookT").onchange = () => { p.settings.book = $("#bookT").checked; save(); showBook(); };
  if ($("#bookT").checked) showBook();
  $("#addPz").onclick = async () => {
    const fen = brd.fen(); toast("Engine is looking for the best move…");
    const [l] = await getEngine().analyse(fen, { movetime: 1500 });
    if (!l?.pv[0]) return toast("No move found");
    const m = new Chess(fen).move({ from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4), promotion: l.pv[0][4] });
    const key = "own#" + Date.now().toString(36);
    p.puzzles[key] = { key, fen, played: "?", best: m.san, bestLine: pvToSan(fen, l.pv, 8), game: "", moveNo: +fen.split(" ")[5], color: fen.split(" ")[1], phase: "own position", tags: [], evalBefore: +(lineToCp(l) / 100).toFixed(2), drop: 0, box: 0, due: today() };
    save(); logEvent("puzzle", "Own position added as puzzle"); toast("Added under Puzzles");
  };
  $("#claude").onclick = () => {
    const fen = brd.fen(), black = fen.split(" ")[1] === "b";
    copy(`Chess question: what is the right plan in this position, and WHY? Explain the pawn structure, the worst piece of each side, and the 2-3 candidate plans.\n\nFEN: ${fen}\n${hist.length ? "Moves played to get here: " + hist.map((h) => h.san).join(" ") + "\n" : ""}${lastLinesFen === fen && lastLines.length ? `Stockfish (eval from White's view):\n${lastLines.map((l) => `${fmtScore(l, black)} ${pvToSan(fen, l.pv, 8)}`).join("\n")}` : "(no engine lines for this position)"}\n\nMy idea was: …`);
  };
  $("#addEg").onclick = () => {
    const box = $("#egForm"); box.classList.toggle("hidden");
    if (!box.classList.contains("hidden")) { $("#egName").value = ""; $("#egName").focus(); }
  };
  $("#egSave").onclick = () => {
    const theme = $("#egName").value.trim(); if (!theme) { toast("Give the position a name"); $("#egName").focus(); return; }
    const fen = brd.fen(); const goal = $("#egGoal").value;
    { // a position where the side NOT to move is in check can't happen in a game (the king could be taken)
      const f = fen.split(" "); f[1] = f[1] === "w" ? "b" : "w"; f[3] = "-"; let bad = false; try { bad = new Chess(f.join(" ")).inCheck(); } catch { bad = false; }
      if (bad) { toast(`Not a legal position: ${fen.split(" ")[1] === "w" ? "Black" : "White"} is in check while it is ${fen.split(" ")[1] === "w" ? "White" : "Black"}'s move.`); return; } }
    p.customEndgames.push({ id: "c" + Date.now().toString(36), level: "Own position", theme, fen, side: fen.split(" ")[1], goal, grade: "engine", idea: "Your own position: work out the plan first, then check it with the engine on the Board." });
    save(); logEvent("endgame", "Position added: " + theme); toast("Added under Endgames"); $("#egForm").classList.add("hidden");
  };
  refresh();
}

// ------------------------------------------------------------------ THINKING TOOLS (reader + checklist + notebook)
const QUESTIONS = [
  ["material", "1. Material & imbalances", "Who has more? Are there special imbalances (bishop pair, two minors vs rook, exchange)?"],
  ["threats", "2. Opponent's threats & loose pieces", "What did their last move change? What do THEY want to take or check next? Which pieces (yours or theirs) are loose or hanging?"],
  ["forcing", "3. My forcing moves", "Checks, captures and threats that I have. Do any of them work?"],
  ["structure", "4. Kings & pawn structure", "Whose king is weaker? Passed, isolated or doubled pawns? Open files? Which pawn breaks are there?"],
  ["plan", "5. Plan: worst piece & goal", "Which of my pieces is worst, and where does it belong? What is my goal for the next 3-5 moves?"],
];

function readerHtml(fen) {
  let R; try { R = readPosition(fen); } catch (e) { return `<p class="muted">Couldn't read this position.</p>`; }
  const sec = (t, k) => `<h3>${t}</h3><ul class="small">${R.sections[k].map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  return `<div class="feedback info small"><b>What this means for ${R.turn === "w" ? "White" : "Black"} (to move):</b><ul>${R.hints.map((h) => `<li>${esc(h)}</li>`).join("")}</ul></div>` +
    sec("Material", "material") + sec("Loose & hanging pieces", "loose") + sec("Threats (opponent)", "threats") + sec("Forcing moves (side to move)", "forcing") +
    sec("King safety", "kings") + sec("Pawn structure & files", "pawns") + sec("Activity", "activity") +
    `<p class="small muted">Rule-based reading (no engine): good for spotting facts, but you have to judge what matters most. Then compare with the engine.</p>`;
}

// Checklist: 5 questions + candidate moves with ideas, checked by the engine on request.
// getFen() returns the position the sheet is about; note = existing notebook entry or null.
function thinkSheet(container, getFen, { note = null, source = "board", title = "" } = {}) {
  const p = P();
  const n = note || { id: null, answers: {}, candidates: [{ move: "", idea: "" }], conclusion: "", title };
  container.innerHTML = `<h2>Checklist</h2>
    <p class="small muted">Answer the questions BEFORE you look at the engine. Short notes are fine, the point is that you look.</p>
    ${QUESTIONS.map(([k, t, help]) => `<label class="f" style="margin-top:8px"><b style="color:var(--ink)">${t}</b><span class="small">${help}</span><textarea data-q="${k}" style="min-height:52px">${esc(n.answers[k] || "")}</textarea></label>`).join("")}
    <h3>Candidate moves</h3><p class="small muted">Write 2-3 moves with the idea behind each one, and the opponent's best answer you expect.</p>
    <div id="cands"></div>
    <div class="row" style="margin-top:6px"><button class="btn secondary" id="addCand">+ Candidate</button><button class="btn" id="checkCands">Check candidates with engine</button></div>
    <label class="f" style="margin-top:10px"><b style="color:var(--ink)">Conclusion / what I learned</b><textarea id="concl" style="min-height:52px">${esc(n.conclusion || "")}</textarea></label>
    <div class="row" style="margin-top:8px"><input class="grow" id="noteTitle" placeholder="Title (e.g. 'Middlegame vs X, move 22')" value="${esc(n.title || "")}"><button class="btn secondary" id="saveNote">Save to notebook</button></div>`;
  const cands = container.querySelector("#cands");
  const drawCands = () => {
    cands.innerHTML = n.candidates.map((c, i) => `<div class="list-item" style="margin:6px 0"><div class="row"><input data-cm="${i}" placeholder="Move (e.g. Nd7)" value="${esc(c.move)}" style="width:110px">
      <input class="grow" data-ci="${i}" placeholder="Idea: why this move, what do I expect?" value="${esc(c.idea)}"><button class="btn secondary small" data-cx="${i}" title="Remove">✕</button></div>
      ${c.verdict ? `<div class="small" style="margin-top:4px"><span class="pill ${c.verdict === "best" || c.verdict === "good" ? "good" : c.verdict}">${esc(c.verdict)}</span> eval ${esc(c.evalTxt)} · line: ${esc(c.line)}</div>` : ""}
      ${c.error ? `<div class="small" style="color:var(--bad)">${esc(c.error)}</div>` : ""}</div>`).join("");
    cands.querySelectorAll("[data-cm]").forEach((x) => (x.oninput = () => { n.candidates[+x.dataset.cm].move = x.value.trim(); n.candidates[+x.dataset.cm].verdict = null; }));
    cands.querySelectorAll("[data-ci]").forEach((x) => (x.oninput = () => (n.candidates[+x.dataset.ci].idea = x.value)));
    cands.querySelectorAll("[data-cx]").forEach((x) => (x.onclick = () => { n.candidates.splice(+x.dataset.cx, 1); drawCands(); }));
  };
  drawCands();
  const collect = () => { container.querySelectorAll("[data-q]").forEach((t) => (n.answers[t.dataset.q] = t.value)); n.conclusion = container.querySelector("#concl").value; n.title = container.querySelector("#noteTitle").value.trim(); };
  container.querySelector("#addCand").onclick = () => { collect(); n.candidates.push({ move: "", idea: "" }); drawCands(); };
  container.querySelector("#checkCands").onclick = async (ev) => {
    collect(); const fen = getFen(); const btn = ev.target; btn.disabled = true; btn.textContent = "Checking…";
    const stm = fen.split(" ")[1];
    for (const c of n.candidates) {
      c.error = null; c.verdict = null;
      if (!c.move) continue;
      let mv; try { mv = new Chess(fen).move(c.move); } catch { mv = null; }
      if (!mv) { c.error = `"${c.move}" is not a legal move in this position.`; continue; }
      c.move = mv.san;
      const g = await gradeMove(fen, mv.from + mv.to + (mv.promotion || ""), 1200);
      c.verdict = g.verdict; const sg = (x) => (x >= 9000 ? "mate" : x <= -9000 ? "getting mated" : (x >= 0 ? "+" : "") + (x / 100).toFixed(2));
      c.evalTxt = `${sg(g.afterCp)} for ${stm === "w" ? "White" : "Black"} (best move: ${sg(g.bestCp)})`;
      const after = new Chess(fen); after.move(c.move);
      const [l] = await getEngine().analyse(after.fen(), { movetime: 600 });
      c.line = `${mv.san} ${pvToSan(after.fen(), l?.pv || [], 6)}`.trim();
      c.best = g.bestLine.split(" ")[0];
    }
    const bestTxt = n.candidates.find((c) => c.best)?.best;
    drawCands(); btn.disabled = false; btn.textContent = "Check candidates with engine";
    if (bestTxt && !n.candidates.some((c) => c.move === bestTxt)) cands.insertAdjacentHTML("beforeend", `<div class="feedback info small">The engine's top move is <b>${esc(bestTxt)}</b>, which is not on your list. Which question would have led you to it?</div>`);
  };
  container.querySelector("#saveNote").onclick = () => {
    collect();
    const entry = { ...n, id: n.id || "n" + Date.now().toString(36), fen: getFen(), date: n.date || today(), updated: today(), source, title: n.title || `Position ${today()}` };
    p.notebook ||= [];
    const i = p.notebook.findIndex((x) => x.id === entry.id);
    if (i >= 0) p.notebook[i] = entry; else { p.notebook.unshift(entry); logEvent("notebook", "Position saved: " + entry.title); }
    n.id = entry.id; save(); toast("Saved in Notebook");
  };
  return { collect, note: n };
}

function evalGuideHtml() {
  return `<details><summary><b>How do I evaluate a position?</b> (tap to open)</summary>
  <div class="small" style="margin-top:8px">
  <p><b>Who is better, and why?</b> Go through these four factors, roughly in order of importance:</p>
  <ol><li><b>Material</b>: pawn 1, knight/bishop 3, rook 5, queen 9. Two minor pieces vs a rook ≈ +1 for the pieces in the middlegame. The bishop pair is worth about half a pawn in open positions.</li>
  <li><b>King safety</b>: a king with few pawns in front of it, or open files toward it, can outweigh material, especially with queens on the board.</li>
  <li><b>Activity</b>: which pieces do something, and which are passive? Look for the worst piece of each side. Who has open files and outposts?</li>
  <li><b>Pawn structure</b>: passed pawns (strong, push them), isolated or doubled pawns (weak, targets), pawn breaks (how you open the position).</li></ol>
  <p><b>From evaluation to plan:</b> if you are ahead in material, remove counterplay and trade pieces. If the enemy king is weak, attack it. If you have the better structure, trade into an endgame. If you have a passive piece, improve it first.</p>
  <p><b>Finding candidate moves:</b></p>
  <ol><li>Forcing moves first: <b>checks, captures, threats</b>, for both sides.</li>
  <li>No tactics? Then look at <b>improving moves</b>: worst piece to a better square, a rook to an open file, a pawn break, prophylaxis (stop their plan).</li>
  <li>Pick 2-3 candidates. For EACH one: what is the opponent's best reply? The candidate that holds up best against the best reply wins.</li>
  <li><b>Blunder check</b> before you play: what does this piece leave unprotected? Which line opens? What can the opponent take or check now?</li></ol>
  <p><b>Reading the engine number</b> (+ = good for White): ±0.3 equal · ±0.7 slightly better · ±1.5 clearly better · ±3 or more winning. The number says WHO is better; your four factors say WHY.</p>
  <p><b>Order matters:</b> pieces before pawns (a pawn move can't be undone), moves with tempo first, and grab free material before trading.</p>
  </div></details>`;
}

// ------------------------------------------------------------------ NOTEBOOK
function notebook(v) {
  const p = P(); p.notebook ||= [];
  v.innerHTML = `<div class="card"><h2>Notebook</h2><p>Positions you saved, with your own thoughts.</p>${evalGuideHtml()}</div>
    ${p.notebook.length ? p.notebook.map((n) => `<div class="card"><div class="row" style="justify-content:space-between"><h2 style="margin:0">${esc(n.title)}</h2><span class="small muted">${esc(n.date)}${n.updated && n.updated !== n.date ? " · updated " + esc(n.updated) : ""}</span></div>
      <div class="small muted" style="margin:4px 0 8px">FEN: <code>${esc(n.fen)}</code></div>
      ${QUESTIONS.filter(([k]) => n.answers?.[k]).map(([k, t]) => `<div class="small"><b>${t}</b>: ${esc(n.answers[k])}</div>`).join("")}
      ${n.candidates?.filter((c) => c.move).length ? `<h3>Candidates</h3>${n.candidates.filter((c) => c.move).map((c) => `<div class="small">• <b>${esc(c.move)}</b>: ${esc(c.idea || "")} ${c.verdict ? `<span class="pill ${c.verdict === "best" || c.verdict === "good" ? "good" : c.verdict}">${esc(c.verdict)}</span>` : ""}</div>`).join("")}` : ""}
      ${n.conclusion ? `<div class="feedback info small"><b>Conclusion:</b> ${esc(n.conclusion)}</div>` : ""}
      <div class="row" style="margin-top:8px"><button class="btn secondary" data-open="${n.id}">Open on Board</button><button class="btn secondary" data-copy="${n.id}">Copy for Claude</button><button class="btn secondary" data-del="${n.id}">Delete</button></div></div>`).join("") : `<section class="card empty"><div class="hero-king">${kingSvg("white", "read")}</div><div><h2>Nothing here yet</h2><p>Set up a position on the board, answer the questions in the Checklist, and save it. It will wait for you here.</p><button class="btn" id="toB">Open the board</button></div></section>`}`;
  $("#toB") && ($("#toB").onclick = () => go("board"));
  v.querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => { const n = p.notebook.find((x) => x.id === b.dataset.open); go("board", { fen: n.fen, note: n }); }));
  v.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => { if (confirm("Delete this position?")) { p.notebook = p.notebook.filter((x) => x.id !== b.dataset.del); save(); go("notebook"); } }));
  v.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => { const n = p.notebook.find((x) => x.id === b.dataset.copy); copy(noteForClaude(n)); }));
}
function noteForClaude(n) {
  return `Chess position: give feedback on my thinking. Is my assessment right, which candidate is best and WHY, and what did I miss?\n\nFEN: ${n.fen}\n\n` +
    QUESTIONS.map(([k, t]) => `${t}: ${n.answers?.[k] || "-"}`).join("\n") +
    `\n\nMy candidates:\n${(n.candidates || []).filter((c) => c.move).map((c) => `- ${c.move}: ${c.idea || ""}${c.verdict ? ` [engine: ${c.verdict}, ${c.evalTxt}]` : ""}`).join("\n")}\n\nConclusion: ${n.conclusion || "-"}`;
}

// ------------------------------------------------------------------ LOG
function log(v) {
  const p = P();
  v.innerHTML = `<div class="card"><h2>Next steps</h2>${nextStepsHtml(p)}</div>
  <div class="card"><h2>Add a note</h2><textarea id="note" placeholder="e.g. 'Session with Claude about the Caro-Kann: main plan …', or tournament results"></textarea><div class="row" style="margin-top:6px"><button class="btn secondary" id="addNote">Save note</button></div></div>
  <div class="card"><h2>Log</h2>${p.log.length ? `<div class="scroll"><table>${p.log.slice(0, 200).map((l) => `<tr><td class="small muted" style="white-space:nowrap">${l.date.slice(0, 10)}</td><td><span class="pill">${esc(l.type)}</span></td><td class="anywhere">${esc(l.text)}</td></tr>`).join("")}</table></div>` : `<p class="muted">Nothing logged yet.</p>`}</div>
  <div class="card"><h2>Export & backup</h2><p class="small">Your data is stored only in this browser. Back it up regularly, or use the backup to move to another device.</p>
    <div class="row"><button class="btn secondary" id="md">Export training log (Markdown)</button><button class="btn secondary" id="bk">Backup all players (JSON)</button><label class="btn secondary" style="cursor:pointer">Restore backup<input type="file" id="rs" accept=".json" class="visually-hidden"></label></div></div>`;
  bindNextSteps(v, p);
  $("#addNote").onclick = () => { const t = $("#note").value.trim(); if (!t) { toast("Type a note first"); $("#note").focus(); return; } logEvent("note", t); toast("Note added"); go("log"); };
  $("#md").onclick = () => download(`chess-coach-${slug(p.name)}.md`, markdownLog(p), "text/markdown");
  $("#bk").onclick = () => download(`chess-coach-backup-${today()}.json`, JSON.stringify(S), "application/json");
  $("#rs").onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const d = normalise(JSON.parse(await f.text())); if (!d || !Object.keys(d.players).length) throw 0; if (!confirm("Replace everything in this browser with the backup?")) return; S = d; save(); go("home"); toast("Backup restored"); } catch { toast("Not a valid backup"); }
  };
}
const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-");
function download(name, text, type) { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); }
function markdownLog(p) {
  const gs = realGames(p); const A = gs.length ? aggregate(gs) : null; const D = A ? diagnose(A, p) : null;
  const L = [`# Chess Coach: ${p.name}`, "", `Updated: ${today()}`, "", "## Profile", `- Lichess: ${p.lichess || "–"} · Chess.com: ${p.chesscom || "–"} · Rating: ${playerElo(p)}`, `- Goal: ${p.goal || "–"} · ${p.hours} h/week`, ""];
  if (A) {
    L.push(`## Diagnosis (${A.games} games, score ${A.scorePct}%)`, "| Phase | Accuracy | Errors/100 moves |", "|---|---|---|", ...Object.keys(A.phaseAcc).map((k) => `| ${k} | ${A.phaseAcc[k]} | ${A.seriousPer100[k]} |`), "");
    L.push("### Strengths", ...D.strengths.map((s) => `- **${s.title}**: ${s.evidence}`), "", "### Points to work on", ...D.weaknesses.map((w) => `- **${w.title}**: ${w.evidence}`), "");
    L.push("## Training plan", ...D.plan.weekly.map((w) => `- ${w.what}: ${w.mins} min/week. ${w.how}`), "");
  }
  L.push("## Repertoire", `- White: ${p.repertoire.white || "–"}`, `- vs 1.e4: ${p.repertoire.vsE4 || "–"}`, `- vs 1.d4: ${p.repertoire.vsD4 || "–"}`, p.repertoire.notes ? `\n${p.repertoire.notes}` : "", "");
  L.push("## Endgame tracker", "| Position | Status | Next review |", "|---|---|---|", ...allEndgames(p).map((e) => { const s = p.endgames[e.id]; return `| ${e.theme} | ${!s ? "new" : s.box >= 4 ? "known" : "learning"} | ${s ? s.due : "–"} |`; }), "");
  const pz = Object.values(p.puzzles); L.push(`## Puzzles from own games`, `${pz.length} total, ${pz.filter((x) => x.box >= 4).length} known, ${pz.filter((x) => !x.due || x.due <= today()).length} due.`, "");
  if ((p.notebook || []).length) L.push("## Notebook", ...p.notebook.slice(0, 30).map((n) => `- **${n.title}** (${n.date}): ${(n.candidates || []).filter((c) => c.move).map((c) => c.move + (c.idea ? " [" + c.idea + "]" : "")).join("; ")}${n.conclusion ? " → " + n.conclusion : ""}`), "");
  L.push("## Next steps", ...p.nextSteps.map((s) => `- [${s.done ? "x" : " "}] ${s.text}`), "", "## Log", ...p.log.slice(0, 100).map((l) => `- ${l.date.slice(0, 10)} · ${l.type} · ${l.text}`));
  return L.join("\n");
}

// ------------------------------------------------------------------ install as app (PWA)
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch((e) => console.warn("SW registration failed", e));
let installEvt = null;
const standalone = () => window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; $("#installBtn").classList.remove("hidden"); });
window.addEventListener("appinstalled", () => { $("#installBtn").classList.add("hidden"); toast("Chess Coach is installed"); });
$("#installBtn").onclick = async () => {
  if (installEvt) { installEvt.prompt(); await installEvt.userChoice; installEvt = null; $("#installBtn").classList.add("hidden"); return; }
  alert("iPhone/iPad: tap the Share button in Safari, then 'Add to Home Screen'.\nAndroid: Chrome menu ⋮ → 'Install app'.\nComputer: the install icon at the right of the Chrome/Edge address bar.");
};
if (!standalone() && /iPhone|iPad|iPod/.test(navigator.userAgent)) $("#installBtn").classList.remove("hidden");

// ------------------------------------------------------------------ boot
if (!S.current || !S.players[S.current]) S.current = Object.keys(S.players)[0] || null;
$("#jobCancel").onclick = () => {
  if (!confirm("Cancel this analysis? Games that are finished are kept; the rest is dropped.")) return;
  { const pl = S.players[loadQueue()?.player]; if (pl && loadQueue().auto) { pl.auto = { ...(pl.auto || {}), hold: today(), full: false }; save(); } }
  if (running) { running.cancel(); return; }
  const q = loadQueue(); for (const e of pool) e.terminate(); pool.length = 0; saveQueue(null);
  jobDone(q ? `Analysis cancelled. ${q.added || 0} game${q.added === 1 ? "" : "s"} finished and kept, ${q.items?.length || 0} not analysed.` : "Analysis cancelled."); if (tab === "games") go("games");
};
$("#jobStop").onclick = () => {
  if (running) { running.stop = true; $("#jobStop").classList.add("hidden"); $("#jobText").textContent = "Pausing: the games being analysed now are finished first… (Cancel stops at once)"; return; }
  const q = loadQueue(); if (q && q.items?.length) processQueue(q);
};
setTimeout(resumeBanner, 800); setTimeout(() => autoLoad(), 2500);
const startTab = new URLSearchParams(location.search).get("tab");
go(startTab && views[startTab] ? startTab : "home");
window.__chesscoach = { get state() { return S; }, go };
applyTheme();
new MutationObserver(() => tidy($("#view").firstElementChild, TITLES[tab])).observe($("#view"), { childList: true, subtree: true });
