// Is each endgame start position instructive? For the position the user first has to decide in:
//  - how many of the legal moves keep the goal (too many = no knowledge needed)
//  - can the goal be reached by a quick tactic (material won within 4 plies) or by grabbing free material
// Run: node tools/instructive.mjs [id]
import { spawn } from "child_process";
import { fileURLToPath } from "url";
import path from "path";
import { Chess } from "../vendor/chess.js";
import { ENDGAMES } from "../data.js";
import { givesMaterial, instructivePick } from "../defend.js";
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


const V = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
const mat = (fen, col) => fen.split(" ")[0].split("").reduce((s, x) => s + (/[pnbrq]/i.test(x) && (col === "w") === (x === x.toUpperCase()) ? V[x.toLowerCase()] : 0), 0);
const E = new Engine();
export async function inspect(e, depth = 18) {
  let fen = e.fen;
  const c0 = new Chess(fen);
  if (c0.turn() !== e.side) { // the computer moves first: its best move that doesn't drop material
    const ls = await E.analyse(fen, { depth: 14, multipv: 8 });
    const u = (ls.find((l) => !givesMaterial(fen, l.uci)) || ls[0]).uci;
    c0.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); fen = c0.fen();
  }
  const c = new Chess(fen), n = c.moves().length, me = e.side, them = me === "w" ? "b" : "w";
  const ls = await E.analyse(fen, { depth, multipv: n });
  const val = (l) => l.cp; // from the mover's (user's) view
  const good = ls.filter((l) => e.goal === "win" ? val(l) >= 300 : val(l) >= -80);
  // quick tactic: along the best line, the user's material lead grows by >= 2 within 4 plies (theme exercises allowed)
  const best = ls[0]; const t = new Chess(fen); let quick = false;
  const lead0 = mat(fen, me) - mat(fen, them);
  for (const u of best.pv.slice(0, 4)) { try { t.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); } catch { break; } if (mat(t.fen(), me) - mat(t.fen(), them) - lead0 >= 2 && !/[=]/.test(t.history().at(-1))) quick = true; }
  const freeGrab = good.some((l) => { const m = new Chess(fen).move({ from: l.uci.slice(0, 2), to: l.uci.slice(2, 4), promotion: l.uci[4] }); return m && m.captured; });
  // play it through (you = Stockfish, computer = the app's policy): does someone win material early for free?
  const p = new Chess(fen); let early = null;
  for (let ply = 0; ply < 12 && !p.isGameOver(); ply++) {
    const f = p.fen(); const ls2 = await E.analyse(f, { depth: 14, multipv: p.turn() === me ? 1 : 8 });
    let u = ls2[0].uci;
    if (p.turn() !== me) {
      if (ls2[0].cp <= -250) u = instructivePick(f, ls2.filter((l) => l.cp <= -250).map((l) => ({ uci: l.uci, len: l.cp / 15 })), { tol: 2 });
      else { const ok = ls2.filter((l) => ls2[0].cp - l.cp <= 30 && !givesMaterial(f, l.uci)); if (ok.length) u = ok[0].uci; }
    }
    p.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] });
    const lead = mat(p.fen(), me) - mat(p.fen(), them) - lead0;
    if (!/=/.test(p.history().at(-1)) && (e.goal === "draw" ? lead >= 1 : lead >= 2) && early == null) early = { ply: ply + 1, line: p.history().join(" ") };
  }
  const flags = [];
  if (early && !e.tactic) flags.push(`you win material after ${Math.ceil(early.ply / 2)} move(s): ${early.line}`);
  if (good.length / n > 0.6 && n > 3 && e.goal === "draw") flags.push(`too easy: ${good.length}/${n} moves hold`);
  if (good.length === 0 && !e.deep) flags.push(`no move reaches the goal (best ${best.cp})`);
  if (quick && !e.tactic) flags.push("solved by a quick tactic (material won within 4 plies)");
  if (freeGrab && !e.tactic) flags.push("a good move simply captures material");
  return { fen, n, good: good.map((l) => new Chess(fen).move({ from: l.uci.slice(0, 2), to: l.uci.slice(2, 4), promotion: l.uci[4] }).san), flags, best: best.cp };
}
if (process.argv[1] && process.argv[1].endsWith("instructive.mjs")) {
  const only = process.argv[2]; let bad = 0;
  for (const e of ENDGAMES.filter((x) => !only || x.id === only)) {
    const r = await inspect(e);
    if (r.flags.length) bad++;
    console.log(`${r.flags.length ? "?? " : "OK "}${e.id} [${e.goal}] good ${r.good.length}/${r.n}: ${r.good.slice(0, 8).join(" ")}${r.flags.length ? "\n   " + r.flags.join("; ") : ""}\n   ${r.fen}`);
  }
  E.quit(); process.exit(bad ? 1 : 0);
}
