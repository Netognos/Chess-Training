"""Component A of the puzzle benchmark: a blind puzzle solver/explainer.

Input: a FEN only (the position the solver has to move in). No solution, no themes, no rating.
Steps (each a separate, testable function):
  1. engine search (MultiPV) -> candidate lines; the line is extended until the position is quiet
  2. objective: mate / win material / promote / hold (defensive) / improve
  3. concept detectors on the line (cu.concepts) -> motifs with evidence
  4. defensive resources: the opponent's alternatives after our first move, and what they cost
  5. a structured explanation (+ a plain-text rendering) built only from steps 1-4

Must not import lab.groundtruth or third_party (tests/test_independence.py).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import chess

from lab import concepts as C
from cu.engine import EnginePool

MOTIF_ORDER = ["mating-attack", "back-rank", "double-check", "discovered-attack", "fork", "skewer", "pin",
               "trapped-piece", "deflection", "decoy", "removing-the-defender", "overloading", "clearance",
               "zwischenzug", "promotion-tactic", "sacrifice", "hanging-piece", "quiet-move",
               "defensive-resources", "perpetual-check"]


@dataclass
class Solution:
    fen: str
    first_move: str | None
    first_san: str | None
    line_uci: list[str]
    line_san: str
    eval_cp: int
    gap_cp: int | None
    objective: str
    motifs: list[str]
    evidence: list[dict]
    key_pieces: list[str]
    target: str | None
    defences: list[dict] = field(default_factory=list)
    explanation: str = ""

    def as_dict(self):
        return asdict(self)


def settle(pool: EnginePool, board: chess.Board, line: list[str], nodes: int, max_ext: int = 6) -> list[str]:
    """Extend a PV while it ends in check, right after a capture, or with a capture to come."""
    b = board.copy()
    out = []
    for u in line:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        out.append(u)
    for _ in range(max_ext):
        if b.is_game_over():
            break
        last_cap = len(b.move_stack) > len(board.move_stack) and _was_capture(b)
        r = pool.analyse([b.fen()], nodes=nodes)[0]
        if not r.best:
            break
        nxt = chess.Move.from_uci(r.best.pv[0])
        if not (b.is_check() or last_cap or b.is_capture(nxt) or _loose_capture(b)):
            break
        b.push(nxt)
        out.append(nxt.uci())
    return out


def _loose_capture(b: chess.Board) -> bool:
    """The side to move can take an undefended piece, or a piece worth more than the capturer: not settled yet."""
    for m in b.legal_moves:
        if not b.is_capture(m) or not b.piece_at(m.to_square):
            continue
        victim, att = b.piece_type_at(m.to_square), b.piece_type_at(m.from_square)
        if victim == chess.PAWN:
            continue
        if not b.attackers(not b.turn, m.to_square) or C.VAL[victim] > C.VAL[att]:
            return True
    return False


def _was_capture(b: chess.Board) -> bool:
    m = b.peek()
    p = b.copy()
    p.pop()
    return p.is_capture(m)


def objective_of(board: chess.Board, line: list[str], eval_cp: int, gap_cp: int | None) -> str:
    boards = C.boards_along(board, line)
    end = boards[-1]
    us = board.turn
    if end.is_checkmate() and end.turn != us or eval_cp >= 9_000:
        return "mate"
    if any(chess.Move.from_uci(u).promotion for u in line[::2]):
        return "promote"
    gain = C.balance(end, us) - C.balance(board, us)
    # the goal is judged by where the line ends, not only by the material swing: winning back material
    # in a worse position only equalises
    if eval_cp < 200:
        if gain >= 1:
            return "regain material to equalise"
        return "hold the balance"
    if gain >= 1:
        return "win material"
    return "gain a decisive advantage"


def solve(pool: EnginePool, fen: str, nodes: int = 1_000_000, multipv: int = 3) -> Solution:
    board = chess.Board(fen)
    res = pool.analyse([fen], nodes=nodes, multipv=multipv)[0]
    if not res.best:
        return Solution(fen, None, None, [], "", 0, None, "none", [], [], [], None)
    best = res.best
    gap = (best.value - res.lines[1].value) if len(res.lines) > 1 else None
    line = settle(pool, board, best.pv[:10], nodes // 4)
    ev = C.detect_tactics(board, line, eval_cp=best.value, gap_cp=gap)
    ev.sort(key=lambda e: MOTIF_ORDER.index(e.concept) if e.concept in MOTIF_ORDER else 99)
    obj = objective_of(board, line, best.value, gap)
    first = chess.Move.from_uci(line[0])
    boards = C.boards_along(board, line)
    # key pieces = our units that move in the line; target = what is captured last / the king for mate
    key = []
    for i in range(0, len(boards) - 1, 2):
        m = chess.Move.from_uci(line[i])
        p = boards[i].piece_at(m.from_square)
        tag = f"{C.NAME[p.piece_type]} {chess.square_name(m.from_square)}"
        if p and tag not in key:
            key.append(tag)
    target = None
    if obj == "mate":
        k = boards[-1].king(not board.turn)
        target = f"king {chess.square_name(k)}" if k is not None else "king"
    else:
        caps = [(i, chess.Move.from_uci(line[i])) for i in range(0, len(boards) - 1, 2)
                if boards[i].is_capture(chess.Move.from_uci(line[i]))]
        if caps:
            i, m = max(caps, key=lambda x: C.VAL.get(boards[x[0]].piece_type_at(x[1].to_square) or 1, 1))
            pt = boards[i].piece_type_at(m.to_square)
            if pt:
                target = f"{C.NAME[pt]} {chess.square_name(m.to_square)}"
    # defences: the opponent's best replies after our first move
    defences = []
    after = board.copy()
    after.push(first)
    if not after.is_game_over():
        rr = pool.analyse([after.fen()], nodes=nodes // 2, multipv=3)[0]
        for ln in rr.lines:
            m = chess.Move.from_uci(ln.pv[0])
            defences.append(dict(move=after.san(m), eval_for_us=-ln.value,
                                 line=after.variation_san([chess.Move.from_uci(u) for u in ln.pv[:6]])))
    sol = Solution(fen=fen, first_move=first.uci(), first_san=board.san(first), line_uci=line,
                   line_san=board.variation_san([chess.Move.from_uci(u) for u in line]), eval_cp=best.value,
                   gap_cp=gap, objective=obj, motifs=[e.concept for e in ev], evidence=[e.as_dict() for e in ev],
                   key_pieces=key, target=target, defences=defences)
    sol.explanation = render(sol)
    return sol


def render(s: Solution) -> str:
    """Plain text built only from the structured facts (no invention)."""
    if not s.first_move:
        return "No legal move."
    parts = [f"{s.first_san}. Goal: {s.objective}" + (f" (target: {s.target})" if s.target else "") + "."]
    if s.evidence:
        parts.append("Idea: " + "; ".join(f"{e['concept'].replace('-', ' ')}: {e['detail']}" for e in s.evidence[:3]) + ".")
    parts.append(f"Line: {s.line_san}.")
    if s.defences:
        d = s.defences[0]
        parts.append(f"Best defence {d['move']} still leaves us at {d['eval_for_us'] / 100:+.1f}"
                     if abs(d["eval_for_us"]) < 9000 else f"Every defence loses ({d['move']} is mated).")
    if s.gap_cp is not None and s.gap_cp >= 150:
        parts.append("It is the only move: the next best is clearly worse.")
    return " ".join(parts)
