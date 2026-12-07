"""Coach explainer v2 - built from the reviewer's feedback on positions 1 and 2.

Route first, then explain in the matching way:
  mate       - forced mate: show the line, nothing else.
  necessity  - every alternative is >= ONLY_MOVE_CP worse ("only move"): played so as not
               to lose. Explanation by elimination: the problem, each idea refuted by one
               concrete line, then why the runner-up fails (tempo, double attack, ...).
               Positional side effects are NOT given as reasons.
  plan       - several moves are close (the usual case, also in won positions): explain
               the SHARED idea of the top moves (themes that recur in several engine lines),
               plus piece values: best piece = where the main idea is, worst / trapped piece
               = what improving moves should fix; and whether the best move rescues it.
Every statement comes from engine searches and board rules.
"""
from __future__ import annotations

import os
from collections import Counter

import chess
import pandas as pd

from .attribution import track
from .elimination import (ONLY_MOVE_CP, eliminate, explain_choice, line_motifs, render)
from .engines import MATE_CP, ModernEngine
from .features import VAL
from .piece_value import NOMINAL, dynamic_values, square_values

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
DECISIVE_CP = 3000    # a removal that swings this much changes the result (mate / no mate)
PLAN_CP = 50          # moves within this of the best share "the plan"
BINS = [(-1, 10, "<=10"), (10, 20, "11-20"), (20, 30, "21-30"), (30, 40, "31-40"), (40, 99, "41+")]


# --------------------------------------------------------------- piece values vs curve
class Curve:
    def __init__(self, path: str | None):
        self.v = {}
        if path and os.path.exists(path):
            for r in pd.read_csv(path).itertuples():
                if r.n >= 5 and r.median_cp > 0:
                    self.v[(r.piece, r.material_left)] = float(r.median_cp)

    def typical(self, piece: str, npm: int) -> float:
        label = next(b for lo, hi, b in BINS if lo < npm <= hi)
        if (piece, label) in self.v:
            return self.v[(piece, label)]
        for _, _, b in reversed(BINS):            # nearest available bucket
            if (piece, b) in self.v:
                return self.v[(piece, b)]
        return NOMINAL[chess.Piece.from_symbol(piece).piece_type] * 1.5


def _npm(board: chess.Board) -> int:
    return sum({chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}.get(p.piece_type, 0)
               for p in board.piece_map().values())


def piece_table(engine, board: chess.Board, curve: Curve, nodes: int) -> list[dict]:
    vals = dynamic_values(engine, board.fen(), nodes=nodes, tempo_check=True)[1:]
    static = engine.piece_values(board.fen())
    npm = _npm(board)
    for v in vals:
        st = static.get(v["square"])
        if st is not None:
            v["static_cp"] = round(100 * (st if v["piece"].isupper() else -st))
        # use the tempo-robust value: a removal that only matters because of a one-move threat is not value
        if v.get("robust_cp") is not None:
            v["raw_cp"], v["value_cp"] = v["value_cp"], v["robust_cp"]
        v["typical"] = round(curve.typical(v["piece"].upper(), npm))
        v["decisive"] = abs(v["value_cp"]) >= DECISIVE_CP      # mate scores: no meaningful multiple
        v["vs_typical"] = None if v["decisive"] else (round(v["value_cp"] / v["typical"], 2) if v["typical"] else None)
        sq = chess.parse_square(v["square"])
        v["mobility"] = len(board.attacks(sq) & ~chess.SquareSet(board.occupied_co[board.piece_at(sq).color]))
    return vals


# --------------------------------------------------------------- our themes along a line
def our_themes(board: chess.Board, pv: list[str], plies: int = 8) -> list[str]:
    us = board.turn
    b = board.copy()
    mob0 = {sq: len(b.attacks(sq)) for sq in chess.SquareSet(b.occupied_co[us])
            if b.piece_type_at(sq) in (chess.KNIGHT, chess.BISHOP, chess.ROOK)}
    where = {sq: sq for sq in mob0}            # original square -> current
    themes = []
    for u in pv[:plies]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        mover = b.turn
        pt = b.piece_type_at(mv.from_square)
        san = b.san(mv)
        for k, s in list(where.items()):
            if s == mv.from_square and mover == us:
                where[k] = mv.to_square
            elif s == mv.to_square and mover != us:
                where.pop(k)
        b.push(mv)
        if mover != us:
            continue
        movers = [(mv.to_square, pt)]
        if pt == chess.KING and abs(chess.square_file(mv.to_square) - chess.square_file(mv.from_square)) == 2:
            rook_sq = chess.square(5 if chess.square_file(mv.to_square) == 6 else 3, chess.square_rank(mv.to_square))
            movers = [(rook_sq, chess.ROOK)]
        # attack with tempo: our moved piece hits an enemy piece that is undefended or worth more
        for t in [t for sq_, _ in movers for t in b.attacks(sq_)]:
            p = b.piece_at(t)
            if p and p.color != us and p.piece_type != chess.KING and \
                    (not b.attackers(not us, t) or VAL[p.piece_type] > VAL[movers[0][1]]):
                themes.append(f"attack the {NAMES[p.piece_type]} on {chess.square_name(t)} with tempo ({san})")
        if pt == chess.PAWN and chess.square_file(mv.from_square) == chess.square_file(mv.to_square):
            if any(b.piece_at(t) and b.piece_at(t).color != us for t in b.attacks(mv.to_square)):
                themes.append(f"pawn advance that chases a piece ({san})")
        if pt == chess.PAWN and chess.square_file(mv.from_square) != chess.square_file(mv.to_square):
            ff = chess.BB_FILES[chess.square_file(mv.from_square)]
            heavy = [sq_ for sq_ in chess.SquareSet(ff & (b.pieces_mask(chess.ROOK, us) | b.pieces_mask(chess.QUEEN, us)))]
            if heavy and not ff & b.pieces_mask(chess.PAWN, us):
                themes.append(f"open the {chess.FILE_NAMES[chess.square_file(mv.from_square)]}-file for the "
                              f"{NAMES[b.piece_type_at(heavy[0])]} on {chess.square_name(heavy[0])} ({san})")
            else:
                themes.append(f"open the position with a pawn capture ({san})")
        if pt in (chess.ROOK, chess.QUEEN):
            fm = chess.BB_FILES[chess.square_file(mv.to_square)]
            if not fm & b.pieces_mask(chess.PAWN, us):
                themes.append(f"bring the {NAMES[pt]} to an open line ({san})")
            if pt == chess.ROOK and chess.square_rank(mv.to_square) == (2 if us == chess.WHITE else 5):
                themes.append(f"rook lift via the 3rd rank ({san})")
        if b.is_check():
            themes.append(f"check ({san})")
    # freed pieces: mobility jump of a passive piece
    for k, s in where.items():
        if s in chess.SquareSet(b.occupied_co[us]) and mob0[k] <= 2 and len(b.attacks(s)) >= mob0[k] + 3:
            themes.append(f"free the {NAMES[b.piece_type_at(s)]} from {chess.square_name(k)} "
                          f"({mob0[k]} -> {len(b.attacks(s))} squares)")
    return themes


def _theme_key(t: str) -> str:
    return t.split(" (")[0]


# --------------------------------------------------------------- main
def coach(engine: ModernEngine, fen: str, nodes: int = 1_000_000, value_nodes: int = 100_000,
          curve_path: str | None = None, fsf=None) -> dict:
    """fsf: optional wall.FSF instance -> wall decomposition (own worth / shield / in own way)."""
    board = chess.Board(fen)
    curve = Curve(curve_path)
    lines = engine.search(fen, nodes=nodes, multipv=5)
    lines.sort(key=lambda l: -l.score_cp_stm)
    best = lines[0]
    gap = best.score_cp_stm - lines[1].score_cp_stm if len(lines) > 1 else MATE_CP
    res = dict(fen=fen, best=board.san(chess.Move.from_uci(best.move)), eval_cp=best.score_cp_stm,
               line=board.variation_san([chess.Move.from_uci(u) for u in best.pv[:8]]))
    if best.mate is not None and best.mate > 0:
        res["route"] = "mate"
        return res
    if gap >= ONLY_MOVE_CP or board.is_check():
        res["route"] = "necessity"
        res["gap"] = gap
        el = eliminate(engine, fen, nodes=max(150_000, nodes // 5))
        res["elimination"] = render(el) if el.get("applicable") else None
        if len(lines) > 1:
            res["why_not_runner_up"] = explain_choice(engine, fen, best.move, lines[1].move, nodes=nodes)
        mv = chess.Move.from_uci(best.move)
        if board.piece_type_at(mv.from_square) not in (chess.KING, chess.PAWN):
            res["square_values"] = square_values(engine, fen, chess.square_name(mv.from_square),
                                                 nodes=max(300_000, nodes // 2))
        return res
    # plan route
    res["route"] = "plan"
    res["decided"] = abs(best.score_cp_stm) >= 300
    window = PLAN_CP if not res["decided"] else 120   # in won positions several moves 'win', just differently
    close = [l for l in lines if best.score_cp_stm - l.score_cp_stm <= window]
    res["close_moves"] = [board.san(chess.Move.from_uci(l.move)) for l in close]
    per_line = [set(map(_theme_key, our_themes(board, l.pv))) for l in close]
    cnt = Counter(t for s in per_line for t in s)
    res["shared_themes"] = [(t, n) for t, n in cnt.most_common() if n >= 2 or len(close) == 1][:6]
    res["best_line_themes"] = our_themes(board, best.pv)[:6]
    # initiative: the opponent's plan if we pass, and how the best move deals with it
    cal_path = os.path.join(os.path.dirname(curve_path), "threat_calibration.json") if curve_path else None
    cal = None
    if cal_path and os.path.exists(cal_path):
        import json
        with open(cal_path) as fh:
            cal = json.load(fh)
    op = opponent_plan(engine, board, nodes, cal)
    if op:
        op["pass_cost"] = best.score_cp_stm - op["eval_if_pass"]
        op["excess"] = op["pass_cost"] - op["normal_pass_cost"]
        king_threat = any(("king" in t) or ("check" in t) for t in op["themes"])
        # a threat aimed at our king counts at a lower bar than a general one
        op["defending"] = op["excess"] >= op["threshold"] * 0.75 or (king_threat and op["excess"] >= 50)
        op["king_threat"] = king_threat
    res["opponent_plan"] = op
    from .plan_pieces import plan_pieces
    if op:
        nb = board.copy()
        nb.push(chess.Move.null())
        tl = engine.search(nb.fen(), nodes=nodes)
        res["their_plan_pieces"] = plan_pieces(engine, board, not board.turn, tl[0].pv if tl else None, start_board=nb)
    res["our_plan_pieces"] = plan_pieces(engine, board, board.turn, best.pv)
    res["king_in_centre"] = king_in_centre(board, board.turn)
    res["best_is_castling"] = board.is_castling(chess.Move.from_uci(best.move))
    td = trade_down(engine, board)
    res["trade_down"] = td if td.get("pawn_balance") else None
    # piece values before and after the best move
    before = piece_table(engine, board, curve, value_nodes)
    res["decisive_pieces"] = [v for v in before if v["side"] == "ours" and v["decisive"]]
    ours = [v for v in before if v["side"] == "ours" and v["piece"].upper() != "P" and not v["decisive"]]
    res["best_piece"] = max(ours, key=lambda v: v["vs_typical"]) if ours else None
    res["worst_piece"] = min(ours, key=lambda v: v["vs_typical"]) if ours else None
    res["trapped"] = [v for v in ours if v["mobility"] <= 2]
    res["key_pawns"] = [v for v in before if v["side"] == "ours" and v["piece"].upper() == "P"
                        and v["vs_typical"] is not None and v["vs_typical"] >= 1.5]
    res["gap"] = gap
    res["harmful_own"] = [v for v in before if v["side"] == "ours" and -DECISIVE_CP < v["value_cp"] < -50]
    after_b, where = track(board, best.pv[:2])   # best move + reply: our side to move again
    after = {v["square"]: v for v in piece_table(engine, after_b, curve, value_nodes) if v["side"] == "ours"}
    if fsf is not None:
        from .wall import piece_values_fsf
        res["wall"] = piece_values_fsf(fsf, fen, nodes=200_000)
    res["values_after"] = {chess.square_name(k): after.get(chess.square_name(w)) for k, w in where.items()
                           if chess.square_name(w) in after}
    res["moved_to"] = {chess.square_name(k): chess.square_name(w) for k, w in where.items() if k != w}
    res["values_before"] = {v["square"]: v for v in before if v["side"] == "ours"}
    return res


def render_coach(r: dict) -> str:
    out = [f"{r['best']} (eval {r['eval_cp']:+d}). Line: {r['line']}."]
    if r["route"] == "mate":
        out.append("Forced mate - the line is the explanation.")
        return "\n".join(out)
    if r["route"] == "necessity":
        out.append(f"ONLY MOVE: every alternative is at least {r['gap']} cp worse - played so as not to lose.")
        if r.get("elimination"):
            out += r["elimination"].split("\n")[1:]
        if r.get("why_not_runner_up"):
            out.append("Best vs runner-up: " + r["why_not_runner_up"])
        if r.get("square_values"):
            def tag(w):
                return "lost there anyway" if w < 100 else ("half lost / out of play" if w < 300 else "keeps its value")
            out.append("What the piece is worth on each square: " + "; ".join(
                f"{v['move']} {v['worth_cp']:+d} cp ({tag(v['worth_cp'])})" for v in r["square_values"]) + ".")
        return "\n".join(out)
    status = ""
    if r["decided"]:
        status = ("The position is won; the question is how to convert. " if r["eval_cp"] > 0 else
                  "The position is lost; the question is how to resist and set problems. ")
    if len(r["close_moves"]) > 1:
        out.append(f"{status}{len(r['close_moves'])} moves are about equally good ({', '.join(r['close_moves'])}): "
                   "explain the shared idea, not the ranking.")
    else:
        out.append(f"{status}One move stands out ({r['gap']} cp ahead of the next) without being an only move.")
    op = r.get("opponent_plan")
    if op:
        verdict = ("WE ARE DEFENDING: the opponent has the initiative - this move is about survival, not improvement."
                   if op["defending"] else "The opponent has no strong threat - we can improve our position.")
        out.append(f"If we pass: {op['line']} (eval {op['eval_if_pass']:+d}); passing costs {op['pass_cost']} cp "
                   f"vs a normal {op['normal_pass_cost']:.0f} cp in the {op['band']}. {verdict}")
        if op["themes"]:
            out.append("The opponent's plan: " + "; ".join(dict.fromkeys(op["themes"])) + ".")
        for pp in r.get("their_plan_pieces", []):
            out.append(f"Key to the opponent's plan (whatever its value says): {pp['piece']} {pp['square']} - "
                       + "; ".join(pp["reasons"]) + ".")
        if op["defending"] and r.get("king_in_centre"):
            out.append("Our king is still in the centre: king safety is the issue" +
                       (f" - {r['best']} takes it out of the centre." if r.get("best_is_castling") else "."))
    td = r.get("trade_down")
    if td and td["pawn_balance"] < 0 and min(td.get("us_to_move", 0), td.get("them_to_move", 0)) <= -200:
        out.append(f"We are {-td['pawn_balance']} pawn(s) down and the pawn ending after a full trade is lost "
                   f"({td.get('us_to_move', 0):+d} / {td.get('them_to_move', 0):+d}): avoid trades - the opponent wants to simplify.")
    elif td and td["pawn_balance"] > 0 and max(td.get("us_to_move", 0), td.get("them_to_move", 0)) >= 200:
        out.append(f"We are {td['pawn_balance']} pawn(s) up and the pawn ending is winning: trades help us.")
    for pp in r.get("our_plan_pieces", []):
        out.append(f"Key to our plan: {pp['piece']} {pp['square']} - " + "; ".join(pp["reasons"]) + ".")
    if r["shared_themes"] and len(r["close_moves"]) > 1:
        out.append("Shared idea (recurs in several engine lines): " +
                   "; ".join(f"{t} [{n} lines]" for t, n in r["shared_themes"]) + ".")
    if r["best_line_themes"]:
        out.append(f"In the {r['best']} line: " + "; ".join(r["best_line_themes"]) + ".")
    fmt = lambda v: (f"{NAMES[chess.Piece.from_symbol(v['piece']).piece_type]} {v['square']} "
                     f"(engine {v['value_cp']} cp, static {v.get('static_cp', '?')} cp, typical {v['typical']} "
                     f"= {v['vs_typical']}x)")
    if r.get("decisive_pieces"):
        out.append("Pieces that decide the game (removing one changes the result): " +
                   ", ".join(f"{NAMES[chess.Piece.from_symbol(v['piece']).piece_type]} {v['square']}"
                             for v in r["decisive_pieces"]) + ".")
    if r["best_piece"]:
        out.append("Strongest piece: " + fmt(r["best_piece"]) + ".")
    if r["key_pawns"]:
        out.append("Pawns worth far more than normal (an idea is attached to them): " +
                   ", ".join(fmt(v) for v in r["key_pawns"]) + ".")
    defending = bool(r.get("opponent_plan") and r["opponent_plan"]["defending"])
    if r.get("wall"):
        W = r["wall"]
        name = lambda w: f"{NAMES[chess.Piece.from_symbol(w['piece']).piece_type]} {w['square']}"
        ours_np = [w for w in W if w["side"] == "ours" and w["piece"].upper() != "P"]
        if ours_np:
            # weakest by its own worth relative to the typical value of its type
            npm = sum({'n': 3, 'b': 3, 'r': 5, 'q': 9}.get(w["piece"].lower(), 0) for w in W)
            worst = min(ours_np, key=lambda w: w["wall"] / max(1, {'n': 3, 'b': 3, 'r': 5, 'q': 9}[w["piece"].lower()]))
            r["worst_piece"] = None     # replaced by the wall-based verdict below
            out.append(f"Weakest piece by its own worth (square effects removed): {name(worst)} "
                       f"(worth {worst['wall']} cp itself)" +
                       (" - secondary for now: first deal with the threat." if defending else " - improving it makes sense."))
        sh = [w for w in W if w["empty_square_worth"] <= -100]
        bl = [w for w in W if w["empty_square_worth"] >= 100]
        for side, label in (("ours", "our"), ("theirs", "their")):
            s_ = [w for w in sh if w["side"] == side]
            b_ = [w for w in bl if w["side"] == side]
            if s_:
                out.append(f"Shields ({label} side - if they disappeared, the square would help the other side): " +
                           ", ".join(f"{name(w)} ({-w['empty_square_worth']} cp of cover)" for w in s_) + ".")
            if b_:
                out.append(f"In {label} own way (their square is worth more empty, to {label} own pieces): " +
                           ", ".join(f"{name(w)} (+{w['empty_square_worth']} cp if it moved away)" for w in b_) + ".")
    if r["worst_piece"]:
        out.append("Weakest piece: " + fmt(r["worst_piece"]) +
                   (" - secondary for now: first deal with the threat." if defending else " - improving it makes sense."))
    if r["trapped"]:
        out.append("Boxed in (<= 2 squares): " + ", ".join(fmt(v) for v in r["trapped"]) + ".")
    arte = [v for v in r["values_before"].values() if v.get("tempo_artefact")]
    if arte:
        out.append("One-move-threat artefacts (value vanishes once the opponent may move first): " +
                   ", ".join(f"{NAMES[chess.Piece.from_symbol(v['piece']).piece_type]} {v['square']} "
                             f"({v['raw_cp']} -> {v['value_cp']} cp)" for v in arte) + ".")
    looks = sorted([v for v in r["values_before"].values() if v.get("static_cp") is not None
                    and not v.get("decisive") and v["piece"].upper() != "P"],
                   key=lambda v: -abs(v["value_cp"] - v["static_cp"]))[:2]
    if looks:
        out.append("Static vs engine (what the board shows vs what the engine counts on): " + ", ".join(
            f"{NAMES[chess.Piece.from_symbol(v['piece']).piece_type]} {v['square']} static {v['static_cp']} "
            f"-> engine {v['value_cp']} cp ({'engine counts on it' if v['value_cp'] > v['static_cp'] else 'worth less than it looks'})"
            for v in looks) + ".")
    if r["harmful_own"]:
        out.append("Pieces/pawns in our own way (we'd be better without them): " +
                   ", ".join(fmt(v) for v in r["harmful_own"]) + ".")
    # coordination after best move + reply: biggest changes in our pieces' value
    ch = []
    for sq, v in r["values_before"].items():
        # follow simple identity by square; moved pieces show up as new squares
        a = r["values_after"].get(sq)
        if a and not a.get("decisive") and not v.get("decisive"):
            ch.append((a["value_cp"] - v["value_cp"], sq, v))
    ch.sort(key=lambda x: -abs(x[0]))
    if ch:
        out.append("After the best move and the reply, our pieces' values change most: " +
                   ", ".join(f"{NAMES[chess.Piece.from_symbol(v['piece']).piece_type]} {sq}"
                             f"{'->' + r['moved_to'][sq] if sq in r['moved_to'] else ''} {d:+d} cp"
                             for d, sq, v in ch[:3]) + ".")
    return "\n".join(out)


# --------------------------------------------------------------- initiative (from review of position 3)
def _skewers(b: chess.Board, mover_sq: int, victim: chess.Color) -> list[str]:
    """Slider on mover_sq attacks a victim piece with a more valuable victim piece / king behind it."""
    pt = b.piece_type_at(mover_sq)
    if pt not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        return []
    out = []
    for t in b.attacks(mover_sq):
        p = b.piece_at(t)
        if not p or p.color != victim:
            continue
        df = (chess.square_file(t) > chess.square_file(mover_sq)) - (chess.square_file(t) < chess.square_file(mover_sq))
        dr = (chess.square_rank(t) > chess.square_rank(mover_sq)) - (chess.square_rank(t) < chess.square_rank(mover_sq))
        f, r = chess.square_file(t) + df, chess.square_rank(t) + dr
        while 0 <= f < 8 and 0 <= r < 8:
            q = b.piece_at(chess.square(f, r))
            if q:
                if q.color == victim and (q.piece_type == chess.KING or VAL[q.piece_type] > VAL[p.piece_type]):
                    out.append(f"{NAMES[pt]} lines up {NAMES[p.piece_type]} {chess.square_name(t)} with the "
                               f"{NAMES[q.piece_type]} on {chess.square_name(chess.square(f, r))} behind it")
                break
            f, r = f + df, r + dr
    return out


def opponent_plan(engine: ModernEngine, board: chess.Board, nodes: int, calibration: dict | None) -> dict | None:
    """What does the opponent want if we pass? Size of the threat vs the normal cost of passing."""
    from .engines import sf_phase
    from .variation import phase_band
    if board.is_check():
        return None
    nb = board.copy()
    nb.push(chess.Move.null())
    t = engine.search(nb.fen(), nodes=nodes)
    if not t:
        return None
    us = board.turn
    themes, b = [], nb.copy()
    king_files = {chess.square_file(board.king(us))} if board.king(us) is not None else set()
    for u in t[0].pv[:8]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        mover, san = b.turn, b.san(mv)
        b.push(mv)
        if mover != us:
            pt = b.piece_type_at(mv.to_square)
            if b.is_check():
                themes.append(f"...{san} check")
            themes += [f"...{san}: {s}" for s in _skewers(b, mv.to_square, us)]
            if pt in (chess.ROOK, chess.QUEEN) and chess.square_file(mv.to_square) in king_files:
                themes.append(f"...{san} puts a {NAMES[pt]} on our king's file")
            if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(mv.from_square) in (0, 7):
                themes.append(f"...{san} develops a piece")
    band = phase_band(sf_phase(board))
    cal = (calibration or {}).get(band, {"median_pass_cost": 0, "threshold_excess": 75})
    return dict(line=nb.variation_san([chess.Move.from_uci(u) for u in t[0].pv[:8]]),
                eval_if_pass=-t[0].score_cp_stm, themes=themes, band=band,
                normal_pass_cost=cal["median_pass_cost"], threshold=cal["threshold_excess"])


def trade_down(engine: ModernEngine, board: chess.Board, nodes: int = 400_000) -> dict:
    """If every piece were traded: who wins the pawn ending? (both sides to move, root perspective)"""
    b = board.copy(stack=False)
    for sq, p in list(b.piece_map().items()):
        if p.piece_type not in (chess.KING, chess.PAWN):
            b.remove_piece_at(sq)
    b.castling_rights = 0
    b.ep_square = None
    b.clear_stack()
    res = {}
    for who in (board.turn, not board.turn):
        bb = b.copy(stack=False)
        bb.turn = who
        if not bb.is_valid():
            continue
        lines = engine.search(bb.fen(), nodes=nodes)
        if lines:
            res["us_to_move" if who == board.turn else "them_to_move"] = lines[0].score_cp_stm * (1 if who == board.turn else -1)
    pawns = len(board.pieces(chess.PAWN, board.turn)) - len(board.pieces(chess.PAWN, not board.turn))
    return dict(pawn_balance=pawns, **res)


def king_in_centre(board: chess.Board, color: chess.Color) -> bool:
    k = board.king(color)
    return k is not None and chess.square_file(k) in (3, 4, 5) and chess.square_rank(k) == (0 if color == chess.WHITE else 7)


# --------------------------------------------------------------- line helper
def settled_line(engine: ModernEngine, board: chess.Board, pv: list[str], nodes: int = 300_000,
                 min_plies: int = 2, max_ext: int = 3) -> tuple[chess.Board, list[str]]:
    """Play the PV; if it is too short or ends in the middle of an exchange (a capture just
    happened, check, or a capture is the engine's next move), extend it by searching on from its
    end. Engine PVs are often cut short, which made 'X wins material' claims wrong."""
    b = board.copy()
    line = []
    for u in pv:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        line.append(u)
    for _ in range(max_ext + 4):
        if b.is_game_over():
            break
        nxt = engine.search(b.fen(), nodes=nodes)
        if not nxt or not nxt[0].pv:
            break
        n0 = chess.Move.from_uci(nxt[0].pv[0])
        unsettled = (len(line) < min_plies or b.is_check() or b.is_capture(n0) or
                     False)
        if line:
            last = chess.Move.from_uci(line[-1])
            bb = b.copy()
            bb.pop()
            unsettled = unsettled or bb.is_capture(last)
        if not unsettled:
            break
        b.push(n0)
        line.append(n0.uci())
    return b, line


# --------------------------------------------------------------- why not THIS move?
def why_not(engine: ModernEngine, fen: str, move_san: str, nodes: int = 1_500_000) -> str:
    """Explain why a move the player suggests is worse than the engine's choice."""
    from .elimination import line_motifs
    board = chess.Board(fen)
    mv = board.parse_san(move_san)
    us = board.turn
    best = engine.search(fen, nodes=nodes)[0]
    best_san = board.san(chess.Move.from_uci(best.move))
    b = board.copy()
    b.push(mv)
    rep = engine.search(b.fen(), nodes=nodes)[0]
    score = -rep.score_cp_stm
    in_check = board.is_check()
    if not in_check:      # a 'pass' from check is an illegal position (it crashes the engine)
        nb = board.copy()
        nb.push(chess.Move.null())
        p = engine.search(nb.fen(), nodes=nodes)[0]
        pass_eval = -p.score_cp_stm
    else:
        nb, p, pass_eval = None, None, None
    out = [f"{move_san}: {score:+d} vs {best_san} {best.score_cp_stm:+d} ({best.score_cp_stm - score} cp worse). "
           f"Engine reply: {board.variation_san([mv] + [chess.Move.from_uci(u) for u in rep.pv[:7]])}."]
    # 1) what does the opponent do right after our move? (the simplest mistakes: something left hanging)
    if rep.pv:
        r0 = chess.Move.from_uci(rep.pv[0])
        if b.is_capture(r0) and b.piece_at(r0.to_square):
            victim = b.piece_at(r0.to_square)
            was_attacked = bool(board.attackers(not us, r0.to_square)) if board.piece_at(r0.to_square) else False
            # only call it a loss if the material balance is really down at the end of the exchange
            bq, _ = settled_line(engine, b, rep.pv[:1], nodes=max(200_000, nodes // 4))
            matf = lambda x: sum(VAL[q.piece_type] * (1 if q.color == us else -1) for q in x.piece_map().values())
            lost = matf(board) - matf(bq)      # compared with BEFORE our move (our own capture counts)
            where = f"our {NAMES[victim.piece_type]} on {chess.square_name(r0.to_square)}"
            if lost >= 1:
                out.append(f"Mistake: after {move_san}, ...{b.san(r0)} wins material ({-lost:+d} for us when the "
                           f"exchanges stop): {where} "
                           + ("was already attacked and the move did not deal with it." if was_attacked
                              else "was left undefended."))
            else:
                out.append(f"After {move_san}, ...{b.san(r0)} takes {where}, but it is an exchange "
                           f"(material level when it stops): the problem is elsewhere.")
    # 2) what did the best move achieve that ours does not? (missed opportunity vs ignored threat)
    bl, bline = settled_line(engine, board, best.pv[:1], nodes=max(200_000, nodes // 4))
    mat0 = sum(VAL[q.piece_type] * (1 if q.color == us else -1) for q in board.piece_map().values())
    gained = sum(VAL[q.piece_type] * (1 if q.color == us else -1) for q in bl.piece_map().values()) - mat0
    # it is only OUR missed chance if we make the first capture of that line
    tb = board.copy()
    for u in bline:
        m_ = chess.Move.from_uci(u)
        if tb.is_capture(m_):
            if tb.turn != us:
                gained = 0
            break
        tb.push(m_)
    if gained > 0:
        out.append(f"Missed chance: {best_san} wins material ({gained:+d} after "
                   f"{board.variation_san([chess.Move.from_uci(u) for u in bline])}).")
    # the opponent's threat itself, named by its first move
    tline = nb.variation_san([chess.Move.from_uci(u) for u in p.pv[:4]]) if p is not None else ""
    threat = best.score_cp_stm - pass_eval if pass_eval is not None else 0
    if threat >= 75 and gained <= 0:
        out.append(f"The opponent's threat (if we pass): {tline}.")
    if threat >= 75:
        share = (score - pass_eval) / threat
        verdict = ("solves the threat" if share >= 0.8 else "only partly deals with the threat" if share >= 0.3
                   else "does almost nothing against the threat - it is close to passing" if share >= 0
                   else "is even worse than passing - it helps the opponent")
        out.append(f"Threat check: passing gives {pass_eval:+d}, {best_san} gives {best.score_cp_stm:+d}; "
                   f"{move_san} gives {score:+d} -> it {verdict} ({share:.0%} of what {best_san} achieves).")
    # does the opponent's plan still work? themes on the reply line
    themes, bb, captures = [], b.copy(), 0
    for u in rep.pv[:8]:
        m = chess.Move.from_uci(u)
        if m not in bb.legal_moves:
            break
        mover, san = bb.turn, bb.san(m)
        captures += bb.is_capture(m)
        bb.push(m)
        if mover != us:
            if bb.is_check():
                themes.append(f"...{san} check")
            themes += [f"...{san}: {s}" for s in _skewers(bb, m.to_square, us)]
            pt = bb.piece_type_at(m.to_square)
            k = bb.king(us)
            if pt in (chess.ROOK, chess.QUEEN) and k is not None and chess.square_file(m.to_square) == chess.square_file(k):
                themes.append(f"...{san} puts a {NAMES[pt]} on our king's file")
    pb_ = b.copy()
    for u in rep.pv[:8]:
        m_ = chess.Move.from_uci(u)
        if m_ not in pb_.legal_moves:
            break
        mover_ = pb_.turn
        san_ = pb_.san(m_)
        pb_.push(m_)
        if mover_ != us and pb_.piece_type_at(m_.to_square) == chess.PAWN and \
                chess.square_rank(m_.to_square) == (6 if mover_ == chess.WHITE else 1):
            themes.append(f"{san_} puts a pawn on the 7th rank, one step from promoting - a piece of ours is tied to stopping it")
    themes += [t for t in line_motifs(board, [mv.uci()] + rep.pv, plies=8)
               if t.startswith("...") and " wins our " not in t]   # captures are judged by the net balance below
    if themes:
        out.append("The opponent's plan still works: " + "; ".join(dict.fromkeys(themes)) + ".")
    mat = lambda x: sum(VAL[q.piece_type] * (1 if q.color == us else -1) for q in x.piece_map().values())
    if mat(bb) != mat(board):
        out.append(f"Net material at the end of that line: {mat(bb) - mat(board):+d} for us.")
    elif captures >= 2:
        traded = sorted({NAMES[q.piece_type] + 's' for sq_, q in board.piece_map().items()
                         if q.piece_type not in (chess.KING, chess.PAWN)} -
                        {NAMES[q.piece_type] + 's' for sq_, q in bb.piece_map().items()})
        pb = len(board.pieces(chess.PAWN, us)) - len(board.pieces(chess.PAWN, not us))
        msg = f"The line liquidates ({captures} captures, net material 0"
        msg += f"; all {', '.join(traded)} come off)" if traded else ")"
        if pb < 0:
            msg += f" into a simpler position where we are {-pb} pawn(s) down - exactly what the opponent wants."
        else:
            msg += "."
        out.append(msg)
    if king_in_centre(b, us) and not king_in_centre(_after_move(board, best.move), us):
        out.append(f"Our king stays in the centre, while {best_san} gets it out.")
    txt = "\n".join(out)
    if us == chess.BLACK:
        # '...' marks Black's moves; here the opponent is White, so drop it outside move numbers
        import re
        txt = re.sub(r"(?<![0-9])\.\.\.(?=[A-Za-z])", "", txt)
    return txt


def _after_move(board: chess.Board, uci: str) -> chess.Board:
    b = board.copy()
    b.push(chess.Move.from_uci(uci))
    return b
