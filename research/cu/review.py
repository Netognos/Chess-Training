"""Game review: a PGN in, a JSON file out with everything the Chess Coach app needs to show every move.

    from cu.review import review_pgn
    data = review_pgn(open("game.pgn").read(), nodes=150_000)

For every move: the evaluation before and after, the verdict (best / good / inaccuracy / mistake / blunder), the better
move, why the move played is wrong (the punishing line and what it wins), and lines to step through on a board. For
every middlegame position the full coach runs (dossier -> claims -> text and long-term plan), with arrows for the best
move, the threat, the plan and each long-term step. Opening and endgame moves get the engine part (the app has the
opening book and the endgame tablebase for those phases).

Speed: all engine work of the game is batched over every core (one Stockfish per core) and cached in SQLite, so the
coach's own per-position calls are cache hits. About 1-3 minutes per game on 2 cores at 150k nodes; reruns are instant.
"""
from __future__ import annotations

import io
import json
import re
import math
import os
import time

import chess
import chess.pgn

from . import decide
from . import plan_play as PP
from . import structures as ST
from .dossier import _candidate_moves, collect, wp
from .engine import EnginePool

CFG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coach_config.json")))
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
CLS = ["best", "good", "inaccuracy", "mistake", "blunder"]
SYMBOL = {"best": "", "good": "", "inaccuracy": "?!", "mistake": "?", "blunder": "??", "book": ""}
COLORS = dict(best="#15781B", played_bad="#c0392b", played_dubious="#d4a017", threat="#e67e22", plan="#1f6fd1",
              step="#7b4fc4", line="#15781B")
DEFAULT_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "chess-coach", "engine.sqlite")
PIECE_NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
               chess.QUEEN: "queen", chess.KING: "king"}


# ------------------------------------------------------------------------------------------------ small helpers
def material(b: chess.Board, col: chess.Color) -> int:
    return sum(v * (len(b.pieces(pt, col)) - len(b.pieces(pt, not col))) for pt, v in VAL.items())


def line_moves(fen: str, pv: list[str], limit: int = 12) -> list[dict]:
    """[{san, uci, fen}] for an engine line; fen is the position after the move."""
    b, out = chess.Board(fen), []
    for u in pv[:limit]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        out.append(dict(san=b.san(m), uci=u))
        b.push(m)
        out[-1]["fen"] = b.fen()
    return out


def line_san(fen: str, pv: list[str], limit: int = 8) -> str:
    b = chess.Board(fen)
    try:
        return b.variation_san([chess.Move.from_uci(u) for u in pv[:limit]])
    except Exception:    # noqa: BLE001
        return ""


def ev(line, white: bool) -> dict:
    """Evaluation from White's side (line is from the side to move; white = White is to move): win% (0-100),
    centipawns, mate (+ White mates)."""
    if line is None:
        return dict(wp=50.0, cp=0, mate=None)
    w = wp(line)
    cp, mate = line.cp, line.mate
    if not white:
        w, cp, mate = 100 - w, (-cp if cp is not None else None), (-mate if mate is not None else None)
    return dict(wp=round(w, 1), cp=cp, mate=mate)


def eval_text(e: dict) -> str:
    if e["mate"] is not None:
        return f"#{e['mate']}" if e["mate"] > 0 else f"#-{-e['mate']}"
    return f"{e['cp'] / 100:+.1f}" if e["cp"] is not None else "0.0"


def accuracy(loss: float) -> float:
    """Lichess-style move accuracy from the win% the move gave away."""
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * loss) - 3.1669))


def swing_words(n: int) -> str:
    if n >= 9:
        return "the queen" if n < 12 else "decisive material"
    if n >= 5:
        return "a rook" if n == 5 else "an exchange and more"
    if n >= 3:
        return "a piece"
    if n == 2:
        return "two pawns"
    if n == 1:
        return "a pawn"
    return ""


def captures_in(fen: str, pv: list[str], col: chess.Color, plies: int = 10) -> tuple[list[int], list[int], bool]:
    """Pieces `col` captures and loses along a line, up to its last quiet point (no capture pending, no check);
    and whether the line mates."""
    b = chess.Board(fen)
    ms = []
    t = b.copy(stack=False)
    for k, u in enumerate(pv[:plies + 4]):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in t.legal_moves:
            break
        if k >= plies and not (t.is_capture(m) or t.is_check()):
            break                       # past the window only an exchange under way is finished
        ms.append(m)
        t.push(m)
    won, lost, best = [], [], ([], [], False)
    for i, m in enumerate(ms):
        cap = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
        if cap:
            (won if b.turn == col else lost).append(cap)
        if m.promotion:
            (won if b.turn == col else lost).append(m.promotion)
            (lost if b.turn == col else won).append(chess.PAWN)
        b.push(m)
        if b.is_checkmate():
            return won, lost, b.turn != col
        nxt = ms[i + 1] if i + 1 < len(ms) else None
        if nxt is not None and not b.is_check() and not b.is_capture(nxt):
            best = (list(won), list(lost), False)
        elif nxt is None and not b.is_check() and not cap:
            best = (list(won), list(lost), False)
    return best


def material_words(won: list[int], lost: list[int]) -> str:
    """'a pawn', 'the exchange', 'a piece for a pawn', 'a rook' ... what is gained, named by the pieces."""
    w, l = sorted(won), sorted(lost)
    for x in list(w):                     # cancel equal trades
        if x in l:
            w.remove(x)
            l.remove(x)
    minors = (chess.KNIGHT, chess.BISHOP)
    for x in list(w):                     # a knight for a bishop is a swap, not a gain: say the net result
        if x in minors:
            y = next((z for z in l if z in minors), None)
            if y is not None:
                w.remove(x)
                l.remove(y)
    gain = sum(VAL[x] for x in w) - sum(VAL[x] for x in l)
    if gain <= 0:
        return ""
    name = {chess.PAWN: "a pawn", chess.KNIGHT: "a knight", chess.BISHOP: "a bishop", chess.ROOK: "a rook",
            chess.QUEEN: "the queen"}
    if w == [chess.ROOK] and l and all(x in (chess.KNIGHT, chess.BISHOP) for x in l) and len(l) == 1:
        return "the exchange (a rook for a minor piece)"
    if [x for x in w if x != chess.PAWN] == [chess.ROOK] and w.count(chess.PAWN) and len(l) == 1 \
            and l[0] in (chess.KNIGHT, chess.BISHOP):
        p_ = w.count(chess.PAWN)
        return f"the exchange and {'a pawn' if p_ == 1 else str(p_) + ' pawns'}"
    if w == [chess.ROOK] and l and sum(1 for x in l if x in (chess.KNIGHT, chess.BISHOP)) == 1 \
            and all(x in (chess.KNIGHT, chess.BISHOP, chess.PAWN) for x in l):
        p_ = l.count(chess.PAWN)
        return f"the exchange for {'a pawn' if p_ == 1 else str(p_) + ' pawns'}"
    big = [x for x in w if x != chess.PAWN]
    pawns = w.count(chess.PAWN)
    if not big:
        return "a pawn" if pawns == 1 else f"{pawns} pawns"
    plural = {chess.PAWN: "pawns", chess.KNIGHT: "knights", chess.BISHOP: "bishops", chess.ROOK: "rooks", chess.QUEEN: "queens"}

    def group(xs):
        out = []
        for pt in sorted(set(xs), key=lambda x: -VAL[x]):
            n = xs.count(pt)
            out.append(name[pt] if n == 1 else f"{'two' if n == 2 else n} {plural[pt]}")
        return " and ".join(out)
    head = group(big)
    if pawns:
        head += f" and {'a pawn' if pawns == 1 else str(pawns) + ' pawns'}"
    if l:
        head += " for " + group(l)
    return head


def consequence(fen: str, pv: list[str], col: chess.Color, plies: int = 10) -> str:
    """What a line wins for `col`, named by the pieces captured on both sides (or 'mate')."""
    from .material import outcome
    return outcome(fen, pv, col, plies).words()


def pinned_defender(b: chess.Board, sq: int, col: chess.Color) -> str | None:
    """Why a piece of `col` on sq cannot be defended: its defender is pinned (to the king, or to a more valuable
    piece that the pinning piece would then win)."""
    for d in b.attackers(col, sq):
        pt = b.piece_type_at(d)
        if pt == chess.KING:
            continue
        if b.is_pinned(col, d):
            return f"the {PIECE_NAMES[pt]} on {chess.square_name(d)} is pinned to the king"
        x = b.copy(stack=False)
        x.remove_piece_at(d)
        for a in x.attackers(not col, d):
            pass
        for tgt in chess.SquareSet(x.occupied_co[col]):
            tp = x.piece_type_at(tgt)
            if tp in (chess.QUEEN, chess.ROOK) and VAL[tp] > VAL[pt]:
                for a in x.attackers(not col, tgt):
                    if a not in b.attackers(not col, tgt) and VAL[x.piece_type_at(a)] < VAL[tp]:
                        return (f"the {PIECE_NAMES[pt]} on {chess.square_name(d)} cannot take part: it is pinned to the "
                                f"{PIECE_NAMES[tp]} by the {PIECE_NAMES[x.piece_type_at(a)]} on {chess.square_name(a)}")
    return None


def _arrow(u: str, color: str, label: str | None = None, opacity: float = 0.85) -> dict:
    a = dict(**{"from": u[:2], "to": u[2:4]}, color=color, opacity=opacity)
    if label:
        a["label"] = label
    return a


# ------------------------------------------------------------------------------------------------ batching
def warm(pool: EnginePool, boards: list[chess.Board], moves: list[str | None], nodes: int) -> None:
    """Run every search that collect() will ask for, for all positions at once (spread over all workers)."""
    from .piece_values import without
    mp2, mp1 = [], []
    for b, mv in zip(boards, moves):
        nb = None
        if not b.is_check():
            nb = b.copy(stack=False)
            nb.push(chess.Move.null())
            nb.ep_square = None
            if not nb.is_valid():
                nb = None
        for board in [b] + ([nb] if nb is not None else []):
            for c in _candidate_moves(board):
                for u in c["moves"]:
                    a = board.copy(stack=False)
                    a.push(chess.Move.from_uci(u))
                    if not a.is_game_over():
                        mp2.append(a.fen())
        if nb is not None:
            mp2.append(nb.fen())
        if mv:
            a = b.copy(stack=False)
            a.push(chess.Move.from_uci(mv))
            if not a.is_game_over():
                mp2.append(a.fen())
        bal = ST.pawn_balance(b)
        mp1.append(b.fen())
        for side, wishes in bal["trades"].items():
            col = chess.WHITE if side == "white" else chess.BLACK
            for w in wishes:
                if w["what"] == "queens":
                    prs = [(x, y) for x in b.pieces(chess.QUEEN, col) for y in b.pieces(chess.QUEEN, not col)]
                else:
                    mins = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, col)]
                    om = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, not col)]
                    prs = [(x, y) for x in mins for y in om]
                for x, y in prs:
                    wb = without(b, [x, y])
                    if wb is not None:
                        mp1.append(wb.fen())
    if mp2:
        pool.analyse(list(dict.fromkeys(mp2)), nodes=nodes, multipv=2)
    if mp1:
        pool.analyse(list(dict.fromkeys(mp1)), nodes=nodes)


# ------------------------------------------------------------------------------------------------ explanations
def explain(b: chess.Board, mv: chess.Move, before, after, cls: str, loss: float,
            prev: tuple[str, str] | None = None) -> tuple[str, dict | None, dict | None]:
    """A short verdict for any move (every phase), the better line and the punishing line. prev = (fen, uci) of the
    opponent's last move when it was a capture: material is then counted from before it (a recapture wins nothing)."""
    from .line_effect import answer_idea, lost_defender
    us = b.turn

    def cons(fen, pv, col):
        # count from before the opponent's capture only when this line starts by taking back on that square
        if prev and pv and pv[0][2:4] == prev[1][2:4]:
            return consequence(prev[0], [prev[1]] + list(pv), col)
        return consequence(fen, pv, col)
    san = b.san(mv)
    best = before.lines[0] if before and before.lines else None
    best_line = refute = None
    parts = []
    if best and best.pv and best.pv[0] == mv.uci():
        parts.append(f"{san} is the engine's choice.")
    elif best and best.pv:
        bsan = b.san(chess.Move.from_uci(best.pv[0]))
        best_line = dict(name=(f"Engine's choice: {bsan}" if cls in ("best", "good") else f"Better: {bsan}"), kind="best", start=b.fen(), moves=line_moves(b.fen(), best.pv))
        if cls in ("best", "good"):
            parts.append(f"{san} is {'fine' if cls == 'good' else 'as good as the best move'}"
                         + (f"; {bsan} was a little more precise." if cls == "good" else "."))
        else:
            gain = cons(b.fen(), best.pv[:12], us)          # only what the shown line (12 plies) proves
            mat_us = sum(VAL.get(x.piece_type, 0) * (1 if x.color == us else -1) for x in b.piece_map().values())
            if gain and mat_us < 0 and not gain.startswith("mate") and "back" not in gain:
                from .material import outcome as _oc2
                if _oc2(b.fen(), best.pv[:12], us).net <= -mat_us:
                    gain = "back " + gain      # the side was down material and the line only restores it
            if gain and not gain.startswith("mate"):
                from .material import outcome as _oc3
                from .coach_view import _concrete_loss as _cl3
                if _oc3(b.fen(), best.pv[:7], us).net < 1 or _oc3(b.fen(), best.pv[:12], us).net < 1 or \
                        _cl3(b.fen(), chess.Move.from_uci(best.pv[0]), list(best.pv[:12]), us, "") == "GIVEN":
                    gain = None               # not won by force: late in the line, or pawns pushed into the capture
                try:                          # an extra pawn the engine does not value is not won by force
                    if gain and not gain.startswith("mate") and before and before.best and before.best.value is not None \
                            and before.best.value < 70 * min(_oc3(b.fen(), best.pv[:12], us).net, 3):
                        gain = None
                except Exception:    # noqa: BLE001
                    pass
                try:                          # the played move wins as much: the gain is no difference
                    if gain and after and after.lines and after.lines[0].pv and \
                            _oc3(b.fen(), [mv.uci()] + list(after.lines[0].pv[:8]), us).net >= _oc3(b.fen(), best.pv[:9], us).net:
                        gain = None
                except Exception:    # noqa: BLE001
                    pass
            if best.mate is not None and best.mate > 0:
                gain = f"mate in {best.mate}"
            try:
                pw_ = max(0, before.best.value + (after.lines[0].value if after and after.lines else 0)) / 100
            except Exception:    # noqa: BLE001
                pw_ = 0
            cost_ = (f" (it costs about {pw_:.1f} pawns)" if 0.3 <= pw_ < 9 else "")
            parts.append(f"{san} is {'an' if cls == 'inaccuracy' else 'a'} {cls}{cost_}. Better was {bsan}"
                         + (f", which {'mates' if gain == 'mate' else ('forces ' + gain) if gain.startswith('mate in') else 'wins ' + gain}"
                            if gain else "") + ".")
    a = b.copy(stack=False)
    a.push(mv)
    if a.is_checkmate():
        return f"{san} is checkmate.", None, None
    rep = after.lines[0] if after and after.lines else None
    if rep and rep.pv and cls not in ("best", "good"):
        rsan = a.san(chess.Move.from_uci(rep.pv[0]))
        # counted from before the move played, never from before the opponent's last capture
        from .material import outcome as _oc, forcing_cut
        oc_played = _oc(b.fen(), forcing_cut(b.fen(), [mv.uci()] + list(rep.pv), 7), not us)   # the immediate consequence of the move
        loss_what = oc_played.words() if oc_played.gain else None
        try:
            drop_ = before.best.value + rep.value if before and before.best else None
        except Exception:    # noqa: BLE001
            drop_ = None
        if loss_what and not oc_played.mate and drop_ is not None and drop_ < 60 * min(oc_played.net, 3):
            loss_what = None                  # the eval does not show that much material lost
        if loss_what and not oc_played.mate:
            from .coach_view import _concrete_loss
            if _concrete_loss(b.fen(), mv, [mv.uci()] + [x["uci"] for x in line_moves(a.fen(), rep.pv)], not us, "") == "GIVEN":
                loss_what = None              # only pawns their owner pushed into the capture
        if loss_what and not oc_played.mate and before and before.best and before.best.pv:
            from .coach_view import _won_squares
            ls_ = _won_squares(b.fen(), forcing_cut(b.fen(), [mv.uci()] + list(rep.pv), 7), not us)
            if ls_ and ls_ <= _won_squares(b.fen(), list(before.best.pv[:12]), not us):
                loss_what = None              # the same material falls after the better move too
        oc_full_ = _oc(b.fen(), [mv.uci()] + [x["uci"] for x in line_moves(a.fen(), rep.pv)], not us)
        if loss_what and not oc_played.mate and oc_full_.net < 1:
            loss_what = None                  # the line shown gives it back: nothing to name
        elif loss_what and not oc_played.mate and not oc_played.promoted and oc_full_.gain and \
                (drop_ is None or drop_ >= 60 * min(oc_full_.net, 3)):
            oc_played = oc_full_              # one count per move: the amount at the end of the line shown
            loss_what = oc_played.words()
        if loss_what and before and before.best and before.best.pv:
            # the same material is lost after the better move too: it is not what this move gives away
            nb_ = max(0, _oc(b.fen(), before.best.pv[:12], not us).net)
            if nb_ >= oc_played.net:
                loss_what = None
            elif nb_ >= 1:
                d_ = oc_played.net - nb_          # name only what this move gives away beyond the better move
                loss_what = "a pawn" if d_ == 1 else f"{d_} pawns' worth of material"
        ld = lost_defender(b, mv)
        idea = [x for x in answer_idea(a.fen(), rep.pv, not us) if not x.startswith("(") and not x.startswith("it wins")][:2]
        try:                                  # a pawn that lands on the 7th rank: queening threat (and a fork)
            r0_ = chess.Move.from_uci(rep.pv[0])
            if a.piece_type_at(r0_.from_square) == chess.PAWN and not r0_.promotion and \
                    chess.square_rank(r0_.to_square) == (6 if not us else 1):
                a7_ = a.copy(stack=False); a7_.push(r0_)
                qs_ = chess.square(chess.square_file(r0_.to_square), 7 if not us else 0)
                hit_ = [t for t in a7_.attacks(r0_.to_square) if a7_.piece_at(t) and a7_.piece_at(t).color == us
                        and a7_.piece_type_at(t) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
                w_ = f"the pawn on {chess.square_name(r0_.to_square)} threatens to queen on {chess.square_name(qs_)}"
                if hit_:
                    w_ += f" and attacks the {chess.piece_name(a7_.piece_type_at(hit_[0]))} on {chess.square_name(hit_[0])}"
                idea = [w_] + [x for x in idea if "passed pawn" not in x][:1]
        except Exception:    # noqa: BLE001
            pass
        # the opponent's threat along the refutation: "then f4 threatens f5, trapping the bishop on g6"
        try:
            from .line_effect import _threat_after
            tb_ = a.copy(stack=False)
            for k_, u_ in enumerate(rep.pv[:6]):
                m_ = chess.Move.from_uci(u_)
                if m_ not in tb_.legal_moves:
                    break
                if tb_.turn != us and not tb_.is_capture(m_):
                    th_ = _threat_after(tb_, m_)
                    if th_ and th_.startswith("it threatens"):
                        idea = [f"then {tb_.san(m_)} " + th_.replace("it threatens", "threatens", 1)] + idea[:1]
                        break
                tb_.push(m_)
        except Exception:    # noqa: BLE001
            pass
        mate_in = rep.mate if rep.mate is not None and rep.mate > 0 else None
        r0x_ = chess.Move.from_uci(rep.pv[0])
        recap_ = a.is_capture(r0x_) and r0x_.to_square == mv.to_square
        refute = dict(name=(f"After {san}: {rsan}" if recap_ else f"Why {san} fails: {rsan}"), kind="refutation", start=b.fen(),
                      moves=[dict(san=san, uci=mv.uci(), fen=a.fen())] + line_moves(a.fen(), rep.pv))
        if mate_in:
            parts.append(f"It allows mate in {mate_in}: {line_san(a.fen(), rep.pv, 2 * mate_in)}.")
        elif loss_what and oc_played.promoted and not oc_played.won:
            parts.append(f"After {rsan} the opponent's pawn promotes on {oc_played.promoted[0][0]}: "
                         f"{line_san(a.fen(), rep.pv, max(8, oc_played.plies - 1))}.")
        elif loss_what:
            parts.append(f"The answer {rsan} wins {loss_what} for the opponent: "
                         f"{line_san(a.fen(), rep.pv, max(8, oc_played.plies - 1))}.")
        else:
            parts.append(f"After {san}, the opponent answers {rsan} ({line_san(a.fen(), rep.pv, 5)})"
                         + (": " + "; ".join(x.replace("it ", "", 1).replace("the enemy king", "your king").replace("the opponent", "you").replace("enemy king", "your king")
                                              for x in idea) if idea else
                            "")
                         + ".")
        # the "problem" sentence must be about what the refutation actually goes after
        hit = set()
        rb = a.copy(stack=False)
        for u in rep.pv[:4]:
            try:
                rm = chess.Move.from_uci(u)
            except ValueError:
                break
            if rm not in rb.legal_moves:
                break
            if rb.turn != us:
                hit.add(rm.to_square)
                rb2 = rb.copy(stack=False)
                rb2.push(rm)
                hit |= set(rb2.attacks(rm.to_square))
            rb.push(rm)
        if ld:
            m_ = _re_sq.search(ld)
            if m_ and chess.parse_square(m_.group(1)) not in hit:
                ld = None
        tr = trapped_by(b, mv, rep.pv)
        guard = None
        try:
            r0_ = chess.Move.from_uci(rep.pv[0])
            if (r0_.to_square in b.attacks(mv.from_square) and r0_.to_square not in a.attacks(mv.to_square)
                    and a.piece_type_at(r0_.from_square) is not None and not a.is_capture(r0_)):
                c_ = a.copy(stack=False)
                c_.push(r0_)
                hits = [t for t in c_.attacks(r0_.to_square) if c_.color_at(t) == us
                        and c_.piece_type_at(t) not in (chess.PAWN, chess.KING)]
                if c_.is_check() or len(hits) >= 1:
                    what_ = (" with check" if c_.is_check() else "") + (
                        " and hits " + " and ".join(f"the {PIECE_NAMES[c_.piece_type_at(t)]} on {chess.square_name(t)}"
                                                    for t in sorted(hits, key=lambda t: -VAL.get(c_.piece_type_at(t), 0))[:2])
                        if hits else "")
                    guard = (f"no longer guards {chess.square_name(r0_.to_square)}: {rsan} lands there{what_}")
        except (ValueError, IndexError):
            guard = None
        if tr:
            parts.append(f"The problem: {san} {tr}.")
        elif guard:
            parts.append(f"The problem: {san} {guard}.")
        elif ld:
            parts.append(f"The problem: {san} {ld.replace('it ', '', 1)}.")
        else:
            r0 = chess.Move.from_uci(rep.pv[0])
            if a.is_capture(r0):
                pin = pinned_defender(a, r0.to_square, us)
                try:
                    from .material import outcome as _ocp
                    won_ = _ocp(a.fen(), list(rep.pv[:12]), not us).net >= 1   # the shown line really keeps it
                except Exception:    # noqa: BLE001
                    won_ = False
                if pin and won_:
                    parts.append(f"The point: {pin}, so {rsan} wins material.")
        # what changes, in plans: the opponent's plan after the refutation against ours after the better move
        if cls in ("mistake", "blunder") and not mate_in and best and best.pv:
            try:
                from . import explain as XP
                sd_us, sd_them = ("white", "black") if us == chess.WHITE else ("black", "white")
                theirs = [f for f in XP.line_plan(a.fen(), list(rep.pv[:12]), 12, base_fen=b.fen()).get(sd_them, {}).get("facts", [])
                          if not f.startswith("castles") and not re.search(r"\b[a-h][1-8]-[a-h][1-8]", f)][:2]   # no route lists
                ours = [f for f in XP.line_plan(b.fen(), best.pv, 12).get(sd_us, {}).get("facts", [])
                        if not f.startswith("castles") and not re.search(r"\b[a-h][1-8]-[a-h][1-8]", f)][:1]
                bsan = b.san(chess.Move.from_uci(best.pv[0]))
                if not loss_what:
                    theirs = [f for f in theirs if " wins " not in f and not f.startswith("wins")]   # rejected above
                if theirs:
                    parts.append(f"What changes: after {rsan} " + ", ".join(
                        x.replace("it ", "the opponent ", 1) if x.startswith("it ") else "the opponent's " + x[4:]
                        if x.startswith("the ") else x for x in theirs)
                        + (f"; with {bsan} instead, your " + ours[0][4:] if ours and ours[0].startswith("the ") else "")
                        + ".")
            except Exception:    # noqa: BLE001
                pass
    return " ".join(parts), best_line, refute


_re_sq = __import__("re").compile(r" on ([a-h][1-8])")


def _safe_squares(b: chess.Board, sq: int) -> list[int]:
    """Squares the piece on `sq` can move to without being lost (static exchange), side to move = its owner."""
    from .tactic_words import see_square
    col = b.color_at(sq)
    x = b.copy(stack=False)
    x.turn = col
    out = []
    for m in x.legal_moves:
        if m.from_square != sq:
            continue
        y = x.copy(stack=False)
        y.push(m)
        if see_square(y, m.to_square, not col) <= 0:
            out.append(m.to_square)
    return out


def trapped_by(b: chess.Board, mv: chess.Move, pv: list[str]) -> str | None:
    """The move took away the only escape square of one of its own pieces, and the refutation attacks that piece:
    'takes e3 away from the knight on g4: after ...h5 it has no safe square'."""
    from .tactic_words import see_square
    us = b.turn
    a = b.copy(stack=False)
    a.push(mv)
    if not pv:
        return None
    try:
        r0 = chess.Move.from_uci(pv[0])
    except ValueError:
        return None
    if r0 not in a.legal_moves:
        return None
    c = a.copy(stack=False)
    c.push(r0)
    for sq in chess.SquareSet(c.occupied_co[us]):
        pt = c.piece_type_at(sq)
        if pt in (chess.KING, chess.PAWN) or sq == mv.to_square:
            continue
        if not (c.attackers(not us, sq) and see_square(c, sq, not us) > 0):
            continue
        safe = _safe_squares(c, sq)
        if len(safe) > 1:
            continue
        # would the square the move occupied have been an escape without the move?
        if chess.Move(sq, mv.to_square) in b.pseudo_legal_moves and sq != mv.from_square:
            if True:
                left = (f"its only safe square is {chess.square_name(safe[0])}" if safe else "it has no safe square left")
                return (f"takes {chess.square_name(mv.to_square)} away from the {chess.piece_name(pt)} on "
                        f"{chess.square_name(sq)}: after {a.san(r0)} {left}")
    return None


def route(b: chess.Board, frm: int, to: int, max_len: int = 3) -> list[int] | None:
    """Shortest route of the piece on `frm` to `to` (at most max_len moves) over empty squares that no enemy pawn
    attacks (the last square may hold an enemy piece). Returns the squares after `frm`, or None."""
    p = b.piece_at(frm)
    if p is None or p.piece_type == chess.PAWN:
        return None
    col = p.color
    enemy_pawn_att = chess.SquareSet()
    for q in b.pieces(chess.PAWN, not col):
        enemy_pawn_att |= b.attacks(q)
    base = b.copy(stack=False)
    base.remove_piece_at(frm)
    prev, frontier = {frm: None}, [frm]
    for _ in range(max_len):
        nxt = []
        for s in frontier:
            base.set_piece_at(s, p)
            att = base.attacks(s)
            base.remove_piece_at(s)
            for t in att:
                if t in prev or base.color_at(t) == col:
                    continue
                if t != to and (base.piece_at(t) is not None or t in enemy_pawn_att):
                    continue
                prev[t] = s
                if t == to:
                    path = [t]
                    while prev[path[-1]] != frm:
                        path.append(prev[path[-1]])
                    return list(reversed(path))
                nxt.append(t)
        frontier = nxt
    return None


def _route_arrows(b: chess.Board, frm: int, to: int, color: str) -> list[dict]:
    r = route(b, frm, to)
    if not r:
        return [dict(_arrow(chess.square_name(frm) + chess.square_name(to), color), dash=True)]
    pts = [frm] + r
    return [dict(_arrow(chess.square_name(a) + chess.square_name(c), color), dash=True) for a, c in zip(pts, pts[1:])]


def _is_passed(b: chess.Board, sq: int) -> bool:
    p = b.piece_at(sq)
    if not p or p.piece_type != chess.PAWN:
        return False
    f, r = chess.square_file(sq), chess.square_rank(sq)
    ahead = range(r + 1, 8) if p.color == chess.WHITE else range(r - 1, -1, -1)
    return not any(b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, not p.color)
                   for ff in (f - 1, f, f + 1) if 0 <= ff <= 7 for rr in ahead)


def exchange_end(fen: str, pv: list[str], max_plies: int = 8) -> chess.Board:
    """The board after the captures at the start of a line (an exchange in progress), and nothing else: checks and
    quiet moves stop it. If the exchange is still going on at the end of the line, the board shown is kept.
    Used so a card is not read in the middle of an exchange."""
    b = chess.Board(fen)
    for k, u in enumerate(pv[:max_plies]):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves or not b.is_capture(m):
            break
        b.push(m)
    else:
        return chess.Board(fen)
    # a card is read after an exchange, not after half a sacrifice: the material must be (nearly) level again
    b0_ = chess.Board(fen)
    def _m(x):
        return sum(VAL.get(p.piece_type, 0) * (1 if p.color else -1) for p in x.piece_map().values())
    if (_m(b) - _m(b0_)) * (1 if b0_.turn == chess.WHITE else -1) <= -2:
        b0_.sacrifice = True            # the side to move gives material for something the board does not show yet
        return b0_
    return b


def traps(b: chess.Board, after: chess.Board, limit: int = 1) -> list[str]:
    """Natural replies of the opponent (developing moves, captures, castling) that walk into mate in one."""
    out = []
    side = "White" if after.turn == chess.WHITE else "Black"
    dots = "" if after.turn == chess.WHITE else "..."

    def _rank(r):
        pt_ = after.piece_type_at(r.from_square)
        return (0 if pt_ == chess.KNIGHT else 1 if after.is_castling(r) else 2 if pt_ == chess.BISHOP else 3)
    for r in sorted(after.legal_moves, key=_rank):
        pt = after.piece_type_at(r.from_square)
        natural = after.is_capture(r) or after.is_castling(r) or (pt in (chess.KNIGHT, chess.BISHOP) and
                                                                  chess.square_rank(r.from_square) in (0, 7))
        if not natural:
            continue
        x = after.copy(stack=False)
        x.push(r)
        for m in x.legal_moves:
            x.push(m)
            mate = x.is_checkmate()
            x.pop()
            if mate:
                out.append(f"for {side}: if {dots}{after.san(r)}??, then {x.san(m)} is mate")
                break
        if len(out) >= limit:
            break
    return out


def _stops_advance(b: chess.Board, m: chess.Move) -> str | None:
    """A pawn move that takes control of the square an enemy pawn wanted to advance to (...a5 stops b4)."""
    us = b.turn
    a = b.copy(stack=False)
    a.push(m)
    d = -8 if us else 8                      # the enemy pawn's direction
    for t in a.attacks(m.to_square):
        if a.piece_at(t) is not None or b.is_attacked_by(us, t) and any(
                b.piece_at(x) == chess.Piece(chess.PAWN, us) for x in b.attackers(us, t)):
            continue
        for back in (t - d, t - 2 * d):
            if 0 <= back < 64 and a.piece_at(back) == chess.Piece(chess.PAWN, not us) and \
                    chess.square_file(back) == chess.square_file(t):
                if back == t - 2 * d and (a.piece_at(t - d) is not None or
                                          chess.square_rank(back) != (6 if us else 1)):
                    continue
                if a.is_attacked_by(not us, t):
                    continue                   # the push is still possible: the square is covered by the other side
                return chess.square_name(t)
    return None


def _supported_advance(a: chess.Board, m: chess.Move, us: chess.Color) -> int | None:
    """The pawn now covers a square that a neighbouring own pawn can advance to (a3 prepares b4)."""
    d = 8 if us else -8
    for t in a.attacks(m.to_square):
        if chess.square_file(t) == chess.square_file(m.to_square) or a.piece_at(t) is not None:
            continue
        if not a.is_attacked_by(not us, t):
            continue                          # the push was possible anyway: nothing is prepared
        if a.piece_at(t - d) == chess.Piece(chess.PAWN, us):
            return t
        start_rank = 1 if us else 6
        if 0 <= t - 2 * d < 64 and a.piece_at(t - 2 * d) == chess.Piece(chess.PAWN, us) and \
                chess.square_rank(t - 2 * d) == start_rank and a.piece_at(t - d) is None:
            return t
    return None


def _mate_threat(a: chess.Board, us: chess.Color) -> str | None:
    """After our move, would we mate next move if the opponent passed? Returns the mating move."""
    if a.is_check():
        return None
    x = a.copy(stack=False)
    x.push(chess.Move.null())
    for mm in x.legal_moves:
        if x.gives_check(mm):
            y = x.copy(stack=False)
            y.push(mm)
            if y.is_checkmate():
                return x.san(mm)
    return None


def _vacated_for(b: chess.Board, m: chess.Move) -> str | None:
    """A pawn move that frees its square for an own piece (a3 to make room for Ba2)."""
    us = b.turn
    a = b.copy(stack=False)
    a.push(m)
    a.turn = us
    for x in a.legal_moves:
        if x.to_square == m.from_square and a.piece_type_at(x.from_square) in (chess.BISHOP, chess.KNIGHT):
            y = a.copy(stack=False)
            y.push(x)
            if len(y.attacks(x.to_square)) < len(a.attacks(x.from_square)) + 2:
                continue                 # no real gain in scope: not the reason for the pawn move
            if any(a.piece_type_at(q_) == chess.PAWN for q_ in a.attackers(not us, m.from_square)):
                continue                 # an enemy pawn covers the square: the piece cannot use it
            return (f"makes room for the {PIECE_NAMES[a.piece_type_at(x.from_square)]} on "
                    f"{chess.square_name(m.from_square)}")
    return None


def _checks_avoided(b: chess.Board, m: chess.Move) -> str | None:
    """A king move that steps out of enemy checks (knight forks, diagonals) that were available before."""
    us = b.turn

    def checks(board):
        x = board.copy(stack=False)
        x.turn = not us
        x.ep_square = None
        if x.is_check():
            return set()
        out = set()
        for c in x.legal_moves:
            if not x.gives_check(c):
                continue
            y = x.copy(stack=False); y.push(c)
            att = y.attackers(us, c.to_square)
            if not att or (all(y.piece_type_at(t) == chess.KING for t in att) and y.is_attacked_by(not us, c.to_square)):
                out.add(x.san(c))                  # only checks that do not simply hang the checking piece
        return out
    before = checks(b)
    a = b.copy(stack=False)
    a.push(m)
    after = checks(a)
    gone = sorted(before - after)
    if gone and len(after) < len(before):
        return f"steps out of possible checks ({', '.join(gone[:2])})"
    return None


_SUPPORT_SAID = [False]       # the explanation of "prepares X" is given once per game


def move_purpose(b: chess.Board, m: chess.Move) -> str:
    """A few words on what a move does, read from the board."""
    from .tactic_words import see_square
    from . import endgame_ideas as EG
    pt = b.piece_type_at(m.from_square)
    us = b.turn
    if b.is_castling(m):
        return "castles: the king to safety, the rook into play"
    a = b.copy(stack=False)
    a.push(m)
    if a.is_checkmate():
        return "mate"
    words = []
    cap = b.piece_type_at(m.to_square) if not b.is_en_passant(m) else chess.PAWN
    if cap:
        recap = any(True for _ in a.attackers(not us, m.to_square))
        words.append(("trades " if recap and VAL.get(cap) == VAL.get(pt) else "takes ") + f"the {PIECE_NAMES[cap]}")
    if m.promotion:
        words.append("promotes")
    if a.is_check():
        words.append("check")
    mt_ = _mate_threat(a, us)
    if mt_:
        words.append(f"threatens mate ({mt_})")
    if pt == chess.PAWN and not cap and b.is_attacked_by(not us, m.from_square) and \
            not b.is_attacked_by(us, m.from_square) and \
            not any(a.piece_type_at(x_) == chess.PAWN for x_ in a.attackers(not us, m.to_square)) and \
            (not a.is_attacked_by(not us, m.to_square) or a.is_attacked_by(us, m.to_square)):
        att_ = [a_ for a_ in b.attackers(not us, m.from_square)]
        words.append(f"the attacked pawn steps away from the {PIECE_NAMES[b.piece_type_at(att_[0])]}")
        return "; ".join(words)             # saving the pawn is the point; no other label
    # new attacks on enemy pieces (undefended, or worth more than the attacker)
    if not cap:
        new = [t for t in a.attacks(m.to_square) if a.color_at(t) == (not us) and a.piece_type_at(t) != chess.KING
               and (VAL.get(a.piece_type_at(t), 0) > VAL.get(pt, 0) or not a.attackers(not us, t))
               and a.piece_type_at(t) != chess.PAWN]
        if new:
            t = max(new, key=lambda x: VAL.get(a.piece_type_at(x), 0))
            words.append(f"attacks the {PIECE_NAMES[a.piece_type_at(t)]} on {chess.square_name(t)}")
    # it saves an attacked piece
    if pt not in (chess.KING, chess.PAWN) and not cap and see_square(b, m.from_square, not us) > 0 and \
            see_square(a, m.to_square, not us) <= 0:
        words.append(f"moves the attacked {PIECE_NAMES[pt]} to safety")
    # it defends a piece that was hanging
    if not words:
        for sq in chess.SquareSet(b.occupied_co[us]):
            if sq in (m.from_square,) or b.piece_type_at(sq) == chess.KING:
                continue
            if see_square(b, sq, not us) > 0 and see_square(a, sq, not us) <= 0:
                blocks = any(m.to_square in chess.SquareSet(chess.between(at, sq)) for at in b.attackers(not us, sq))
                if sq in a.attacks(m.to_square):
                    words.append(f"defends the {PIECE_NAMES[b.piece_type_at(sq)]} on {chess.square_name(sq)}")
                elif blocks:
                    words.append(f"blocks the attack on the {PIECE_NAMES[b.piece_type_at(sq)]} on {chess.square_name(sq)}")
                else:
                    continue                          # it helps some other way (a counter-attack): no "defends"
                break
    if not words:
        phase_end = not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
        r = EG.move_reason(b, m) if phase_end else None
        if r:
            words.append(r.replace("it ", "", 1))
        elif pt in (chess.KNIGHT, chess.BISHOP) and b.fullmove_number <= 15 and m.from_square in (
                (chess.B1, chess.G1, chess.C1, chess.F1) if us else (chess.B8, chess.G8, chess.C8, chess.F8)):
            words.append(f"develops the {PIECE_NAMES[pt]}")
        elif pt == chess.PAWN and m.from_square in [x if isinstance(x, int) else x.get("square")
                                                   for x in ST.analyse(b)["features"][us]["passed"]]:
            words.append("pushes the passed pawn")
        elif pt == chess.ROOK and chess.square_rank(m.to_square) == (6 if us else 1):
            words.append("rook to the 7th rank")
        elif pt == chess.PAWN and m.to_square in (chess.D4, chess.E4, chess.D5, chess.E5) and \
                chess.square_rank(m.from_square) in ((1, 2) if us else (6, 5)):
            words.append(f"occupies the centre with the pawn on {chess.square_name(m.to_square)}")
        elif pt == chess.PAWN and _opens_bishop(b, a, m, us):
            words.append(_opens_bishop(b, a, m, us))
        elif pt == chess.PAWN and _supported_advance(a, m, us):
            t = _supported_advance(a, m, us)
            words.append(f"prepares {chess.square_name(t)}" + ("" if _SUPPORT_SAID[0] else " (the pawn will be supported there)"))
            _SUPPORT_SAID[0] = True
        elif pt == chess.PAWN and any(a.piece_at(t) == chess.Piece(chess.PAWN, not us) for t in a.attacks(m.to_square)):
            t = next(t for t in a.attacks(m.to_square) if a.piece_at(t) == chess.Piece(chess.PAWN, not us))
            words.append(f"challenges the pawn on {chess.square_name(t)} (a pawn lever)")
        elif pt == chess.PAWN and b.king(not us) is not None and \
                abs(chess.square_file(m.to_square) - chess.square_file(b.king(not us))) <= 1 and \
                chess.square_file(b.king(not us)) in (0, 1, 2, 5, 6, 7) and \
                (chess.square_rank(m.to_square) if us else 7 - chess.square_rank(m.to_square)) >= 3 and \
                b.pieces(chess.QUEEN, us) and (b.king(us) is None or
                    abs(chess.square_file(b.king(us)) - chess.square_file(b.king(not us))) >= 3) and \
                ((chess.square_rank(m.to_square) if us else 7 - chess.square_rank(m.to_square)) >= 4 or
                 any(chess.square_file(t) in (chess.square_file(m.to_square) - 1, chess.square_file(m.to_square) + 1)
                     and (chess.square_rank(t) if us else 7 - chess.square_rank(t)) >= 3 for t in b.pieces(chess.PAWN, us))):
            words.append("storms the enemy king with the pawn")
        elif pt == chess.PAWN and _vacated_for(b, m):
            words.append(_vacated_for(b, m))
        elif pt == chess.PAWN and b.king(us) is not None and chess.square_distance(m.from_square, b.king(us)) <= 2 \
                and chess.square_file(m.from_square) in (0, 1, 6, 7) and b.pieces(chess.QUEEN, not us):
            words.append("makes room for the king (luft) or gains space by the king")
        else:
            ks = decide.kinds_of(b.fen(), m.uci()) - {"prophylaxis"}
            if ks:
                k = sorted(ks)[0]
                txt = decide.KIND_TEXT.get(k, k)
                if k == "attack":
                    txt = decide._wing_text(b, m)
                if k == "outpost":
                    if _pawn_hits(a, m.to_square, not us):
                        txt = ""                  # an enemy pawn can chase it: not a strong square
                if k == "passed" and not (pt == chess.PAWN and _is_passed(b, m.from_square)):
                    if pt == chess.PAWN:
                        wing_ = (0, 1, 2, 3) if chess.square_file(m.from_square) <= 3 else (4, 5, 6, 7)
                        mine_ = sum(1 for p_ in b.pieces(chess.PAWN, us) if chess.square_file(p_) in wing_)
                        theirs_ = sum(1 for p_ in b.pieces(chess.PAWN, not us) if chess.square_file(p_) in wing_)
                        txt = "advances the pawn majority" if mine_ > theirs_ else ""
                    else:
                        txt = f"improves the {PIECE_NAMES[pt]}"
                if k == "file" and chess.square_file(m.from_square) == chess.square_file(m.to_square):
                    txt = f"advances the rook on the {chess.FILE_NAMES[chess.square_file(m.to_square)]}-file"
                if txt:
                    words.append(txt)
            elif "prophylaxis" in decide.kinds_of(b.fen(), m.uci()):
                pass                              # an unnamed idea says nothing: leave it out
            elif pt == chess.PAWN and _stops_advance(b, m):
                words.append(f"stops {_stops_advance(b, m)}")
            elif pt == chess.PAWN:
                if (chess.square_rank(m.to_square) >= 4 if us else chess.square_rank(m.to_square) <= 3):
                    words.append("gains space")
            elif pt == chess.KING:
                to = m.to_square
                corner = chess.square_rank(to) in ((0, 1) if us else (6, 7)) and chess.square_file(to) in (0, 7)
                if b.is_check():
                    words.append("gets the king out of check")
                elif phase_end and (chess.square_distance(to, chess.E4) + chess.square_distance(to, chess.D5) <
                                    chess.square_distance(m.from_square, chess.E4) + chess.square_distance(m.from_square, chess.D5)
                                    or (chess.square_rank(to) > chess.square_rank(m.from_square)) == us
                                    and chess.square_rank(to) != chess.square_rank(m.from_square)):
                    words.append("brings the king closer to the action")
                elif phase_end and (chess.square_rank(to) < chess.square_rank(m.from_square)) == us \
                        and chess.square_rank(to) != chess.square_rank(m.from_square):
                    words.append("a king move back (it waits or defends)")
                elif _checks_avoided(b, m):
                    words.append(_checks_avoided(b, m))
                elif corner:
                    words.append("steps the king into the corner, off the lines the opponent's pieces use")
                else:
                    words.append(f"brings the king to {chess.square_name(to)}")
            else:
                words.append(f"improves the {PIECE_NAMES[pt]}")
    return ", ".join(words)


def next_moves(fen: str, pv: list[str], col: chess.Color, color: str, n: int = 3) -> list[dict]:
    """The engine's next n moves for one side, each with its purpose and a numbered arrow (the blue plan)."""
    b, out = chess.Board(fen), []
    for u in pv[:2 * n + 1]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if b.turn == col:
            last = b.peek() if b.move_stack else None
            purpose = move_purpose(b, m)
            last_cap = False
            if last is not None:
                b.pop()
                last_cap = b.is_capture(last)
                b.push(last)
            if last is not None and last_cap and last.to_square == m.to_square and b.is_capture(m):
                purpose = "takes back" + (", check" if b.gives_check(m) else "")
            out.append(dict(san=b.san(m), uci=u, purpose=purpose, fen=b.fen(),
                            arrow=dict(_arrow(u, color, str(len(out) + 1)), layer="plan")))
            if len(out) >= n:
                break
        b.push(m)
    return out


def plan_arrows(d: dict, cl: list[dict], steps: list[dict], nm: list[dict] | None = None) -> tuple[list, list, list]:
    """Arrows for the threat and for each long-term step (routes over several moves), plus whether the engine's next
    moves (nm) carry a step out."""
    b = chess.Board(d["fen"])
    us = b.turn
    arrows, marks, per_step = [], {}, []
    th = next((x for x in cl if x["type"] == "threat"), None)
    if th and th.get("line"):
        arrows.append(dict(_arrow(th["line"][0], COLORS["threat"]), layer="threat"))
    for s in steps:
        sa, sm = [], {}
        if s.get("move"):
            sa.append(dict(_arrow(s["move"], COLORS["step"]), dash=True))
        elif s.get("square"):
            sq = chess.parse_square(s["square"])
            mt = __import__("re").search(r"from ([a-h][1-8]) to", s["text"])
            frm = chess.parse_square(mt.group(1)) if mt else None
            if frm is None:
                best_d = 99
                for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                    for p in b.pieces(pt, us):
                        r = route(b, p, sq)
                        dd = (len(r) if r else 9) + (0 if pt == chess.KNIGHT else 0.5)
                        if p != sq and dd < best_d:
                            best_d, frm = dd, p
            if frm is not None and frm != sq:
                sa += _route_arrows(b, frm, sq, COLORS["step"])
            sm[s["square"]] = "hl"
        elif s.get("file"):
            rooks = list(b.pieces(chess.ROOK, us))
            if rooks:
                r0 = rooks[0]
                to = chess.square(chess.FILE_NAMES.index(s["file"]), chess.square_rank(r0))
                if to != r0:
                    sa += _route_arrows(b, r0, to, COLORS["step"])
            for rk in range(8):
                sm[f"{s['file']}{rk + 1}"] = "file"
        elif s.get("to"):
            t = chess.parse_square(s["to"])
            f, r = chess.square_file(t), chess.square_rank(t)
            step = -1 if us == chess.WHITE else 1
            rr = r + step
            while 0 <= rr <= 7:
                p = b.piece_at(chess.square(f, rr))
                if p:
                    if p.piece_type == chess.PAWN and p.color == us:
                        sa.append(dict(_arrow(chess.square_name(chess.square(f, rr)) + s["to"], COLORS["step"]), dash=True))
                    break
                rr += step
            sm[s["to"]] = "hl"
        elif s.get("opp_move"):
            sa.append(dict(_arrow(s["opp_move"], COLORS["threat"]), dash=True))
            sm[s["opp_move"][2:4]] = "hl"
        elif s.get("pawn"):
            p = chess.parse_square(s["pawn"])
            prom = chess.square(chess.square_file(p), 7 if us == chess.WHITE else 0)
            sa.append(dict(_arrow(s["pawn"] + chess.square_name(prom), COLORS["step"]), dash=True))
        elif s["step"] == "king" and b.king(us) is not None:
            tgt = chess.E4 if us == chess.WHITE else chess.E5
            sa += _route_arrows(b, b.king(us), tgt, COLORS["step"])
        # does the engine's next moves carry it out?
        when = None
        if nm and s.get("move"):
            when = next((k + 1 for k in range(len(nm)) if nm[k]["uci"] == s["move"]), None)
        elif nm and s.get("kind") and (s.get("square") or s.get("file") or s.get("to")):
            for k in range(len(nm)):
                if decide.step_hit(s, [(nm[k]["fen"], nm[k]["uci"])]):
                    when = k + 1
                    break
        txt_ = s["text"]
        if s["step"] in ("break",) and s.get("to") and s["to"] not in txt_ and "the break " in txt_:
            txt_ = txt_.replace("the break ", f"the break with the pawn to {s['to']} ", 1)
        per_step.append(dict(text=txt_, step=s["step"], kind=s.get("kind"), arrows=sa, marks=sm, engine_move=when))
        marks.update(sm)
    return arrows, marks, per_step


def extend_lines(pool: EnginePool, lines: list, fens: list[str], nodes: int, target: int = 10, rounds: int = 2) -> None:
    """Make short engine lines (the PV is often cut after a few moves) at least `target` plies long, by searching the
    position at their end; changes the lines in place."""
    for _ in range(rounds):
        todo = []
        for ln, f in zip(lines, fens):
            if not ln.pv or len(ln.pv) >= target:
                continue
            b = chess.Board(f)
            ok = True
            for u in ln.pv:
                try:
                    m = chess.Move.from_uci(u)
                except ValueError:
                    ok = False
                    break
                if m not in b.legal_moves:
                    ok = False
                    break
                b.push(m)
            if ok and not b.is_game_over():
                todo.append((ln, b.fen()))
        if not todo:
            return
        rs = pool.analyse(list(dict.fromkeys(f for _, f in todo)), nodes=nodes)
        got = dict(zip(list(dict.fromkeys(f for _, f in todo)), rs))
        for ln, f in todo:
            r = got.get(f)
            if r and r.best and r.best.pv:
                ln.pv = list(ln.pv) + list(r.best.pv[:target - len(ln.pv)])


def _filter_steps(b: chess.Board, steps: list[dict], nm: list[dict], pv: list[str] | None = None) -> list[dict]:
    """Keep the long-term steps consistent with the board and with the blue moves: no step that sends a piece
    somewhere else than the blue line does, no break against a pawn that is not on the board, and the threat is met
    by the blue move."""
    import re as _re
    us = b.turn
    blue_from = {}
    for x in nm or []:
        blue_from.setdefault(x["uci"][:2], x["uci"][2:4])
    out = []
    for s_ in steps:
        t = s_["text"]
        m = _re.search(r"from ([a-h][1-8]) to ([a-h][1-8])", t)
        if m and m.group(1) in blue_from and blue_from[m.group(1)] != m.group(2):
            continue
        m = _re.search(r"against (?:the pawns? on )?([a-h][1-8](?:,? (?:and )?[a-h][1-8])*)", t)
        if m and s_["step"] in ("break", "idea"):
            sqs = _re.findall(r"[a-h][1-8]", m.group(1))
            if not any(b.piece_at(chess.parse_square(q)) == chess.Piece(chess.PAWN, not us) for q in sqs):
                continue
        if s_["step"] == "defend" and nm:
            m = _re.match(r"meet the threat (\S+)", t)
            if m:
                th_san = m.group(1)
                later = [x["san"].rstrip("+#") for x in nm[1:4]]
                if pv:
                    try:
                        later += [s_.rstrip("+#") for s_ in b.variation_san([chess.Move.from_uci(u) for u in pv[:8]])
                                  .replace("...", ". ").split() if not s_[0].isdigit()]
                    except ValueError:
                        pass
                mv0 = chess.Move.from_uci(nm[0]["uci"])
                if th_san.rstrip("+#") in later:
                    # the engine's line lets the opponent carry out the "threat": say so, never "meets the threat"
                    s_ = dict(s_, text=f"the engine does not stop {th_san}: it plays {nm[0]['san']} and allows it, "
                                       f"for activity elsewhere", engine_move=1)
                elif b.is_capture(mv0):
                    s_ = dict(s_, text=f"first take on {chess.square_name(mv0.to_square)} with {nm[0]['san']}",
                              engine_move=1)
                else:
                    s_ = dict(s_, text=f"meet the threat {th_san} with {nm[0]['san']}", engine_move=1)
        out.append(s_)
    return out


def _fen_before(fen: str, d: dict, nm: list[dict], k: int) -> str:
    """The position before the engine's k-th own move (replaying the engine line)."""
    root = decide._root(d, "base")
    b = chess.Board(fen)
    if not root:
        return fen
    own = 0
    for u in root[0]["pv"]:
        m = chess.Move.from_uci(u)
        if b.turn == chess.Board(fen).turn:
            if own == k:
                return b.fen()
            own += 1
        b.push(m)
    return b.fen()


# ------------------------------------------------------------------------------------------------ the review
def _own_arrows(fen: str, pv: list[str], col: chess.Color, color: str, n: int = 3, layer: str = "plan") -> list[dict]:
    """Numbered arrows for the first n moves of one side in a line."""
    b, out, k = chess.Board(fen), [], 0
    for u in pv[:2 * n + 2]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if b.turn == col:
            k += 1
            out.append(dict(_arrow(u, color, str(k)), layer=layer))
            if k >= n:
                break
        b.push(m)
    return out


def _structure_steps(b: chess.Board, col: chess.Color, pv_fen: str, pv: list[str], color: str) -> tuple[str | None, list]:
    """The named pawn structure and its plans for one side (knowledge/structures), with arrows; plans that the
    engine's line also carries out come first and say so."""
    a = ST.analyse(b)
    name = a["named"][0]["name"] if a.get("named") else None
    own = []
    bb = chess.Board(pv_fen)
    for u in pv[:14]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in bb.legal_moves:
            break
        if bb.turn == col:
            own.append((bb.piece_type_at(m.from_square), m))
        bb.push(m)
    out = []
    for p in a["plans"].get(col, []):
        if p["source"].startswith("generic") and len(out) >= 2:
            continue
        arrows, marks, hit = [], {}, False
        if p["kind"] in ("outpost", "blockade") and p.get("squares"):
            sq = chess.parse_square(p["squares"][0])
            occ = b.piece_at(sq)
            if occ and occ.piece_type == chess.PAWN:
                continue
            frm, best_d = None, 99
            for pt in (chess.KNIGHT, chess.BISHOP):
                for q in b.pieces(pt, col):
                    dd = chess.square_distance(q, sq) + (0 if pt == chess.KNIGHT else 1)
                    if dd < best_d:
                        best_d, frm = dd, q
            if frm is not None and frm != sq:
                arrows.append(dict(_arrow(chess.square_name(frm) + p["squares"][0], color), dash=True))
            marks[p["squares"][0]] = "hl"
            hit = any(m.to_square == sq and pt != chess.PAWN for pt, m in own)
        elif p["kind"] in ("break", "majority") and p.get("to"):
            t = chess.parse_square(p["to"])
            step = -1 if col == chess.WHITE else 1
            rr = chess.square_rank(t) + step
            while 0 <= rr <= 7:
                q = b.piece_at(chess.square(chess.square_file(t), rr))
                if q:
                    if q.piece_type == chess.PAWN and q.color == col:
                        arrows.append(dict(_arrow(chess.square_name(chess.square(chess.square_file(t), rr)) + p["to"], color),
                                           dash=True))
                    break
                rr += step
            marks[p["to"]] = "hl"
            hit = any(m.to_square == t and pt == chess.PAWN for pt, m in own)
        elif p["kind"] == "file" and p.get("files"):
            f = p["files"][0]
            for rk in range(8):
                marks[f"{f}{rk + 1}"] = "file"
            rooks = list(b.pieces(chess.ROOK, col))
            if rooks:
                r0 = rooks[0]
                to = chess.square(chess.FILE_NAMES.index(f), chess.square_rank(r0))
                if to != r0:
                    arrows.append(dict(_arrow(chess.square_name(r0) + chess.square_name(to), color), dash=True))
            hit = any(pt == chess.ROOK and chess.FILE_NAMES[chess.square_file(m.to_square)] == f for pt, m in own)
        txt = p["text"].split(": a pawn break")[0].split(": A half-open")[0]
        mc = __import__("re").match(r"the opponent's chain ([a-h][1-8](?:-[a-h][1-8])+).*Base: ([a-h][1-8])", txt, __import__("re").S)
        if mc:
            txt = f"attack the enemy pawn chain {mc.group(1)} at its base, the pawn on {mc.group(2)}"
        txt = txt[0].upper() + txt[1:] if not __import__("re").match(r"[a-h][1-8]", txt) else txt
        out.append(dict(text=txt + (" (the engine's line goes for it)" if hit else ""),
                        arrows=arrows, marks=marks, engine=hit, named=not p["source"].startswith("generic")))
    out.sort(key=lambda x: (not x["engine"], not x["named"]))
    return name, out[:4]


def _cp_side(line, white_view: bool) -> float | None:
    """Centipawns for White from a line of the side to move (mate = +-10000)."""
    if line is None:
        return None
    v = line.cp if line.mate is None else (10000 if line.mate > 0 else -10000)
    return v if white_view else -v


def _sac_job(b: chess.Board, mv: chess.Move):
    """If the move leaves the moved piece en prise (static exchange loses), the opponent's natural capture."""
    from .tactic_words import hanging_after, see_move
    if see_move(b, mv) >= 0:
        return None
    h = hanging_after(b, mv)
    if not h or h[0] != mv.to_square:
        return None
    a = b.copy(stack=False)
    a.push(mv)
    caps = [m for m in a.legal_moves if m.to_square == mv.to_square]
    if not caps:
        return None
    from .tactic_words import VAL
    c = min(caps, key=lambda m: VAL[a.piece_type_at(m.from_square)])
    a.push(c)
    return dict(move=mv.uci(), capture=c.uci(), fen=a.fen(), san=b.san(mv), csan=_san_after(b, mv, c), piece=a.piece_type_at(c.to_square))


def _san_after(b, mv, c):
    a = b.copy(stack=False)
    a.push(mv)
    return a.san(c)


def _settle(pool, res, boards, moves, fens, nodes, say, most: int = 8) -> None:
    """The moves that matter, once more: every candidate and the move played get a full search of their own. A search that
    splits its effort over five moves can put the wrong one first, and then the advice and its reason are wrong too."""
    todo = []
    for i, mv in enumerate(moves):
        r0, r1 = res.get(fens[i]), res.get(fens[i + 1])
        if not (r0 and r0.lines and r1 and r1.lines) or boards[i + 1].is_game_over():
            continue
        e0, e1 = ev(r0.best, boards[i].turn), ev(r1.best, boards[i + 1].turn)
        d = (e0["wp"] - e1["wp"]) * (1 if boards[i].turn else -1)
        if d >= 5 and any(x.pv for x in r0.lines) and r0.best.mate is None:
            todo.append((d, i))
    todo = [i for _, i in sorted(todo, reverse=True)[:most]]
    if not todo:
        return
    say(f"settling {len(todo)} moves: every candidate gets its own search")
    jobs = {}
    for i in todo:
        for u in dict.fromkeys([x.pv[0] for x in res[fens[i]].lines[:4] if x.pv] + [moves[i].uci()]):
            b = boards[i].copy(stack=False)
            b.push_uci(u)
            if not b.is_game_over():
                jobs[(i, u)] = b.fen()
    fs = list(dict.fromkeys(jobs.values()))
    got = dict(zip(fs, pool.analyse(fs, nodes=nodes)))
    for i in todo:
        new = []
        for (k, u), f in jobs.items():
            r = got.get(f)
            if k != i or not r or not r.best:
                continue
            x = r.best
            new.append(type(x)(rank=0, cp=None if x.cp is None else -x.cp, mate=None if x.mate is None else -x.mate, pv=[u] + list(x.pv), depth=x.depth))
            if u == moves[i].uci() and i + 1 < len(fens) and res.get(fens[i + 1]):
                old = res[fens[i + 1]]
                old.lines = [x] + [y for y in old.lines if y.pv and x.pv and y.pv[0] != x.pv[0]]
        new.sort(key=lambda x: -x.value)
        for j, x in enumerate(new):
            x.rank = j + 1
        if len(new) >= 2:
            res[fens[i]].lines = new


# deep: the reference, minutes per game. fast: seconds per game; neighbouring positions share their search, so far fewer
# nodes are needed, and only doubtful moves are searched again.
DEPTH = {"deep": dict(nodes=None, multipv=5, verify=None, jump=None, block=0, extend=None, verify_max=None, deep_max=None),
         # max: for one game that matters; unstable positions need millions of nodes before the first choice settles
         "max": dict(nodes=600_000, multipv=5, verify=4_000_000, jump=8_000_000, block=0, extend=200_000, settle=10_000_000, verify_max=40, deep_max=16),
         "fast": dict(nodes=40_000, multipv=3, verify=150_000, jump=600_000, block=16, extend=8_000, verify_max=16, deep_max=6),
         "instant": dict(nodes=12_000, multipv=3, verify=60_000, jump=200_000, block=16, extend=3_000, verify_max=16, deep_max=4)}


def review_game(game: chess.pgn.Game, pool: EnginePool, nodes: int = 150_000, coach: str = "middlegame",
                side: str | None = None, progress=None, endgame_min_cp: int = 10, deep_max: int = 16,
                verify_max: int = 40, depth: str = "deep") -> dict:
    from . import book as BK
    from . import endgame_ideas as EG
    from .tactic_words import NAME as PNAME, motif
    from . import assess as AS
    from .line_effect import why_best
    t0 = time.time()
    _SUPPORT_SAID[0] = False
    say = progress or (lambda *_: None)
    moves = list(game.mainline_moves())
    clocks = [n.clock() for n in game.mainline()]
    boards = [game.board()]
    for m in moves:
        nb = boards[-1].copy()
        nb.push(m)
        boards.append(nb)
    fens = [x.fen() for x in boards]
    live = [f for f, x in zip(fens, boards) if not x.is_game_over()]
    say(f"engine: {len(live)} positions")
    if os.environ.get("REVIEW_MAIA", "1") != "0":
        import threading
        from . import maia as MAIA0
        threading.Thread(target=MAIA0._load, daemon=True).start()      # the human-move model loads while the engine works
    D = DEPTH[depth]
    nodes = D["nodes"] or nodes
    mpv, block = D["multipv"], D["block"]
    if D["verify_max"]:
        verify_max, deep_max = D["verify_max"], D["deep_max"]
    vnodes, jnodes = D["verify"] or max(nodes * 6, 900_000), D["jump"] or max(nodes * 40, 6_000_000)
    res = dict(zip(live, pool.analyse(live, nodes=nodes, multipv=mpv, shared=block)))
    # sharp positions get a deeper look: a mating attack or a long run of checks is where a short search misses
    # mates and misjudges which capture is best (at most deep_max positions, deep_nodes each)
    def _sharp(r_):
        if not r_ or not r_.lines or not r_.lines[0].pv:
            return False
        l0 = r_.lines[0]
        if l0.mate is not None:
            return True                      # a mate is re-searched so its length is right
        bb = chess.Board(r_.fen)
        checks = 0
        for u in l0.pv[:6]:
            try:
                mm = chess.Move.from_uci(u)
            except ValueError:
                break
            if mm not in bb.legal_moves:
                break
            checks += bb.gives_check(mm)
            bb.push(mm)
        return checks >= 2 or abs(l0.cp or 0) >= 300
    # every move that would get a mark (?!, ?, ??) is checked with a deeper search of the position before and after
    # it, so a mark is never the noise of a short search
    verify, small = [], []
    for i_, mv_ in enumerate(moves):
        r0_, r1_ = res.get(fens[i_]), res.get(fens[i_ + 1])
        if not (r0_ and r0_.best and r1_ and r1_.best) or boards[i_ + 1].is_game_over():
            continue
        e0_ = ev(r0_.best, boards[i_].turn == chess.WHITE)
        e1_ = ev(r1_.best, boards[i_ + 1].turn == chess.WHITE)
        m0_ = e0_["wp"] if boards[i_].turn else 100 - e0_["wp"]
        m1_ = e1_["wp"] if boards[i_].turn else 100 - e1_["wp"]
        if m0_ - m1_ >= 4.5:            # also for the first choice: then the search before it was too shallow
            verify += [fens[i_], fens[i_ + 1]]
        elif m1_ - m0_ >= 6 and i_ >= 1:
            # the position got better for the side that moved: the search before it was too shallow, and the
            # opponent's previous move may be the real mistake - check both with a deeper search
            verify += [fens[i_ - 1], fens[i_], fens[i_ + 1]]
        elif r0_.best.pv and r0_.best.pv[0] != mv_.uci() and not (boards[i_].pieces(chess.QUEEN, True) or
                                                                   boards[i_].pieces(chess.QUEEN, False)):
            # queenless positions: a "Y is a little more precise" verdict is checked too (after the marked moves)
            c0_ = (r0_.best.cp if r0_.best.mate is None else None)
            c1_ = (r1_.best.cp if r1_.best.mate is None else None)
            if c0_ is not None and c1_ is not None and c0_ + c1_ >= 25:   # side to move flips: c1 is the opponent's view
                small.append((c0_ + c1_, fens[i_], fens[i_ + 1]))
    small.sort(key=lambda x: -x[0])
    for _, a_, b_ in small:
        verify += [a_, b_]
    verify = list(dict.fromkeys(verify))[:verify_max + (24 if depth in ("deep", "max") else 0)]
    if verify:
        say(f"verifying {len(verify) // 2} marked moves with a deeper search")
        for f, r_ in zip(verify, pool.analyse(verify, nodes=vnodes, multipv=mpv, shared=block and 2)):
            if r_ and r_.lines:
                res[f] = r_
    # a best move that still gains a pawn or more after the deeper search: the shot was not seen from the move before.
    # Search those two positions much deeper, so the move that walked into it gets its mark
    jumps = []
    for i_, mv_ in enumerate(moves):
        if i_ < 1:
            continue
        r0_, r1_ = res.get(fens[i_]), res.get(fens[i_ + 1])
        if not (r0_ and r0_.best and r1_ and r1_.best) or r0_.best.mate is not None or r1_.best.mate is not None:
            continue
        if r0_.best.pv and r0_.best.pv[0] == mv_.uci():
            gain_ = -(r1_.best.cp or 0) - (r0_.best.cp or 0)     # side to move flips
            if gain_ >= 100:
                jumps.append((gain_, i_))
    jumps.sort(reverse=True)
    jf = list(dict.fromkeys(f for _, i_ in jumps[:4] for f in (fens[i_ - 1], fens[i_])))
    if jf:
        say(f"looking deeper at {len(jf)} positions before a hidden shot")
        for f, r_ in zip(jf, pool.analyse(jf, nodes=jnodes, multipv=mpv, shared=block and 2)):
            if r_ and r_.lines:
                res[f] = r_
    sharp = [f for f in live if _sharp(res.get(f)) and f not in verify]
    sharp.sort(key=lambda f: -abs(res[f].lines[0].cp or 0))
    deep_nodes = vnodes
    if sharp:
        say(f"deeper search: {len(sharp[:deep_max])} sharp positions")
        for f, r_ in zip(sharp[:deep_max], pool.analyse(sharp[:deep_max], nodes=deep_nodes, multipv=mpv, shared=block and 1)):
            if r_ and r_.lines:
                res[f] = r_
    if D.get("settle"):
        _settle(pool, res, boards, moves, fens, D["settle"], say)
    extend_lines(pool, [l_ for r_ in res.values() if r_ for l_ in r_.lines[:2]], [r_.fen for r_ in res.values() if r_
                                                                                  for _ in r_.lines[:2]], D["extend"] or nodes)
    def _phase(x):
        ph = PP.phase(x)
        npm = sum(PP.NOMINAL[p.piece_type] for p in x.piece_map().values() if p.piece_type != chess.PAWN)
        # with the queens off and at most two rooks and two minor pieces each, play is about endgame technique
        if ph == "middlegame" and not x.pieces(chess.QUEEN, chess.WHITE) and not x.pieces(chess.QUEEN, chess.BLACK) \
                and npm <= 2 * (2 * PP.NOMINAL[chess.ROOK] + 2 * PP.NOMINAL[chess.KNIGHT]):
            return "endgame"
        return ph
    phases = [_phase(x) for x in boards]
    k_ = next((i for i in range(len(phases) - 5) if all(ph == "endgame" for ph in phases[i:i + 6])), None)
    if k_ is not None:                             # an endgame stays one, also when a pawn queens
        phases = phases[:k_] + ["endgame"] * (len(phases) - k_)
    eg_f = [f for f, x, ph in zip(fens, boards, phases) if ph == "endgame" and res.get(f) and res[f].lines]
    if eg_f:
        extend_lines(pool, [res[f].lines[0] for f in eg_f], eg_f, D["extend"] or nodes, target=16)
    # opening theory: a move is theory while masters played it often (or it is a named line), up to the first deviation
    theo, opening = [], (None, None)
    in_book = boards[0].fen() == chess.STARTING_FEN
    for i, mv in enumerate(moves):
        t = BK.theory(boards[i], mv) if in_book and i < 30 else dict(book=False, games=0, total=0, alternatives=[])
        if not t["book"]:
            in_book = False
        theo.append(t)
        nm = BK.opening_name(boards[i + 1])
        if nm[1] and t["book"]:
            opening = nm
    out_of_book = next((i for i, t in enumerate(theo) if not t["book"]), len(moves))
    # end of the opening: development done (both sides: at most one minor piece at home, king castled or castling
    # gone; or queens off), not before theory ends and not before move 5; at the latest move 20
    mid = next((i for i, ph in enumerate(phases) if ph != "opening"), len(moves))
    done = next((i for i in range(len(moves)) if AS.opening_done(boards[i])), len(moves))
    end_op = min(max(out_of_book, min(done, mid + 8), 8), 40, len(moves) - 2) if len(moves) > 10 else None
    # not in the middle of an exchange: move on while the last move was a capture or the best move is one
    while end_op is not None and end_op < len(moves) - 2 and end_op < 48:
        r_ = res.get(fens[end_op])
        bm = chess.Move.from_uci(r_.lines[0].pv[0]) if r_ and r_.lines and r_.lines[0].pv else None
        if boards[end_op - 1].is_capture(moves[end_op - 1]) or (bm and boards[end_op].is_capture(bm)) or boards[end_op].is_check():
            end_op += 1
        else:
            break
    want = {"white": chess.WHITE, "black": chess.BLACK}.get((side or "").lower())
    full = [i for i in range(len(moves)) if coach != "none" and (coach == "all" or phases[i] == "middlegame")
            and (want is None or boards[i].turn == want)]
    if end_op is not None and coach != "none":
        full = sorted(set(full) | {end_op, end_op + 1})
    # moves that look like they hang a piece: the best move and the move played -> search the natural capture
    jobs = {}
    for i, mv in enumerate(moves):
        if theo[i]["book"]:
            continue
        b = boards[i]
        r = res.get(fens[i])
        cands = [mv]
        if r and r.lines and r.lines[0].pv:
            cands.append(chess.Move.from_uci(r.lines[0].pv[0]))
        for c in cands:
            j = _sac_job(b, c)
            if j:
                jobs[(i, c.uci())] = j
    if jobs:
        say(f"tactics: {len(jobs)} sacrifice checks")
        sr = pool.analyse(list({j["fen"] for j in jobs.values()}), nodes=nodes)
        sres = dict(zip(list({j["fen"] for j in jobs.values()}), sr))
        for j in jobs.values():
            j["res"] = sres.get(j["fen"])
    if full:
        say(f"coach: {len(full)} positions")
        warm(pool, [boards[i] for i in full], [moves[i].uci() for i in full], nodes)
    plies, coach_out = [], {}
    tot = {"white": [0.0, 0, 0, 0, 0], "black": [0.0, 0, 0, 0, 0]}   # accuracy sum, n, ?!, ?, ??
    for i, mv in enumerate(moves):
        b = boards[i]
        us = b.turn
        col = "white" if us else "black"
        before, after = res.get(fens[i]), res.get(fens[i + 1])
        e0 = ev(before.best if before else None, us == chess.WHITE)
        e1 = ev(after.best if after else None, boards[i + 1].turn == chess.WHITE) if not boards[i + 1].is_game_over() else (
            dict(wp=100.0 if us else 0.0, cp=None, mate=0) if boards[i + 1].is_checkmate() else dict(wp=50.0, cp=0, mate=None))
        mover0 = e0["wp"] if us else 100 - e0["wp"]
        mover1 = e1["wp"] if us else 100 - e1["wp"]
        loss = max(0.0, mover0 - mover1)
        best_uci = before.lines[0].pv[0] if before and before.lines and before.lines[0].pv else None
        if best_uci == mv.uci():
            loss = 0.0
        cp0 = _cp_side(before.best if before else None, us == chess.WHITE)
        cp1 = _cp_side(after.best if after else None, boards[i + 1].turn == chess.WHITE) if after else cp0
        cp_loss = 0 if cp0 is None or cp1 is None else max(0, (cp0 - cp1) if us else (cp1 - cp0))
        th = theo[i]
        san = b.san(mv)
        arrows, lines, extra = [], [], []
        if th["book"]:
            cls, loss = "book", 0.0
            nm = BK.opening_name(boards[i + 1])
            text = (f"Theory{': ' + nm[0] + ' ' + nm[1] if nm[1] else ''}. "
                    + (f"Masters played {san} {'more than 65,000' if th.get('capped') else th['games']} times here"
                       + (f" (the side that played it scored {th['score']}%)" if th.get("score") is not None else "") + "."
                       if th["games"] else f"{san} is a known opening line."))
            best_line = refute = None
            arrows.append(dict(_arrow(mv.uci(), "#7a6a3a", opacity=0.7), layer="played"))
        else:
            cls = CLS[decide._cls(loss)]
            mate1 = before and before.best and before.best.mate == 1
            played_mate = boards[i + 1].is_checkmate()
            if played_mate:
                cls, loss = "best", 0.0
            quiet_end = phases[i] == "endgame" and cp_loss < endgame_min_cp and abs(mover1 - mover0) < 5
            decided = (mover0 >= 90 and mover1 >= 88) or (mover0 <= 10 and mover1 <= 10)   # the result does not change
            # clearly won or lost before and after (4 pawns or mate, same side): no marks, the result stands
            sgn_ = 1 if us else -1
            def _big(e_):
                if e_.get("mate") is not None:
                    return 1 if e_["mate"] * sgn_ > 0 else -1
                c_ = (e_.get("cp") or 0) * sgn_
                return 1 if c_ >= 400 else -1 if c_ <= -400 else 0
            if _big(e0) != 0 and _big(e0) == _big(e1):
                decided = True
            # a mate that is not slower than the engine's is as good as the engine's move
            m0_, m1_ = e0.get("mate"), e1.get("mate")
            fast_mate = False
            if m0_ is not None and m1_ is not None and m0_ * sgn_ > 0 and m1_ * sgn_ > 0 and abs(m1_) <= abs(m0_) - 1:
                cls, loss, decided, fast_mate = "best", 0.0, True, True
            if quiet_end or decided:
                cls = "best" if (best_uci == mv.uci() or fast_mate) else "good"
            if cls == "best" and best_uci and best_uci != mv.uci() and not fast_mate:
                cls = "good"                 # "best" is only the engine's own first choice (or an equally fast mate)
            # a "??" is for a move that throws the game away; if the mover is still clearly better afterwards it is
            # at most a mistake ("?"), and the text says the advantage remains
            if cls == "blunder" and mover1 >= 60:
                cls = "mistake"
            # the size of the symbol also follows the evaluation in pawns: "??" for a move that costs about two pawns
            # or leaves the mover clearly worse; a pawn thrown away is never just "fine"
            if not decided and not quiet_end and not played_mate and e0.get("mate") is None and e1.get("mate") is None:
                lop_ = min(abs(e0.get("cp") or 0), abs(e1.get("cp") or 0)) if (e0.get("cp") or 0) * (e1.get("cp") or 0) > 0 else 0
                if abs(e0.get("cp") or 0) < 300 and best_uci != mv.uci():
                    # in a balanced position the symbol follows the size of the loss in pawns, the same in every section
                    if cp_loss >= 200:
                        cls = "blunder" if mover1 < 60 else "mistake"
                    elif cp_loss >= 90:                # about a pawn
                        cls = "mistake"
                    elif cp_loss >= 50 and lop_ < 200:
                        cls = "inaccuracy"
                    elif cls in ("inaccuracy", "mistake", "blunder"):
                        cls = "good"
                else:
                    if cls == "inaccuracy" and lop_ >= 200 and cp_loss < 110:
                        cls = "good"                   # far from equal, a point more or less is within the engine's doubt
                    if cls in ("inaccuracy",) and cp_loss < 30:
                        cls = "good"                   # a few hundredths in a clear position: engine noise, no mark
                    if cls == "blunder" and cp_loss < 150 and mover1 >= 33:
                        cls = "mistake"
                    if cls == "inaccuracy" and cp_loss >= 150:
                        cls = "mistake"
            prev = (fens[i - 1], moves[i - 1].uci()) if i > 0 and boards[i - 1].is_capture(moves[i - 1]) else None
            text, best_line, refute = explain(b, mv, before, after, cls, loss, prev)
            if mate1 and not played_mate and best_uci:
                if not decided:                   # a mate that is still there next move costs nothing: note, no mark
                    cls = "inaccuracy" if cls in ("best", "good") else cls
                text = f"{san} misses mate in one: {b.san(chess.Move.from_uci(best_uci))}#. " + text
            if played_mate:
                text = f"{san} is checkmate."
                best_line = None
            elif decided and best_uci != mv.uci() and not mate1:
                bmate = before.lines[0].mate if before and before.lines else None
                faster = (f"forces mate in {bmate}" if bmate is not None and bmate > 0 else "is only faster")
                winning_ = mover0 >= 50 if not (e0.get("mate") is not None) else (e0["mate"] * sgn_ > 0)
                faster = "mates just as fast" if fast_mate else faster
                text = (f"{san} keeps the win: the result does not change (the engine's {b.san(chess.Move.from_uci(best_uci))} "
                        f"{faster})." if winning_ else f"{san}: the position stays lost whatever is played.")
                best_line = None
            elif quiet_end and best_uci != mv.uci():
                text = f"{san} keeps the evaluation (within {endgame_min_cp} cp of the best move)."
                best_line = None
            if i == out_of_book and i < 30 and boards[0].fen() == chess.STARTING_FEN:
                alts = th.get("alternatives") or []
                text = ("Out of theory: " + (f"{san} was played {th['games']} time{'s' if th['games'] != 1 else ''} by "
                                             f"masters here; " if th["games"] else f"masters never played {san} here; ")
                        + (("they chose " + ", ".join(f"{a['san']} ({a['games']})" for a in alts) + ". ") if alts else "")
                        + text)
            if phases[i] == "endgame" and best_line and best_uci and best_uci != mv.uci():
                bsan_ = b.san(chess.Move.from_uci(best_uci))
                why = EG.move_reason(b, chess.Move.from_uci(best_uci))
                if cls in ("best", "good"):
                    if why and why == EG.move_reason(b, mv):
                        why = None
                    # small differences are within the engine's noise at this depth: no number, just "more precise"
                    head_ = (f"{san} is fine, but {bsan_} is {cp_loss / 100:.1f} pawns better" if cp_loss >= 100 else
                             f"{san} is fine; {bsan_} was a little more precise")
                    text = head_ + (f": {why}." if why else ".")
                elif why and why != EG.move_reason(b, mv):
                    text += f" {bsan_} is better because {why}."   # only a reason the move played does not share
                arrows += _own_arrows(fens[i], before.lines[0].pv, us, COLORS["plan"])
            # sacrifices: the best move or the move played looks like it hangs a piece
            for u, who in ((best_uci, "best"), (mv.uci(), "played")):
                j = jobs.get((i, u)) if u else None
                if not j or (who == "best" and (u == mv.uci() or cls in ("best", "good"))) or \
                        (who == "played" and cls not in ("best", "good")):
                    continue
                r = j.get("res")
                if not r or not r.best or not r.best.pv:
                    continue
                mot = motif(j["fen"], r.best.pv, us)
                if not mot or ("mate" not in mot and not consequence(fens[i], [u, j["capture"]] + list(r.best.pv), us)):
                    continue
                piece = PNAME[b.piece_type_at(chess.Move.from_uci(u).from_square)]
                csan = j["csan"]
                start = chess.Board(fens[i])
                mv1 = chess.Move.from_uci(u)
                seq = [dict(san=start.san(mv1), uci=u)]
                start.push(mv1)
                seq[-1]["fen"] = start.fen()
                c = chess.Move.from_uci(j["capture"])
                seq.append(dict(san=start.san(c), uci=j["capture"]))
                start.push(c)
                seq[-1]["fen"] = start.fen()
                seq += line_moves(start.fen(), r.best.pv, 8)
                nm_ = f"Why {csan} fails"
                lines.append(dict(name=nm_, kind="tactic", start=fens[i], moves=seq))
                if who == "best":
                    text += (f" {j['san']} looks like it gives away the {piece}, but if {csan}, then {mot}. "
                             f"That tactic was the point.")
                else:
                    text += f" {san} looks like it hangs the {piece}, but if {csan}, then {mot}."
            # the punishing line: name its tactic
            if refute and after and after.lines and after.lines[0].pv:
                mot = motif(fens[i], [mv.uci()] + list(after.lines[0].pv), not us)
                if mot and "mate" not in mot and not consequence(fens[i], [mv.uci()] + list(after.lines[0].pv), not us):
                    mot = None                           # a "fork" that wins nothing is not the point
                if mot:
                    from .tactic_words import see_move
                    looks = see_move(b, mv) > 0
                    text += (f" {san} looks like it wins material, but " if looks else " The tactic: ") + mot + "."
        t = tot[col]
        t[0] += accuracy(loss)
        t[1] += 1
        if cls in ("inaccuracy", "mistake", "blunder"):
            t[{"inaccuracy": 2, "mistake": 3, "blunder": 4}[cls]] += 1
        if best_line and best_line["moves"] and (cls not in ("best", "good") or phases[i] == "endgame"):
            arrows.append(dict(_arrow(best_line["moves"][0]["uci"], COLORS["best"]), layer="best"))
        if cls != "book":
            played_col = COLORS["best"] if cls == "best" else "#5b8f5e" if cls == "good" else \
                COLORS["played_dubious"] if cls == "inaccuracy" else COLORS["played_bad"]
            arrows.append(dict(_arrow(mv.uci(), played_col, opacity=0.6 if cls in ("best", "good") else 0.9), layer="played"))
        p = dict(ply=i + 1, num=f"{i // 2 + 1}{'.' if us else '...'}", san=san, uci=mv.uci(),
                 color=col[0], fen=fens[i], fen_after=fens[i + 1], phase=phases[i], eval=e0, eval_after=e1,
                 loss=round(loss, 1), cls=cls, symbol=SYMBOL.get(cls, ""), text=text, arrows=arrows, marks={},
                 lines=[x for x in (best_line, refute) if x] + lines, coach=None, steps=[])
        if th["book"] and th.get("alternatives"):
            p["theory"] = dict(games=th["games"], score=th.get("score"), total=th["total"],
                               alternatives=th["alternatives"])
        if before and len(before.lines) > 1 and not th["book"]:
            p["alternatives"] = [dict(san=b.san(chess.Move.from_uci(x.pv[0])), uci=x.pv[0],
                                      eval=ev(x, us == chess.WHITE), line=line_san(fens[i], x.pv, 6),
                                      moves=line_moves(fens[i], x.pv, 10))
                                 for x in before.lines[:3] if x.pv]
        wcp = _cp_side(before.best if before else None, us == chess.WHITE)
        if not th["book"] and not boards[i + 1].is_game_over():
            tr = traps(b, boards[i + 1])
            if tr:
                p["text"] += f" Trap {tr[0]}."
        mate_on = bool(before and before.best and before.best.mate is not None)
        if phases[i] == "endgame" and not mate_on:
            bm0 = chess.Move.from_uci(before.lines[0].pv[0]) if before and before.lines and before.lines[0].pv else None
            # the ideas are about the board in front of the player, never about pawns that exist only in the line;
            # while a piece is being traded (this move takes one) the ending type is still changing: no ideas yet
            cap_ = b.piece_type_at(mv.to_square) if b.is_capture(mv) else None
            p["endgame"] = EG.ideas(b, wcp) if cap_ in (None, chess.PAWN) else None
            if before and before.lines and before.lines[0].pv:
                from . import explain as XP
                lp = XP.line_plan(fens[i], before.lines[0].pv, 16,
                                  fens[i - 1] if i > 0 and boards[i - 1].is_capture(moves[i - 1]) else None)
                if p["endgame"] is not None and (lp.get("white", {}).get("text") or lp.get("black", {}).get("text")):
                    p["endgame"]["plan"] = dict(white=lp["white"], black=lp["black"],
                                                line=line_san(fens[i], before.lines[0].pv, lp["white"]["plies"]))
        nm = []
        if not th["book"] and before and before.lines and before.lines[0].pv:
            nm = next_moves(fens[i], before.lines[0].pv, us, COLORS["plan"])
            p["next_moves"] = [dict(san=x["san"], uci=x["uci"], purpose=x["purpose"]) for x in nm]
            p["arrows"] += [x["arrow"] for x in nm]
            prev_cap = i > 0 and boards[i - 1].is_capture(moves[i - 1])
            try:
                # for a mistake the verdict already says what goes wrong; the played move's side effects would only
                # give a false reason ("keeps the queens on" when it loses a bishop)
                w = why_best(b, before.lines, mv.uci() if cls not in ("mistake", "blunder") else None,
                             after.best if after and cls not in ("mistake", "blunder") else None,
                             fens[i - 1] if prev_cap else None)
            except Exception:    # noqa: BLE001
                w = None
            if w:
                p["why"] = w
            if best_uci and best_uci != mv.uci() and not th["book"]:
                try:
                    from . import explain as XP
                    idea_ = XP.played_idea(b, mv, after, fens[i - 1] if prev_cap else None)
                    if idea_:
                        p["idea"] = idea_
                except Exception as e:    # noqa: BLE001
                    p["idea_error"] = str(e)
        if i in full:
            try:
                d = collect(pool, b, mv.uci(), [m.uci() for m in moves[i + 1:i + 7]], base=nodes, deep=None)
                if i > 0 and boards[i - 1].is_capture(moves[i - 1]):
                    d["prev_capture"] = chess.square_name(moves[i - 1].to_square)
                cl = decide.claims(d, CFG)
                secs = decide.render(d, cl, CFG, sections=True)
                # one evaluation everywhere: the first look uses the review's own (verified) evaluation
                stand_w = mover0
                stand = ("winning" if stand_w >= 85 else "clearly better" if stand_w >= 65 else "slightly better"
                         if stand_w >= 55 else "about equal" if stand_w >= 45 else "slightly worse" if stand_w >= 35
                         else "clearly worse" if stand_w >= 15 else "losing")
                import re as _re_fl
                secs = [(t_, _re_fl.sub(r"is (winning|clearly better|slightly better|about equal|slightly worse|clearly worse|losing) "
                                        r"\((\d+)% winning chances", f"is {stand} ({stand_w:.0f}% winning chances", x_, count=1))
                        for t_, x_ in secs]
                steps = decide.setup_plan(d, cl, CFG)
                pa, pm, per = plan_arrows(d, cl, steps, nm)
                coach_out[i] = dict(d=d, cl=cl, steps=per)
                if phases[i] == "middlegame" or coach == "all":
                    # one verdict per move: the review's own (drop the coach's "The move played"); no material
                    # count in the middle of an exchange
                    import re as _re2
                    mid_ex = i > 0 and boards[i - 1].is_capture(moves[i - 1])
                    secs2 = []
                    for t_, x_ in secs:
                        if t_ == "The move played":
                            continue
                        if t_ == "First look" and mid_ex:
                            import re as _re
                            x_ = _re.sub(r"[^;.]*points? (down|up) in material", "material is being exchanged", x_)
                            x_ = _re.sub(r"(\w+) wins (a piece|the queen|a rook|an exchange)[^;.]*", r"\1 takes back", x_)
                        x_ = _re2.sub(r"[^.;]*\b(is|was) (an? )?(inaccuracy|mistake|blunder|good move|best move)\b[^.;]*[.;]?\s*", "", x_).strip()
                        if x_:
                            secs2.append((t_, x_))
                    secs = secs2
                    per = _filter_steps(b, per, nm, before.lines[0].pv if before and before.lines else None)
                    root_ = decide._root(d, "base")
                    aft_ = decide.settled(fens[i], root_[0]["pv"]).move_stack if root_ else []
                    if aft_:
                        p["steps_after"] = b.variation_san(aft_)
                    p["coach"] = [dict(title=t_, text=x_) for t_, x_ in secs]
                    p["arrows"] += pa
                    p["marks"] = pm
                    p["steps"] = per
                    root = decide._root(d, "base")
                    tp = next((x for x in cl if x["type"] == "the_plan"), None)
                    if tp and root:
                        p["lines"].append(dict(name=f"Plan: {tp['text']}", kind="plan", start=fens[i],
                                               moves=line_moves(fens[i], root[0]["pv"])))
                    th_ = next((x for x in cl if x["type"] == "threat"), None)
                    if th_ and th_.get("line") and d.get("null"):
                        p["lines"].append(dict(name=f"The threat: {th_['san']}", kind="threat", start=d["null"]["fen"],
                                               moves=line_moves(d["null"]["fen"], th_["line"])))
                    ho = next((x for x in cl if x["type"] == "hands_over"), None)
                    rep_m = after.lines[0].pv[0] if after and after.lines and after.lines[0].pv else None
                    if ho and ho.get("value") and not (rep_m and rep_m[2:4] == mv.uci()[2:4]):   # not a plain recapture
                        p["text"] += f" It hands the opponent a tactic ({ho['reply']})."
            except Exception as e:   # noqa: BLE001  (a coach failure must not lose the engine review)
                p["coach_error"] = str(e)
        if not th["book"] and (phases[i] != "opening" or i in (end_op, (end_op or 0) + 1)):
            try:
                bm_ = chess.Move.from_uci(before.lines[0].pv[0]) if before and before.lines and before.lines[0].pv else None
                mid_ex_ = i > 0 and boards[i - 1].is_capture(moves[i - 1])
                ab = exchange_end(fens[i], before.lines[0].pv) if bm_ and (b.is_capture(bm_) or mid_ex_) else b
                if not ab.move_stack and mid_ex_ and b.is_capture(mv) and moves[i - 1].to_square == mv.to_square \
                        and cls in ("best", "good") and after and after.lines:
                    # the game's own recapture is as good as the engine's move: read the card after it
                    ab = exchange_end(fens[i], [mv.uci()] + list(after.lines[0].pv))
                tov = {}
                for x in ((coach_out.get(i) or {}).get("cl", []) if ab is b else []):   # claims are about board b only
                    if x["type"] == "trade":
                        why_ = x.get("why") if x["wants"] == x.get("rule_want", x["wants"]) else \
                            "the engine's check: piece activity and king safety matter more here than the pawn structure"
                        tov[(x["side"], x["what"])] = (x["wants"], why_)
                a_ = AS.assess(ab, wcp, phases[i], tov)
                p["assess"] = dict(zones=a_["zones"], marks=a_["marks"], white=a_["white"], black=a_["black"],
                                   sacrifice=bool(getattr(ab, "sacrifice", False)),
                                   after=(b.variation_san(ab.move_stack) if ab is not b and ab.move_stack else None))
                try:
                    from . import explain as XP
                    pv_ = list(before.lines[0].pv) if before and before.lines else []
                    if ab.move_stack and pv_[:len(ab.move_stack)] == [x.uci() for x in ab.move_stack]:
                        pv_ = pv_[len(ab.move_stack):]
                    elif ab.move_stack:
                        pv_ = []
                    mt_ = None
                    if before and before.best and before.best.mate is not None and not ab.move_stack:
                        mt_ = before.best.mate if us == chess.WHITE else -before.best.mate
                    p["card"] = XP.plan_card(ab, wcp, a_, pv_, mt_)
                    if ab.move_stack:
                        p["card"]["after"] = b.variation_san(ab.move_stack)
                except Exception as e:    # noqa: BLE001
                    p["card_error"] = str(e)
            except Exception as e:    # noqa: BLE001
                p["assess_error"] = str(e)
        if before and before.lines:
            p["pv"] = before.lines[0].pv[:14]
        if clocks[i] is not None:
            p["clk"] = clocks[i]
        plies.append(p)
    # a card that did not change since the same side's previous move is marked, so the app can fold it
    # 1) advice that flips without a reason is held steady: the queen-trade line keeps its previous wording while the
    #    material is the same and the evaluation moved by less than a pawn
    # 2) a card shows what changed since the last card shown; a card with no change is folded
    FIELDS = ("strengths", "weaknesses", "how", "avoid")

    def _mat(fen_):
        bb = chess.Board(fen_)
        return sum(VAL.get(x.piece_type, 0) * (1 if x.color else -1) for x in bb.piece_map().values())

    def _qline(lst):
        return next((k for k, h in enumerate(lst) if h.startswith(("Trade queens", "Keep the queens on", "Trading queens"))), None)
    prev_q = None
    shown = None
    for q in plies:
        a_ = q.get("assess")
        if not a_:
            continue
        if prev_q is not None:
            pa = prev_q["assess"]
            same_mat = _mat(prev_q["fen"]) == _mat(q["fen"])
            calm = abs((q["eval"].get("cp") or 0) - (prev_q["eval"].get("cp") or 0)) < 100
            if same_mat and calm:
                for sd in ("white", "black"):
                    k_new, k_old = _qline(a_[sd]["how"]), _qline(pa[sd]["how"])
                    if k_new is not None and k_old is not None and a_[sd]["how"][k_new] != pa[sd]["how"][k_old]:
                        a_[sd]["how"][k_new] = pa[sd]["how"][k_old]
        prev_q = q
        if shown is not None:
            sa = shown["assess"]
            changed = {sd: ([f"Win condition: {a_[sd]['win_condition']}"] if a_[sd]["win_condition"] != sa[sd]["win_condition"] else [])
                       + [it for f in FIELDS for it in a_[sd].get(f, []) if it not in sa[sd].get(f, [])]
                       for sd in ("white", "black")}
            gone = {sd: [it for f in FIELDS for it in sa[sd].get(f, []) if it not in a_[sd].get(f, [])]
                    for sd in ("white", "black")}
            if not any(changed.values()) and not any(gone.values()):
                a_["same_as"] = shown["num"] + shown["san"]
                continue
            a_["changed"] = dict(since=shown["num"] + shown["san"], new=changed, gone=gone)
        shown = q
    # the phase shown: the opening lasts until the end of development
    if end_op is not None:
        for q in plies[:end_op]:
            q["phase"] = "opening"
    # plan cards: a new card only when material, pawns or the evaluation band change
    card_shown = None
    prev_card = None
    for q in plies:
        c_ = q.get("card")
        if not c_:
            continue
        if prev_card is not None:
            same_mat = prev_card["key"].split("|")[0] == c_["key"].split("|")[0]
            for sd in ("white", "black"):
                if same_mat and prev_card["key"].split("|")[2:] == c_["key"].split("|")[2:] and \
                        prev_card[sd]["band"] == c_[sd]["band"] and \
                        not c_[sd]["goal"].startswith("Mate") and not prev_card[sd]["goal"].startswith("Mate"):
                    c_[sd]["goal"] = prev_card[sd]["goal"]       # the goal holds while material and band hold
        prev_card = c_
        # folded when nothing a reader would notice changed: the same goals for both sides and the same material
        goal_key = (c_["key"].split("|")[0], c_["white"]["goal"], c_["black"]["goal"])
        if card_shown and (card_shown[0] == c_["key"] or card_shown[2] == goal_key):
            c_["same_as"] = card_shown[1]
        else:
            card_shown = (c_["key"], q["num"] + q["san"], goal_key)
    # endgame ideas that did not change since the last ones shown are folded the same way
    eg_shown = None
    for q in plies:
        e_ = q.get("endgame")
        if not e_:
            continue
        sig_ = json.dumps([[x["text"] for sd in ("white", "black") for k in ("do", "dont") for x in (e_.get(sd) or {}).get(k, [])]])
        if eg_shown and eg_shown[0] == sig_:
            e_["same_as"] = eg_shown[1]
        else:
            eg_shown = (sig_, q["num"] + q["san"])
    # the story of the game: the turning points in one line each
    story = []
    for q in sorted([q for q in plies if q["cls"] in ("mistake", "blunder")], key=lambda q: -q["loss"])[:7]:
        better = next((ln["name"].split(": ", 1)[1] for ln in q["lines"] if ln["kind"] == "best"), None)
        import re as _re
        sents = [x.strip() for x in _re.split(r"(?:(?<=[a-z)\]%+#])|(?<=[a-h][1-8]))\. (?=[A-Z])", q["text"]) if x.strip()]
        point = next((x for pre in ("The problem", "It allows mate", "The tactic", "The point", "The answer",
                                    "After ") for x in sents if x.startswith(pre)
                      and (pre != "After " or "the opponent answers" in x)), None)
        story.append(dict(ply=q["ply"], num=q["num"], san=q["san"], cls=q["cls"], loss=q["loss"],
                          text=f"{q['num']}{q['san']}{q['symbol']} ({q['cls']}, -{q['loss']:.0f}% winning chances)"
                               + (f": better was {better}" if better else "")
                               + (f". {point.rstrip('.')}" if point else "") + "."))
    # material stretches: a side a pawn or more down for a while, with the evaluation saying whether it had
    # compensation (the story a coach tells: "Black was a pawn down from 17 to 30 but had play for it")
    run = None
    for q in plies + [None]:
        md = _mat(q["fen_after"]) if q else 0
        sgn = (md > 0) - (md < 0)
        if run and (q is None or sgn != run["sgn"] or abs(md) != run["md"]):
            if run["n"] >= 8:
                down = "Black" if run["sgn"] > 0 else "White"
                # winning chances of the side that is down (mate scores count as 0 or 100, never as "equal")
                wps = [(x["eval_after"].get("wp", 50) if down == "White" else 100 - x["eval_after"].get("wp", 50))
                       for x in run["qs"]]
                lo_ = min(wps)
                comp = ("and had full compensation (the engine saw it as equal or better)" if lo_ >= 42 else
                        "with some compensation" if lo_ >= 28 else "without real compensation")
                if any(x["eval_after"].get("mate") is not None and
                       ((x["eval_after"]["mate"] > 0) == (down == "Black")) for x in run["qs"]):
                    comp = "and was getting mated"
                q0, q1 = run["qs"][0], run["qs"][-1]
                story.append(dict(ply=q0["ply"], num=q0["num"], san=q0["san"], cls="material", loss=0,
                                  text=f"From {q0['num']}{q0['san']} to {q1['num']}{q1['san']} {down} was "
                                       f"{run['md']} point{'s' if run['md'] > 1 else ''} down in material {comp}."))
            run = None
        if q and sgn != 0 and run is None:
            run = dict(sgn=sgn, md=abs(md), n=0, qs=[])
        if run and q:
            run["n"] += 1
            run["qs"].append(q)
    if plies:
        lastq = plies[-1]
        end_b = chess.Board(lastq["fen_after"])
        res_ = game.headers.get("Result", "*")
        how = ("checkmate" if end_b.is_checkmate() else "stalemate" if end_b.is_stalemate() else
               (("White" if res_ == "0-1" else "Black") + " lost on time" if res_ in ("0-1", "1-0") and "time" in game.headers.get("Termination", "").lower() else "White resigned" if res_ == "0-1" else "Black resigned" if res_ == "1-0" else
                "a draw was agreed" if res_ == "1/2-1/2" else "the game stopped"))
        e_ = lastq["eval_after"]
        ev_ = ("checkmate" if end_b.is_checkmate() else
               f"mate in {abs(e_['mate'])}" if e_.get("mate") else f"{(e_.get('cp') or 0) / 100:+.1f}")
        story.append(dict(ply=lastq["ply"], num=lastq["num"], san=lastq["san"], cls="result", loss=0,
                          text=f"The game ended after {lastq['num']}{lastq['san']}: {how} ({res_})"
                               + ("." if end_b.is_checkmate() else
                                  f"; the engine's evaluation at the end is {ev_} (White's view).")))
    story.sort(key=lambda x: x["ply"])
    # plans for both sides at the end of the opening
    opening_plans = None
    if end_op is not None and end_op + 1 < len(moves):
        opening_plans = dict(ply=end_op + 1, name=" ".join(x for x in opening if x) or None,
                             left_theory=out_of_book + 1 if out_of_book < len(moves) else None, sides={})
        for k_, idx in ((boards[end_op].turn, end_op), (boards[end_op + 1].turn, end_op + 1)):
            sidename = "white" if k_ else "black"
            color = COLORS["plan"] if k_ else "#16a085"
            r = res.get(fens[idx])
            pv = r.lines[0].pv if r and r.lines and r.lines[0].pv else []
            co = coach_out.get(idx)
            txt, steps = [], []
            if co:
                tp = next((x for x in co["cl"] if x["type"] == "the_plan"), None)
                if tp:
                    txt.append(tp["text"])
                steps = [dict(s_, arrows=[dict(a, color=color) for a in s_["arrows"]]) for s_ in co["steps"]
                         if s_["step"] not in ("defend", "critical")]
            sans = []
            bb = chess.Board(fens[idx])
            for u in pv[:7]:
                m = chess.Move.from_uci(u)
                if bb.turn == k_:
                    sans.append(bb.san(m))
                bb.push(m)
            sname, ssteps = _structure_steps(boards[end_op], k_, fens[idx], pv, color)
            try:
                ass = AS.assess(boards[end_op], _cp_side(res[fens[end_op]].best, boards[end_op].turn == chess.WHITE)
                                if res.get(fens[end_op]) else None, "middlegame")[sidename]
            except Exception:    # noqa: BLE001
                ass = None
            nmo = next_moves(fens[idx], pv, k_, color)
            opening_plans["structure"] = sname
            opening_plans["sides"][sidename] = dict(
                plan=txt, steps=steps, structure_plans=ssteps, engine_moves=sans[:3], assess=ass,
                next_moves=[dict(san=x["san"], purpose=x["purpose"]) for x in nmo],
                arrows=[dict(x["arrow"], layer="opening") for x in nmo],
                line=dict(name=f"{sidename.title()}'s way to continue", kind="plan", start=fens[idx],
                          moves=line_moves(fens[idx], pv)))
        plies[end_op]["opening_plans"] = True
    summary = {}
    for col, t in tot.items():
        summary[col] = dict(accuracy=round(t[0] / t[1], 1) if t[1] else None, moves=t[1], inaccuracies=t[2],
                            mistakes=t[3], blunders=t[4])
    key = sorted([p for p in plies if p["cls"] in ("mistake", "blunder")], key=lambda p: -p["loss"])[:6]
    h = dict(game.headers)
    first = {ph: next((i for i, x in enumerate(phases) if x == ph), None) for ph in ("middlegame", "endgame")}
    from . import explain as XP
    lessons_ = XP.lessons(plies)
    try:
        phase_story_ = XP.phase_story(plies)
    except Exception:    # noqa: BLE001
        phase_story_ = []
    try:
        import re as _re_e
        eco_ = game.headers.get("ECO") if _re_e.match(r"^[A-E]\d\d$", game.headers.get("ECO", "")) else opening[0]
        osum = XP.opening_summary(eco_, opening[1], out_of_book, plies, (opening_plans or {}).get("structure"),
                                  boards[end_op] if end_op is not None else boards[min(len(boards) - 1, 20)])
    except Exception:    # noqa: BLE001
        osum = None
    res_ = dict(version=4, headers=h, story=story, phase_story=phase_story_, lessons=lessons_, opening_summary=osum, start_fen=fens[0], end_fen=fens[-1], end_line=(dict(name="At the end", kind="end", start=fens[-1], moves=line_moves(fens[-1], res[fens[-1]].lines[0].pv)) if res.get(fens[-1]) and res[fens[-1]].lines else None), result=h.get("Result", "*"),
                engine=dict(name="Stockfish", nodes=nodes, coach=coach, depth=depth), summary=summary,
                opening=dict(eco=opening[0], name=opening[1], theory_until=out_of_book),
                opening_plans=opening_plans,
                key_moments=[p["ply"] for p in sorted(key, key=lambda p: p["ply"])],
                phase_start={k: (v + 1 if v is not None else None) for k, v in first.items()},
                plies=plies, seconds=round(time.time() - t0, 1))
    # material claims must agree with the evaluation: "wins a knight" with an equal evaluation is a deep or wrong line
    _vals = {"pawn": 1, "pawns": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9, "exchange": 2}
    _num = {"a": 1, "the": 1, "two": 2, "three": 3, "four": 4}

    def _claim_value(words_: str) -> int:
        head = re.split(r" for ", words_)[0]
        tail = re.split(r" for ", words_)[1] if " for " in words_ else ""
        tot = 0
        for part, sg in ((head, 1), (tail, -1)):
            for n_, w_ in re.findall(r"\b(a|the|two|three|four|new) (pawns?|knight|bishop|rook|queen|exchange)", part):
                tot += sg * (8 if n_ == "new" else _num.get(n_, 1) * _vals[w_])
        return tot

    def _eval_ok(q, words_, back_):
        e1_ = q["eval_after"]
        sg_ = 1 if q["color"] == "w" else -1
        if e1_.get("mate") is not None:
            return e1_["mate"] * sg_ > 0
        cp_now = (e1_.get("cp") or 0) * sg_
        cp_before = (q["eval"].get("cp") or 0) * sg_ if q["eval"].get("mate") is None else cp_now
        v_ = _claim_value(words_)
        if back_ or v_ <= 0:
            return True
        # the gain must show: either the evaluation is clearly in the mover's favour by about that much, or it rose
        return cp_now >= v_ * 100 - 150 or cp_now - cp_before >= v_ * 100 - 150
    from .material import outcome as _ocx

    def _shown_gain(q, t_):
        """The line printed in the sentence ('Why X (42...h5 43.Ke2 ...)'): does IT win material for the mover?"""
        mm = re.match(r"(?:Why|The idea of) \S+ \(([^)]*)\)", t_)
        if not mm:
            return None
        bb = chess.Board(q["fen"])
        if not mm.group(1).strip().startswith(q["num"].rstrip(". ").rstrip(".")):
            pass
        ucis = []
        x = bb.copy(stack=False)
        for tok in mm.group(1).split():
            tok = re.sub(r"^\d+\.(\.\.)?", "", tok)
            if not tok:
                continue
            try:
                mv_ = x.parse_san(tok)
            except ValueError:
                break
            ucis.append(mv_.uci())
            x.push(mv_)
        if not ucis:
            return None
        col_ = chess.WHITE if q["color"] == "w" else chess.BLACK
        # the line may start with another move than the one played (Why <engine move>): count from its own start
        return _ocx(q["fen"], ucis, col_, plies=len(ucis)).gain
    def _mate_n(t_):
        # long mate counts change from move to move with the search: name only short ones
        t_ = re.sub(r"(forces|starts a forced|allows a forced) mate in (\d+)",
                    lambda m_: m_.group(0) if int(m_.group(2)) <= 5 else f"{m_.group(1)} mate", t_)
        return re.sub(r"\bmate in (\d+)", lambda m_: m_.group(0) if int(m_.group(1)) <= 5 else "a forced mate", t_)
    for q in plies:
        for fld in ("text", "why", "idea"):
            if q.get(fld):
                q[fld] = _mate_n(q[fld])
    # the trade advice is said once per side and trade, not on every move
    seen_tr = set()
    for q in plies:
        cl_ = q.get("coach")
        if not isinstance(cl_, list):
            continue
        keep_ = []
        for sec_ in cl_:
            if sec_.get("title") == "Trades":
                k_ = re.sub(r"\b(slightly|clearly|much)\b ", "", sec_.get("text", "")).split(";")[0]
                if k_ in seen_tr:
                    continue
                seen_tr.add(k_)
            keep_.append(sec_)
        q["coach"] = keep_
    for qi, q in enumerate(plies):
        # 'it stops X' is false when the opponent plays X next and it works
        nx_ = plies[qi + 1]["san"] if qi + 1 < len(plies) else None
        if nx_:
            for fld in ("short", "idea", "why", "text"):
                t_ = q.get(fld)
                if t_ and f"stops {nx_}" in t_:
                    q[fld] = re.sub(rf"(?:; |, |: )?(?:it )?stops {re.escape(nx_)}(?: \([^)]*\))?(?:, which would win material)?",
                                    "", t_).replace(":.", ".")
    for qi, q in enumerate(plies):
        later_ = {x["san"].rstrip("+#") for x in plies[qi + 1:qi + 13] if x["color"] == q["color"]}
        for fld in ("short", "idea", "why", "text"):
            t_ = q.get(fld)
            if not t_ or "prepares " not in t_:
                continue
            def _prep(m_, later_=later_):
                return m_.group(0) if m_.group(2).rstrip("+#") in later_ else ""
            # only for the move's own sentence: 'prepares g4' must come in the game within six moves
            if fld in ("short",) or t_.startswith(q["san"]):
                q[fld] = re.sub(r"(; |, |: )?(?:it )?prepares ([A-Za-z0-9=+#]+)(?: \([^)]*\))?", lambda m_: m_.group(0)
                                if m_.group(2).rstrip("+#") in later_ else "", t_).replace(":.", ".").replace(": ;", ":")
    from .material import balance as _bal
    _PW = {1: "a pawn", 2: "two pawns", 3: "three pawns"}
    for qi, q in enumerate(plies):
        for fld in ("why", "idea", "short"):
            t_ = q.get(fld)
            if not t_:
                continue
            sg_ = _shown_gain(q, t_) if fld != "short" else None
            own_ = bool(re.match(rf"The idea of {re.escape(q['san'])} ", t_)) and fld == "idea"
            def _fix(m_, q=q, sg_=sg_, qi=qi, own_=own_):
                if sg_ is False:
                    return ""                  # the line printed in the sentence does not win it
                if not _eval_ok(q, m_.group(2), bool(m_.group(1))):
                    return ""
                if own_ and qi + 8 < len(plies) + 1:
                    # the move was played: say what the game itself won when it is less than the engine line
                    col_ = chess.WHITE if q["color"] == "w" else chess.BLACK
                    end_ = plies[min(qi + 8, len(plies) - 1)]
                    try:
                        eb_ = chess.Board(end_["fen"])
                        eb_.push(chess.Move.from_uci(end_["uci"]))
                        got_ = _bal(eb_, col_) - _bal(chess.Board(q["fen"]), col_)
                    except Exception:    # noqa: BLE001
                        got_ = None
                    cv_ = _claim_value(m_.group(2))
                    if got_ is not None and 0 < cv_ <= 3 and got_ < cv_:
                        return m_.group(0) + (f" in the line shown (in the game: {_PW[got_]})" if got_ >= 1
                                              else " in the line shown (not in the game)")
                return m_.group(0)
            new_ = re.sub(r"(?:; |: |^)?it wins (back )?((?:a|the|two|three|four|new) [^;.]+?)(?=[;.]|$)", _fix, t_)
            new_ = re.sub(r":\s*;", ":", new_).replace(": .", ".").replace("::", ":")
            q[fld] = _dedup_parts(new_)
    # the coach view: story, key moments, lessons and one plain sentence per move, built from the checked facts
    try:
        from . import maia as MAIA
        if os.environ.get("REVIEW_MAIA", "1") != "0":
            MAIA.annotate(res_["plies"], res_.get("headers") or {})
    except Exception:    # noqa: BLE001
        pass
    try:
        from . import plan_windows as PW
        res_["plan_tests"] = PW.test(res_["plies"], pool, max(nodes, 40_000))
        res_["castle_tests"] = PW.castle_test(res_["plies"], pool, max(nodes, 40_000))
    except Exception as e:    # noqa: BLE001
        res_["plan_tests_error"] = repr(e)
    try:
        from . import coach_view as CV
        res_["coach_view"] = CV.build_levels(res_)
    except Exception as e:    # noqa: BLE001
        res_["coach_view_error"] = repr(e)
    return res_


def _pawn_hits(a: chess.Board, sq: int, col: chess.Color) -> bool:
    """Can a pawn of `col` attack the square now or after one push?"""
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for df in (-1, 1):
        if not 0 <= f + df <= 7:
            continue
        for p_ in a.pieces(chess.PAWN, col):
            if chess.square_file(p_) != f + df:
                continue
            pr = chess.square_rank(p_)
            ahead = (r - pr) if col == chess.WHITE else (pr - r)
            if 1 <= ahead <= 3:
                return True
    return False


def _opens_bishop(b: chess.Board, a: chess.Board, m: chess.Move, us: chess.Color) -> str:
    """A pawn move that opens a diagonal for an own bishop (b6 for Bb7 or Ba6, g6 for Bg7)."""
    for sq in b.pieces(chess.BISHOP, us):
        gained = [t for t in a.attacks(sq) if t not in b.attacks(sq) and a.piece_at(t) is None]
        key_ = chess.square_file(m.from_square) in (1, 6) and len(gained) >= 2 and \
            any(t in (chess.A6, chess.B7, chess.G7, chess.H6, chess.A3, chess.B2, chess.G2, chess.H3) for t in gained)
        home_ = sq in ((chess.C1, chess.F1) if us == chess.WHITE else (chess.C8, chess.F8))
        if gained and ((len(gained) >= 2 and b.fullmove_number <= 15 and home_) or key_):
            t = m.from_square if m.from_square in a.attacks(sq) else gained[0]
            return f"opens the diagonal for the bishop (it can go to {chess.square_name(t)})"
    return ""


def _dedup_parts(t: str) -> str:
    """Within each sentence, drop a '; '-part that repeats an idea already said (a promotion, a mate)."""
    out = []
    for sent in re.split(r"(?<=\.) ", t):
        parts, seen = [], set()
        for x in sent.split("; "):
            k_ = ("promot" if "promot" in x else "mate" if ("#" in x or " mate" in x) else None)
            if k_ and k_ in seen:
                continue
            if k_:
                seen.add(k_)
            parts.append(x)
        j_ = "; ".join(parts)
        if sent.endswith(".") and not j_.endswith("."):
            j_ += "."
        out.append(j_)
    return " ".join(out)


def review_pgn(text: str, nodes: int = 150_000, workers: int | None = None, cache_path: str | None = DEFAULT_CACHE,
               coach: str = "none", side: str | None = None, progress=None, pool: EnginePool | None = None,
               endgame_min_cp: int = 10, depth: str = "deep") -> list[dict]:
    games = []
    f = io.StringIO(text)
    while True:
        g = chess.pgn.read_game(f)
        if g is None:
            break
        if list(g.mainline_moves()):
            games.append(g)
    def run(pl):
        out = []
        for g in games:
            try:
                out.append(review_game(g, pl, nodes, coach, side, progress, endgame_min_cp, depth=depth))
            except Exception as e:    # noqa: BLE001  (one broken game must not lose the others)
                if progress:
                    progress(f"FAILED {g.headers.get('White')} - {g.headers.get('Black')}: {e!r}")
        return out
    if pool is not None:
        return run(pool)
    import gc
    gc.disable()                                   # short-lived objects only: collecting them costs more than it frees
    try:
        with EnginePool(workers=workers, cache_path=cache_path if depth in ("deep", "max") else None) as pl:
            return run(pl)
    finally:
        gc.enable()
