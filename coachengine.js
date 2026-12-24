// Stockfish without waiting: every search returns when it is finished (vendor/stockfish/stockfish-19-sync.js), so Python in the
// same worker can use it like a normal function. Two engines: one with a real hash table, a small one for thousands of quick looks.
export async function makeSearch(factory, options) {
  const make = async (hash) => {
    const lines = [], M = { ...options(), listener: (l) => lines.push(...String(l).split("\n")) };
    await factory()(M);
    const cmd = (c) => M.ccall("command", null, ["string"], [c], { async: false });
    cmd("uci"); cmd(`setoption name Hash value ${hash}`); cmd("isready"); lines.length = 0;
    return { cmd, lines, mpv: 1 };
  };
  const big = await make(32), small = await make(2);
  const read = (e, n) => {      // the last complete line per variation
    const best = [];
    for (const l of e.lines) {
      if (!l.startsWith("info") || !l.includes(" pv ") || !l.includes(" score ")) continue;
      const t = l.split(" "), i = t.indexOf("score"), k = t.includes("multipv") ? +t[t.indexOf("multipv") + 1] : 1, v = +t[i + 2];
      best[k - 1] = [t[i + 1] === "cp" ? v : null, t[i + 1] === "mate" ? v : null, l.slice(l.indexOf(" pv ") + 4), +t[t.indexOf("depth") + 1]];
    }
    e.lines.length = 0; return best.filter(Boolean).slice(0, n);
  };
  let count = 0;
  const search = (json, kind, limit, multipv, step) => {
    const fens = JSON.parse(json);
    if (kind === "quick") {
      const e = small, out = []; if (e.mpv !== 1) { e.cmd("setoption name MultiPV value 1"); e.mpv = 1; }
      fens.forEach((f, i) => {
        if (i % 192 % step === 0) e.cmd("ucinewgame");
        e.cmd(`position fen ${f}`); e.cmd(`go depth ${limit}`);
        let v = 0; for (const l of e.lines) { const k = l.indexOf(" score "); if (k > 0) { const [a, b] = l.slice(k + 7).split(" "); v = a === "cp" ? +b : +b > 0 ? 3000 : -3000; } }
        e.lines.length = 0; out.push(v);
      });
      count += fens.length; return JSON.stringify(out);
    }
    const e = limit <= 20000 && kind !== "keep" ? small : big, out = [];
    if (e.mpv !== multipv) { e.cmd(`setoption name MultiPV value ${multipv}`); e.mpv = multipv; }
    const one = (i, fresh) => { if (fresh) e.cmd("ucinewgame"); e.cmd(`position fen ${fens[i]}`); e.cmd(`go nodes ${limit}`); out[i] = read(e, multipv); };
    if (kind === "keep") for (let a = 0; a < fens.length; a += step) for (let i = Math.min(a + step, fens.length) - 1; i >= a; i--) one(i, i === Math.min(a + step, fens.length) - 1);
    else for (let i = 0; i < fens.length; i++) one(i, limit > 2000 || i % 24 === 0);      // clearing costs more time than a very short search
    count += fens.length; return JSON.stringify(out);
  };
  return { search, count: () => count };
}

export const BOOT = `
import sys
sys.path[:0] = ["/app", "/app/research"]
sys.setrecursionlimit(3000)
from cu import web
web.warm()
web.start(search)
`;
