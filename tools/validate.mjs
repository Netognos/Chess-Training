// Checks every training position with chess rules + Stockfish, instead of trusting the text written beside it.
// Run: node tools/validate.mjs            (all)   ·   node tools/validate.mjs lessons|endgames
// Exit code 1 when something is wrong, so a release can be stopped on it.
import { spawn } from "child_process";
import { fileURLToPath } from "url";
import path from "path";
import { Chess } from "../vendor/chess.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const SF = path.join(here, "../vendor/stockfish/stockfish-19-lite-single.js");
const VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };

// ---------------------------------------------------------------- Stockfish over UCI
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

// ---------------------------------------------------------------- chess facts (no engine needed)
const sanToMove = (fen, san) => { try { return new Chess(fen).move(san); } catch { return null; } };
// can the side to move in `fen` legally capture on `sq`?
const canCapture = (fen, sq) => new Chess(fen).moves({ verbose: true }).some((m) => m.to === sq && m.captured);
// is the black (or other-side) piece on `sq` protected? = after removing it and putting a white piece there, can the owner recapture
function protectedBy(fen, sq) {
  const c = new Chess(fen); const owner = c.get(sq)?.color; if (!owner) return false;
  const t = new Chess(fen); t.remove(sq); t.put({ type: "q", color: owner === "w" ? "b" : "w" }, sq);
  const parts = t.fen().split(" "); parts[1] = owner; parts[3] = "-";
  try { return canCapture(parts.join(" "), sq); } catch { return false; }
}

// fewest White moves that land on every star (Black never moves; no checks; safe = never land where Black attacks)
function starPar(fen, targets, safe, kingMoves) {
  const norm = (f) => { const p = f.split(" "); p[1] = "w"; p[3] = "-"; p[4] = "0"; p[5] = "1"; return p.join(" "); };
  let frontier = [{ fen: norm(fen), left: targets.slice().sort() }]; const seen = new Set();
  for (let d = 1; d <= 12; d++) {
    const next = [];
    for (const st of frontier) for (const m of new Chess(st.fen).moves({ verbose: true })) {
      if (m.piece === "k" && !kingMoves) continue;
      const t = new Chess(st.fen); t.move(m); const nf = norm(t.fen());
      if (t.inCheck()) continue; // giving check is not allowed in the star hunts (chess.js accepts such a FEN, so test it directly)
      if (safe && new Chess(nf).isAttacked(m.to, "b")) continue;
      const left = st.left.filter((x) => x !== m.to); if (!left.length) return d;
      const k = nf.split(" ")[0] + left.join(); if (!seen.has(k)) { seen.add(k); next.push({ fen: nf, left }); }
    }
    frontier = next; if (!frontier.length) return null;
  }
  return null;
}

const problems = []; let checked = 0;
const bad = (where, msg) => problems.push(`${where}: ${msg}`);

async function lessons(eng) {
  const { LESSONS } = await import("../learn.js");
  for (const L of LESSONS) for (const [i, E] of L.ex.entries()) {
    const where = `lesson "${L.title}" #${i + 1}`;
    if (!E.fen) continue;
    let c; try { c = new Chess(E.fen); } catch (e) { bad(where, `illegal FEN (${e.message})`); continue; }
    checked++;
    if (E.type === "best") {
      for (const s of E.ok) if (!sanToMove(E.fen, s)) bad(where, `accepted move ${s} is not legal`);
      // what the text claims about free / protected pieces
      const txt = `${E.msg} ${E.hint || ""}`.toLowerCase();
      if (/free|not protected|unprotected|nobody protects|isn't protected/.test(txt)) {
        for (const s of E.ok) { const m = sanToMove(E.fen, s); if (m && m.captured && protectedBy(E.fen, m.to)) bad(where, `${s} takes a piece the text calls free, but it is protected (it can be taken back on ${m.to})`); }
      }
      if (/the other is protected|is protected/.test(txt)) {
        const caps = c.moves({ verbose: true }).filter((m) => m.captured && !E.ok.includes(m.san));
        for (const m of caps) if (!protectedBy(E.fen, m.to) && VAL[m.captured] >= 3) bad(where, `the text says the other piece is protected, but ${m.san} takes a free ${m.captured}`);
      }
      // the engine: is an accepted move among the best, and is there a clearly better move nobody accepts?
      const lines = await eng.analyse(E.fen, { depth: 16, multipv: 5 });
      const top = lines[0]; const okLines = lines.filter((l) => E.ok.some((s) => sanToMove(E.fen, s)?.lan === l.uci || sanToMove(E.fen, s)?.from + sanToMove(E.fen, s)?.to + (sanToMove(E.fen, s)?.promotion || "") === l.uci));
      const bestOk = okLines.length ? Math.max(...okLines.map((l) => l.cp)) : null;
      if (bestOk == null) {
        // not in the top 5: evaluate the accepted move itself
        const m = sanToMove(E.fen, E.ok[0]); const t = new Chess(E.fen); t.move(m);
        const [r] = await eng.analyse(t.fen(), { depth: 14 }); const cp = r ? -r.cp : null;
        if (cp != null && top.cp - cp > 150) bad(where, `accepted ${E.ok[0]} is much worse than ${new Chess(E.fen).move({ from: top.uci.slice(0, 2), to: top.uci.slice(2, 4), promotion: top.uci[4] }).san} (${(cp / 100).toFixed(1)} vs ${(top.cp / 100).toFixed(1)})`);
      } else if (top.cp - bestOk > 150 && Math.abs(top.cp) < 90000 && bestOk < 500) bad(where, `a clearly better move is not accepted: ${new Chess(E.fen).move({ from: top.uci.slice(0, 2), to: top.uci.slice(2, 4), promotion: top.uci[4] }).san} (${(top.cp / 100).toFixed(1)} vs ${(bestOk / 100).toFixed(1)})`);
    } else if (E.type === "mate") {
      const mates = c.moves({ verbose: true }).filter((m) => { const t = new Chess(E.fen); t.move(m); return t.isCheckmate(); });
      if (!mates.length) bad(where, "no mate in one exists");
    } else if (E.type === "reach") {
      for (const sq of E.targets || []) if (!/^[a-h][1-8]$/.test(sq)) bad(where, `bad star square ${sq}`);
      if (E.par) { const onlyKing = !c.board().flat().some((q) => q && q.color === "w" && q.type !== "k"); const real = starPar(E.fen, E.targets, !!E.safe, onlyKing || L.id === "king");
        if (real !== E.par) bad(where, `the text says the stars take ${E.par} moves, the search finds ${real}`); }
    }
  }
}

async function endgames(eng) {
  const { ENDGAMES } = await import("../data.js");
  for (const e of ENDGAMES) {
    const where = `endgame "${e.theme}"`;
    let c; try { c = new Chess(e.fen); } catch (er) { bad(where, `illegal FEN (${er.message})`); continue; }
    checked++;
    if (c.turn() !== (e.side || "w")) { /* the computer may move first; fine */ }
    // textbook wins Stockfish can't see to the end at this depth (long mates with few pieces)
    const mat = e.fen.split(" ")[0].replace(/[^a-zA-Z]/g, "").split("").sort().join("");
    if (e.goal === "win" && ["BKNk", "BBKk", "KQk", "KRk"].includes(mat)) continue;
    const [l] = await eng.analyse(e.fen, { depth: 22 });
    const forSide = c.turn() === (e.side || "w") ? l.cp : -l.cp;
    if (e.goal === "win" && forSide < 250) bad(where, `goal is to win, but Stockfish gives only ${(forSide / 100).toFixed(1)} for the trainee`);
    if (e.goal === "draw" && (forSide < -250)) bad(where, `goal is to hold a draw, but Stockfish says the trainee is lost (${(forSide / 100).toFixed(1)})`);
  }
}

// exact result under the mini-game rules, by search (small material only): +1 trainee wins, -1 loses, 0 not decided in `depth` plies
function goalSearch(fen, goal, depth) {
  const memo = new Map();
  const pieces = (c, col) => c.board().flat().filter((q) => q && q.color === col && q.type !== "k").length;
  const rec = (c, d, last) => {
    if (last && last.promotion) return last.color === "w" ? (goal === "queen" ? 1 : 1) : -1;
    if (goal === "stop" && pieces(c, "b") === 0) return 1;
    if (c.isCheckmate()) return c.turn() === "b" ? 1 : -1;
    if (c.isDraw() || c.isStalemate() || d === 0) return 0;
    const key = c.fen().split(" ").slice(0, 4).join(" ") + d; if (memo.has(key)) return memo.get(key);
    const white = c.turn() === "w"; let best = white ? -2 : 2;
    for (const m of c.moves({ verbose: true })) { const t = new Chess(c.fen()); t.move(m); const r = rec(t, d - 1, m); if (white ? r > best : r < best) best = r; if (white ? best === 1 : best === -1) break; }
    memo.set(key, best); return best;
  };
  return rec(new Chess(fen), depth, null);
}
async function minigames(eng) {
  const { MINIGAMES } = await import("../learn.js");
  for (const g of MINIGAMES) {
    const where = `mini-game "${g.title}"`;
    try { new Chess(g.fen); } catch (er) { bad(where, `illegal FEN (${er.message})`); continue; }
    checked++;
    if (g.expect !== "win") continue;
    if (g.solve) { const r = goalSearch(g.fen, g.goal, g.solve); if (r !== 1) bad(where, `the trainee can't force the goal within ${g.solve} half-moves (search result ${r})`); continue; }
    const [l] = await eng.analyse(g.fen, { depth: 24 });
    if (l.cp < 250) bad(where, `should be a win for the trainee, Stockfish gives ${(l.cp / 100).toFixed(1)}`);
  }
}

const what = process.argv[2] || "all";
const eng = new Engine();
if (what === "all" || what === "lessons") await lessons(eng);
if (what === "all" || what === "endgames") await endgames(eng);
if (what === "all" || what === "minigames") await minigames(eng);
eng.quit();
console.log(`${checked} positions checked, ${problems.length} problem(s)`);
for (const p of problems) console.log(" ✗ " + p);
process.exit(problems.length ? 1 : 0);
