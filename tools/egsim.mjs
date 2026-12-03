// Plays every "win" endgame through: you = Stockfish's best move, the computer = the app's defence (defend.js).
// Shows whether the defender lets the theme happen and where the exercise stops. Run: node tools/egsim.mjs [id]
import { spawn } from "child_process";
import { fileURLToPath } from "url";
import path from "path";
import { Chess } from "../vendor/chess.js";
import { ENDGAMES } from "../data.js";
import { instructivePick } from "../defend.js";
const here = path.dirname(fileURLToPath(import.meta.url));
const SF = path.join(here, "../vendor/stockfish/stockfish-19-lite-single.js");
class Engine {
  constructor() {
    this.p = spawn(process.execPath, [SF], { cwd: path.dirname(SF) });
    this.buf = ""; this.wait = null;
    this.p.stdout.on("data", (d) => { this.buf += d; let i; while ((i = this.buf.indexOf("\n")) >= 0) { const line = this.buf.slice(0, i).trim(); this.buf = this.buf.slice(i + 1); this.wait && this.wait(line); } });
    this.send("uci"); this.send("setoption name Hash value 64");
  }
  send(s) { this.p.stdin.write(s + "\n"); }
  // → [{ uci, cp (from the side to move; mate = ±100000-n), pv }] best first
  analyse(fen, { depth = 16, multipv = 1 } = {}) {
    return new Promise((res) => {
      const lines = {};
      this.wait = (l) => {
        if (l.startsWith("info") && l.includes(" pv ")) {
          const mp = +(/multipv (\d+)/.exec(l) || [0, 1])[1];
          const m = /score (cp|mate) (-?\d+)/.exec(l); const pv = l.split(" pv ")[1].split(" ");
          if (m) lines[mp] = { uci: pv[0], cp: m[1] === "cp" ? +m[2] : (+m[2] > 0 ? 100000 - +m[2] : -100000 - +m[2]), pv };
        } else if (l.startsWith("bestmove")) { this.wait = null; res(Object.keys(lines).sort((a, b) => a - b).map((k) => lines[k])); }
      };
      this.send("ucinewgame"); this.send(`setoption name MultiPV value ${multipv}`); this.send(`position fen ${fen}`); this.send(`go depth ${depth}`);
    });
  }
  quit() { this.send("quit"); }
}


const nonKing = (fen, col) => fen.split(" ")[0].split("").filter((x) => /[pnbrq]/i.test(x) && (col === "w" ? x === x.toUpperCase() : x === x.toLowerCase())).length;
const E = new Engine();
const only = process.argv[2];
let bad = 0;
for (const e of ENDGAMES.filter((x) => x.goal === "win" && !x.limit && (!only || x.id === only))) {
  const c = new Chess(e.fen), me = e.side, them = me === "w" ? "b" : "w";
  const san = []; let end = "no end after 60 moves", ok = false, n = 0;
  while (n < 120) {
    if (c.isCheckmate()) { end = c.turn() === me ? "you were mated" : "checkmate"; ok = c.turn() !== me; break; }
    if (c.isDraw()) { end = "draw"; break; }
    const fen = c.fen();
    if (c.turn() === me) {
      const [b] = await E.analyse(fen, { depth: 14 });
      const m = c.move({ from: b.uci.slice(0, 2), to: b.uci.slice(2, 4), promotion: b.uci[4] }); san.push(m.san); n++;
      if (m.promotion) { const [a] = await E.analyse(c.fen(), { depth: 12 }); if (-a.cp > 300) { end = "STOP: promoted, winning"; ok = true; break; } }
      if (nonKing(e.fen, them) > 0 && nonKing(c.fen(), them) === 0 && nonKing(c.fen(), me) > 0 && !c.isInsufficientMaterial()) { end = "STOP: opponent has only the king"; ok = true; break; }
    } else {
      const ls = await E.analyse(fen, { depth: 12, multipv: 6 });
      const lost = ls[0].cp <= -250;
      const u = lost ? instructivePick(fen, ls.filter((l) => l.cp <= -250).map((l) => ({ uci: l.uci, len: l.cp <= -99000 ? -1000 + (100000 + l.cp) : l.cp / 15 })), { tol: 2 }) : ls[0].uci;
      const m = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); san.push(m.san + (lost && u !== ls[0].uci ? "*" : "")); n++;
    }
  }
  if (!ok) bad++;
  console.log(`${ok ? "OK " : "?? "}${e.id} (${e.theme}): ${end} after ${Math.ceil(n / 2)} moves\n   ${san.join(" ")}`);
}
// draws: you = Stockfish's best, the computer attacks with its best try; the exercise passes after 20 moves held or when the last attacking pawn is gone
for (const e of ENDGAMES.filter((x) => x.goal === "draw" && (!only || x.id === only))) {
  const c = new Chess(e.fen), me = e.side, them = me === "w" ? "b" : "w";
  const pawns = (fen, col) => fen.split(" ")[0].split("").filter((x) => x === (col === "w" ? "P" : "p")).length;
  const san = []; let end = "", ok = false, mine = 0;
  while (true) {
    if (c.isCheckmate()) { end = "mate"; ok = c.turn() !== me; break; }
    if (c.isDraw()) { end = "draw by rule"; ok = true; break; }
    const [b] = await E.analyse(c.fen(), { depth: 14 });
    const m = c.move({ from: b.uci.slice(0, 2), to: b.uci.slice(2, 4), promotion: b.uci[4] }); san.push(m.san);
    if (m.color === me) { mine++;
      if (pawns(e.fen, them) > 0 && pawns(c.fen(), them) === 0) { end = "STOP: last attacking pawn gone"; ok = true; break; }
      if (mine >= 20) { end = "20 moves held"; ok = true; break; } }
  }
  if (!ok) bad++;
  console.log(`${ok ? "OK " : "?? "}${e.id} (${e.theme}): ${end} after ${mine} of your moves\n   ${san.join(" ")}`);
}
console.log("* = the computer chose the principled defence instead of the engine's first choice");
E.quit(); process.exit(bad ? 1 : 0);
