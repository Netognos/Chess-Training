import { subPage, kingSays } from "./shell.js";
// Learn chess from zero: short lessons with exercises on the board, then games against an easy computer.
// Every exercise position has both kings (the rules engine needs them); lessons say when to ignore them.
import { Chess } from "./vendor/chess.js";
import { Board, IMG } from "./board.js";
import { lineToCp } from "./engine.js";
import { givesMaterial } from "./defend.js";
// one plain reason for a hint move
function hintWhy(fen, pv) {
  try {
    const c = new Chess(fen); const m = c.move({ from: pv[0].slice(0, 2), to: pv[0].slice(2, 4), promotion: pv[0][4] });
    if (c.isCheckmate()) return ": it's checkmate";
    if (m.promotion) return `: the pawn becomes a ${PN[m.promotion]}`;
    if (m.captured) { const back = c.moves({ verbose: true }).some((x) => x.to === m.to); return `: it takes the ${PN[m.captured]}${back ? "" : ", and nothing can take back"}`; }
    if (pv[1] && pv[2]) { const d = new Chess(c.fen()); try { d.move({ from: pv[1].slice(0, 2), to: pv[1].slice(2, 4), promotion: pv[1][4] }); const m3 = d.move({ from: pv[2].slice(0, 2), to: pv[2].slice(2, 4), promotion: pv[2][4] }); if (d.isCheckmate()) return ": it leads to checkmate next move"; if (m3.captured && m3.captured !== "p") return `: it prepares to win the ${PN[m3.captured]} on the next move`; } catch {} }
    if (m.san.includes("+")) return ": it gives check";
    { const opp = m.color === "w" ? "b" : "w"; const qn = c.board().flat().find((q) => q && q.color === opp && q.type === "q"); if (qn && c.attackers(qn.square, m.color).includes(m.to)) return ": it attacks the queen"; }
    // "was attacked" only when it really hung: not defended, or attacked by something cheaper
    const VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 };
    const b = new Chess(fen); const opp = m.color === "w" ? "b" : "w";
    const threatened = b.board().flat().filter((q) => q && q.color === m.color && q.type !== "k" && q.type !== "p" && b.isAttacked(q.square, opp) && (!b.isAttacked(q.square, m.color) || b.attackers(q.square, opp).some((s2) => VAL[b.get(s2).type] < VAL[q.type]))).map((q) => q.square);
    if (threatened.includes(m.from)) return `: your ${PN[m.piece]} was attacked, this brings it to safety`;
    if (m.piece === "p" && (m.color === "w" ? +m.to[1] >= 6 : +m.to[1] <= 3)) return ": push the pawn towards promotion";
    if (["n", "b"].includes(m.piece) && m.from[1] === (m.color === "w" ? "1" : "8")) return ": it brings a piece into the game";
    if (m.san.startsWith("O-O")) return ": your king gets safe";
  } catch {}
  return "";
}
// does the piece move like that (ignoring checks)? Then the real reason is the king.
export function shapeOk(fen, from, to) {
  const c = new Chess(fen); const pc = c.get(from); if (!pc) return false;
  const fx = from.charCodeAt(0), fy = +from[1], tx = to.charCodeAt(0), ty = +to[1], dx = tx - fx, dy = ty - fy, adx = Math.abs(dx), ady = Math.abs(dy);
  const tgt = c.get(to); if (tgt && tgt.color === pc.color) return false;
  const clear = () => { const sx = Math.sign(dx), sy = Math.sign(dy); for (let x = fx + sx, y = fy + sy; x !== tx || y !== ty; x += sx, y += sy) if (c.get(String.fromCharCode(x) + y)) return false; return true; };
  switch (pc.type) {
    case "n": return (adx === 1 && ady === 2) || (adx === 2 && ady === 1);
    case "b": return adx === ady && adx > 0 && clear();
    case "r": return (dx === 0 || dy === 0) && adx + ady > 0 && clear();
    case "q": return ((adx === ady && adx > 0) || ((dx === 0 || dy === 0) && adx + ady > 0)) && clear();
    case "k": return adx <= 1 && ady <= 1 && adx + ady > 0;
    case "p": { const dir = pc.color === "w" ? 1 : -1; if (dx === 0 && !tgt) return dy === dir || (dy === 2 * dir && fy === (pc.color === "w" ? 2 : 7) && clear()); return adx === 1 && dy === dir && !!tgt; }
  }
  return false;
}
// the same for any position (used by the test's line input)
export function whyIllegalFen(fen, from, to) { const c = new Chess(fen); const pc = c.get(from); return pc && pc.color === c.turn() ? whyIllegal(c, from, to, pc) : null; }
// why a move that looks fine is not allowed
// the piece moves like that, but something stands in the way (or on the square)
function blocked(chess, from, to, pc) {
  const fx = from.charCodeAt(0), fy = +from[1], tx = to.charCodeAt(0), ty = +to[1], dx = tx - fx, dy = ty - fy, adx = Math.abs(dx), ady = Math.abs(dy);
  const tgt = chess.get(to);
  if (tgt && tgt.color === pc.color) return `Your own ${PN[tgt.type]} is on ${to}: you can't move onto your own piece.`;
  const line = (pc.type === "b" && adx === ady) || (pc.type === "r" && (dx === 0 || dy === 0)) || (pc.type === "q" && (adx === ady || dx === 0 || dy === 0)) || (pc.type === "p" && dx === 0 && ady === 2);
  if (!line || adx + ady === 0) return null;
  const sx = Math.sign(dx), sy = Math.sign(dy);
  for (let x = fx + sx, y = fy + sy; x !== tx || y !== ty; x += sx, y += sy) { const s2 = String.fromCharCode(x) + y; const q = chess.get(s2); if (q) return `The ${PN[pc.type]} can't jump: ${q.color === pc.color ? "your own" : "the"} ${PN[q.type]} on ${s2} is in the way.`; }
  return null;
}
function whyIllegal(chess, from, to, pc) {
  if (!shapeOk(chess.fen(), from, to)) return blocked(chess, from, to, pc);
  if (pc.type === "k") return `Your king can't go to ${to}: it would be in check there.`;
  if (chess.inCheck()) return `You're in check: ${PN[pc.type] ? `that ${PN[pc.type]} move` : "that move"} doesn't stop the check. Move the king, take the checking piece, or block it.`;
  return `The ${PN[pc.type]} moves like that, but it can't move now: it is <b>pinned</b>. If it moved, your king would be in check from the piece behind it. A pinned piece has to stay in the line.`;
}

const PN = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };
const HOW = {
  r: "A rook moves in straight lines: up, down, left or right, as far as it likes, but it can't jump over pieces.",
  b: "A bishop moves diagonally, as far as it likes, and always stays on squares of the same colour.",
  q: "The queen moves like a rook and a bishop together: straight or diagonal, as far as she likes.",
  k: "The king moves one square in any direction, and may never move to a square where it can be taken.",
  n: "The knight jumps in an L: two squares one way, then one square to the side. It's the only piece that jumps over others.",
  p: "A pawn moves one square forward (two from its starting square) and captures one square diagonally forward. It never moves backwards.",
};

// type: reach (collect the stars, you keep moving), mate (checkmate in one), best (play one of the right moves), quiz
export const LESSONS = [
  { id: "goal", title: "The board and the goal", text: `<p>Each player starts with 16 pieces. <b>White moves first</b>, then the players take turns, one move each.</p><p>The board has 8×8 squares. Your 16 pieces are a king, a queen, two rooks, two bishops, two knights and eight pawns.</p><p>The goal is to <b>checkmate</b> the other king: attack it so that it can't escape. You'll learn exactly what that means in a few lessons. First: how each piece moves.</p><p class="small muted">Columns are called files (a to h), rows are ranks (1 to 8). So every square has a name, like e4.</p>`,
    ex: [
      { type: "show", fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", msg: "This is how a game starts. White's pieces are at the bottom, Black's at the top. Tap \"Got it\" when you've had a look." },
      { type: "quiz", q: "What is the goal of a game of chess?", options: ["Capture all the opponent's pieces", "Checkmate the opponent's king", "Get a pawn to the other side"], answer: 1, explain: "Capturing pieces helps, but the game is won by checkmating the king." },
      { type: "quiz", q: "Who makes the first move?", options: ["White", "Black", "Whoever wants"], answer: 0, explain: "White always starts." },
    ] },
  { id: "setup", title: "Setting up the board", text: `<p>To play on a real board:</p><ol><li>Turn the board so each player has a <b>light square in the right-hand corner</b> ("light on the right").</li><li>Pawns fill the second row in front of each player.</li><li>In the corners the <b>rooks</b>, next to them the <b>knights</b>, then the <b>bishops</b>.</li><li>The <b>queen goes on her own colour</b>: the white queen on a light square (d1), the black queen on a dark square (d8). The king goes next to her.</li></ol>`,
    ex: [
      { type: "show", fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", msg: "The starting position. Check: light square bottom right (h1), the white queen on d1, a light square." },
      { type: "quiz", q: "Which square must be in the right-hand corner in front of you?", options: ["A light square", "A dark square", "It doesn't matter"], answer: 0, explain: "\"Light on the right.\"" },
      { type: "quiz", q: "Where does the white queen start?", options: ["On the light square d1 (her own colour)", "On the dark square e1"], answer: 0, explain: "The queen goes on her own colour; the king next to her on e1." },
      { type: "quiz", q: "What stands in the corners?", options: ["Rooks", "Knights", "Kings"], answer: 0, explain: "Rooks in the corners, then knights, then bishops." },
    ] },
  { id: "rook", title: "The rook", piece: "r", text: `<p>${HOW.r}</p><p>Tap the rook (or drag it) and the dots show where it can go. Move it to the ★.</p>`,
    ex: [
      { type: "reach", fen: "8/8/7k/8/8/8/8/R5K1 w - - 0 1", targets: ["a8"], msg: "Move the rook to the star." },
      { type: "reach", fen: "k7/8/8/8/3R4/8/8/6K1 w - - 0 1", targets: ["d7", "h4"], par: 3, msg: "Collect both stars, one move at a time." },
      { type: "reach", fen: "6k1/8/8/p3p3/8/8/8/R3K3 w - - 0 1", targets: ["a5", "e5"], par: 2, msg: "Capture the two black pawns: move onto their square." },
    ] },
  { id: "bishop", title: "The bishop", piece: "b", text: `<p>${HOW.b}</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/8/8/8/8/2B3K1 w - - 0 1", targets: ["h6"], msg: "Move the bishop to the star." },
      { type: "reach", fen: "k7/8/8/8/3B4/8/8/6K1 w - - 0 1", targets: ["a7", "h8"], par: 3, msg: "Collect both stars." },
      { type: "quiz", q: "A bishop stands on a dark square. Can it ever reach a light square?", options: ["Yes", "No"], answer: 1, explain: "A bishop moves only diagonally, so it stays on squares of one colour all game." },
    ] },
  { id: "queen", title: "The queen", piece: "q", text: `<p>${HOW.q} She is the strongest piece.</p>`,
    ex: [
      { type: "reach", fen: "1k6/8/8/8/8/8/8/3QK3 w - - 0 1", targets: ["d7", "a4", "h4"], par: 3, msg: "Collect all three stars." },
      { type: "reach", fen: "6k1/1p6/8/8/8/5p2/8/Q5K1 w - - 0 1", targets: ["b7", "f3"], par: 3, msg: "Capture both pawns." },
    ] },
  { id: "king", title: "The king", piece: "k", text: `<p>${HOW.k} If your king is attacked, you must deal with it right away. The king is never actually taken: when it is attacked and can't escape, that's checkmate, and the game is over.</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/8/8/8/8/K7 w - - 0 1", targets: ["c3"], msg: "Walk the king to the star (one square at a time)." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/4K3 w - - 0 1", targets: ["c3", "c6", "f5"], par: 8, msg: "Three stars for the king. Diagonal steps save moves!" },
      { type: "quiz", q: "May your king move to a square that an enemy piece attacks?", options: ["Yes, if it wants to", "No, never"], answer: 1, explain: "A king may never move into an attack. The game won't let you." },
    ] },
  { id: "knight", title: "The knight", piece: "n", text: `<p>${HOW.n} A knight always lands on a square of the other colour.</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/8/8/8/8/1N4K1 w - - 0 1", targets: ["c3"], msg: "Jump to the star." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/1N4K1 w - - 0 1", targets: ["e4"], par: 2, msg: "Now to this star: it takes two jumps." },
      { type: "reach", fen: "7k/8/8/3p4/8/2N5/8/6K1 w - - 0 1", targets: ["d5"], msg: "Capture the pawn. (Hint: from c3, a knight can reach d5 in one jump.)" },
    ] },
  { id: "pawn", title: "The pawn", piece: "p", text: `<p>${HOW.p} When a pawn reaches the last row, it <b>promotes</b>: it becomes a queen (or rook, bishop or knight, your choice).</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/8/8/8/4P3/6K1 w - - 0 1", targets: ["e4"], par: 1, msg: "Move the pawn two squares forward in one move (allowed from its starting square)." },
      { type: "reach", fen: "7k/8/8/8/3p4/4P3/8/6K1 w - - 0 1", targets: ["d4"], msg: "Capture the black pawn: pawns capture diagonally forward." },
      { type: "reach", fen: "8/3P4/7k/8/8/8/8/6K1 w - - 0 1", targets: ["d8"], promo: "q", msg: "Promote the pawn: move it to the last row and choose a queen." },
    ] },
  { id: "stars", title: "Star hunt: plan your route", text: `<p>Now several stars and sometimes several pieces. Every move counts, so <b>plan before you move</b>: which piece gets which star, and in which order?</p><p>The black king just watches, but you may not give it check. Your own king stays home.</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/8/8/8/8/R3K3 w - - 0 1", targets: ["a5", "e5", "e7"], par: 3, msg: "Collect the three stars with the rook." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/1N2K3 w - - 0 1", targets: ["d5", "e7"], par: 3, msg: "Two stars for the knight.", hint: "From b1 the knight reaches c3, then d5. From d5 one more jump reaches e7." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/R1B1K3 w - - 0 1", targets: ["a6", "f4", "c7", "h6"], par: 4, msg: "Rook and bishop: every piece takes the stars it can reach fastest.", hint: "Three stars (h6, f4, c7) are on the bishop's colour: one diagonal leads from each to the next. The rook only needs a6." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/1N1QK3 w - - 0 1", targets: ["f6", "d7", "a4", "g3"], par: 7, msg: "Queen and knight. One star can only be taken by the knight: the queen would give check there.", hint: "A queen on f6 would attack the black king on h8. Send the knight to f6 (b1, d2, e4, f6) and the queen to the others." },
      { type: "reach", fen: "7k/8/8/8/8/8/8/1NB1K3 w - - 0 1", targets: ["d5", "g5", "b7", "a3"], par: 9, msg: "Expert: knight and bishop, four stars. Hard to do in 9!", hint: "The bishop can only reach stars on its own colour. Which stars are for the knight?" },
    ] },
  { id: "notation", title: "Reading moves", text: `<p>Moves are written with the piece letter and the square it goes to: <b>K</b> king, <b>Q</b> queen, <b>R</b> rook, <b>B</b> bishop, <b>N</b> knight (the king already uses K, so the knight gets N). Pawns have no letter: <b>e4</b> is a pawn to e4. A pawn that captures is written with the file it came from: <b>exd5</b> = the pawn from the e-file takes on d5.</p><p><b>x</b> means a capture, <b>+</b> check, <b>#</b> checkmate. <b>O-O</b> and <b>O-O-O</b> are castling (short and long), a special king move you'll learn in "Special moves". A <b>?</b> marks a mistake, <b>!</b> a good move.</p>`,
    ex: [
      { type: "quiz", q: "What does Nf3 mean?", options: ["A knight moves to f3", "A pawn moves to f3", "The king moves to f3"], answer: 0, explain: "N is the knight." },
      { type: "quiz", q: "What does Bxe5+ mean?", options: ["Bishop to e5", "Bishop captures on e5, with check", "Bishop captures on e5, checkmate"], answer: 1, explain: "x = capture, + = check." },
      { type: "quiz", q: "And Qh7#?", options: ["Queen to h7, checkmate", "Queen to h7, check", "Queen to h7, a mistake"], answer: 0, explain: "# means checkmate." },
    ] },
  { id: "values", title: "Capturing and piece values", text: `<p>Pieces are not worth the same. A common guide: <b>pawn 1, knight 3, bishop 3, rook 5, queen 9</b>. The king can't be traded: it decides the game.</p><p>So taking a free piece is good, and giving away a strong piece for a weak one is bad. Before you capture, check whether the piece is defended.</p>`,
    ex: [
      { type: "quiz", q: "Which is worth more?", options: ["A rook (5)", "A knight and a pawn (3 + 1)"], answer: 0, explain: "5 against 4: the rook is worth a bit more." },
      { type: "best", fen: "6k1/5ppp/8/3q4/8/2N5/5PPP/6K1 w - - 0 1", ok: ["Nxd5"], msg: "Black's queen is not protected. Take it!", hint: "The knight on c3 can reach d5." },
      { type: "best", fen: "6k1/5ppp/4p3/3r4/6n1/8/5PPP/3Q2K1 w - - 0 1", ok: ["Qxg4"], msg: "One black piece is free, the other is protected. Take the free one.", hint: "If you take the rook on d5, the pawn on e6 takes your queen back. What about the knight on g4: can anything take back there?" },
    ] },
  { id: "safe", title: "Star hunt: safe squares", text: `<p>Black pieces are on the board now. They don't move, but they guard squares: <b>never land where a black piece can take you</b>. You may take a black piece that nobody protects.</p>`,
    ex: [
      { type: "reach", fen: "7k/8/8/3n4/8/8/8/R3K3 w - - 0 1", targets: ["c5", "e5", "f3"], par: 6, safe: true, msg: "The knight guards eight squares. Collect the stars with the rook without landing on one of them. (You may take the knight if it is free.)" },
      { type: "reach", fen: "7k/8/2p3p1/8/8/8/8/3QK3 w - - 0 1", targets: ["b6", "f4", "a5", "c6"], par: 6, safe: true, msg: "The pawns guard the squares diagonally in front of them. One star is a pawn you can take." },
      { type: "reach", fen: "r6k/8/8/8/8/8/8/1NB1K3 w - - 0 1", targets: ["b6", "d4", "g5", "a8"], par: 8, safe: true, msg: "The rook guards its whole row and column. In the end, take the rook itself." },
    ] },
  { id: "check", title: "Check", text: `<p>When a piece attacks the king, that's <b>check</b>. The player in check must get out of it at once, in one of three ways:</p><ol><li><b>Move</b> the king to a safe square,</li><li><b>Capture</b> the piece that gives check,</li><li><b>Block</b>: put a piece in between.</li></ol>`,
    ex: [
      { type: "best", fen: "4r1k1/8/8/8/8/8/3P1P2/R3K3 w - - 0 1", ok: ["Kd1", "Kf1"], msg: "Your king is in check from the rook on e8. Move the king out of check.", hint: "Squares next to the king that the rook doesn't attack." },
      { type: "best", fen: "6k1/8/8/8/1b6/8/4P3/2BQK3 w - - 0 1", ok: ["Bd2"], bad: { Qd2: "Qd2 blocks the check, but the bishop takes your queen (Bxd2+): you'd give 9 points for 3. Block with a cheaper piece.", Kf2: "Kf2 also gets out of check (a good move!), but this exercise is about blocking. Try a block.", Kf1: "Kf1 also gets out of check, but this exercise is about blocking. Try a block." }, msg: "Check from the bishop on b4! Block it with your cheapest piece.", hint: "The squares between the bishop and your king are c3 and d2. Which of your pieces can go there? Use the one worth least." },
      { type: "best", fen: "4k3/8/8/8/8/8/4q3/4K3 w - - 0 1", ok: ["Kxe2"], msg: "Check from the queen! Capture it with your king: nothing protects it.", hint: "The king can take a piece next to it, if that piece isn't protected." },
    ] },
  { id: "mate", title: "Checkmate", text: `<p><b>Checkmate</b> is check with no way out: the king can't move to safety, the checking piece can't be captured, and the check can't be blocked. Checkmate ends the game.</p><p>Find the checkmate in one move in each position.</p>`,
    ex: [
      { type: "mate", fen: "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", msg: "Checkmate in one move.", hint: "The black king is stuck behind its own pawns. Use the back row." },
      { type: "mate", fen: "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", msg: "Checkmate in one move.", hint: "Your king guards g7 and h7. Where can the queen give check?" },
      { type: "mate", fen: "k7/8/1K6/8/8/8/8/7R w - - 0 1", msg: "Checkmate in one move.", hint: "Your king keeps the black king on the edge." },
      { type: "mate", fen: "6k1/5p1p/6pQ/8/8/8/1B6/6K1 w - - 0 1", msg: "Checkmate in one move.", hint: "Your bishop on b2 points at g7." },
    ] },
  { id: "special", title: "Special moves and draws", text: `<p>Three rules that don't fit the normal moves: castling, en passant, and draws. One at a time.</p>`,
    ex: [
      { type: "best", intro: "<b>Castling</b>: once per game, the king moves two squares toward a rook, and the rook jumps to the other side of the king. Only if neither has moved, the squares between are empty, and the king isn't in check and doesn't cross an attacked square. It puts your king in safety.", fen: "r3k2r/pppq1ppp/2npbn2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R w KQkq - 0 1", ok: ["O-O"], msg: "Castle short: drag the king two squares to the right.", hint: "Move the king from e1 to g1." },
      { type: "best", intro: "<b>En passant</b>: if an enemy pawn moves two squares and lands right next to your pawn, you may take it as if it had moved only one square. Only on the very next move.", fen: "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", ok: ["exd6"], msg: "Black just played d7-d5. Capture en passant.", hint: "Your pawn on e5 takes diagonally onto d6." },
      { type: "mate", intro: "<b>Stalemate</b> is the classic way to throw away a won game: the other side has no legal move but isn't in check. That's a draw!", fen: "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", msg: "Give checkmate in one, and don't stalemate! (Qf7 would be stalemate.)", hint: "Check the king along the back row, where your king covers the escape squares." },
      { type: "quiz", intro: "<b>Draws</b>: a game can also end equal: by stalemate, by the same position three times, by 50 moves without a capture or pawn move, or when nobody has enough pieces left to checkmate.", q: "Black to move: the black king isn't in check, and Black has no legal move. What happens?", options: ["Black loses", "It's a draw (stalemate)", "Black skips a turn"], answer: 1, explain: "Stalemate is a draw. Careful when you're winning: leave the king a square!" },
    ] },
  { id: "tactics", title: "Winning pieces", text: `<p>Most games between beginners are decided by a piece left unprotected. Two simple ways to win one:</p><ol><li><b>Take what is free</b>: a piece nobody protects.</li><li><b>A fork</b>: one move that attacks two things at once. Your opponent can only save one.</li></ol><p>Before every move, look at what you can take, and what your opponent can take after your move.</p>`,
    ex: [
      { type: "best", fen: "4k3/8/8/3n4/8/8/8/3QK3 w - - 0 1", ok: ["Qxd5"], msg: "One black piece is not protected. Take it.", hint: "Your queen looks straight up the d-file." },
      { type: "best", fen: "q3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ok: ["Nc7+"], msg: "Find a knight move that attacks the king and the queen at the same time.", hint: "The knight jumps to a square two steps from both: look at c7." },
      { type: "best", fen: "4k3/8/2n1n3/8/3P4/8/8/4K3 w - - 0 1", ok: ["d5"], msg: "A pawn can fork too. Attack both knights with one pawn move.", hint: "A pawn takes diagonally forward: which square touches c6 and e6?" },
    ] },
  { id: "pins", title: "Pins", text: `<p>A <b>pin</b>: a piece can't move because a more valuable piece stands behind it on the same line. If the piece behind is the <b>king</b>, the pinned piece may not leave that line (your king would be in check); at most it can slide along the line, towards the attacker or even take it.</p><p>Bishops, rooks and queens pin. Pin a piece to the king, then attack it again: it can't run away.</p>`,
    ex: [
      { type: "best", fen: "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", ok: ["Bb5"], msg: "Pin the knight to the king with your bishop.", hint: "Put the bishop on the diagonal that runs through c6 to e8." },
      { type: "best", fen: "4k3/8/8/4n3/8/8/8/R5K1 w - - 0 1", ok: ["Re1"], msg: "Pin the knight with your rook.", hint: "The knight and the king are on the same file." },
    ] },
  { id: "backrank", title: "Back-rank mate", text: `<p>A king behind its own row of pawns has no square to run to. A rook or queen on that back row gives <b>checkmate</b>.</p><p>To protect yourself, give your king an escape square ("luft"): move one of the pawns in front of it one step, when you have a quiet moment.</p>`,
    ex: [
      { type: "mate", fen: "6k1/5ppp/8/8/8/8/8/3R2K1 w - - 0 1", msg: "Checkmate on the back row.", hint: "The black king is boxed in by its own pawns." },
      { type: "mate", fen: "6k1/5ppp/8/8/8/8/1Q6/6K1 w - - 0 1", msg: "Checkmate with the queen.", hint: "Which square on the 8th row can your queen reach?" },
      { type: "best", fen: "3r2k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1", ok: ["Kf1", "h3", "g3", "f3", "h4", "g4", "f4"], msg: "Black threatens Rd1, checkmate. Stop it.", hint: "Give your king an escape square: move a pawn in front of it, or walk the king out." },
    ] },
  { id: "opening", title: "How to start a game", text: `<p>Three habits that make your first moves good:</p><ol><li><b>Take the centre</b> (the four middle squares d4, e4, d5, e5) with a pawn: e4 or d4.</li><li><b>Develop</b>: bring knights and bishops out, towards the centre. Don't move the same piece twice without a reason.</li><li><b>Castle</b> early, so your king is safe.</li></ol><p>And on every move: <b>can my opponent take something of mine?</b> That one question saves most beginner games.</p>`,
    ex: [
      { type: "best", fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", ok: ["e4", "d4"], msg: "Your first move: take the centre with a pawn.", hint: "The pawn in front of your king or queen, two squares." },
      { type: "best", fen: "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1", ok: ["Nf3", "Nc3", "Bc4", "Bb5", "d4"], msg: "Now develop a piece towards the centre.", hint: "A knight or a bishop." },
      { type: "best", fen: "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1", ok: ["O-O"], msg: "Knight and bishop are out. Make your king safe.", hint: "Castle short." },
    ] },
  { id: "kqmate", title: "Mate with king and queen", text: `<p>When only your king and queen are left against a lone king, you can always win. The plan:</p><ol><li><b>Box the king in</b> with your queen, a knight's jump away from it. Each move, make the box smaller.</li><li>When the king is on the edge, <b>bring your own king</b> close (two squares in front of it).</li><li>Then <b>mate</b> with the queen on the edge, protected by your king.</li></ol><p><b>Watch out for stalemate:</b> if the king has no move and is not in check, it's a draw. Before each queen move, check the king still has a square.</p><p>Practise the whole thing in Train → Endgames.</p>`,
    ex: [
      { type: "mate", fen: "6k1/8/6K1/8/8/8/8/1Q6 w - - 0 1", msg: "Your king is close. Checkmate on the back row.", hint: "Your king guards f7, g7 and h7. Check along the 8th row." },
      { type: "mate", fen: "k7/8/1K6/8/8/8/8/3Q4 w - - 0 1", msg: "Checkmate in one move.", hint: "Your king guards a7 and b7." },
      { type: "mate", fen: "7k/8/5K2/6Q1/8/8/8/8 w - - 0 1", msg: "Mate with the queen next to the king, protected by your king.", hint: "g7 is next to the black king, and your king on f6 protects it." },
      { type: "mate", fen: "3k4/8/3K4/8/8/8/8/7Q w - - 0 1", msg: "Checkmate in one move.", hint: "Your king takes c7, d7 and e7 away. Check along the back row." },
    ] },
  { id: "rookmate", title: "Mate with king and rook", text: `<p>A king and a rook can also mate a lone king, always on the edge of the board:</p><ol><li>Use the rook to <b>cut the king off</b>: it can't cross the rook's line.</li><li>Bring your king in front of the other king (one square between them).</li><li>Check with the rook along the edge: mate.</li></ol><p>Practise the whole thing in Train → Endgames.</p>`,
    ex: [
      { type: "mate", fen: "6k1/8/6K1/8/8/8/8/R7 w - - 0 1", msg: "Checkmate in one move.", hint: "Your king covers f7, g7 and h7. Check along the 8th row." },
      { type: "mate", fen: "k7/8/1K6/8/8/8/8/7R w - - 0 1", msg: "Checkmate in one move.", hint: "Your king covers a7 and b7." },
      { type: "mate", fen: "7k/8/7K/8/8/8/8/1R6 w - - 0 1", msg: "Checkmate in one move.", hint: "Your king covers g7 and h7." },
    ] },
];

export const LEVELS = [
  { n: 1, label: "Level 1 · just learning (≈400)", depth: 1, rand: 0.45, margin: 400 },
  { n: 2, label: "Level 2 · beginner (≈600)", depth: 2, rand: 0.28, margin: 250 },
  { n: 3, label: "Level 3 · casual (≈800)", depth: 4, rand: 0.16, margin: 150 },
  { n: 4, label: "Level 4 · club beginner (≈1000)", depth: 6, rand: 0.08, margin: 80 },
  { n: 5, label: "Level 5 · improving (≈1300)", depth: 9, rand: 0.03, margin: 40 },
  { n: 6, label: "Level 6 · club player (≈1600)", depth: 12, rand: 0, margin: 15 },
];

// ---------------------------------------------------------------- mini-games: little material, one clear goal
// goal "queen": first to make a new queen wins (a pawn that promotes ends the game).
// goal "stop": you win when the other side has no pawns left; you lose if one of its pawns promotes.
// Each start position is checked with Stockfish by tools/validate.mjs (expect = the result with best play).
export const MINIGAMES = [
  { id: "run", title: "Run, pawn, run", fen: "7k/8/8/8/P7/8/8/7K w - - 0 1", goal: "queen", expect: "win", solve: 9, text: "Your pawn against a king that's far away. Push it to the end and make a queen before the king catches it." },
  { id: "catch", title: "Catch the pawn", fen: "7k/8/8/p7/8/3K4/8/8 w - - 0 1", goal: "stop", expect: "win", solve: 9, text: "Now you're the king. Stop the black pawn before it becomes a queen: walk your king in front of it, then take it." },
  { id: "escort", title: "King helps the pawn", fen: "3k4/8/3K4/3P4/8/8/8/8 w - - 0 1", goal: "queen", expect: "win", solve: 13, text: "One pawn and your king against the black king. The pawn can't do it alone: use your king to push the black king out of the way." },
  { id: "majority", title: "3 pawns against 2", fen: "6k1/5pp1/8/8/8/8/5PPP/6K1 w - - 0 1", goal: "queen", expect: "win", text: "You have one pawn more. Make a passed pawn (one that no black pawn can stop) and queen it. Bring your king!" },
  { id: "rookpawns", title: "Rook against 3 pawns", fen: "4k3/5ppp/8/8/8/8/8/R3K3 w - - 0 1", goal: "stop", expect: "win", text: "Your rook against three pawns. Win all the pawns without letting one of them queen. Attack them from behind or the side." },
  { id: "knightpawns", title: "Knight against a pawn", fen: "8/8/8/4k3/8/p7/8/2N1K3 w - - 0 1", goal: "stop", expect: "win", solve: 9, text: "A knight is slow over long distances, but it can still stop a pawn: get in front of it in time, then win it." },
  { id: "pawnwar", title: "Pawn war", fen: "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1", goal: "queen", expect: "any", text: "All the pawns and the kings. First to make a queen wins. Make a passed pawn, and don't let the computer get one." },
];

const sanOf = (fen, mv) => { try { return new Chess(fen).move(mv).san; } catch { return null; } };

export function learnView(v, arg, C) {
  const p = C.P(); p.learn ||= {};
  if (arg && arg.lesson) return lessonView(v, arg.lesson, C);
  if (arg && arg.play) return playView(v, C);
  if (arg && arg.mini) return miniView(v, arg.mini, C);
  const done = LESSONS.filter((l) => p.learn[l.id]).length;
  const next = LESSONS.find((l) => !p.learn[l.id]);
  const games = p.learn.games || [];
  v.innerHTML = `<div class="card"><h2>Learn the basics</h2><p>Short lessons on the rules, each with a few exercises on the board. Then play the computer at an easy level. ${done ? `<b>${done} of ${LESSONS.length}</b> lessons done.` : "About 30 minutes in total; do one or two a day."}</p>
      <div class="progress" style="margin:8px 0">${LESSONS.map((l) => `<span class="${p.learn[l.id] ? "done" : ""}"></span>`).join("")}</div>
      ${next ? `<button class="btn" data-lesson="${next.id}">${done ? "Continue" : "Start"}: ${C.esc(next.title)}</button>` : `<p><b>All lessons done!</b> Now play the computer, then load your games to find what to improve.</p>`}</div>
    <div class="card"><h2>Lessons</h2><div class="lessons">${LESSONS.map((l, i) => `<button class="lesson ${p.learn[l.id] ? "done" : ""}" data-lesson="${l.id}"><span class="n">${p.learn[l.id] ? "✓" : i + 1}</span><span>${C.esc(l.title)}<br><span class="small muted">${l.ex.length} exercise${l.ex.length === 1 ? "" : "s"}</span></span></button>`).join("")}</div></div>
    <div class="card"><h2>Play the computer</h2><p class="small">A full game against the computer at an easy level, with a hint button and take-backs. Start at level 1 and go up when you win.</p>
      ${games.length ? `<p class="small muted">Your games: ${games.length} · won ${games.filter((g) => g.res === "win").length} · best level won: ${Math.max(0, ...games.filter((g) => g.res === "win").map((g) => g.level))}</p>` : ""}
      <button class="btn ${next && done < 6 ? "secondary" : ""}" id="playBtn">Play a game</button></div>`;
  const mini = p.learn.mini || {};
  v.insertAdjacentHTML("beforeend", `<div class="card"><h2>Mini-games</h2><p class="small">Little on the board, one clear goal. Learn to plan with a few pieces before the whole army: first to make a queen, or stop the pawns.</p><div class="lessons">${MINIGAMES.map((g, i) => `<button class="lesson ${mini[g.id]?.won ? "done" : ""}" data-mini="${g.id}"><span class="n">${mini[g.id]?.won ? "✓" : i + 1}</span><span>${C.esc(g.title)}<br><span class="small muted">${mini[g.id]?.won ? `won ${mini[g.id].won}×, best level ${mini[g.id].best}` : g.goal === "queen" ? "make a queen first" : "stop the pawns"}</span></span></button>`).join("")}</div></div>`);
  v.querySelectorAll("[data-mini]").forEach((b) => (b.onclick = () => C.go("learn", { mini: b.dataset.mini })));
  v.querySelectorAll("[data-lesson]").forEach((b) => (b.onclick = () => C.go("learn", { lesson: b.dataset.lesson })));
  v.querySelector("#playBtn").onclick = () => C.go("learn", { play: true });
  const any = done || Object.keys(p.learn.at || {}).length || Object.keys(mini).length;
  if (any) {
    v.insertAdjacentHTML("beforeend", `<div class="card"><h2>Start over</h2><p class="small muted">Removes the ticks of all lessons, where you stopped in a lesson, and your mini-game results, so you can do everything again from the start. Your games against the computer and their level are kept.</p><button class="btn danger" id="lreset">Reset lesson progress</button></div>`);
    v.querySelector("#lreset").onclick = () => {
      if (!confirm("Reset all lesson progress and mini-game results? This can't be undone.")) return;
      const keep = { play: p.learn.play, games: p.learn.games };
      p.learn = {}; if (keep.play) p.learn.play = keep.play; if (keep.games) p.learn.games = keep.games;
      C.save(); C.logEvent && C.logEvent("training", "Lesson progress reset"); C.toast && C.toast("Lesson progress reset"); C.go("learn");
    };
  }
}

// what a move is in words, for beginners: "the knight to e4 (Ne4)"
const say = (m) => {
  if (m.san.startsWith("O-O")) return `castling (${m.san})`;
  const where = m.captured ? (m.flags.includes("e") ? `takes the pawn on ${m.to[0]}${m.from[1]} en passant` : `takes the ${PN[m.captured]} on ${m.to}`) : `to ${m.to}`;
  return `the ${PN[m.piece]} ${where}${m.san.replace(/[+#]/g, "") === m.to ? "" : ` (${m.san})`}`;
};
const Cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
// the names under the pieces, for the first lessons
const LEGEND = `<div class="plegend small">${[["k", "K", "king"], ["q", "Q", "queen"], ["r", "R", "rook"], ["b", "B", "bishop"], ["n", "N", "knight"], ["p", "P", "pawn"]].map(([t, u, n]) => `<span><img src="${IMG[u]}" alt="" width="26" height="26">${n}</span>`).join("")}</div>`;

function lessonView(v, id, C) {
  const p = C.P(); const L = LESSONS.find((l) => l.id === id); if (!L) return C.go("learn");
  const at = (p.learn.at ||= {});
  const okKey = L.id + ":ok";
  let k = Math.min(at[L.id] || 0, L.ex.length - 1), ok = k ? at[okKey] || 0 : 0;
  const idx = LESSONS.indexOf(L), nextL = LESSONS[idx + 1];
  // one column, in reading order: the lesson text, the task, the board, then right under it feedback and buttons
  subPage(L.title, () => C.go("learn"));
  v.innerHTML = `<div class="learnone">
    <div class="tstrip"><span class="muted">Lesson ${idx + 1} of ${LESSONS.length}</span><span class="pill" id="lxn"></span></div>
    ${(() => { const d = document.createElement("div"); d.innerHTML = L.text; const out = [d.firstElementChild]; if (/:\s*$/.test(out[0]?.textContent || "") && d.children[1]) out.push(d.children[1]); const more = [...d.children].filter((x) => !out.includes(x));
      // the king keeps it short: two sentences, the rest behind "Tell me more"
      if (out.length === 1 && out[0] && out[0].textContent.length > 120) { const s = out[0].innerHTML.split(/(?<=\.) (?=[A-Z])/), a = s.slice(0, 2).join(" "), b = s.slice(2).join(" "); if (b && (a.match(/<b>/g) || []).length === (a.match(/<\/b>/g) || []).length) { const r = document.createElement("p"); r.innerHTML = b; out[0].innerHTML = a; more.unshift(r); } } return kingSays(out.map((x) => x.outerHTML).join("") + (more.length ? `<details class="more"><summary>Tell me more</summary>${more.map((x) => x.outerHTML).join("")}</details>` : ""), "happy"); })()}
    <div id="lmsg" class="ltask"></div><div id="lb"></div>
    <div id="lfb"></div><div class="row" style="gap:8px;margin-top:8px" id="lbtns"></div>
    <div class="row" style="gap:8px;margin-top:14px"><button class="btn secondary small" id="lback">All lessons</button></div></div>`;
  v.querySelector("#lback").onclick = () => C.go("learn");
  const bEl = v.querySelector("#lb");
  let brd = null;
  const fb = (cls, html) => { const el = v.querySelector("#lfb"); el.innerHTML = html ? `<div class="feedback ${cls}" style="margin-top:8px">${html}</div>` : ""; if (html) setTimeout(() => { const r = el.getBoundingClientRect(); if (r.bottom > innerHeight - 80 || r.top < 0) el.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, 30); };
  const btns = (html) => (v.querySelector("#lbtns").innerHTML = html);
  const top = () => { const el = v.querySelector(".tstrip"); if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: "start" }); };
  const finish = () => {
    p.learn[L.id] = true; delete at[L.id]; delete at[okKey]; delete at[L.id + ":counted"]; C.save(); C.logEvent && C.logEvent("training", `Lesson done: ${L.title}`);
    bEl.innerHTML = ""; v.querySelector("#lxn").textContent = "Done";
    v.querySelector("#lmsg").innerHTML = `<b>Lesson done!</b> ${Math.min(ok, L.ex.filter((x) => x.type !== "show").length)} of ${L.ex.filter((x) => x.type !== "show").length} exercises right first time${L.ex.some((x) => x.type === "show") ? " (the demonstration doesn't count)" : ""}.`;
    fb("ok", nextL ? `Next: <b>${C.esc(nextL.title)}</b>.` : "That was the last lesson. Time to play a game!");
    btns(nextL ? `<button class="btn" id="lnext">Next lesson</button><button class="btn secondary" id="lagain">Do it again</button>` : `<button class="btn" id="lplay">Play the computer</button>`);
    if (nextL) { v.querySelector("#lnext").onclick = () => C.go("learn", { lesson: nextL.id }); v.querySelector("#lagain").onclick = () => { at[L.id] = 0; C.go("learn", { lesson: L.id }); }; }
    else v.querySelector("#lplay").onclick = () => C.go("learn", { play: true });
    top();
  };
  // exercises already scored (kept with the lesson position, so a reload in between can't count one twice)
  const cKey = L.id + ":counted";
  const counted = new Set(k ? at[cKey] || [] : []);
  const show = () => {
    if (k >= L.ex.length) return finish();
    at[L.id] = k; at[okKey] = ok; at[cKey] = [...counted]; C.save();
    setTimeout(() => (bEl.firstChild || v.querySelector("#lmsg")).scrollIntoView({ block: "nearest" }), 30);
    const E = L.ex[k]; let first = true;
    if (k > 0) { const lt = v.querySelector(".kingsays"); if (lt) lt.hidden = !(false); }
    v.querySelector("#lxn").textContent = `Exercise ${k + 1} of ${L.ex.length}`;
    fb("", ""); btns(""); top();
    const intro = E.intro ? `<div class="small" style="margin-bottom:6px">${E.intro}</div>` : "";
    const advance = () => {
      if (first && E.type !== "show" && !counted.has(k)) ok++;
      counted.add(k); const me = k; k++;
      btns(`<button class="btn" id="lgo">${k >= L.ex.length ? "Finish" : "Next exercise"}</button><button class="btn secondary" id="lretry">Try this exercise again</button>`);
      v.querySelector("#lgo").onclick = show;
      v.querySelector("#lretry").onclick = () => { k = me; show(); };
    };
    const miss = () => { first = false; };
    if (E.type === "quiz") {
      bEl.innerHTML = ""; brd = null;
      v.querySelector("#lmsg").innerHTML = `${intro}<b>${C.esc(E.q)}</b>`;
      btns(E.options.map((o, i) => `<button class="btn secondary" data-opt="${i}">${C.esc(o)}</button>`).join(""));
      v.querySelectorAll("[data-opt]").forEach((b) => (b.onclick = () => {
        if (+b.dataset.opt === E.answer) { fb("ok", `Right! ${C.esc(E.explain)}`); advance(); }
        else { miss(); fb("bad", `Not quite. ${E.hint ? C.esc(E.hint) : "The answer is in the lesson text above"}. Try again.`); b.disabled = true; { const lt = v.querySelector(".kingsays"); if (lt) { lt.hidden = !!E.hint; const m = lt.querySelector("details"); if (m) m.open = !E.hint; } } }
      }));
      return;
    }
    bEl.innerHTML = ""; const el = document.createElement("div"); bEl.appendChild(el);
    brd = new Board(el, { orientation: "w" });
    let left = (E.targets || []).slice(), nMv = 0;
    const reset = () => { left = (E.targets || []).slice(); nMv = 0; brd.setFen(E.fen); brd.setMarks(Object.fromEntries(left.map((s) => [s, "star"]))); brd.locked = false; fb("", ""); };
    reset();
    v.querySelector("#lmsg").innerHTML = `${intro}<b>${C.esc(E.msg)}</b>${E.par && E.targets.length > 1 ? `<br><span class="small muted">Target: all stars in ${E.par} moves. Plan your route first.</span>` : ""}`;
    if (idx <= 1 || L.piece) v.querySelector("#lmsg").insertAdjacentHTML("beforeend", LEGEND);
    if (E.type === "show") { brd.locked = true; btns(`<button class="btn" id="lgot">Got it</button>`); v.querySelector("#lgot").onclick = () => { k++; show(); }; return; }
    const helpBtns = () => btns(`${E.hint ? `<button class="btn secondary small" id="lhint">Hint</button>` : ""}<button class="btn secondary small" id="lreset">Start this exercise again</button>`);
    helpBtns();
    const bindHelp = () => { const h = v.querySelector("#lhint"); if (h) h.onclick = () => { miss(); fb("info", C.esc(E.hint)); }; const r = v.querySelector("#lreset"); if (r) r.onclick = () => { miss(); reset(); }; };
    bindHelp();
    brd.onIllegal = (from, to, pc) => {
      if (pc.color === "w") miss();
      if (pc.color !== "w") return fb("info", "That's a black piece: you play White here.");
      const why = whyIllegal(brd.chess, from, to, pc); if (why) return fb("info", why);
      if (brd.chess.inCheck()) return fb("info", "Your king is in check! First get out of check: move the king, capture the piece that gives check, or block it.");
      fb("info", `The ${PN[pc.type]} can't go there. ${HOW[pc.type]}`);
    };
    brd.onMove = (m, before) => {
      if (E.type === "reach" && E.par && E.targets.length > 1 && m.piece === "k" && L.id !== "king") { brd.setFen(before); brd.setMarks(Object.fromEntries(left.map((x) => [x, "star"]))); return fb("info", "Your king stays home in this exercise: use the other pieces."); }
      if (E.type === "reach" && E.safe) {
        const t = new Chess(before); t.move(m); const parts = t.fen().split(" "); parts[1] = "w"; let att = false;
        try { att = new Chess(parts.join(" ")).isAttacked(m.to, "b"); } catch {}
        if (att) { miss(); brd.setFen(before); brd.setMarks(Object.fromEntries(left.map((x) => [x, "star"]))); return fb("bad", `Careful: on ${m.to} a black piece could take your ${PN[m.piece]}. Only land on safe squares. (The move doesn't count; try another one.)`); }
      }
      if (E.type === "reach") {
        // giving check is not allowed: the black king would have to answer, and these exercises have no black moves
        if (E.promo && m.promotion && m.promotion !== E.promo) { brd.setFen(before); brd.setMarks(Object.fromEntries(left.map((x) => [x, "star"]))); return fb("info", `That made a ${PN[m.promotion]}. The task asks for a queen, the strongest piece: try again and pick the queen.`); }
        { const t = new Chess(before); t.move(m); if (t.inCheck()) { brd.setFen(before); brd.setMarks(Object.fromEntries(left.map((x) => [x, "star"]))); return fb("info", `${C.esc(m.san)} would give check to the black king. In these exercises you may not: find another route. (The move doesn't count.)`); } }
        if (!left.includes(m.to)) nMv++;
        if (!left.includes(m.to)) fb("info", E.targets.length > 1 || /two|jumps|walk/i.test(E.msg) || m.piece === "k" ? `${m.captured ? Cap(say(m).replace(/^the /, "your ")) : `You moved ${say(m)}`}. Keep going.` : `${m.captured ? Cap(say(m).replace(/^the /, "your ")) : `You moved ${say(m)}`}: a legal move, but not to the star. Keep going from here, or start again.`);
        else { left = left.filter((s) => s !== m.to); nMv++; const over = E.par && !left.length && nMv > E.par; if (over) miss();
          const what = E.targets.length > 1 ? "all stars" : "the star", mvs = (n) => `${n} move${n === 1 ? "" : "s"}`;
          const rate = !E.par ? "★ Well done!" : nMv <= E.par ? `★★★ Perfect: ${what} in ${mvs(nMv)}, the shortest way!` : nMv <= E.par + 2 ? `★★ ${what[0].toUpperCase() + what.slice(1)} in ${mvs(nMv)}. The shortest way takes ${E.par}: can you find it? (Try this exercise again.)` : `★ ${what[0].toUpperCase() + what.slice(1)} in ${mvs(nMv)}. It can be done in ${E.par}: plan the route before you move.`;
          fb("ok", left.length ? `★ Got it! ${left.length} to go${E.par ? ` · move ${nMv}, target ${E.par}` : ""}.` : rate); }
        // you keep the move: White to move again (the black pieces stand still in these exercises)
        const parts = brd.fen().split(" "); parts[1] = "w"; parts[3] = "-";
        let okFen = true; try { new Chess(parts.join(" ")); } catch { okFen = false; }
        if (!okFen) { brd.setFen(before); brd.setMarks(Object.fromEntries(left.map((x) => [x, "star"]))); nMv--; if (m.to && E.targets.includes(m.to) && !left.includes(m.to)) left.push(m.to); return fb("info", `That would give check to the black king. In these exercises you may not: find another route. (The move doesn't count.)`); }
        brd.setFen(parts.join(" "), { last: [m.from, m.to] });
        brd.setMarks(Object.fromEntries(left.map((s) => [s, "star"])));
        // stuck: a pawn that went past its target can't come back
        // stuck: pawns never go back, so a star behind (or too far to the side of) every pawn can't be reached anymore
        const wp = brd.chess.board().flat().filter((x) => x && x.color === "w" && x.type !== "k");
        const canReach = (t) => wp.some((x) => x.type !== "p" || (+t[1] > +x.square[1] && Math.abs(t.charCodeAt(0) - x.square.charCodeAt(0)) <= +t[1] - +x.square[1]));
        if (left.length && m.piece === "p" && !left.every(canReach)) { fb("bad", "Your pawn can't reach the star anymore: pawns never go back. Start this exercise again."); btns(`<button class="btn" id="lreset">Start this exercise again</button>`); bindHelp(); }
        if (!left.length) { brd.locked = true; advance(); }
        return;
      }
      if (E.type === "mate") {
        if (brd.chess.isCheckmate()) { fb("ok", `Checkmate! You played ${say(m)}: the king is attacked and has no way out.`); brd.locked = true; advance(); return; }
        miss(); const chk = brd.chess.inCheck();
        // where can the king go? say it, so the next try is a real try
        const esc2 = chk ? brd.chess.moves({ verbose: true }) : [];
        const kEsc = esc2.filter((x) => x.piece === "k").map((x) => x.to), capChk = esc2.find((x) => x.captured && x.to === m.to), blk = esc2.find((x) => x.piece !== "k" && !x.captured);
        if (!chk && brd.chess.isStalemate()) fb("bad", `Careful: that's <b>stalemate</b>. The king isn't in check but has no legal move, so the game is a draw. Try again: give check.`);
        else fb("bad", chk ? `${C.esc(m.san)} is check, but not mate: ${kEsc.length ? (() => { const kc = esc2.filter((x) => x.piece === "k" && x.captured && x.to === m.to); const run = kEsc.filter((t) => t !== m.to); return kc.length ? `the king can take your ${PN[m.piece]} on ${m.to} (nothing protects it)${run.length ? `, or escape to ${run.join(" or ")}` : ""}` : `the king can escape to ${kEsc.join(" or ")}`; })() : capChk ? `your piece can be taken (${capChk.san})` : blk ? `the check can be blocked (${blk.san})` : "there's a way out"}. Try again.` : `${C.esc(Cap(say(m)))} is not check. Checkmate always starts with a check. Try again.`);
        setTimeout(() => brd.setFen(E.fen), 1200); return;
      }
      if (E.type === "best") {
        const okList = E.ok.map((x) => sanOf(E.fen, x) || x);
        if (okList.includes(m.san)) { fb("ok", `Yes! ${C.esc(Cap(say(m)))}.`); brd.locked = true; advance(); return; }
        miss();
        if (E.bad && E.bad[m.san]) { brd.setFen(E.fen); fb("bad", C.esc(E.bad[m.san]) + " Try again."); return; }
        // why it's wrong, when we can tell: the piece you took was protected, or your piece can now be taken
        const back = brd.chess.moves({ verbose: true }).find((x) => x.to === m.to && x.captured);
        const VAL = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 99 };
        const why = m.captured && back ? ` That ${PN[m.captured]} was protected: ${back.san} takes your ${PN[m.piece]} back${VAL[m.piece] > VAL[m.captured] ? `, and your ${PN[m.piece]} is worth more` : ""}.` : back && (() => { const t = new Chess(brd.chess.fen()); t.move(back); const re = t.moves({ verbose: true }).some((y) => y.to === m.to && y.captured); return !re || VAL[back.piece] < VAL[m.piece]; })() ? ` After it, your ${PN[m.piece]} can be taken (${back.san}) and you lose material.` : "";
        fb("bad", `You played ${C.esc(say(m))}. That's not it here.${C.esc(why)}${!why && E.hint ? ` Hint: ${C.esc(E.hint)}` : ""} Try again.`);
        setTimeout(() => brd.setFen(E.fen), 1600);
      }
    };
  };
  show();
}

// ------------------------------------------------------------------ play the computer
function miniView(v, id, C) {
  const p = C.P(); const G = MINIGAMES.find((g) => g.id === id); if (!G) return C.go("learn");
  const rec = ((p.learn.mini ||= {})[G.id] ||= { won: 0, played: 0, best: 0, level: 1 });
  const idx = MINIGAMES.indexOf(G), nextG = MINIGAMES[idx + 1];
  v.innerHTML = `<div class="learnone">
    <div class="tstrip"><span class="tsl"><b>Mini-game: ${C.esc(G.title)}</b></span><span class="tsr"><span class="pill" id="mst"></span></span></div>
    <p class="ltask"><b>${C.esc(G.text)}</b><br><span class="small muted">${G.goal === "queen" ? "Goal: make a queen first. If the computer queens first, you lose." : "Goal: win every black pawn. If one of them becomes a queen, you lose."}</span></p>
    <div id="mb"></div><div id="mfb"></div>
    <div class="row" style="gap:8px;margin-top:8px"><label class="small">Computer <select id="mlv">${LEVELS.map((l) => `<option value="${l.n}" ${l.n === rec.level ? "selected" : ""}>${C.esc(l.label)}</option>`).join("")}</select></label>
      <button class="btn secondary small" id="mre">Start again</button><button class="btn secondary small" id="mhint">Hint</button><button class="btn secondary small" id="mback">All mini-games</button></div></div>`;
  const brd = new Board(v.querySelector("#mb"), { orientation: "w" });
  const eng = C.engine();
  let over = false, gen = 0;
  const fb = (cls, h) => (v.querySelector("#mfb").innerHTML = h ? `<div class="feedback ${cls}" style="margin-top:8px">${h}</div>` : "");
  const st = (t) => (v.querySelector("#mst").textContent = t);
  const pawns = (c, col) => c.board().flat().filter((q) => q && q.color === col && q.type === "p").length;
  const pieces = (c, col) => c.board().flat().filter((q) => q && q.color === col && q.type !== "k").length;
  const end = (res, msg) => {
    over = true; brd.locked = true; st(res === "win" ? "Game over: you won" : res === "loss" ? "Game over: you lost" : "Game over: draw"); rec.played++; if (res === "win") { rec.won++; rec.best = Math.max(rec.best, rec.level); } C.save();
    C.logEvent && C.logEvent("training", `Mini-game ${G.title} (level ${rec.level}): ${res}`);
    fb(res === "win" ? "ok" : res === "loss" ? "bad" : "info", `${msg}<div class="row" style="gap:8px;margin-top:8px"><button class="btn small" id="magain">Play again</button>${res === "win" && rec.level < LEVELS.length ? `<button class="btn small secondary" id="mup">Play again, computer one level stronger</button>` : ""}${nextG ? `<button class="btn small secondary" id="mnext">Next: ${C.esc(nextG.title)}</button>` : ""}</div>`);
    v.querySelector("#magain").onclick = start;
    const u = v.querySelector("#mup"); if (u) u.onclick = () => { rec.level++; C.save(); v.querySelector("#mlv").value = rec.level; start(); };
    const n = v.querySelector("#mnext"); if (n) n.onclick = () => C.go("learn", { mini: nextG.id });
  };
  // the rules of the mini-game, checked after every move
  const check = (m) => {
    const c = brd.chess;
    if (m && m.promotion) { const mine = m.color === "w"; if (G.goal === "queen" || !mine) { end(mine ? "win" : "loss", mine ? "A new queen: you win! 🎉" : `The computer made a queen with ${C.esc(m.san)}. ${G.goal === "queen" ? "It got there first." : "A pawn got through."}`); return true; } }
    if (G.goal === "stop" && pawns(c, "b") === 0 && pieces(c, "b") === 0) { end("win", "All the black pawns are gone: you win! 🎉"); return true; }
    if (G.goal === "queen" && pieces(c, "w") === 0 && pieces(c, "b") > 0) { end("loss", "You have no pawns left, the computer still has some: you lose this one."); return true; }
    if (G.goal === "queen" && pieces(c, "w") === 0 && pieces(c, "b") === 0) { end("draw", "No pawns left on either side: a draw."); return true; }
    if (c.isCheckmate()) { const youWon = c.turn() === "b"; end(youWon ? "win" : "loss", youWon ? "Checkmate: you win!" : "Checkmate: the computer wins."); return true; }
    if (c.isDraw() || c.isStalemate()) { end("draw", c.isStalemate() ? "Stalemate: the side to move has no move but isn't in check. A draw." : c.isThreefoldRepetition() ? "A draw: the same position came up three times (repetition). To win, make progress instead of moving back and forth." : c.isInsufficientMaterial() ? "A draw: neither side has enough left to win." : "A draw."); return true; }
    return false;
  };
  const pick = async () => {
    const my = ++gen; brd.locked = true; st("The computer is thinking…");
    const c = brd.chess, fen = c.fen(), lv = LEVELS.find((x) => x.n === rec.level) || LEVELS[0];
    const legal = c.moves({ verbose: true }); let mv = null;
    await new Promise((r) => setTimeout(r, 300));
    // a promotion that is on the board is always taken (that's the point of the game)
    const prom = legal.find((x) => x.promotion === "q");
    if (prom) mv = prom;
    else if (Math.random() < lv.rand) mv = legal[Math.floor(Math.random() * legal.length)];
    else {
      try { const lines = await eng.analyse(fen, { depth: lv.depth + 2, multipv: 5, tag: "mini" }); const best = lineToCp(lines[0]);
        const okl = lines.filter((l) => l && l.pv && l.pv[0] && best - lineToCp(l) <= lv.margin);
        // the mini-game goal is a pawn race, not normal chess: among the good lines, prefer pushing a pawn that is safe,
        // then bringing the king closer to its own pawns (normal chess evaluation sees "0.00 either way" and wanders off)
        const me = c.turn(), them = me === "w" ? "b" : "w";
        const myPawns = c.board().flat().filter((x) => x && x.color === me && x.type === "p").map((x) => x.square);
        const d = (a, b2) => Math.max(Math.abs(a.charCodeAt(0) - b2.charCodeAt(0)), Math.abs(+a[1] - +b2[1]));
        const goalScore = (u) => { const t = new Chess(fen); const m = t.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || "q" }); if (!m) return -99;
          if (m.piece === "p") return t.isAttacked(m.to, them) && !t.isAttacked(m.to, me) ? -5 : 3;
          if (m.piece === "k" && myPawns.length) return Math.min(...myPawns.map((q) => d(m.from, q))) - Math.min(...myPawns.map((q) => d(m.to, q)));
          return 0; };
        const ranked = okl.map((l) => ({ l, s: goalScore(l.pv[0]) })).sort((a, b) => b.s - a.s);
        const topS = ranked.length ? ranked[0].s : 0;
        const pool = ranked.filter((x) => x.s >= topS - 0.5).map((x) => x.l);
        const ch = pool[Math.floor(Math.random() * pool.length)] || lines[0];
        mv = { from: ch.pv[0].slice(0, 2), to: ch.pv[0].slice(2, 4), promotion: ch.pv[0][4] }; } catch { mv = legal[Math.floor(Math.random() * legal.length)]; }
    }
    if (my !== gen || over) return;
    const r = brd.play({ from: mv.from, to: mv.to, promotion: mv.promotion || "q" });
    if (r && !check(r)) { brd.locked = false; st("Your move"); fb("info", r.captured ? `The computer took your ${PN[r.captured]} with ${C.esc(r.san)}.` : `The computer played ${C.esc(say(r))}.`); }
  };
  brd.onMove = (m) => { fb("", ""); brd.setArrows([]); if (!check(m)) pick(); };
  brd.onIllegal = (from, to, pc) => { if (pc.color !== "w") return; const why = whyIllegal(brd.chess, from, to, pc); fb("info", why || `The ${PN[pc.type]} can't go there. ${HOW[pc.type]}`); };
  const start = () => { gen++; over = false; brd.setFen(G.fen); brd.setArrows([]); brd.locked = false; fb("", ""); st("Your move"); };
  v.querySelector("#mlv").onchange = (e) => { rec.level = +e.target.value; C.save(); start(); };
  v.querySelector("#mre").onclick = start;
  v.querySelector("#mback").onclick = () => C.go("learn");
  // exact search under the mini-game's own rules (a promotion ends the game; in "stop" games all black pawns gone wins):
  // the hint must win the mini-game, not normal chess (in normal chess Nb3 "covers a1"; here …a1 already wins)
  const miniVal = (c, mv) => { // +1 White wins, -1 loses, 0 draw, null = game goes on
    if (mv && mv.promotion) { if (mv.color === "b") return -1; if (G.goal === "queen") return 1; }   // as check(): your promotion ends only a "queen" game
    if (G.goal === "stop" && pawns(c, "b") === 0 && pieces(c, "b") === 0) return 1;
    if (G.goal === "queen" && pieces(c, "w") === 0) return pieces(c, "b") > 0 ? -1 : 0;
    if (c.isCheckmate()) return c.turn() === "b" ? 1 : -1;
    if (c.isStalemate() || c.isInsufficientMaterial()) return 0;
    return null; };
  const solve = (fen0, maxPly, until) => {
    const TT = new Map(); let out = false, nodes = 0; const c = new Chess(fen0);
    const ab = (d, a, b) => {
      if ((++nodes & 255) === 0 && Date.now() > until) out = true;
      if (out) return 0;
      const key = c.hash(), hit = TT.get(key);
      if (hit && (hit.d >= d || hit.v !== 0)) return hit.v;        // a win or loss found is final; a 0 only for that depth
      if (d === 0) return 0;
      const white = c.turn() === "w"; let best = white ? -2 : 2;
      const ms = c.moves({ verbose: true }).sort((x, y) => (!!y.promotion - !!x.promotion) || (!!y.captured - !!x.captured));
      for (const m of ms) {
        const mv = c.move(m); const z = miniVal(c, mv); const v = z !== null ? z : ab(d - 1, a, b); c.undo();
        if (white) { if (v > best) best = v; if (best > a) a = best; } else { if (v < best) best = v; if (best < b) b = best; }
        if (a >= b || out) break;
      }
      if (best === 2 || best === -2) best = 0;
      if (!out) TT.set(key, { v: best, d }); return best; };
    let res = null;
    for (let d = 1; d <= maxPly; d += 2) {
      const wins = [], safe = [];
      for (const m of c.moves({ verbose: true })) { const mv = c.move(m); const z = miniVal(c, mv); const v = z !== null ? z : ab(d - 1, -2, 2); c.undo(); if (out) return res; if (v === 1) wins.push(m); if (v >= 0) safe.push(m); }
      wins.sort((x, y) => (y.promotion === "q") - (x.promotion === "q"));
      res = { wins, safe, depth: d }; if (wins.length) return res;
    }
    return res; };
  v.querySelector("#mhint").onclick = async () => {
    if (over) return; fb("info", "Thinking…");
    try { const fen0 = brd.chess.fen();
      const r = solve(fen0, 13, Date.now() + 2500);
      if (r && r.wins.length) { const m = r.wins[0]; brd.setArrows([{ from: m.from, to: m.to }]); fb("info", `Try <b>${C.esc(m.san)}</b> (the green arrow): with best play it wins this mini-game${r.depth > 1 ? ` in ${Math.ceil(r.depth / 2)} moves` : ""}.`); return; }
      const [l0] = await eng.analyse(fen0, { depth: 14, movetime: 800, multipv: 5, tag: "hint" }).then((ls) => [ls.find((x) => x && x.pv && (!r || !r.safe.length || r.safe.some((m) => m.from + m.to === x.pv[0].slice(0, 4)))) || ls[0]]);
      const l = l0; const san = sanOf(fen0, { from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4), promotion: l.pv[0][4] });
      brd.setArrows([{ from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4) }]); fb("info", `Try <b>${C.esc(san)}</b> (the green arrow)${hintWhy(fen0, l.pv)}.`); } catch { fb("info", "No hint available right now."); }
  };
  start();
}

function playView(v, C) {
  const p = C.P(); p.learn ||= {};
  // first game: start at about your own level (a 1100 player shouldn't start against a ≈400 computer)
  const startLevel = (() => { const r = +p.rating || (p.level === "new" ? 400 : p.level === "rules" ? 600 : 900); const els = [400, 600, 800, 1000, 1300, 1600]; let n = 1; els.forEach((e, i) => { if (r >= e + 50) n = i + 1; }); return Math.min(n, 6); })();
  const st = (p.learn.play ||= { level: startLevel, color: "w" });
  // two wins at a level: the next game is one level up
  let upMsg = "";
  if (!(st.moves && st.moves.length) && st.level < LEVELS.length) { const w = (p.learn.games || []).filter((x) => x.level === st.level && x.res === "win").length; if (w >= 2) { st.level++; C.save(); upMsg = `Two wins at level ${st.level - 1}: you're now playing level ${st.level}. (You can change it below.)`; } }
  v.innerHTML = `<div class="two"><div><div class="tstrip"><span class="tsl"><b id="pst">Your move</b></span><span class="tsr"><span class="pill" id="plv"></span></span></div><div id="gb"></div>
      <div class="row" style="gap:8px;margin-top:8px"><button class="btn secondary" id="gundo">↶ Take back</button><button class="btn secondary" id="ghint">Hint</button><button class="btn secondary" id="gnew">New game</button></div><div id="gfb" style="margin-top:8px"></div></div>
    <div><div class="card"><h2>Play the computer</h2>
      <label class="f">Level<select id="glevel">${LEVELS.map((L) => `<option value="${L.n}" ${L.n === st.level ? "selected" : ""}>${L.label}</option>`).join("")}</select></label>
      <label class="f">You play<select id="gcol"><option value="w" ${st.color === "w" ? "selected" : ""}>White (you start)</option><option value="b" ${st.color === "b" ? "selected" : ""}>Black</option></select></label>
      <p class="small muted">Changing the level or colour starts a new game. Before every move ask: <b>what does my opponent attack, and can they take something of mine after my move?</b></p>
      <div class="small" id="gmoves"></div></div>
      <button class="btn secondary" id="gback">Back to the lessons</button></div></div>`;
  const L = () => LEVELS.find((x) => x.n === st.level) || LEVELS[0];
  v.querySelector("#plv").textContent = L().label.split(" · ")[0];
  const brd = new Board(v.querySelector("#gb"), { orientation: st.color });
  const eng = C.engine();
  let over = false, thinking = false, gen = 0;
  const fb = (cls, h) => (v.querySelector("#gfb").innerHTML = h ? `<div class="feedback ${cls}">${h}</div>` : "");
  // the game survives a reload (phones reload tabs when you switch apps)
  const keep = () => { st.moves = over ? [] : brd.chess.history(); C.save(); };
  const status = () => {
    const c = brd.chess; keep(); v.querySelector("#gmoves").textContent = c.history().length ? c.history().map((m, i) => (i % 2 ? m : `${i / 2 + 1}. ${m}`)).join(" ") : "";
    if (c.isCheckmate()) { const youWon = c.turn() !== st.color; end(youWon ? "win" : "loss", youWon ? "Checkmate: you win! 🎉" : "Checkmate: the computer wins. Look at the last moves: what did you miss?"); return true; }
    if (c.isDraw() || c.isStalemate()) { end("draw", c.isStalemate() ? "Stalemate: it's a draw (the side to move has no legal move but isn't in check)." : "Draw."); return true; }
    v.querySelector("#pst").textContent = c.turn() === st.color ? (c.inCheck() ? "Your move: you're in check!" : "Your move") : "The computer is thinking…";
    return false;
  };
  const end = (res, msg) => {
    over = true; st.moves = []; brd.locked = true; v.querySelector("#pst").textContent = "Game over";
    const winsHere = (p.learn.games || []).filter((x) => x.level === st.level && x.res === "win" && !(st.gid && x.gid === st.gid)).length + (res === "win" ? 1 : 0);
    const upOk = res === "win" && st.level < LEVELS.length;
    fb(res === "win" ? "ok" : res === "loss" ? "bad" : "info", `${msg}${upOk ? `<div class="small" style="margin-top:4px">${winsHere >= 2 ? `That's ${winsHere} wins at this level: time to go one up.` : "One win at this level. Win once more, then go one level up (or try it now)."}</div>` : ""}<div class="row" style="gap:8px;margin-top:8px">${upOk ? `<button class="btn small ${winsHere >= 2 ? "" : "secondary"}" id="gup">Try level ${st.level + 1}</button>` : ""}${!(upOk && winsHere >= 2) ? `<button class="btn small" id="gagain">Play again</button>` : ""}<button class="btn secondary small" id="grev">Look at my mistakes</button></div>`);
    const ag = v.querySelector("#gagain"); if (ag) ag.onclick = () => start(false);
    const rv = v.querySelector("#grev"); if (rv && C.analysePgn) rv.onclick = () => {
      const c = brd.chess, d = C.today().replace(/-/g, ".");
      const H = { Event: "Game vs computer", Site: "computer-" + Date.now(), Date: d, White: st.color === "w" ? p.name : `Computer level ${st.level}`, Black: st.color === "b" ? p.name : `Computer level ${st.level}`, Result: c.isCheckmate() ? (c.turn() === "w" ? "0-1" : "1-0") : "1/2-1/2" };
      const g = new Chess(); for (const mv of c.history()) g.move(mv); for (const [k2, x] of Object.entries(H)) g.setHeader(k2, x);
      const pgn = g.pgn();
      C.analysePgn(pgn, p.name);
    };
    // one result per game: taking back after the end and finishing again replaces it (no farming the level-up)
    { const gs = (p.learn.games ||= []), rec2 = { level: st.level, res, date: C.today(), moves: brd.chess.history().length, gid: st.gid }, k2 = gs.findIndex((x) => st.gid && x.gid === st.gid);
      if (k2 >= 0) gs[k2] = rec2; else gs.push(rec2); } C.save();
    C.logEvent && C.logEvent("training", `Game vs computer level ${st.level}: ${res}`);
    const up = v.querySelector("#gup"); if (up) up.onclick = () => { st.level++; st.stay = false; C.save(); C.go("learn", { play: true }); };
  };
  const pick = async () => {
    const my = ++gen; thinking = true; brd.locked = true; status();
    const c = brd.chess, fen = c.fen(), lv = L();
    const legal = c.moves({ verbose: true });
    let mv = null;
    await new Promise((r) => setTimeout(r, 350));
    // the "human" random move: from level 3 on it doesn't simply give away material (a ≈1000 player rarely hangs the queen)
    if (Math.random() < lv.rand) { const pool = lv.n >= 3 ? legal.filter((x) => !givesMaterial(fen, x.from + x.to + (x.promotion || ""))) : legal; const src = pool.length ? pool : legal; mv = src[Math.floor(Math.random() * src.length)]; }
    else {
      try {
        const lines = await eng.analyse(fen, { depth: lv.depth, multipv: 4, tag: "play" });
        const best = lineToCp(lines[0]);
        const ok = lines.filter((l) => l && l.pv && l.pv[0] && best - lineToCp(l) <= lv.margin);
        const ch = ok[Math.floor(Math.random() * ok.length)] || lines[0];
        mv = { from: ch.pv[0].slice(0, 2), to: ch.pv[0].slice(2, 4), promotion: ch.pv[0][4] };
      } catch { mv = legal[Math.floor(Math.random() * legal.length)]; }
    }
    if (my !== gen || over) return;
    const r = brd.play({ from: mv.from, to: mv.to, promotion: mv.promotion || "q" });
    thinking = false; if (!status()) brd.locked = false;
    if (r && !over) fb("info", r.captured ? `The computer took your ${PN[r.captured]} with ${C.esc(r.san)}.` : `The computer played ${C.esc(say(r))}${r.san.endsWith("+") ? ": you're in check!" : "."}`);
  };
  brd.onMove = () => { fb("", ""); if (status()) return; pick(); };
  brd.onIllegal = (from, to, pc) => { if (pc.color !== st.color) return; const why = whyIllegal(brd.chess, from, to, pc); if (why) return fb("info", why); fb("info", `The ${PN[pc.type]} can't go there${brd.chess.inCheck() ? " (you're in check: first get out of check)" : ""}. ${HOW[pc.type]}`); };
  const start = (resume) => { gen++; over = false; if (!resume || !st.gid) st.gid = Date.now(); brd.setFen(new Chess().fen()); brd.setOrientation(st.color); brd.locked = false; fb("", "");
    if (resume && st.moves && st.moves.length) { for (const mv of st.moves) { try { brd.chess.move(mv); } catch { break; } } brd.render(); fb("info", "Your game continues where you left it."); }
    status(); if (!over && brd.chess.turn() !== st.color) pick(); };
  v.querySelector("#gnew").onclick = () => start(false);
  v.querySelector("#glevel").onchange = (e) => { st.level = +e.target.value; st.stay = true; C.save(); C.go("learn", { play: true }); };
  v.querySelector("#gcol").onchange = (e) => { st.color = e.target.value; C.save(); C.go("learn", { play: true }); };
  v.querySelector("#gback").onclick = () => C.go("learn");
  v.querySelector("#gundo").onclick = () => { if (thinking) return; gen++; const c = brd.chess; if (!c.history().length) return; c.undo(); if (c.turn() !== st.color && c.history().length) c.undo();
    over = false; brd.sel = null; brd.last = null; brd.arrows = []; brd.render(); brd.locked = false; fb("", ""); status(); };
  v.querySelector("#ghint").onclick = async () => {
    if (over || thinking) return; fb("info", "Looking for a good move…");
    try { const fen0 = brd.chess.fen(); const [l] = await eng.analyse(fen0, { depth: 14, movetime: 800, tag: "hint" }); const san = sanOf(fen0, { from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4), promotion: l.pv[0][4] });
      brd.setArrows([{ from: l.pv[0].slice(0, 2), to: l.pv[0].slice(2, 4) }]); fb("info", `Try <b>${C.esc(san)}</b> (the green arrow)${hintWhy(fen0, l.pv)}.`); } catch { fb("info", "No hint available right now."); }
  };
  start(true); if (upMsg) fb("ok", upMsg);
}
