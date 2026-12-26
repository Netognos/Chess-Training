// The player's own rating: how well the results of the last 30 serious games score against the opponents met,
// on one scale for every site and speed. Rapid and classical together, blitz apart; bullet and games by mail give no rating.
//   performance(games, "slow" | "blitz") -> { rating, n } | null
import { toMaia, siteOf, tcOf, ANCHORS } from "./rating.js";

export const LAST = 30, MIN = 10;      // games that count, games needed before the rating shows

// rating.js puts a rating of any site on the scale of the human model; from there to the scale shown in the app
const T = ANCHORS.fide, A = T[0], Z = T[T.length - 1];
// below and above the table: on with the slope of the table as a whole
const SLOPE = (Z[0] - A[0]) / (Z[1] - A[1]);
export function toScale(x) {
  if (x <= A[1]) return A[0] + SLOPE * (x - A[1]);
  if (x >= Z[1]) return Z[0] + SLOPE * (x - Z[1]);
  const i = T.findIndex((a) => a[1] >= x), [r0, m0] = T[i - 1], [r1, m1] = T[i];
  return r0 + ((r1 - r0) * (x - m0)) / (m1 - m0);
}
const heads = (g) => ({ Site: g.site, TimeControl: g.timeControl });
export const universal = (rating, g) => { const h = heads(g); if (siteOf(h) === "fide") return parseInt(rating, 10) >= 100 ? parseInt(rating, 10) : null; const m = toMaia(rating, { site: siteOf(h), tc: tcOf(h) || g.tc }); return m ? toScale(m.elo) : null; };

// "slow" (rapid and classical), "blitz" or null (does not count)
export function listOf(g) {
  if (g.vsComputer || g.tc === "correspondence") return null;
  const h = heads(g), tc = tcOf(h) || (g.tc === "unknown" && siteOf(h) === "fide" ? "classical" : g.tc);      // over the board without a clock in the file
  return tc === "rapid" || tc === "classical" ? "slow" : tc === "blitz" ? "blitz" : null;
}

// the rating at which the expected score against these opponents equals the real score.
// All won or all lost has no such rating: then half a point is taken off or added.
export function solve(opps, points) {
  const n = opps.length; if (!n) return null;
  const s = Math.min(n - 0.5, Math.max(0.5, points)); let lo = -1000, hi = 5000;
  for (let k = 0; k < 40; k++) { const m = (lo + hi) / 2; if (opps.reduce((a, o) => a + 1 / (1 + 10 ** ((o - m) / 400)), 0) < s) lo = m; else hi = m; }
  return Math.max(100, Math.round((lo + hi) / 2));
}
const when = (g) => g.at || Date.parse(String(g.date || "").replace(/\./g, "-")) || 0;
export function performance(games, list = "slow", min = MIN) {
  const xs = [...games].filter((g) => typeof g.score === "number" && listOf(g) === list).sort((a, b) => when(b) - when(a));
  const use = []; for (const g of xs) { const o = universal(g.opponentElo, g); if (o != null) use.push([o, g.score]); if (use.length === LAST) break; }
  return use.length < min ? null : { rating: solve(use.map((x) => x[0]), use.reduce((a, x) => a + x[1], 0)), n: use.length };
}
