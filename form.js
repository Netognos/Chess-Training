// "Your form": the last results straight from the accounts in the profile, also for games that are not loaded in the app.
// Bullet doesn't count, like in the rating. Every item: { t: end of the game (ms), s: 1 | 0.5 | 0 }.
import { siteOf } from "./rating.js";

export const SHOWN = 10;
const same = (a, b) => String(a || "").toLowerCase() === String(b || "").toLowerCase();
export const accountsOf = (p) => `${(p.lichess || "").toLowerCase()}|${(p.chesscom || "").toLowerCase()}`;
export const linked = (p) => !!(p.lichess || p.chesscom);

// is this loaded game from one of the accounts in the profile?
export function fromAccount(g, p) {
  const s = siteOf({ Site: g.site }), me = g.color === "w" ? g.white : g.black;
  return (s === "lichess" && !!p.lichess && same(me, p.lichess)) || (s === "chesscom" && !!p.chesscom && same(me, p.chesscom));
}

export function readLichess(text, user) {
  const out = [];
  for (const line of String(text).split("\n")) {
    let g; try { g = JSON.parse(line); } catch { continue; }
    const w = g.players?.white?.user?.name, b = g.players?.black?.user?.name, me = same(w, user) ? "white" : same(b, user) ? "black" : null;
    if (!me || /bullet/i.test(g.speed || "") || ["created", "started", "aborted", "noStart"].includes(g.status) || (g.variant && g.variant !== "standard" && g.variant !== "fromPosition")) continue;
    out.push({ t: g.lastMoveAt || g.createdAt || 0, s: !g.winner ? 0.5 : g.winner === me ? 1 : 0 });
  }
  return out;
}
export function readChesscom(json, user) {
  const out = [];
  for (const g of json?.games || []) {
    const me = same(g.white?.username, user) ? g.white : same(g.black?.username, user) ? g.black : null; if (!me || g.rules !== "chess" || g.time_class === "bullet") continue;
    const other = me === g.white ? g.black : g.white;
    out.push({ t: (g.end_time || 0) * 1000, s: me.result === "win" ? 1 : other.result === "win" ? 0 : 0.5 });
  }
  return out;
}
const newest = (xs, n = SHOWN) => xs.sort((a, b) => b.t - a.t).slice(0, n);

// null when one of the accounts could not be reached: a form with half of the games would be wrong
export async function fetchForm(p, get = fetch) {
  const jobs = [];
  if (p.lichess) jobs.push((async () => {
    const r = await get(`https://lichess.org/api/games/user/${encodeURIComponent(p.lichess)}?max=${SHOWN}&moves=false&perfType=blitz,rapid,classical,correspondence`, { headers: { Accept: "application/x-ndjson" } });
    if (!r.ok) throw new Error(r.status); return readLichess(await r.text(), p.lichess);
  })());
  if (p.chesscom) jobs.push((async () => {
    const r = await get(`https://api.chess.com/pub/player/${encodeURIComponent(p.chesscom.toLowerCase())}/games/archives`); if (!r.ok) throw new Error(r.status);
    const months = ((await r.json()).archives || []).slice(-3).reverse(); let out = [];
    for (const m of months) { const q = await get(m); if (!q.ok) throw new Error(q.status); out = out.concat(readChesscom(await q.json(), p.chesscom)); if (out.length >= SHOWN) break; }
    return out;
  })());
  const rs = await Promise.allSettled(jobs), ok = rs.filter((r) => r.status === "fulfilled");
  return ok.length === jobs.length && jobs.length ? newest(ok.flatMap((r) => r.value)) : null;
}
