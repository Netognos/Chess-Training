// The question before the answer: what is loose, and what does the other side threaten? Asked at an exercise from your own games,
// answered on request. `loose` only reads the board; `nullFen` is the position with the turn passed on, for the engine.
import { attackers } from "./piece_story.js";
const NAME = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen" }, VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 };
const white = (c) => c === c.toUpperCase(), square = (i) => "abcdefgh"[i % 8] + (1 + (i >> 3));
export function men(fen) { return fen.split(" ")[0].split("/").reverse().flatMap((r) => [...r].flatMap((ch) => (/\d/.test(ch) ? Array(+ch).fill("") : [ch]))); }      // a1 = 0
// men that are attacked and not protected, or attacked by a smaller man: [{ sq, name, mine }], the biggest first
export function loose(fen, board) {
  const b = board || men(fen), me = fen.split(" ")[1] === "w", out = [];
  b.forEach((c, i) => {
    if (!c || c.toLowerCase() === "k") return;
    const w = white(c), at = attackers(b, i, !w), df = attackers(b, i, w); if (!at.length) return;
    const small = Math.min(...at.map((a) => VAL[b[a].toLowerCase()])), v = VAL[c.toLowerCase()];
    if (!df.length || small < v) out.push({ sq: square(i), name: NAME[c.toLowerCase()], mine: w === me, v });
  });
  return out.sort((a, b2) => b2.v - a.v);
}
export function nullFen(fen) { const f = fen.split(" "); f[1] = f[1] === "w" ? "b" : "w"; f[3] = "-"; return f.join(" "); }
const list = (l) => { const x = l.slice(0, 3).map((q) => `the ${q.name} on ${q.sq}`); return x.length > 1 ? `${x.slice(0, -1).join(", ")} and ${x[x.length - 1]}` : x[0]; };
// threat: { san, gain in pawns, mate } | null
export const inCheck = (fen) => { const b = men(fen), w = fen.split(" ")[1] === "w", k = b.indexOf(w ? "K" : "k"); return k >= 0 && attackers(b, k, !w).length > 0; };
export function answer(fen, threat) {
  const l = loose(fen), mine = l.filter((x) => x.mine), theirs = l.filter((x) => !x.mine), out = inCheck(fen) ? ["You are in check: that comes first. Move the king, block the check, or take the piece that gives it."] : [];
  const chk = out.length;
  if (mine.length || !chk) out.push(mine.length ? `In danger on your side: ${list(mine)}.` : "Nothing of yours is in danger at once.");
  if (theirs.length || !chk) out.push(theirs.length ? `In danger on the other side: ${list(theirs)}.` : "Nothing of the other side hangs, so look for checks, forks and pins.");
  if (threat) out.push(threat.mate ? `The threat: ${threat.san}, with mate.` : threat.gain >= 1.5 ? `The threat: ${threat.san}. Your move has to deal with it, or be stronger.` : "There is no big threat: you have time for your own idea.");
  return { text: out, marks: Object.fromEntries(l.slice(0, 6).map((x) => [x.sq, "hl"])) };
}
