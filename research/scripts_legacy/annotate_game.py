"""Annotate EVERY move of a game with the current explainer (both sides).

usage: python scripts/annotate_game.py --modern SF --fsf FSF --pgn GAME --evals EVALS.json --out OUT.md
       [--start PLY] [--end PLY]   (run in chunks; outputs are appended per ply as JSON lines)
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from nnue_explain.coach import NAMES, our_themes, why_not  # noqa: E402
from nnue_explain.elimination import eliminate, render, square_facts, threatened_pieces  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.wall import FSF, piece_values_fsf  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modern", required=True)
ap.add_argument("--fsf", required=True)
ap.add_argument("--pgn", required=True)
ap.add_argument("--evals", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--end", type=int, default=999)
a = ap.parse_args()

eng = ModernEngine(a.modern)
fsf = FSF(a.fsf)
game = chess.pgn.read_game(open(a.pgn))
EV = json.load(open(a.evals))
N = 600_000


def verdict(r):
    if r["loss"] >= 300:
        return "blunder"
    if r["loss"] >= 100:
        return "mistake"
    if r["loss"] >= 50:
        return "inaccuracy"
    if r["move"] == r["best"] and r["gap12"] >= 100:
        return "only move (found it)"
    if r["move"] == r["best"]:
        return "best move"
    return "good"


board = game.board()
for ply, mv in enumerate(game.mainline_moves()):
    if ply >= a.end:
        break
    if ply < a.start:
        board.push(mv)
        continue
    r = EV[ply]
    side = "White" if board.turn else "Black"
    fen = board.fen()
    san = board.san(mv)
    notes = []
    v = verdict(r)
    to_white = (lambda x: x) if board.turn else (lambda x: -x)
    notes.append(f"eval before {to_white(r['best_eval']) / 100:+.2f} (White's view); after {san}: "
                 f"{to_white(r['played_eval']) / 100:+.2f}. Verdict: {v}"
                 + (f" (costs {r['loss']} cp)" if r["loss"] >= 50 else ""))
    if r["move"] != r["best"]:
        notes.append(f"Engine: {r['best']} - line {r['pv']}")
    elif r["gap12"] >= 100:
        notes.append(f"Every alternative is at least {r['gap12']} cp worse.")
    # pending threats in the position before the move
    th = threatened_pieces(board)
    if th and not board.is_check():
        t = th[0]
        notes.append(f"Problem on the board: {side}'s {NAMES[t['piece']]} on {chess.square_name(t['square'])} "
                     f"is attacked by the {NAMES[board.piece_type_at(t['attacker'])]} on {chess.square_name(t['attacker'])}.")
    # what the opponent would do if this side passed
    if not board.is_check():
        nb = board.copy()
        nb.push(chess.Move.null())
        tl = eng.search(nb.fen(), nodes=N)
        if tl:
            pass_eval = -tl[0].score_cp_stm
            cost = r["best_eval"] - pass_eval
            if cost >= 150:
                notes.append(f"Opponent's threat if {side} passed: {nb.variation_san([chess.Move.from_uci(u) for u in tl[0].pv[:4]])} "
                             f"(passing would cost {cost} cp).")
    # what the played move does in its own line
    after = board.copy()
    after.push(mv)
    if not after.is_game_over():
        rep = eng.search(after.fen(), nodes=N)
        if rep:
            pv = [mv.uci()] + rep[0].pv[:7]
            th_ = our_themes(board, pv, plies=8)
            if th_:
                notes.append("In the line after it: " + "; ".join(dict.fromkeys(th_)) + ".")
            notes.append(f"Expected continuation: {board.variation_san([chess.Move.from_uci(u) for u in pv[:6]])}")
    if board.piece_type_at(mv.from_square) not in (chess.PAWN, chess.KING):
        f = square_facts(board, mv)
        notes.append(f"The {NAMES[board.piece_type_at(mv.from_square)]} on {f['square']}: "
                     f"{'protected' if f['defended'] else 'unprotected'}, sees {f['mobility']} squares"
                     + (f", guards {', '.join(f['protects'])}" if f["protects"] else "") + ".")
    # mistakes: full why-not
    if r["loss"] >= 100:
        notes.append("Why it is a mistake: " + why_not(eng, fen, san, nodes=N * 2).replace("\n", " | "))
    # only moves with a piece under attack: the elimination
    elif r["gap12"] >= 100 and th and not board.is_check() and r["move"] == r["best"]:
        el = eliminate(eng, fen, nodes=N // 3)
        if el.get("applicable"):
            notes.append("Why it is the only move: " + " | ".join(render(el).split("\n")[1:4]))
    # piece readings for the side that just moved (after the move), skipped in trivial endings
    if not after.is_game_over() and len(after.piece_map()) > 4:
        try:
            W = piece_values_fsf(fsf, after.fen(), nodes=120_000)
            mover = [w for w in W if w["side"] == "theirs"]       # after the move the mover is 'theirs'
            nonp = [w for w in mover if w["piece"].upper() != "P"]
            parts = []
            if nonp:
                nomv = {'n': 3, 'b': 3, 'r': 5, 'q': 9}
                weak = min(nonp, key=lambda w: w["wall"] / nomv[w["piece"].lower()])
                parts.append(f"weakest piece {NAMES[chess.Piece.from_symbol(weak['piece']).piece_type]} {weak['square']}"
                             f" ({weak['wall']} cp)")
            sh = [w for w in mover if w["empty_square_worth"] <= -120]
            bl = [w for w in mover if w["empty_square_worth"] >= 120]
            if sh:
                parts.append("cover: " + ", ".join(f"{NAMES[chess.Piece.from_symbol(w['piece']).piece_type]} {w['square']}" for w in sh))
            if bl:
                parts.append("in own way: " + ", ".join(f"{NAMES[chess.Piece.from_symbol(w['piece']).piece_type]} {w['square']}" for w in bl))
            if parts:
                notes.append(f"{side}'s pieces now: " + "; ".join(parts) + ".")
        except Exception as ex:          # never let one reading stop the annotation
            notes.append(f"(piece readings skipped: {ex})")
    rec = dict(ply=ply, num=ply // 2 + 1, side=side, move=san, verdict=v, loss=r["loss"], notes=notes)
    with open(a.out, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(f"{rec['num']}{'.' if side == 'White' else '...'} {san} {v}", flush=True)
    board.push(mv)
fsf.close()
eng.close()
