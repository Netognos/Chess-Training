"""Explanation by elimination - how a human explains a forced decision.

1. Problem: which of our pieces is attacked and not adequately defended?
2. Families of answers: move the attacked piece / defend it / capture the attacker /
   in-between move (check or a bigger threat) / other.
3. Each family: its best move, the engine's refutation line, material at the quiet end.
4. Inside the best family: moves that lose material on the spot are dropped.
5. What remains is the real choice (best vs runner-up), explained by engine-verified reasons.

All verdicts come from engine searches; the families are plain board rules.
"""
from __future__ import annotations

import chess

from .engines import MATE_CP, ModernEngine
from .features import VAL
from .variation import quiet_endpoint

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}


def threatened_pieces(board: chess.Board) -> list[dict]:
    """Our pieces attacked by a cheaper piece, or attacked and undefended."""
    us, them = board.turn, not board.turn
    out = []
    for sq in chess.SquareSet(board.occupied_co[us]):
        pt = board.piece_type_at(sq)
        if pt == chess.KING:
            continue
        atk = board.attackers(them, sq)
        if not atk:
            continue
        cheapest = min(atk, key=lambda a: VAL[board.piece_type_at(a)])
        if VAL[board.piece_type_at(cheapest)] < VAL[pt] or not board.attackers(us, sq):
            out.append(dict(square=sq, piece=pt, attacker=cheapest))
    out.sort(key=lambda t: -VAL[t["piece"]])
    return out


def _material(board: chess.Board, color: chess.Color) -> int:
    return sum(VAL[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


def family(board: chess.Board, mv: chess.Move, threat: dict) -> str:
    sq, att = threat["square"], threat["attacker"]
    if mv.from_square == sq:
        return "move the attacked piece"
    if mv.to_square == att:
        return "capture the attacker"
    if board.gives_check(mv):
        return "in-between move (check)"
    b = board.copy(stack=False)
    b.push(mv)
    if b.attackers(board.turn, sq) and len(b.attackers(board.turn, sq)) > len(board.attackers(board.turn, sq)):
        return "defend it"
    # counter-threat: after the move we attack an enemy piece worth >= the threatened one, undefended or by cheaper piece
    for t in chess.SquareSet(b.occupied_co[not board.turn]):
        p = b.piece_type_at(t)
        if p == chess.KING or mv.to_square not in b.attackers(board.turn, t):
            continue
        if VAL[p] >= VAL[threat["piece"]] and (not b.attackers(not board.turn, t) or VAL[b.piece_type_at(mv.to_square)] < VAL[p]):
            return "in-between move (counter-threat)"
    return "ignore it (other move)"


ONLY_MOVE_CP = 100   # every alternative at least this much worse => the move is a necessity


def eliminate(engine: ModernEngine, fen: str, nodes: int = 200_000, lose_cp: int = 150) -> dict:
    board = chess.Board(fen)
    threats = threatened_pieces(board)
    if not threats or board.is_check():
        return dict(applicable=False)
    th = threats[0]
    # score every legal move (MultiPV over all moves)
    n = board.legal_moves.count()
    lines = engine.search(fen, nodes=nodes * 2, multipv=min(n, 40))
    lines.sort(key=lambda l: -l.score_cp_stm)
    best = lines[0].score_cp_stm
    m0 = _material(board, board.turn)
    fams: dict[str, list] = {}
    for l in lines:
        mv = chess.Move.from_uci(l.move)
        q = quiet_endpoint(board, l.pv)
        b = board.copy()
        for u in l.pv[:max(q, 2)]:
            b.push(chess.Move.from_uci(u))
        entry = dict(move=board.san(mv), score=max(-MATE_CP, min(MATE_CP, l.score_cp_stm)),
                     behind_best=best - l.score_cp_stm,
                     material_change=_material(b, board.turn) - m0,
                     refutation=board.variation_san([chess.Move.from_uci(u) for u in l.pv[:6]]))
        fams.setdefault(family(board, mv, th), []).append(entry)
    summary = []
    for name, moves in fams.items():
        moves.sort(key=lambda e: -e["score"])
        summary.append(dict(family=name, best=moves[0], n_moves=len(moves),
                            verdict="best idea" if moves[0]["behind_best"] == 0 else
                            ("fails" if moves[0]["behind_best"] >= lose_cp else "playable")))
    summary.sort(key=lambda f: f["best"]["behind_best"])
    top = fams[summary[0]["family"]]
    # the real choice = best move + runner-up of the best family, even if the runner-up is clearly worse
    remaining = top[:2]
    dropped = [e for e in top[2:] if e["behind_best"] >= lose_cp]
    runner_up_gap = lines[1].score_cp_stm and (best - lines[1].score_cp_stm) if len(lines) > 1 else 10 ** 6
    motive = "necessity" if runner_up_gap >= ONLY_MOVE_CP else "choice"
    return dict(applicable=True, motive=motive, runner_up_gap=runner_up_gap,
                problem=f"our {NAMES[th['piece']]} on {chess.square_name(th['square'])} is attacked by the "
                        f"{NAMES[board.piece_type_at(th['attacker'])]} on {chess.square_name(th['attacker'])}",
                families=summary, dropped_in_best_family=dropped[:6], remaining=remaining)


def _cp(x: int) -> str:
    return "loses by force" if x >= 3000 else f"{x} cp worse"


def render(res: dict) -> str:
    if not res.get("applicable"):
        return "No piece under attack: elimination does not apply."
    head = (f"Only move: every alternative is at least {res['runner_up_gap']} cp worse. "
            "It is played to avoid losing, not to improve the position."
            if res["motive"] == "necessity" else
            "Several moves are close: this is a choice, explained by what each move improves.")
    out = [head, f"Problem: {res['problem']}.", "Ideas:"]
    for f in res["families"]:
        b = f["best"]
        mat = f", material {b['material_change']:+d}" if b["material_change"] else ""
        out.append(f"  - {f['family']}: best {b['move']} -> {f['verdict']}"
                   + (f" ({_cp(b['behind_best'])}{mat}; line {b['refutation']})" if f["verdict"] != "best idea" else ""))
    if res["dropped_in_best_family"]:
        out.append("Dropped inside the best idea: " + ", ".join(
            f"{e['move']} ({_cp(e['behind_best'])}, material {e['material_change']:+d})" for e in res["dropped_in_best_family"]))
    r = res["remaining"]
    out.append("Real choice: " + " vs ".join(e["move"] for e in r))
    if len(r) > 1:
        out.append(f"Why not {r[1]['move']}: {_cp(r[1]['behind_best'])}, engine line {r[1]['refutation']}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Line motifs: the vocabulary a player uses, measured on the engine's own line
# ---------------------------------------------------------------------------
def _weak_targets(b: chess.Board, attacker_sq: int, color: chess.Color) -> list[int]:
    """Pieces of `color` attacked from attacker_sq that are undefended or worth more than the attacker."""
    a = b.piece_type_at(attacker_sq)
    out = []
    for t in b.attacks(attacker_sq):
        p = b.piece_at(t)
        if p is None or p.color != color or p.piece_type == chess.KING:
            continue
        if not b.attackers(color, t) or VAL[a] < VAL[p.piece_type]:
            out.append(t)
    return out


def square_facts(board: chess.Board, mv: chess.Move) -> dict:
    """Is the piece safe and active on its new square? What does it protect there?"""
    b = board.copy(stack=False)
    b.push(mv)
    us, sq = board.turn, mv.to_square
    guards = [chess.square_name(t) + ("" if b.piece_type_at(t) == chess.PAWN else f" ({NAMES[b.piece_type_at(t)]})")
              for t in b.attacks(sq) if b.piece_at(t) and b.piece_at(t).color == us
              and b.piece_type_at(t) != chess.KING]
    f, r = chess.square_file(sq), chess.square_rank(sq)
    return dict(square=chess.square_name(sq), defended=len(b.attackers(us, sq)),
                attackable_next=sorted({chess.square_name(m.from_square) for m in b.legal_moves
                                        if sq in _after_attacks(b, m)}),
                mobility=len(b.attacks(sq) & ~chess.SquareSet(b.occupied_co[us])),
                protects=guards, on_edge=f in (0, 7) or r in (0, 7))


def _after_attacks(b: chess.Board, m: chess.Move) -> chess.SquareSet:
    bb = b.copy(stack=False)
    bb.push(m)
    return bb.attacks(m.to_square)


def line_motifs(board: chess.Board, pv: list[str], plies: int = 6) -> list[str]:
    us = board.turn
    b = board.copy()
    out, pending = [], {}
    for i, u in enumerate(pv[:plies]):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        mover = b.turn
        piece = b.piece_type_at(mv.from_square)
        san = b.san(mv)
        cap = b.piece_type_at(mv.to_square) if b.is_capture(mv) else None
        if mover == us and mv.from_square in pending:
            out.append(f"{pending.pop(mv.from_square)} gains a tempo: our {NAMES[piece]} has to move again ({san})")
            if chess.square_file(mv.to_square) in (0, 7) and piece in (chess.BISHOP, chess.KNIGHT):
                out.append(f"{san} sends our {NAMES[piece]} to the edge")
            b.push(mv)
            continue
        if mover == us and chess.square_file(mv.to_square) in (0, 7) and piece in (chess.BISHOP, chess.KNIGHT):
            out.append(f"{san} sends our {NAMES[piece]} to the edge")
        before = {t: len(b.attackers(us, t)) for t in pending}
        b.push(mv)
        if mover == us:
            for t in list(pending):
                if b.piece_at(t) and len(b.attackers(us, t)) > before[t]:
                    out.append(f"{pending.pop(t)} gains a tempo: we have to spend {san} defending our "
                               f"{NAMES[b.piece_type_at(t)]} on {chess.square_name(t)}")
            continue
        if mover != us:
            if cap:
                out.append(f"...{san} wins our {NAMES[cap]}")
            targets = _weak_targets(b, mv.to_square, us)
            if len(targets) >= 2:
                out.append(f"...{san} is a double attack on " +
                           " and ".join(f"{NAMES[b.piece_type_at(t)]} {chess.square_name(t)}" for t in targets))
            for t in targets:
                if b.piece_type_at(t) != chess.PAWN:
                    pending[t] = f"...{san}"
            if piece in (chess.ROOK, chess.QUEEN):
                fmask = chess.BB_FILES[chess.square_file(mv.to_square)]
                if not fmask & b.pieces_mask(chess.PAWN, mover):
                    out.append(f"...{san} activates the {NAMES[piece]} on the "
                               f"{'open' if not fmask & b.pieces_mask(chess.PAWN, us) else 'half-open'} "
                               f"{chess.FILE_NAMES[chess.square_file(mv.to_square)]}-file")
    return out


def explain_choice(engine: ModernEngine, fen: str, best: str, alt: str, nodes: int = 1_500_000) -> str:
    """Best vs runner-up in a player's terms: where each piece stands, and what the alternative allows."""
    board = chess.Board(fen)
    parts = []
    for tag, m in (("best", best), ("alt", alt)):
        mv = chess.Move.from_uci(m)
        f = square_facts(board, mv)
        san = board.san(mv)
        safe = f"protected ({f['defended']}x)" if f["defended"] else "unprotected"
        prot = f", guards {', '.join(f['protects'])}" if f["protects"] else ""
        edge = ", on the edge" if f["on_edge"] else ""
        b = board.copy()
        b.push(mv)
        l = engine.search(b.fen(), nodes=nodes)[0]
        motifs = line_motifs(board, [m] + l.pv)
        txt = f"{san}: {safe}, sees {f['mobility']} squares{prot}{edge}."
        if motifs:
            txt += " Then: " + "; ".join(motifs[:7]) + "."
        parts.append(txt)
    return " | ".join(parts)
