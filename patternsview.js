// "Patterns": which patterns are behind the mistakes in your own games, when they happen, and training for each of them.
// Works on the games that are stored for the player. A game analysed before this page existed misses the opponent's answer to
// each mistake (e.ref); the engine finds it here, once, and it is kept.
import { kingSays } from "./shell.js";
import { Chess } from "./vendor/chess.js";
import { find, inSolution, NAMES } from "./patterns.js";
import { miniBoard } from "./openingsview.js";

const VERSION = 1, PIECE = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight", P: "pawn" };
// how far a count is from what you would expect by chance (in standard deviations): below about 1.6 it is not told
const far = (c, n, p) => (n && p > 0 && p < 1 ? (c - n * p) / Math.sqrt(n * p * (1 - p)) : 0);
const serious = (e) => e.label === "mistake" || e.label === "blunder";
const pieceOf = (san) => (/^[KQRBN]/.test(san || "") ? san[0] : /^O-O/.test(san || "") ? "K" : "P");
const pct = (n, t) => (t ? Math.round((100 * n) / t) : 0);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const after = (e) => { try { const c = new Chess(e.fen); c.move(e.played); return c; } catch { return null; } };
export const waiting = (games) => games.flatMap((g) => (g.errors || []).filter((e) => serious(e) && (e.ref === undefined || !e.best)));

// the pattern of one stored mistake: { k, how } is kept, the sentence is made again when it is shown
function read(e) {
  if (e.pat && e.pat.v === VERSION) return e.pat.k ? e.pat : null;
  if (e.ref === undefined || !e.best) return null;
  let z = null; try { z = find(e); } catch (x) { console.warn("pattern", x); }
  e.pat = z ? { v: VERSION, k: z.k, how: z.how } : { v: VERSION };
  return z ? e.pat : null;
}
export const sentence = (e) => { try { return find(e)?.text || ""; } catch { return ""; } };

// { rows: [{ k, n, lost, errs, allowed, missed, trend }], n, named, games }
export function profile(games, gameTime) {
  const by = {}, seen = new Set(); let n = 0, named = 0;
  const timed = games.map((g) => [gameTime(g), g]).filter(([t]) => t !== null).sort((a, b) => a[0] - b[0]).map(([, g]) => g), half = new Map(timed.map((g, i) => [g, i < timed.length / 2 ? 0 : 1]));
  for (const g of games) for (const e of g.errors || []) {
    if (!serious(e)) continue; n++;
    const p = read(e); if (!p) continue; named++;
    const r = (by[p.k] ||= { k: p.k, n: 0, lost: 0, allowed: 0, missed: 0, h: [0, 0], errs: [] });
    r.n++; r.lost += e.drop || 0; r[p.how]++; if (half.has(g)) r.h[half.get(g)]++;
    const key = e.fen + e.played; if (!seen.has(key)) { seen.add(key); r.errs.push({ e, g }); }
  }
  const sizes = [Math.ceil(timed.length / 2), Math.floor(timed.length / 2)];
  const rows = Object.values(by).map((r) => {
    const z = far(r.h[1], r.h[0] + r.h[1], sizes[1] / Math.max(1, sizes[0] + sizes[1]));
    r.trend = sizes[1] < 10 || r.h[0] + r.h[1] < 8 ? null : z <= -1.6 ? "down" : z >= 1.6 ? "up" : "same";      // small numbers say nothing
    r.errs.sort((x, y) => y.e.drop - x.e.drop); r.lost = r.lost / Math.max(1, games.length); return r;
  }).sort((a, b) => b.lost - a.lost);
  return { rows, n, named, games: games.length };
}

// Is a pattern beaten? Only your own new games can tell. Compared are the games before you started training it and the games
// since: how often would it have come at the old rate, and how likely is it that you see so few by luck?
export function progress(p, k, gameTime, games = Object.values(p.games || {}).filter((g) => !g.vsComputer)) {
  const start = p.patternStart?.[k]; if (!start) return null;
  const t0 = Date.parse(start), hits = (g) => (g.errors || []).filter((e) => serious(e) && read(e)?.k === k).length, all = games.map((g) => [gameTime(g), g]).filter(([t]) => t !== null).sort((a, b) => a[0] - b[0]);
  const before = all.filter(([t]) => t <= t0).slice(-150).map(([, g]) => g), since = all.filter(([t]) => t > t0).map(([, g]) => g), open = waiting(since).length;
  const n0 = before.reduce((a, g) => a + hits(g), 0), n1 = since.reduce((a, g) => a + hits(g), 0), expect = before.length ? (n0 / before.length) * since.length : 0;
  // if nothing had changed, every case would fall in the new games with the share those games have: chance of this few, or this many
  const N = n0 + n1, q = since.length / Math.max(1, since.length + before.length), P = []; let t = (1 - q) ** N; for (let i = 0; i <= N; i++) { P.push(t); t *= ((N - i) / (i + 1)) * (q / (1 - q || 1)); }
  const few = P.slice(0, n1 + 1).reduce((a, b) => a + b, 0), many = P.slice(n1).reduce((a, b) => a + b, 0);
  const need = n0 ? Math.max(0, Math.ceil((2.5 * before.length) / n0) - since.length) : null;      // games until even "never again" says something
  const state = open ? "unread" : expect < 2.5 ? "early" : few <= 0.05 && n1 <= expect / 2 ? "beaten" : few <= 0.25 ? "better" : many <= 0.1 ? "worse" : "same";
  return { start, since: since.length, n: n1, expect, need, open, state };
}
const STATE = {
  unread: (r) => `${plural(r.since, "new game")} since you started; press "Read them now" to see how it goes.`,
  early: (r) => `${r.since ? `${plural(r.since, "new game")} since you started, and it came back ${plural(r.n, "time")}.` : "No new games since you started."} Too early to say${r.need ? `: about ${plural(r.need, "more game")} needed` : ""}.`,
  beaten: (r) => `Beaten for now: ${plural(r.n, "time")} in ${plural(r.since, "new game")}, where your old rate would give about ${Math.round(r.expect)}.`,
  better: (r) => `Going the right way: ${plural(r.n, "time")} in ${plural(r.since, "new game")}, about ${Math.round(r.expect)} at your old rate. This can still be luck.`,
  same: (r) => `No change yet: ${plural(r.n, "time")} in ${plural(r.since, "new game")}, about ${Math.round(r.expect)} at your old rate.`,
  worse: (r) => `Still coming back: ${plural(r.n, "time")} in ${plural(r.since, "new game")}, about ${Math.round(r.expect)} at your old rate.`,
};
// the pattern to work on now: the costliest one that is not beaten
export function focus(p, games, gameTime) { return profile(games, gameTime).rows.find((r) => r.n >= 3 && progress(p, r.k, gameTime)?.state !== "beaten") || null; }
// a small daily portion: up to n positions of the focus pattern, what is due first, then new ones
export function daily(p, r, today, n = 3) {
  const due = () => Object.values(p.puzzles).filter((x) => x.pat === r.k && (!x.due || x.due <= today)).sort((a, b) => (a.box || 0) - (b.box || 0) || (b.drop || 0) - (a.drop || 0));
  const miss = n - due().length; if (miss > 0) addTraining(p, [r], today, miss);
  (p.patternStart ||= {})[r.k] ||= today;
  return due().slice(0, n);
}

// when it happens: sentences with numbers, only where they say something
export function habits(r, games) {
  const E = r.errs, out = [], n = E.length; if (n < 3) return out;
  const top = (f, m = E) => Object.entries(m.reduce((o, x) => { const k = f(x); if (k) o[k] = (o[k] || 0) + 1; return o; }, {})).sort((a, b) => b[1] - a[1]);
  const all = games.flatMap((g) => (g.errors || []).filter(serious).map((e) => ({ e, g })));
  const more = (f, label) => { const [k, c] = top(f)[0] || []; if (!k || c < 3) return; const base = all.filter((x) => f(x) === k).length / Math.max(1, all.length); if (far(c, n, base) >= 1.6) out.push(label(k, c)); };
  const range = ({ e }) => (e.moveNo <= 10 ? "moves 1–10" : e.moveNo <= 20 ? "moves 11–20" : e.moveNo <= 30 ? "moves 21–30" : "after move 30");
  const [w, wc] = top(range)[0]; if (wc / n >= 0.45 || far(wc, n, all.filter((x) => range(x) === w).length / all.length) >= 1.6) out.push(`Most often ${w === "after move 30" ? w : `in ${w}`} (${wc} of ${n}).`);
  more(({ e }) => pieceOf(e.played), (k, c) => `${c} of ${n} times the move was made with the ${PIECE[k]}.`);
  more(({ g }) => g.tc, (k, c) => `${c} of ${n} came in ${k} games, more than your other mistakes do.`);
  more(({ g }) => (g.opening || "").split(":")[0].slice(0, 40), (k, c) => `${c} of ${n} came from the ${k}.`);
  more(({ g }) => (g.color === "w" ? "White" : "Black"), (k, c) => `${c} of ${n} happened with ${k}.`);
  const cl = E.filter(({ e }) => e.clock != null), low = cl.filter(({ e }) => (e.tags || []).includes("time trouble")).length;
  if (cl.length >= 5) { if (low >= 2 && low / cl.length >= 0.25) out.push(`${low} of ${cl.length} were made in time trouble.`); else if (n >= 8 && low / cl.length < 0.12) out.push(`The clock is not the reason: ${low ? `only ${low}` : "none"} of ${cl.length} in time trouble.`); }
  const ahead = E.filter(({ e }) => e.evalBefore >= 1.5).length; if (ahead >= 3 && far(ahead, n, all.filter(({ e }) => e.evalBefore >= 1.5).length / all.length) >= 1.6) out.push(`${ahead} of ${n} came when you were already better: that is when attention drops.`);
  return out.slice(0, 4);
}

// patterns whose punishment is a move that can be found
const TRICK = new Set("backrank net hunt fork skewer pin discovered guard overload trapped guardleft enprise loose count promote tworook check chase tempo further".split(" "));

// puzzles from your own mistakes with this pattern. "allowed": first find what the opponent could do, later the better move yourself
export function addTraining(p, rows, today, max = 8) {
  let n = 0;
  const have = new Set(Object.values(p.puzzles).map((z) => z.fen + (z.spot ? "!" : "")));
  const list = rows.flatMap((r) => r.errs.map((x) => ({ ...x, r }))).sort((a, b) => b.e.drop - a.e.drop);
  for (const { e, g, r } of list) {
    const old = Object.values(p.puzzles).find((z) => z.fen === e.fen && !z.spot);
    if (old && !old.pat) { old.pat = r.k; old.ptext = sentence(e); }
    if (n >= max) continue;
    const how = e.pat.how, c = after(e); if (!c || !e.best) continue;
    const base = { game: g.site || "", moveNo: e.moveNo, phase: e.phase, tags: e.tags || [], drop: e.drop, pat: r.k, ptext: sentence(e), box: 0 };
    const reply = String(e.ref || "").split(" ")[0], tomorrow = new Date(Date.parse(today) + 86400000).toISOString().slice(0, 10);
    let added = false;
    if (how === "allowed" && TRICK.has(r.k) && reply && !have.has(c.fen() + "!")) {
      const d = new Chess(c.fen()); const line = []; for (const u of e.ref.split(" ").slice(0, 6)) { try { line.push(d.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san); } catch { break; } }
      if (line.length) { const key = `pt:${c.fen()}`; p.puzzles[key] = { ...base, key, fen: c.fen(), spot: e.played, played: "?", best: line[0], bestLine: line.join(" "), color: c.turn(), evalBefore: -e.evalAfter, due: today }; have.add(c.fen() + "!"); added = true; }
    }
    if (!old) { const key = `pt:${e.fen}`; p.puzzles[key] = { ...base, key, fen: e.fen, played: e.played, best: e.best, bestLine: e.bestLine || e.best, color: e.fen.split(" ")[1], evalBefore: e.evalBefore, due: added ? tomorrow : today }; added = true; }
    if (added) n++;
  }
  return n;
}

// positions of the same pattern from the puzzle bank, around your rating
export async function trainList(k, elo, today, n = 10) {
  const { TACTICAL } = await import("./testbank.js");
  const near = TACTICAL.filter((t) => Math.abs(t.r - elo) <= 300).sort(() => Math.random() - 0.5), out = [];
  let i = 0;
  for (const t of near) {
    if (out.length >= n) break;
    if (++i % 25 === 0) await new Promise((r) => setTimeout(r));      // keep the page alive
    if (inSolution(t.fen, t.sol) !== k) continue;
    const c = new Chess(t.fen), line = []; for (const u of t.sol.split(" ")) { try { line.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san); } catch { break; } }
    if (line.length) out.push({ key: `bank:${t.id}`, fen: t.fen, best: line[0], bestLine: line.join(" "), played: "?", bank: true, r: t.r, game: "", moveNo: +t.fen.split(" ")[5], color: t.fen.split(" ")[1], phase: "", tags: [], drop: 0, evalBefore: 0, pat: k, ptext: "", box: 0, due: today });
  }
  return out;
}

let job = null;      // one search at a time, also when you come back to the page
async function fill(C, games, note) {
  const eng = C.engine(), p = C.P(), gen = eng.gen, list = waiting(games), t0 = Date.now(); let done = 0;
  const J = (job = { stop: false });
  for (const e of list) {
    if (J.stop || eng.gen !== gen) break;
    const c = after(e);
    try {
      if (!e.best || (e.bestLine || "").split(" ").length < 3) {
        const [b] = await eng.analyse(e.fen, { movetime: 350 }), d = new Chess(e.fen), line = [];
        for (const u of (b?.pv || []).slice(0, 8)) line.push(d.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san);
        if (line.length && (!e.best || line[0] === e.best)) { e.best = line[0]; e.bestLine = line.join(" "); }
      }
      if (!c || c.isGameOver()) e.ref = ""; else if (e.ref === undefined) { const [r] = await eng.analyse(c.fen(), { movetime: 350 }); e.ref = (r?.pv || []).slice(0, 10).join(" "); }
      if (!e.best) e.best = e.played;
    } catch (x) { console.warn(x); e.ref ??= ""; }
    done++; if (done % 10 === 0 && C.P() === p) C.save();
    note(done, list.length, (Date.now() - t0) / done);
  }
  C.save(); if (job === J) job = null; return done;
}

export function patternsView(v, arg, C) {
  job = null;                                                          // leaving the page stopped the search
  const p = C.P(), esc = C.esc, games = C.periodGames(), real = Object.values(p.games || {}).filter((g) => !g.vsComputer);
  if (!real.length) { v.innerHTML = `<div class="card"><h2>Your patterns</h2><p>Load and analyse your games first: this page finds the patterns behind your own mistakes and makes exercises from them.</p><button class="btn" id="g">Load games</button></div>`; v.querySelector("#g").onclick = () => C.go("games"); return; }
  const D = profile(games, C.gameTime), todo = waiting(games).length, sel = D.rows.find((r) => r.k === arg?.k) || (arg?.k ? null : D.rows[0]);
  C.save();
  const trained = (k) => { const z = Object.values(p.puzzles).filter((x) => x.pat === k); return { n: z.length, known: z.filter((x) => (x.box || 0) >= 4).length, due: z.filter((x) => !x.due || x.due <= C.today()).length }; };
  const PROG = Object.fromEntries(D.rows.map((r) => [r.k, progress(p, r.k, C.gameTime, real)]));
  const TREND = { down: "less often lately", up: "more often lately", same: "" };
  const card = (r, i) => `<button class="ddr ${sel && r.k === sel.k ? "on" : ""}" data-k="${r.k}"><span class="ddn">${i + 1}</span><span><b>${esc(NAMES[r.k][0])}</b><br><span class="small">${PROG[r.k]?.state === "beaten" ? "✓ beaten · " : PROG[r.k] ? "in training · " : ""}${plural(r.n, "time")}${r.trend && TREND[r.trend] ? `<br><span class="pt-${r.trend}">${r.trend === "down" ? "▼" : "▲"} ${TREND[r.trend]}</span>` : ""}</span><span class="cost"><i style="width:${Math.max(4, Math.round(100 * r.lost / (D.rows[0].lost || 1)))}%"></i></span></span></button>`;
  const few = D.games < 10 ? `<p class="small muted">Only ${plural(D.games, "game")}: take the order as a first impression. From about 20 games it starts to mean something.</p>` : "";
  v.innerHTML = `${D.rows.length ? kingSays(`<p>Your most expensive habit is <b>${esc(NAMES[D.rows[0].k][0].toLowerCase())}</b>. Learn to see it, and train it until it is gone.</p>`, "thinking") : ""}<div class="card"><h2>The patterns behind your mistakes</h2>${C.periodBar()}
      ${todo ? `<div class="feedback info" id="ptTodo"><b>${plural(todo, "mistake")} still to read.</b> Stockfish looks up what your opponent could do after each one (about ${todo < 90 ? "a minute" : `${Math.ceil(todo * 0.45 / 60)} minutes`}, only once). <button class="btn small" id="ptGo">Read them now</button><div class="small" id="ptNote"></div></div>` : ""}
      ${D.rows.length ? `<p class="small muted">${D.named} of ${D.n} mistakes and blunders in ${plural(D.games, "game")} follow a known pattern. The longer the bar, the more it costs you.</p>${few}
      <div class="ddrank">${D.rows.slice(0, arg?.all ? 99 : 8).map(card).join("")}</div>${D.rows.length > 8 && !arg?.all ? `<p><button class="btn secondary small" id="ptAll">Show all ${D.rows.length}</button></p>` : ""}
      <div class="row" style="margin-top:12px"><button class="btn" id="ptMix">Train my top 5, mixed</button><span class="small muted">You get the position without the name of the pattern, as in a game.</span></div>` : todo ? "" : `<p>No mistakes or blunders in this period.</p>`}</div>
    <div id="ptBody">${sel ? detail(sel) : arg?.k && NAMES[arg.k] ? `<div class="card"><h2>${esc(NAMES[arg.k][0])}</h2><p>${esc(NAMES[arg.k][1])}</p><p class="muted">Not found in your own games in this period.</p><button class="btn secondary" id="ptBank">Practise it with other positions</button><div class="small" id="ptMsg"></div></div>` : ""}</div>`;

  function detail(r) {
    const t = trained(r.k), h = habits(r, games), months = byMonth(r), pos = r.errs.slice(0, 4);
    return `<div class="card"><h2>${esc(NAMES[r.k][0])}</h2><p><b>How to see it:</b> ${esc(NAMES[r.k][1])}</p>
      <p class="small">${r.allowed ? `You allowed it ${plural(r.allowed, "time")}` : ""}${r.allowed && r.missed ? " and " : r.missed ? "You " : ""}${r.missed ? `missed it ${plural(r.missed, "time")} when it was there for you` : ""}.</p>
      ${PROG[r.k] ? `<div class="feedback ${PROG[r.k].state === "beaten" ? "ok" : "info"} small"><b>In your new games.</b> ${esc(STATE[PROG[r.k].state](PROG[r.k]))}</div>` : ""}
      ${h.length ? `<h3>When it happens</h3><ul>${h.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : r.n >= 3 ? `<p class="small muted">It is spread over your games: no phase, piece or opening stands out.</p>` : ""}
      ${months ? `<h3>Per month</h3>${months}` : ""}
      <div class="row" style="margin-top:12px"><button class="btn" id="ptTrain">Train it with my own positions</button><button class="btn secondary" id="ptBank">Similar positions from other games</button></div>
      <div class="small muted" id="ptMsg">${t.n ? `${plural(t.n, "exercise")} so far: ${t.known} known, ${t.due} due today.` : "A position comes back after 1, 3, 7, 21 and 60 days until you know it."}</div></div>
      <div class="card"><h2>Your positions</h2><div class="ddpos">${pos.map(({ e, g }) => `<div class="ddp">${miniBoard(e.fen, e.fen.split(" ")[1] === "b")}<div><b>Move ${e.moveNo}, ${e.fen.split(" ")[1] === "w" ? "White" : "Black"} to move</b> <span class="pill ${e.label}">${e.label === "blunder" ? "Blunder" : e.label === "mistake" ? "Mistake" : "Slip"}</span>
        <div class="small muted">vs ${esc((g.color === "w" ? g.black : g.white) || "?")}${/^https?:/.test(g.site || "") ? ` · <a href="${esc(g.site)}" target="_blank" rel="noopener">game</a>` : ""}</div>
        <details class="small"><summary>Show the answer</summary><p>You played <b>${esc(e.played)}</b>; better was <b>${esc(e.best)}</b>. ${esc(sentence(e))}</p></details>
        <button class="btn secondary small" data-fen="${esc(e.fen)}">Try it on the board</button></div></div>`).join("")}</div></div>`;
  }
  // times per ten games, month by month
  function byMonth(r) {
    const M = {}; for (const g of games) { const t = C.gameTime(g); if (t === null) continue; const k = new Date(t).toISOString().slice(0, 7); (M[k] ||= [0, 0])[0]++; }
    for (const { e, g } of r.errs) { const t = C.gameTime(g); if (t !== null) M[new Date(t).toISOString().slice(0, 7)][1]++; }
    const ks = Object.keys(M).sort().filter((k) => M[k][0] >= 3).slice(-8); if (ks.length < 2) return "";
    const rate = (k) => (10 * M[k][1]) / M[k][0], top = Math.max(...ks.map(rate), 1);
    return `<div class="ptmonths">${ks.map((k) => `<div title="${plural(M[k][1], "time")} in ${plural(M[k][0], "game")}"><span class="small">${rate(k).toFixed(1)}</span><i style="height:${Math.round((56 * rate(k)) / top) + 2}px"></i><span class="small muted">${new Date(k + "-01T00:00:00Z").toLocaleDateString(undefined, { month: "short", year: "2-digit", timeZone: "UTC" })}</span></div>`).join("")}</div><p class="small muted">Times per 10 games.</p>`;
  }

  C.bindPeriod(v, arg);
  const on = (id, f) => { const b = v.querySelector(id); if (b) b.onclick = f; };
  v.querySelectorAll("[data-k]").forEach((b) => (b.onclick = () => { C.go("patterns", { ...arg, k: b.dataset.k }); }));
  v.querySelectorAll("[data-fen]").forEach((b) => (b.onclick = () => C.go("board", { fen: b.dataset.fen })));
  on("#ptAll", () => C.go("patterns", { ...arg, all: true }));
  const own = (rows, pattern) => { p.patternStart ||= {}; for (const r of rows) p.patternStart[r.k] ||= C.today(); const n = addTraining(p, rows, C.today()); C.save(); const any = Object.values(p.puzzles).some((x) => x.pat && (pattern === "*" || pattern.split(",").includes(x.pat))); if (!any) { C.toast("No position of this pattern can be used as an exercise yet."); return; } if (n) C.logEvent("puzzle", `${plural(n, "exercise")} added: ${pattern === "*" || pattern.includes(",") ? "your top patterns" : NAMES[pattern][0]}`); C.go("puzzles", { pattern }); };
  on("#ptTrain", () => own([sel], sel.k));
  on("#ptMix", () => own(D.rows.slice(0, 5), D.rows.slice(0, 5).map((r) => r.k).join(",")));
  on("#ptBank", async () => {
    const k = sel ? sel.k : arg.k, m = v.querySelector("#ptMsg"), gen = C.gen(); m.textContent = "Looking for positions around your rating…";
    const list = await trainList(k, C.elo() || 1400, C.today()); if (gen !== C.gen()) return;
    if (!list.length) { m.textContent = "The puzzle collection has no positions of this kind around your rating."; return; }
    C.go("puzzles", { pattern: k, list });
  });
  const start = async () => {
    const b = v.querySelector("#ptGo"), note = v.querySelector("#ptNote"), gen = C.gen(); if (!b) return;
    b.textContent = "Pause"; b.onclick = () => { if (job) job.stop = true; };
    await fill(C, games, (d, n, ms) => { if (note.isConnected) note.textContent = `${d} of ${n}${d > 5 ? `, about ${Math.max(1, Math.round(((n - d) * ms) / 60000))} min left` : ""}`; });
    if (gen === C.gen()) C.go("patterns", arg);
  };
  on("#ptGo", start);
  if (todo && todo <= 15 && !job) start();
}
