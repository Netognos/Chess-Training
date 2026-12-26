// The last results straight from the accounts in the profile, also for games that are not loaded in the app: the last 30 rapid and
// classical games and the last 30 blitz games, however old. "Your form", the rating and the search for new games all start from here.
// Bullet and games by mail don't count. Every item: { t: end of the game (ms), s: 1 | 0.5 | 0, site: link, tc, clock, o: opponent's rating, opp, c: "w" | "b" }.
import { siteOf } from "./rating.js";

export const SHOWN = 10, EACH = 30;
const same = (a, b) => String(a || "").toLowerCase() === String(b || "").toLowerCase();
export const accountsOf = (p) => `${(p.lichess || "").toLowerCase()}|${(p.chesscom || "").toLowerCase()}`;
export const linked = (p) => !!(p.lichess || p.chesscom);

// is this loaded game from one of the accounts in the profile?
export function fromAccount(g, p) {
  const s = siteOf({ Site: g.site }), me = g.color === "w" ? g.white : g.black;
  return (s === "lichess" && !!p.lichess && same(me, p.lichess)) || (s === "chesscom" && !!p.chesscom && same(me, p.chesscom));
}

// the same game has another link in a downloaded file (lichess.org/game/ID): the last part is what counts
export const gameTail = (x) => (/^https?:\/\/.*\/([^/?#]+)/.exec(String(x || "")) || [])[1] || null;

export function readLichess(text, user) {
  const out = [];
  for (const line of String(text).split("\n")) {
    let g; try { g = JSON.parse(line); } catch { continue; }
    const W = g.players?.white, B = g.players?.black, c = same(W?.user?.name, user) ? "w" : same(B?.user?.name, user) ? "b" : null;
    if (!c || /bullet|correspondence/i.test(g.speed || "") || ["created", "started", "aborted", "noStart"].includes(g.status) || (g.variant && g.variant !== "standard")) continue;
    const o = c === "w" ? B : W;
    out.push({ t: g.lastMoveAt || g.createdAt || 0, s: !g.winner ? 0.5 : (g.winner === "white") === (c === "w") ? 1 : 0, site: g.id ? `https://lichess.org/${g.id}` : "", tc: g.speed || "", clock: g.clock ? `${g.clock.initial}+${g.clock.increment}` : "", o: o?.rating || null, opp: o?.user?.name || (o?.aiLevel ? `Stockfish level ${o.aiLevel}` : "?"), c });
  }
  return out;
}
export function readChesscom(json, user) {
  const out = [];
  for (const g of json?.games || []) {
    const c = same(g.white?.username, user) ? "w" : same(g.black?.username, user) ? "b" : null; if (!c || g.rules !== "chess" || ["bullet", "daily"].includes(g.time_class)) continue;
    const me = c === "w" ? g.white : g.black, o = c === "w" ? g.black : g.white;
    out.push({ t: (g.end_time || 0) * 1000, s: me.result === "win" ? 1 : o.result === "win" ? 0 : 0.5, site: g.url || "", tc: g.time_class || "", clock: g.time_control || "", o: o.rating || null, opp: o.username || "?", c });
  }
  return out;
}
const isBlitz = (x) => x.tc === "blitz", newest = (xs) => { xs.sort((a, b) => b.t - a.t); const n = [0, 0]; return xs.filter((x) => ++n[+isBlitz(x)] <= EACH); };

// Lichess answers one request at a time from one address; a second one gets a 429 and must wait a minute
let line = Promise.resolve();
export function lichess(url, accept, get = fetch, wait = 61000) {
  const one = async () => { let r = await get(url, { headers: { Accept: accept } }); if (r.status === 429) { await new Promise((f) => setTimeout(f, wait)); r = await get(url, { headers: { Accept: accept } }); } return r.ok ? { ok: true, status: r.status, text: await r.text() } : { ok: false, status: r.status, text: "" }; };
  const p = line.then(one); line = p.catch(() => {}); return p;
}

// null when one of the accounts could not be reached: a form with half of the games would be wrong
export async function fetchForm(p, get = fetch) {
  const jobs = [];
  if (p.lichess) for (const perf of ["rapid,classical", "blitz"]) jobs.push((async () => {
    const r = await lichess(`https://lichess.org/api/games/user/${encodeURIComponent(p.lichess)}?max=${EACH}&moves=false&perfType=${perf}`, "application/x-ndjson", get);
    if (!r.ok) throw new Error(r.status); return readLichess(r.text, p.lichess);
  })());
  if (p.chesscom) jobs.push((async () => {
    const r = await get(`https://api.chess.com/pub/player/${encodeURIComponent(p.chesscom.toLowerCase())}/games/archives`); if (!r.ok) throw new Error(r.status);
    const months = ((await r.json()).archives || []).slice(-12).reverse(); let out = [];
    for (const m of months) { const q = await get(m); if (!q.ok) throw new Error(q.status); out = out.concat(readChesscom(await q.json(), p.chesscom)); const b = out.filter(isBlitz).length; if (b >= EACH && out.length - b >= EACH) break; }
    return out;
  })());
  const rs = await Promise.allSettled(jobs), ok = rs.filter((r) => r.status === "fulfilled");
  return ok.length === jobs.length && jobs.length ? newest(ok.flatMap((r) => r.value)) : null;
}

// ---------- the results next to the games in the app
export const recentOf = (p) => (linked(p) && p.recent?.v === 2 && p.recent.key === accountsOf(p) && Array.isArray(p.recent.list) ? p.recent.list : []);
const day = (t) => new Date(t).toISOString().slice(0, 10).replace(/-/g, ".");
// x -> the game in the app that is this result, or undefined. A game from a file without a link: same opponent, colour, result and day
export function finder(games) {
  const by = new Map(), loose = [];
  for (const g of games) { const k = gameTail(g.id) || gameTail(g.site); if (k) by.set(k, g); else loose.push(g); }
  return (x) => by.get(gameTail(x.site)) || loose.find((g) => g.color === x.c && g.score === x.s && same(g.color === "w" ? g.black : g.white, x.opp) && [0, 1].some((d) => String(g.date).replace(/-/g, ".") === day(x.t - d * 86400000)));
}
// results that have no game in the app yet
export const notLoaded = (p) => { const f = finder(Object.values(p.games || {})); return recentOf(p).filter((x) => !f(x)); };
// the games that make the rating: the loaded ones, and the results from the accounts that are not loaded
export const forRating = (p) => Object.values(p.games || {}).concat(notLoaded(p).map((x) => ({ id: x.site, site: x.site, timeControl: x.clock, tc: x.tc, score: x.s, opponentElo: x.o, date: day(x.t), at: x.t })));
