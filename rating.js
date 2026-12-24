// Ratings of other sites and speeds on the scale of the human model (Maia-2: Lichess rapid).
//   toMaia(1250, { site: "chesscom", tc: "blitz" }) -> { elo, sure: "good" | "rough" }
//   levelsOf(headers, { game, profile })            -> { white: { elo, from, system, raw, sure, assumed? }, black }   (elo is never empty)
// Every column holds [rating there, Lichess rapid]; between two rows a straight line, outside the table one point for one point.
// Source: chessgoals.com/rating-comparison (July 2026, players with accounts in both systems). Chess.com rapid is the mean of that table
// and a second method (lichess.org/@/lucb3, 2025, games matched on engine precision). About half of the players fall within 100 points.
const LI = [1290, 1360, 1490, 1615, 1740, 1850, 1960, 2065, 2165, 2260, 2355, 2445];
const col = (xs) => xs.map((x, i) => [x, LI[i + LI.length - xs.length]]);
export const ANCHORS = {
  "chesscom blitz": col([500, 600, 800, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2400, 2600]),
  "chesscom bullet": col([550, 615, 760, 920, 1100, 1290, 1485, 1690, 1900, 2110, 2320, 2530]),
  "chesscom rapid": [[800, 1225], [1000, 1390], [1200, 1545], [1400, 1690], [1600, 1830], [1800, 1975], [2000, 2135], [2200, 2305]],
  "lichess blitz": col([1090, 1160, 1290, 1425, 1555, 1685, 1820, 1950, 2080, 2210, 2340, 2475]),
  "lichess bullet": col([1060, 1120, 1240, 1375, 1515, 1660, 1815, 1970, 2135, 2300, 2465, 2635]),
  "lichess classical": col([1505, 1540, 1610, 1690, 1770, 1860, 1945, 2035, 2120, 2205, 2280, 2350]),
  "lichess rapid": null,      // the scale itself
  "fide": col([1670, 1710, 1780, 1865, 1965, 2075, 2190, 2300]),
};
const systemOf = (site, tc) => site === "fide" ? "fide" : `${site} ${site === "chesscom" && tc === "classical" ? "rapid" : tc}`;      // chess.com has no classical rating
const num = (r) => { const n = parseInt(r, 10); return n >= 100 && n < 4000 ? n : null; };      // "1500?" (provisional) counts, "?" "-" "0" "" do not

export function toMaia(rating, { site, tc } = {}) {
  const r = num(rating); if (r == null) return null;
  const known = site === "fide" || (["lichess", "chesscom"].includes(site) && ["bullet", "blitz", "rapid", "classical"].includes(tc));
  const sys = systemOf(["lichess", "chesscom", "fide"].includes(site) ? site : "lichess", ["bullet", "blitz", "rapid", "classical"].includes(tc) ? tc : "rapid"), t = ANCHORS[sys];
  if (!t) return { elo: r, sure: known ? "good" : "rough" };
  const last = t[t.length - 1], inside = r >= t[0][0] && r <= last[0];
  let elo;
  if (r <= t[0][0]) elo = t[0][1] + r - t[0][0];
  else if (r >= last[0]) elo = last[1] + r - last[0];
  else { const i = t.findIndex((a) => a[0] >= r), [x0, y0] = t[i - 1], [x1, y1] = t[i]; elo = y0 + (y1 - y0) * (r - x0) / (x1 - x0); }
  const good = known && inside && sys !== "lichess classical" && !(sys === "chesscom rapid" && r < 1000);      // few players behind these
  return { elo: Math.round(elo), sure: good ? "good" : "rough" };
}

// Where the ratings in this game come from: "lichess" | "chesscom" | "fide" | null (not known).
export function siteOf(h = {}) {
  const site = String(h.Site || ""), ev = String(h.Event || ""), all = [site, ev, h.Link, h.Source].join(" ").toLowerCase();
  if (+h.WhiteFideId > 0 || +h.BlackFideId > 0) return "fide";      // also a broadcast or study on Lichess
  if (/chess\.com/.test(all) || /^(live chess|let's play)/i.test(ev)) return "chesscom";
  if (/lichess/.test(all) || /^(rated|casual) (ultrabullet|bullet|blitz|rapid|classical|correspondence)\b/i.test(ev)) return "lichess";
  return /[a-z]{3}/i.test(site) && !/https?:|\.(com|org|net)\b|computer|local|internet|unknown/i.test(site) ? "fide" : null;      // a town: over the board
}

// The rating list of this game: "bullet" | "blitz" | "rapid" | "classical" | null. Lichess names it in Event; else the clock (base + 40 moves).
// Chess.com calls everything under 10 minutes blitz and has no classical; a game by mail counts as the slowest list.
export function tcOf(h = {}) {
  const site = siteOf(h), slow = site === "chesscom" ? "rapid" : "classical", tc = String(h.TimeControl || "").trim();
  const w = site === "lichess" && /\b(ultrabullet|bullet|blitz|rapid|classical|correspondence)\b/i.exec(h.Event || "");
  if (w) return { ultrabullet: "bullet", correspondence: "classical" }[w[1].toLowerCase()] || w[1].toLowerCase();
  if (/^\d+\/\d+/.test(tc)) return slow;      // 1/86400 (days per move), 40/7200:3600
  const m = /^(\d+)(?:\+(\d+(?:\.\d+)?))?$/.exec(tc); if (!m || (!+m[1] && !+m[2])) return tc === "-" && site === "lichess" ? "classical" : null;
  const s = +m[1] + 40 * (+m[2] || 0);
  return s < 180 ? "bullet" : s < (site === "chesscom" ? 600 : 480) ? "blitz" : s < 1500 ? "rapid" : slow;
}

// Both players' levels. The game's own rating first, then the opponent's, then the profile, then 1500.
//   from: "game" | "opponent" | "profile" | "assumed";  system: "chesscom blitz" ...;  raw: the rating as it was given
export function levelsOf(headers, { game, profile } = {}) {
  const h = { ...(headers || {}) }, g = game || {}, white = g.color !== "b";
  h.WhiteElo = num(h.WhiteElo) ?? num(white ? g.playerElo : g.opponentElo); h.BlackElo = num(h.BlackElo) ?? num(white ? g.opponentElo : g.playerElo);
  h.Site ||= g.site; h.Event ||= g.event; h.TimeControl ||= g.timeControl;
  const site = siteOf(h), tc = tcOf(h) || (["bullet", "blitz", "rapid", "classical"].includes(g.tc) ? g.tc : null);
  const make = (raw, from, s, t) => { const x = toMaia(raw, { site: s, tc: t }); return { ...x, from, system: systemOf(s || "lichess", t || "rapid"), raw }; };
  const p = profile || {}, mine = num(p.rating);
  // the profile does not say which rating it is: the site with an account, else this game's
  const ps = p.chesscom && !p.lichess ? "chesscom" : p.lichess && !p.chesscom ? "lichess" : site;
  const other = mine ? { ...make(mine, "profile", ps, ps === site ? tc : "rapid"), sure: "rough" } : { elo: 1500, from: "assumed", system: "lichess rapid", raw: null, sure: "rough", assumed: true };
  const one = (own, opp) => own ? make(own, "game", site, tc) : opp ? { ...make(opp, "opponent", site, tc), sure: "rough" } : { ...other };
  return { white: one(h.WhiteElo, h.BlackElo), black: one(h.BlackElo, h.WhiteElo) };
}
