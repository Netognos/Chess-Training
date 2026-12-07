"""Balance sheet: every piece's value, summed per side, compared with the engine.

Per piece (value to its own side, cp):
  static     - NNUE per-piece value, no search
  stm        - removal value, searched, side to move as in the position
  opp_first  - removal value with the other side to move (root likewise)
  robust     - the smaller of stm / opp_first if they agree in sign, else 0 (no one-move threats)
  replaced   - the piece is REPLACED by an own pawn instead of removed: the square stays occupied,
               so ideas that only work because the square becomes empty (...Rhe8 through f8) are
               not credited to its absence. value = eval(with) - eval(pawn instead) + pawn value
  corrected  - robust, unless the removal frees an idea through the square (vacancy move):
               then the replaced value
Sums per side and the difference (ours - theirs) are compared with the engine eval.
Extra: initiative (tempo gain per side), nominal vs dynamic material, trade preferences.
"""
from __future__ import annotations

import chess
import chess.engine

from .engines import MATE_CP, ModernEngine
from .piece_value import NOMINAL, _flip

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
NOM = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
CLIP = 3000
PENDING_CP = 250     # if giving the opponent the move swings the eval this much, a tactic is pending


class Evaluator:
    """Searched eval from a fixed point of view, with a cache (many positions repeat)."""

    def __init__(self, engine: ModernEngine, pov: chess.Color, nodes: int):
        self.e, self.pov, self.nodes, self.cache = engine, pov, nodes, {}

    def __call__(self, b: chess.Board | None) -> int | None:
        if b is None or not b.is_valid():
            return None
        key = b.fen()
        if key not in self.cache:
            if b.is_game_over():
                if b.is_checkmate():
                    v = -MATE_CP if b.turn == self.pov else MATE_CP
                else:
                    v = 0
            else:
                info = self.e.uci.analyse(b, chess.engine.Limit(nodes=self.nodes), game=object())
                v = info["score"].pov(self.pov).score(mate_score=MATE_CP)
            self.cache[key] = max(-CLIP, min(CLIP, v))
        return self.cache[key]


def _without(board: chess.Board, sq: int, turn: chess.Color | None = None, put_pawn: bool = False):
    b = board.copy(stack=False)
    color = b.piece_at(sq).color
    b.remove_piece_at(sq)
    if put_pawn:
        if chess.square_rank(sq) in (0, 7):
            return None
        b.set_piece_at(sq, chess.Piece(chess.PAWN, color))
    b.castling_rights = b.clean_castling_rights()
    if turn is not None:
        b.turn = turn
    b.ep_square = None
    b.clear_stack()
    return b if b.is_valid() else None


def _vacancy(engine: ModernEngine, board: chess.Board, sq: int, nodes: int) -> str | None:
    """With the piece gone and its side to move: does the best move use the empty square?"""
    b = _without(board, sq, turn=board.piece_at(sq).color)
    if b is None:
        return None
    info = engine.uci.analyse(b, chess.engine.Limit(nodes=nodes), game=object())
    pv = info.get("pv") or []
    if not pv:
        return None
    mv = pv[0]
    path = chess.SquareSet(chess.between(mv.from_square, mv.to_square)) | chess.SquareSet.from_square(mv.to_square)
    return b.san(mv) if sq in path else None


def balance_sheet(engine: ModernEngine, fen: str, nodes: int = 120_000, check_vacancy: bool = True) -> dict:
    board = chess.Board(fen)
    us = board.turn
    ev = Evaluator(engine, us, nodes)
    root = ev(board)
    flip = _flip(board)
    root_opp = ev(flip) if flip is not None else None
    # a pending tactic (the opponent would win something with the move) contaminates every
    # opponent-first value: then the tempo check is skipped and stm values are used
    pending = root_opp is not None and abs(root - root_opp) > PENDING_CP
    tempo_ok = root_opp is not None and not pending
    static = engine.piece_values(fen)
    pieces = []
    for sq, pc in board.piece_map().items():
        if pc.piece_type == chess.KING:
            continue
        own = 1 if pc.color == us else -1           # convert 'good for us' into 'value to its own side'
        name = chess.square_name(sq)
        st = static.get(name)
        row = dict(square=name, piece=pc.symbol(), side="ours" if pc.color == us else "theirs",
                   nominal=NOM[pc.piece_type] * 100,
                   static=round(100 * (st if pc.color == chess.WHITE else -st)) if st is not None else None)
        e1 = ev(_without(board, sq))
        row["stm"] = own * (root - e1) if e1 is not None else None
        e2 = ev(_without(board, sq, turn=not us)) if root_opp is not None else None
        row["opp_first"] = own * (root_opp - e2) if e2 is not None else None
        a, b_ = row["stm"], row["opp_first"]
        if a is not None and b_ is not None and tempo_ok:
            row["robust"] = min(a, b_, key=abs) if (a > 0) == (b_ > 0) else 0
            row["tempo_artefact"] = abs(b_) < 0.5 * abs(a) and abs(a) - abs(b_) >= 100
        else:
            row["robust"], row["tempo_artefact"] = a, False
        row["corrected"], row["vacancy"] = row["robust"], None
        if check_vacancy and pc.piece_type != chess.PAWN:
            vm = _vacancy(engine, board, sq, nodes)
            if vm:
                e3 = ev(_without(board, sq, put_pawn=True))
                if e3 is not None:
                    row["replaced"] = own * (root - e3) + 100     # + the pawn it was replaced by
                    row["vacancy"] = vm
                    row["corrected"] = row["replaced"]
        pieces.append(row)
    res = dict(fen=fen, eval=root, eval_opp_first=root_opp, pieces=pieces, pending_tactic=pending)
    for key in ("nominal", "static", "stm", "opp_first", "robust", "corrected"):
        o = sum(p[key] or 0 for p in pieces if p["side"] == "ours")
        t = sum(p[key] or 0 for p in pieces if p["side"] == "theirs")
        res[f"sum_{key}"] = dict(ours=o, theirs=t, diff=o - t)
    # initiative: how much each side's pieces gain when THAT side has the move
    res["tempo_gain"] = dict(
        ours=sum((p["stm"] or 0) - (p["opp_first"] or 0) for p in pieces if p["side"] == "ours"),
        theirs=sum((p["opp_first"] or 0) - (p["stm"] or 0) for p in pieces if p["side"] == "theirs"))
    res["_ev"] = ev
    return res


def trade_preferences(engine: ModernEngine, fen: str, sheet: dict, max_pairs: int = 30) -> list[dict]:
    """Remove one of our pieces and one of theirs of similar nominal value (|diff| <= 2 pawns),
    same side to move. delta > 0: the trade is good for us (we want it), < 0: they want it."""
    board = chess.Board(fen)
    ev = sheet["_ev"]
    root = sheet["eval"]
    ours = [chess.parse_square(p["square"]) for p in sheet["pieces"] if p["side"] == "ours" and p["piece"].upper() != "P"]
    theirs = [chess.parse_square(p["square"]) for p in sheet["pieces"] if p["side"] == "theirs" and p["piece"].upper() != "P"]
    out = []
    for a in ours:
        for t in theirs:
            if NOM[board.piece_type_at(a)] != NOM[board.piece_type_at(t)]:
                continue          # only equal trades: B/N for B/N, R for R, Q for Q
            b = board.copy(stack=False)
            b.remove_piece_at(a)
            b.remove_piece_at(t)
            b.castling_rights = b.clean_castling_rights()
            b.clear_stack()
            if not b.is_valid():
                continue
            v = ev(b)
            out.append(dict(ours=f"{NAMES[board.piece_type_at(a)]} {chess.square_name(a)}",
                            theirs=f"{NAMES[board.piece_type_at(t)]} {chess.square_name(t)}", delta=v - root))
            if len(out) >= max_pairs:
                break
    out.sort(key=lambda r: -r["delta"])
    return out


def render_sheet(s: dict, trades: list[dict] | None = None) -> str:
    L = [f"Engine eval: {s['eval']:+d} (us to move)" +
         (f", {s['eval_opp_first']:+d} if the opponent were to move" if s["eval_opp_first"] is not None else "")]
    L.append(f"{'':10s}{'nominal':>9s}{'static':>8s}{'stm':>7s}{'opp-1st':>9s}{'robust':>8s}{'corrected':>10s}")
    for side in ("ours", "theirs"):
        L.append(f"{side:10s}" + "".join(f"{s['sum_' + k][side]:>{w}d}" for k, w in
                                       (("nominal", 9), ("static", 8), ("stm", 7), ("opp_first", 9), ("robust", 8), ("corrected", 10))))
    L.append(f"{'difference':10s}" + "".join(f"{s['sum_' + k]['diff']:>+{w}d}" for k, w in
                                           (("nominal", 9), ("static", 8), ("stm", 7), ("opp_first", 9), ("robust", 8), ("corrected", 10))))
    fixed = [p for p in s["pieces"] if p["vacancy"] or p["tempo_artefact"]]
    for p in fixed:
        why = (f"removal frees {p['vacancy']} through its square -> measured by replacing it with a pawn"
               if p["vacancy"] else "one-move threat (value vanishes if the other side moves first)")
        L.append(f"  corrected {p['side']} {NAMES[chess.Piece.from_symbol(p['piece']).piece_type]} {p['square']}: "
                 f"stm {p['stm']}, opp-first {p['opp_first']} -> {p['corrected']} ({why})")
    if s.get("pending_tactic"):
        L.append(f"A tactic is pending: with the opponent to move the eval would be {s['eval_opp_first']:+d} "
                 f"instead of {s['eval']:+d}. The tempo check is skipped; the next move must deal with it.")
    else:
        tg = s["tempo_gain"]
        who = ("our pieces" if tg["ours"] > tg["theirs"] + 50 else "the opponent's pieces"
               if tg["theirs"] > tg["ours"] + 50 else "neither side clearly")
        L.append(f"Tempo: one extra move is worth {tg['ours']:+d} cp to our pieces and {tg['theirs']:+d} cp to "
                 f"theirs -> the next move matters most to {who}.")
    nd, cd = s["sum_nominal"]["diff"], s["sum_corrected"]["diff"]
    L.append(f"Material by the book: {nd / 100:+.0f} pawns; by actual piece value: {cd:+d} cp.")
    if trades:
        good = [t for t in trades if t["delta"] >= 50][:3]
        bad = [t for t in trades if t["delta"] <= -50][-3:]
        if good:
            L.append("Trades we want: " + "; ".join(f"our {t['ours']} for their {t['theirs']} ({t['delta']:+d})" for t in good))
        if bad:
            L.append("Trades the opponent wants: " + "; ".join(f"our {t['ours']} for their {t['theirs']} ({t['delta']:+d})" for t in bad))
    return "\n".join(L)


def blocker_values(engine: ModernEngine, fen: str, square: str, nodes: int = 150_000) -> dict:
    """A piece's worth when its square stays blocked: replace it by an own pawn AND by an enemy
    pawn (neither is a neutral wall: own pawns attack forward, enemy pawns can be captured).
    The mean is the estimate, the spread shows how much the blocker itself distorts it."""
    board = chess.Board(fen)
    sq = chess.parse_square(square)
    pc = board.piece_at(sq)
    own = 1 if pc.color == board.turn else -1
    ev = Evaluator(engine, board.turn, nodes)
    root = ev(board)
    out = {}
    for label, color in (("own pawn", pc.color), ("enemy pawn", not pc.color)):
        if chess.square_rank(sq) in (0, 7):
            continue
        b = board.copy(stack=False)
        b.remove_piece_at(sq)
        b.set_piece_at(sq, chess.Piece(chess.PAWN, color))
        b.castling_rights = b.clean_castling_rights()
        b.clear_stack()
        v = ev(b)
        if v is not None:
            pawn_adj = 100 if color == pc.color else -100     # remove the pawn's own material effect
            out[label] = own * (root - v) + pawn_adj
    vals = list(out.values())
    return dict(square=square, **out, mean=round(sum(vals) / len(vals)) if vals else None,
                spread=(max(vals) - min(vals)) if len(vals) > 1 else None)


def relocation(engine: ModernEngine, fen: str, nodes: int = 150_000) -> list[dict]:
    """For each piece of the side to move: its best move (only that piece moves), and its value
    now vs on the new square - both measured with the OPPONENT to move, so they are comparable.
    A big gain = the piece stands badly now and the plan improves it."""
    board = chess.Board(fen)
    us = board.turn
    ev = Evaluator(engine, us, nodes)
    flip = _flip(board)
    base_opp = ev(flip) if flip is not None else None
    out = []
    for sq, pc in board.piece_map().items():
        if pc.color != us or pc.piece_type in (chess.KING, chess.PAWN):
            continue
        moves = [m for m in board.legal_moves if m.from_square == sq]
        if not moves or base_opp is None:
            continue
        info = engine.uci.analyse(board, chess.engine.Limit(nodes=nodes), root_moves=moves, game=object())
        if not info.get("pv"):
            continue
        mv = info["pv"][0]
        move_eval = info["score"].pov(us).score(mate_score=MATE_CP)
        w = _without(board, sq, turn=not us)
        now = base_opp - ev(w) if w is not None else None
        after = board.copy()
        after.push(mv)
        a_eval = ev(after)
        w2 = _without(after, mv.to_square)
        then = a_eval - ev(w2) if w2 is not None else None
        if now is None or then is None:
            continue
        out.append(dict(piece=NAMES[pc.piece_type], square=chess.square_name(sq), best_move=board.san(mv),
                        move_eval=max(-CLIP, min(CLIP, move_eval)), value_now=now, value_after=then, gain=then - now))
    out.sort(key=lambda r: -r["gain"])
    return out


def move_potential(engine: ModernEngine, fen: str, nodes: int = 600_000) -> list[dict]:
    """Third reading for every unit (pawns included) of the side to move: what MOVING it does.
    best_own_move: eval of its best move (only this unit may move)
    vs_pass      : that eval minus the eval of passing     (> 0: moving it does something)
    vs_best      : that eval minus the best move overall   (~0: its move IS a top move)
    A unit can be a shield standing still AND a lever when it moves (g2-g4 in position 2), or a
    shield whose every move is a blunder (b2 in position 3)."""
    board = chess.Board(fen)
    us = board.turn
    best = engine.search(fen, nodes=nodes)[0].score_cp_stm
    flip = _flip(board)
    pass_eval = None
    if flip is not None:
        info = engine.uci.analyse(flip, chess.engine.Limit(nodes=nodes), game=object())
        pass_eval = -info["score"].relative.score(mate_score=MATE_CP)
    out = []
    for sq, pc in board.piece_map().items():
        if pc.color != us or pc.piece_type == chess.KING:
            continue
        moves = [m for m in board.legal_moves if m.from_square == sq]
        if not moves:
            out.append(dict(unit=f"{NAMES[pc.piece_type]} {chess.square_name(sq)}", best_own_move=None,
                            eval=None, vs_pass=None, vs_best=None, line=""))
            continue
        info = engine.uci.analyse(board, chess.engine.Limit(nodes=nodes), root_moves=moves, game=object())
        ev = max(-CLIP, min(CLIP, info["score"].relative.score(mate_score=MATE_CP)))
        pv = info.get("pv", [])
        out.append(dict(unit=f"{NAMES[pc.piece_type]} {chess.square_name(sq)}", best_own_move=board.san(pv[0]),
                        eval=ev, vs_pass=(ev - pass_eval) if pass_eval is not None else None, vs_best=ev - best,
                        line=board.variation_san(pv[:8])))
    out.sort(key=lambda r: -(r["eval"] if r["eval"] is not None else -10**6))
    return out


def unit_labels(wall_rows: list[dict], potential: list[dict]) -> list[dict]:
    """Combine standing-still (wall) and moving (potential) readings into one label per unit."""
    pot = {r["unit"]: r for r in potential}
    out = []
    for w in wall_rows:
        if w["side"] != "ours":
            continue
        unit = f"{NAMES[chess.Piece.from_symbol(w['piece']).piece_type]} {w['square']}"
        p = pot.get(unit)
        empty = w["empty_square_worth"]
        stand = "cover" if empty <= -100 else ("in its own side's way" if empty >= 100 else None)
        if p is None or p["eval"] is None:
            move = "cannot move"
        elif p["vs_best"] >= -100 and p["vs_pass"] >= -30:
            move = f"lever: {p['best_own_move']} is a real idea"
        elif p["vs_pass"] <= -100:
            move = f"must stay: its best move {p['best_own_move']} costs {-p['vs_pass']} cp vs passing"
        else:
            move = None
        if stand or (move and not move.startswith("cannot")):
            out.append(dict(unit=unit, own_worth=w["wall"], standing=stand, moving=move,
                            line=p["line"] if p else ""))
    return out
