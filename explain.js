// Explain WHY a move is good (from engine lines + board facts) and check the player's written thoughts against it.
// No language model: everything is derived from Stockfish lines and the position; the text check is keyword/move based.
import { Chess } from "./vendor/chess.js";
import { lineToCp } from "./engine.js";
import { pvToSan } from "./analysis.js";

const V = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };
const NAME = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
const other = (c) => (c === "w" ? "b" : "w");
const fmt = (cp) => (cp >= 9000 ? "mate" : cp <= -9000 ? "getting mated" : (cp >= 0 ? "+" : "") + (cp / 100).toFixed(1));
const uciMove = (c, u) => { try { return c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); } catch { return null; } };
function withTurn(fen, color) { const p = fen.split(" "); p[1] = color; p[3] = "-"; try { return new Chess(p.join(" ")); } catch { return null; } }
function pieces(c, color) { const o = []; for (const row of c.board()) for (const x of row) if (x && (!color || x.color === color)) o.push(x); return o; }
// enemy pieces attacked by `color`, as a set of squares
function attackedSet(c, color) { return new Set(pieces(c, other(color)).filter((x) => c.attackers(x.square, color).length).map((x) => x.square)); }

// Concepts we can detect, with words a player might write (Dutch + English)
const CONCEPTS = {
  double: { label: "double attack / fork", kw: ["vork", "fork", "dubbele aanval", "double attack", "twee stukken", "two pieces", "beide", "both"] },
  queenAway: { label: "the opponent's queen has to move", kw: ["dame weg", "dame moet", "queen away", "queen moves", "queen must", "dame vlucht", "dame verplaatsen"] },
  retreat: { label: "opponent's piece has to retreat to a passive square", kw: ["passief", "passive", "terug", "retreat", "back", "achteruit", "slecht veld"] },
  pin: { label: "pin / x-ray on a line (why you can't capture straight away)", kw: ["pen", "pin", "x-ray", "röntgen", "rontgen", "e-lijn", "e-file", "lijn open", "file open", "opent de", "opens the"] },
  unpin: { label: "first remove the pin (defend the piece / move it off the line)", kw: ["eerst", "first", "dekken", "defend", "dekt", "uit de penning", "unpin", "weg van de", "off the"] },
  space: { label: "gaining space / tempo", kw: ["ruimte", "space", "tempo", "initiatief", "initiative", "opdringen", "push"] },
  development: { label: "developing a piece", kw: ["ontwikkel", "develop", "loper eruit", "activ"] },
  check: { label: "check", kw: ["schaak", "check", "mate", "mat", "back rank", "back-rank", "achterste rij"] },
  material: { label: "winning material", kw: ["win", "wint", "materiaal", "material", "stuk winnen", "piece up", "free", "take", "takes", "grab", "capture", "hanging", "undefended", "loose", "gratis", "pak", "slaan"] },
  mate: { label: "mating attack", kw: ["mat", "mate", "checkmate"] },
  trade: { label: "trading pieces", kw: ["ruil", "trade", "exchange", "afruilen"] },
};

export async function explainMove(eng, fen, bestUci, userText = "", userLine = "", solPv = null) {
  const me = fen.split(" ")[1], opp = other(me);
  const root = new Chess(fen);
  const facts = [], concepts = new Set(), keyMoves = new Set();
  // 1. engine view of the position
  const top = await eng.analyse(fen, { movetime: 1500, multipv: 3 });
  const best = bestUci || top[0]?.pv[0];
  const c1 = new Chess(fen); const m = uciMove(c1, best);
  if (!m) return null;
  keyMoves.add(m.san.replace(/[+#]/g, ""));
  const bestCp = lineToCp(top.find((l) => l.pv[0] === best) || top[0]);
  // 2. what the move does
  const before = attackedSet(root, me), after = attackedSet(c1, me);
  const newAll = [...after].filter((s) => !before.has(s)).map((s) => ({ ...c1.get(s), square: s })).filter((p) => p.type !== "p");
  // only what the moved piece itself attacks; other new attacks come from a line it opened (a discovered attack)
  const newly = newAll.filter((p) => c1.attackers(p.square, me).includes(m.to));
  const disc = newAll.filter((p) => !c1.attackers(p.square, me).includes(m.to) && p.type !== "k");
  if (disc.length) { const by = c1.attackers(disc[0].square, me)[0]; facts.push(`${m.san} opens a line: your ${NAME[c1.get(by)?.type] || "piece"} on ${by} now attacks the ${NAME[disc[0].type]} on ${disc[0].square} (a discovered attack).`); concepts.add("double"); }
  if (m.san.includes("#")) { const ks = pieces(c1, opp).find((p) => p.type === "k")?.square; facts.push(`${m.san} is checkmate: the king${ks ? ` on ${ks}` : ""} is in check, it can't take the checking piece or block it, and every square around it is covered or taken by its own pieces.`); concepts.add("check"); }
  else if (m.san.includes("+")) { facts.push(`${m.san} gives check.`); concepts.add("check"); }
  // a sacrifice that ends in mate: say so instead of "fork" or "offer to trade"
  const mateLine = (() => { if (!solPv || solPv[0] !== best || m.san.includes("#")) return null; const t = new Chess(fen); const sans = []; for (const u of solPv.slice(0, 9)) { const x = uciMove(t, u); if (!x) return null; sans.push(x.san); if (t.isCheckmate()) return sans; } return null; })();
  if (mateLine) { facts.push(`${m.san} leads by force to checkmate: ${mateLine.join(" ")}.${c1.moves({ verbose: true }).some((x) => x.to === m.to && x.captured) ? " Your piece may be taken: that doesn't matter, the mate comes anyway (a sacrifice)." : ""}${(() => { const t = new Chess(fen); for (const u of solPv.slice(0, mateLine.length)) uciMove(t, u); const ks = t.board().flat().find((q) => q && q.type === "k" && q.color === t.turn()); if (!ks || !/^[18]$/.test(ks.square[1])) return ""; const r = ks.square[1] === "8" ? 7 : 2; const f = ks.square.charCodeAt(0); const own = [-1, 0, 1].map((d) => t.get(String.fromCharCode(f + d) + r)).filter((q) => q && q.type === "p" && q.color === ks.color).length; return own >= 2 && /^[RQ]/.test(mateLine[mateLine.length - 1]) ? " A back-rank mate: the king is shut in by its own pawns." : ""; })()}`); concepts.add("check"); }
  const settle = (t) => { const h = t.history({ verbose: true }); const last = h.at(-1); if (!last || !last.captured) return t; const back = t.moves({ verbose: true }).filter((x) => x.to === last.to && x.captured).sort((a, b) => ({ p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 })[a.piece] - ({ p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 })[b.piece])[0]; if (back) { const V2 = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 }; const u = new Chess(t.fen()); u.move(back); const again = u.moves({ verbose: true }).filter((x) => x.to === last.to && x.captured);
    // only a recapture that holds: if the piece that takes back can itself be taken for profit, it isn't a real trade (…Rxd6?? Qxd6)
    const loses = again.some((x) => V2[x.piece] < V2[back.piece]) || (again.length && !u.moves({ verbose: true }).length);
    const defended = (() => { if (!again.length) return true; const w = new Chess(u.fen()); w.move(again[0]); return w.moves({ verbose: true }).some((x) => x.to === last.to && x.captured); })();
    if (!loses && (defended || !again.length)) t.move(back); }
  return t; };
  const lineGain = (() => { if (!solPv || solPv[0] !== best || mateLine) return null; const t = new Chess(fen); const mat0 = (c, col) => c.board().flat().filter((q) => q && q.color === col).reduce((a, q) => a + ({ p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 })[q.type], 0); const b0 = mat0(t, me) - mat0(t, opp); const sans = []; for (const u of solPv.slice(0, 6)) { const x = uciMove(t, u); if (!x) break; sans.push(x.san); } settle(t); return { gain: mat0(t, me) - mat0(t, opp) - b0, sans }; })();
  const canBeTaken = c1.moves({ verbose: true }).some((x) => x.to === m.to && x.captured);
  const takenInLine = !!(solPv && solPv[0] === best && solPv[1] && solPv[1].slice(2, 4) === m.to); // the offer is really accepted in the line
  const lure = canBeTaken && takenInLine && lineGain && lineGain.gain >= 2 && !m.captured;
  if (lure) facts.push(`${m.san} can be taken, and that is the point: the piece that takes is lured away (a deflection). After ${lineGain.sans.join(" ")} you win ${lineGain.gain} points of material.`);
  const capsOnTo = c1.moves({ verbose: true }).filter((x) => x.to === m.to && x.captured);
  const reTake = (x) => { const t = new Chess(c1.fen()); t.move(x); return t.moves({ verbose: true }).some((y) => y.to === m.to && y.captured); };
  // the attacker can just be taken (by an attacked piece, or by the king when nothing takes back): no real double attack
  const takesBack = newly.some((p) => p.type !== "k" && capsOnTo.some((x) => x.from === p.square)) || capsOnTo.some((x) => x.piece === "k" && !reTake(x)) || (m.san.includes("+") && capsOnTo.length);
  // only targets that really hang: undefended, or worth more than the attacker (a defended bishop is not a target for a queen)
  const VV = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };
  const real = newly.filter((p) => p.type === "k" || VV[p.type] > VV[m.piece] || !c1.isAttacked(p.square, opp));
  if (mateLine || lure) {}
  else if (real.length >= 2 && !m.san.includes("#") && !takesBack) { facts.push(`${m.san} attacks ${real.length === 2 ? "two" : real.length} pieces at once: the ${real.map((p) => `${NAME[p.type]} on ${p.square}`).join(" and the ")} (a double attack).`); concepts.add("double"); if (real.some((p) => p.type === "q")) concepts.add("queenAway"); }
  else if (newly.length >= 1 && !m.san.includes("#") && !(newly.length === 1 && newly[0].type === "k")) { if (newly.length >= 2) { if (real.length < 2) { /* the other "target" is defended: no fork to talk about */ } else { const tg = real; const wins = lineGain && lineGain.gain >= 2;
      facts.push(wins ? `${m.san} attacks the ${tg.map((p) => `${NAME[p.type]} on ${p.square}`).join(" and the ")} at once. It can be taken, but that doesn't help: the line still wins material (a fork that works even as a sacrifice).`
        : `${m.san} attacks the ${tg.map((p) => `${NAME[p.type]} on ${p.square}`).join(" and the ")}, but it can be taken, so this is an offer to trade rather than a fork.`); } } else { facts.push(`${m.san} attacks the ${NAME[newly[0].type]} on ${newly[0].square}.`); if (newly[0].type === "q") concepts.add("queenAway"); } }
  if (m.piece === "p" && !m.captured && newly.length) concepts.add("space");
  if (m.captured) {
    // does the line really win material? count it after the engine's main line (6 half-moves)
    const mat = (c, col) => pieces(c, col).reduce((a, x) => a + (x.type === "k" ? 0 : V[x.type]), 0);
    const bal = (c) => mat(c, me) - mat(c, opp);
    const pvTop = solPv && solPv[0] === best ? solPv : (top.find((l) => l.pv[0] === best) || top[0])?.pv || [];
    const cEnd = new Chess(fen); for (const u of pvTop.slice(0, 6)) if (!uciMove(cEnd, u)) break;
    settle(cEnd); // a line that stops in the middle of an exchange: count the recapture
    const gain = bal(cEnd) - bal(root);
    if (cEnd.isCheckmate()) facts.push(`${m.san} captures a ${NAME[m.captured]}, and the line ends in checkmate.`);
    else facts.push(`${m.san} captures a ${NAME[m.captured]}${gain >= 1 ? `, and the main line wins ${gain} point${gain === 1 ? "" : "s"} of material${(() => { const b = bal(cEnd); return b >= 1 ? ` (you end up ${b} up)` : b <= -1 ? ` (that wins material back: you are still ${-b} down)` : " (material is level again)"; })()}` : gain <= -1 ? " (material comes back later in the line: the point is the position, not the material)" : " (a trade: material stays level)"}.`);
    if (gain >= 1) concepts.add("material");
  }
  if (["n", "b"].includes(m.piece) && ((me === "w" && m.from[1] === "1") || (me === "b" && m.from[1] === "8"))) concepts.add("development");
  // 3. opponent's best answer
  let reply = null, c2 = null;
  if (!c1.isGameOver()) {
    const [r] = solPv && solPv[0] === best && solPv.length > 1 ? [{ pv: solPv.slice(1) }] : await eng.analyse(c1.fen(), { movetime: 1000 });
    if (r?.pv[0]) {
      c2 = new Chess(c1.fen()); reply = uciMove(c2, r.pv[0]);
      const line = pvToSan(c1.fen(), r.pv, 7);
      keyMoves.add(reply.san.replace(/[+#]/g, ""));
      const backward = opp === "w" ? +reply.to[1] < +reply.from[1] : +reply.to[1] > +reply.from[1];
      let desc = `The opponent's best answer is ${reply.san}`;
      if (c1.inCheck() && reply.piece !== "k" && !reply.captured) desc += `: it blocks the check with the ${NAME[reply.piece]}`;
      else if (backward && reply.piece !== "p" && reply.piece !== "k" && !reply.captured && c1.isAttacked(reply.from, me)) {
        const t1 = withTurn(c1.fen(), opp), t2 = withTurn(c2.fen(), opp);
        const mob1 = t1 ? t1.moves({ square: reply.from }).length : null, mob2 = t2 ? t2.moves({ square: reply.to }).length : null;
        desc += `: the ${NAME[reply.piece]} has to retreat${mob1 !== null && mob2 !== null && mob2 <= mob1 - 3 ? " and becomes more passive" : ""}`;
        concepts.add("retreat");
      } else if (reply.captured) desc += ` (capturing a ${NAME[reply.captured]})`;
      facts.push(`${desc}. Likely continuation: ${m.san} ${line}.`);
      // your follow-up in the main line
      if (r.pv[1]) {
        const c3 = new Chess(c2.fen()); const f = uciMove(c3, r.pv[1]);
        if (f) {
          keyMoves.add(f.san.replace(/[+#]/g, ""));
          // "defends" only a piece that is actually attacked and wasn't defended before
          const defended = pieces(c3, me).filter((p) => p.type !== "k" && p.square !== f.to && c3.attackers(p.square, me).includes(f.to) && !c2.attackers(p.square, me).length && c3.attackers(p.square, opp).length);
          if (defended.length && !(f.piece === "k" && c2.inCheck())) facts.push(`Then ${f.san} defends your ${NAME[defended[0].type]} on ${defended[0].square}, which was attacked.`);
          else facts.push(`Your follow-up in that line is ${f.san}.`);
        }
      }
    }
  }
  // 4. tempting captures that fail: after the opponent's best answer, after their other good answers,
  //    and after the reply the player expected in their own line
  const tempting = [];
  const replyPositions = [];
  if (c2 && !c2.isGameOver()) replyPositions.push({ c: c2, san: reply.san });
  if (!c1.isGameOver()) {
    const rs = await eng.analyse(c1.fen(), { movetime: 700, multipv: 3 });
    for (const r of rs.slice(1)) { const t = new Chess(c1.fen()); const x = uciMove(t, r.pv[0]); if (x) replyPositions.push({ c: t, san: x.san }); }
    const ul = (userLine || "").replace(/^\s*\S+/, "").trim().split(/\s+/)[0];
    if (ul) { const t = new Chess(c1.fen()); let x = null; try { x = t.move(ul.replace(/^D/, "Q").replace(/^T/, "R").replace(/^L/, "B").replace(/^P/, "N")); } catch {} if (x) { const i = replyPositions.findIndex((r) => r.san === x.san); if (i >= 0) replyPositions.splice(i, 1); replyPositions.unshift({ c: t, san: x.san, user: true }); } }
  }
  const seen = new Set();
  for (const rp of replyPositions.slice(0, 4)) {
    const base = rp.c; if (base.isGameOver()) continue;
    const caps = base.moves({ verbose: true }).filter((x) => x.captured && V[x.captured] >= 3 && !seen.has(x.san)).slice(0, 2);
    if (!caps.length) continue;
    const [b0] = await eng.analyse(base.fen(), { movetime: 500 });
    const bcp = lineToCp(b0);
    // the solution's own continuation is never "tempting but fails"; mates (+73 style evals) neither
    const solNext = rp.san === reply?.san ? (top.find((l) => l.pv[0] === best) || top[0])?.pv?.[2] : null;
    for (const cap of caps) {
      if (b0?.pv?.[0] === cap.from + cap.to || solNext === cap.from + cap.to) continue;
      if (Math.abs(bcp) >= 5000) continue;
      const t = new Chess(base.fen()); t.move(cap.san);
      if (t.isCheckmate()) continue;
      const [rr] = await eng.analyse(t.fen(), { movetime: 500 });
      const aft = -lineToCp(rr);
      if (bcp - aft < 100 || !rr?.pv[0]) continue;
      // only about moves you wrote, or a capture after the reply you expected that turns the result (win → not a win, or holding → losing)
      // "you wrote it": only when it is the move you wrote right at this point (after this reply), not later in your line
      const clean = (x) => x.replace(/[+#?!]/g, "");
      const toks = `${userLine}`.split(/\s+/).map((x) => clean(x.replace(/^\d+\.+/, ""))).filter(Boolean);
      const at = toks.indexOf(clean(rp.san));
      const said = at >= 0 ? toks[at + 1] === clean(cap.san) : !userLine && `${userText}`.replace(/[+#?!]/g, "").includes(clean(cap.san));
      const turns = (bcp >= 150 && aft < 50) || (bcp > -50 && aft <= -150);
      if (!said && !(rp.user && turns)) continue;
      if (aft >= 250) continue; // still clearly winning: not a move that "fails"
      seen.add(cap.san);
      const t2 = new Chess(t.fen()); const ref = uciMove(t2, rr.pv[0]);
      let why = `Later in the line, after ${rp.san}${rp.user ? " (the reply you expected)" : ""}: ${cap.san}${bcp - aft >= 250 ? "? looks tempting but fails" : " is possible but weaker"}: ${ref.san}${ref.captured ? (V[cap.captured] >= V[ref.captured] && ref.to === cap.to ? ` takes back (a trade), and then the position is worse for you` : ` takes your ${NAME[ref.captured]}`) : ""} (at that point ${fmt(aft)} instead of ${fmt(bcp)}).`;
      const v = cap.from;
      // only a real line: the square the piece left lies strictly between the attacker and what it now takes
      const between = (a, b, x) => { const fx = a.charCodeAt(0), fy = +a[1], tx = b.charCodeAt(0), ty = +b[1], xx = x.charCodeAt(0), xy = +x[1];
        const dx = Math.sign(tx - fx), dy = Math.sign(ty - fy); if (!(fx === tx || fy === ty || Math.abs(tx - fx) === Math.abs(ty - fy))) return false;
        for (let cx = fx + dx, cy = fy + dy; cx !== tx || cy !== ty; cx += dx, cy += dy) if (cx === xx && cy === xy) return true; return false; };
      if (ref.captured && ref.to !== cap.to && "qrb".includes(ref.piece) && between(ref.from, ref.to, v)) {
        why += ` Your ${NAME[cap.piece]} on ${v} was blocking that line, so capturing opens it. First defend or move the piece behind it.`; concepts.add("pin");
      }
      tempting.push(why); keyMoves.add(ref.san.replace(/[+#]/g, ""));
    }
  }
  // 5. alternatives
  const alts = top.filter((l, i, all) => l.pv[0] && l.pv[0] !== best && all.findIndex((o) => o.pv[0] === l.pv[0]) === i).map((l) => ({ san: new Chess(fen).move({ from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4), promotion: l.pv[0][4] }).san, cp: lineToCp(l) }))
    // an alternative rated higher than the solution only confuses (short thinking time); keep the weaker ones
    .filter((a) => a.cp <= bestCp + 30);

  // 6. compare with what the player wrote
  const text = (userText + " " + userLine).toLowerCase();
  const said = new Set(Object.entries(CONCEPTS).filter(([, c]) => c.kw.some((w) => text.includes(w))).map(([k]) => k));
  if (/[a-h1-8]\+|#/.test(`${userText} ${userLine}`)) said.add("check"); // a written check ("Qh2+") counts as mentioning it
  const PN = { q: ["dame", "queen"], n: ["paard", "knight"], r: ["toren", "rook"], b: ["loper", "bishop"], k: ["koning", "king"] };
  if (newly.length >= 2 && newly.filter((p) => (PN[p.type] || []).some((w) => text.includes(w))).length >= 2 && /(valt|aanval|attack|bedreig|threat)/.test(text)) said.add("double");
  const mentioned = [...new Set(((userText + " " + userLine).match(/\b(O-O(-O)?|0-0(-0)?|[KQRBNDTLP]?[a-h]?[1-8]?x?[a-h][1-8](=[QRBNDTLP])?)/g) || []).map((t) => t.replace(/^D/, "Q").replace(/^T/, "R").replace(/^L/, "B").replace(/^P/, "N").replace(/^0-0-0/, "O-O-O").replace(/^0-0/, "O-O")))];
  const hitMoves0 = mentioned.filter((t) => keyMoves.has(t));
  // a bare square ("c3") is usually a square, not a move: only keep it when it is a move of the line
  mentioned.splice(0, mentioned.length, ...mentioned.filter((t) => !/^[a-h][1-8]$/.test(t) || keyMoves.has(t)));
  const hitMoves = hitMoves0;
  const conceptCheck = [...concepts].map((k) => ({ k, label: CONCEPTS[k].label, hit: said.has(k) }));
  return { san: m.san, bestCp, facts, tempting, alts, conceptCheck, hitMoves, mentioned, keyMoves: [...keyMoves] };
}

export function explainHtml(x, esc) {
  if (!x) return "";
  const ok = x.conceptCheck.filter((c) => c.hit), miss = x.conceptCheck.filter((c) => !c.hit);
  return `<div class="card" style="margin-top:10px"><h3 style="margin-top:0">Why ${esc(x.san)}?</h3>
    <ul class="small">${x.facts.map((f) => `<li>${esc(f)}</li>`).join("")}${x.tempting.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
    ${x.alts.length ? `<p class="small muted">Engine: ${esc(x.san)} ${fmt(x.bestCp)}; alternatives ${x.alts.map((a) => `${esc(a.san)} ${fmt(a.cp)}`).join(", ")} (from your point of view).</p>` : ""}
    <h3>Your thoughts compared</h3>
    ${x.conceptCheck.length ? `<ul class="small">${ok.map((c) => `<li>✓ You saw: <b>${esc(c.label)}</b></li>`).join("")}${miss.map((c) => `<li>✗ Not in your notes: <b>${esc(c.label)}</b></li>`).join("")}</ul>` : ""}
    ${x.mentioned.length ? `<p class="small">Moves in your notes: ${x.mentioned.map((t) => (x.hitMoves.includes(t) ? `<b>${esc(t)} ✓</b>` : esc(t))).join(", ")}${x.hitMoves.length ? " (✓ = also in the engine's main line)." : "."}</p>` : ""}
    <p class="small muted">Rough check on keywords and moves, not a real reading of your text. For real feedback: finish the test, then Test → Results → "Copy for Claude".</p></div>`;
}
