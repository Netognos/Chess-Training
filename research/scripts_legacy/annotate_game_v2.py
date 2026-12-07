"""Annotate every move, v2 (teaching layer): opening mode, error type, idea from the follow-up,
moved-piece value before/after and what goes down.

usage: python scripts/annotate_game_v2.py --modern SF --fsf FSF --pgn GAME --evals EVALS.json --out OUT.jsonl [--start PLY]
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from nnue_explain.coach import NAMES, our_themes, settled_line, why_not  # noqa: E402
from nnue_explain.elimination import eliminate, render, threatened_pieces  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.teach import (error_type, followup_intent, in_opening, moved_piece_values,  # noqa: E402
                                opening_info, principle_tags)
from nnue_explain.wall import FSF  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modern", required=True)
ap.add_argument("--fsf", required=True)
ap.add_argument("--pgn", required=True)
ap.add_argument("--evals", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--start", type=int, default=0)
a = ap.parse_args()

eng = ModernEngine(a.modern)
fsf = FSF(a.fsf)
game = chess.pgn.read_game(open(a.pgn))
moves = list(game.mainline_moves())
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
reported_pins = set()


def dedupe_pins(tags):
    out = []
    for t in tags:
        if t.startswith("leaves our"):
            key = t.split(" by ")[0]
            if key in reported_pins:
                continue
            reported_pins.add(key)
        out.append(t)
    return out


moved_count = {}
sans = []
opening_named = False
for ply, mv in enumerate(moves):
    r = EV[ply]
    san = board.san(mv)
    if ply < a.start:
        moved_count[mv.to_square] = moved_count.pop(mv.from_square, 0) + 1
        sans.append(san)
        board.push(mv)
        continue
    side = "White" if board.turn else "Black"
    fen = board.fen()
    v = verdict(r)
    to_white = (lambda x: x) if board.turn else (lambda x: -x)
    head = (f"{to_white(r['best_eval']) / 100:+.2f} → {to_white(r['played_eval']) / 100:+.2f}"
            if abs(r["best_eval"]) < 5000 else "mate")
    notes = []
    opening = in_opening(board, ply)
    tags = dedupe_pins(principle_tags(board, mv, moved_count))
    after = board.copy()
    after.push(mv)

    # ---------------------------------------------------------------- opening mode
    if opening and r["loss"] < 80:
        if not opening_named:
            info = opening_info(sans + [san]) if ply >= 3 else None
            if info:
                notes.append(f"Opening: {info['name']}. {info['white_plan']} {info['black_plan']}")
                opening_named = True
        good = [t for t in tags if not t.startswith(("moves the same piece", "early queen", "leaves our", "now blocks"))]
        warn = [t for t in tags if t not in good]
        if r["loss"] < 30 and good:
            notes.append("Good: " + "; ".join(good) + ".")
        elif good:
            notes.append("Fine: " + "; ".join(good) + ".")
        if warn:
            notes.append("Watch out: " + "; ".join(warn) + ".")
        if r["move"] != r["best"] and r["loss"] >= 30:
            alt = [t for t in principle_tags(board, board.parse_san(r["best"]), moved_count) if not t.startswith("leaves our")]
            notes.append(f"Engine prefers {r['best']}" + (f" ({'; '.join(alt)})" if alt else "") + ".")
        if board.piece_type_at(mv.from_square) == chess.PAWN and chess.square_file(mv.to_square) not in (3, 4):
            intent = followup_intent(board, moves, ply)
            if intent:
                notes.append(intent)
    else:
        # ------------------------------------------------------------ middlegame / endgame / opening mistakes
        if r["move"] != r["best"]:
            notes.append(f"Engine: {r['best']}, line {r['pv']}.")
        elif r["gap12"] >= 100:
            notes.append(f"Only move: every alternative is at least {r['gap12']} cp worse.")
        if tags:
            notes.append("The move: " + "; ".join(tags) + ".")
        th = threatened_pieces(board)
        if th and not board.is_check():
            t = th[0]
            notes.append(f"Problem on the board: {side}'s {NAMES[t['piece']]} on {chess.square_name(t['square'])} "
                         f"is attacked by the {NAMES[board.piece_type_at(t['attacker'])]} on {chess.square_name(t['attacker'])}.")
        if not after.is_game_over():
            rep = eng.search(after.fen(), nodes=N)
            if rep:
                th_ = our_themes(board, [mv.uci()] + rep[0].pv[:7], plies=8)
                if th_:
                    notes.append("In the line after it: " + "; ".join(dict.fromkeys(th_)) + ".")
        if r["loss"] >= 50:
            # error type + why + idea from the follow-up
            wn = why_not(eng, fen, san, nodes=N * 2)
            m_share = re.search(r"\((-?\d+)% of what", wn)
            share = int(m_share.group(1)) / 100 if m_share else None
            rp = eng.search(after.fen(), nodes=N)
            settled, _ = settled_line(eng, after, rp[0].pv[:1] if rp else [], nodes=300_000)
            best_uci = board.parse_san(r["best"]).uci()
            et = error_type(board, mv, best_uci, rp[0].pv if rp else [], share, settled)
            notes.append("What kind of error: " + "; ".join(et) + ".")
            notes.append("Why: " + wn.split("\n", 1)[1].replace("\n", " ") if "\n" in wn else "Why: " + wn)
            intent = followup_intent(board, moves, ply)
            if intent:
                notes.append(intent)
            if opening:
                alt = [t for t in principle_tags(board, board.parse_san(r["best"]), moved_count) if not t.startswith("leaves our")]
                notes.append(f"Standard alternative: {r['best']}" + (f" ({'; '.join(alt)})" if alt else "") + ".")
        elif r["gap12"] >= 100 and r["move"] == r["best"] and threatened_pieces(board) and not board.is_check():
            el = eliminate(eng, fen, nodes=N // 3)
            if el.get("applicable"):
                notes.append("Why it is the only move: " + " | ".join(render(el).split("\n")[1:4]))
        elif ply + 2 < len(moves) and board.piece_type_at(mv.from_square) == chess.KING:
            intent = followup_intent(board, moves, ply)
            if intent:
                notes.append(intent)
        # moved piece value before -> after, and what goes down
        if not after.is_game_over() and len(after.piece_map()) > 4:
            try:
                mp = moved_piece_values(fsf, board, mv)
            except Exception:
                mp = None
            if mp and mp["moved"]:
                m_ = mp["moved"]
                was_attacked = bool(board.attackers(not board.turn, mv.from_square))
                line = (f"The {m_['piece']} is worth {m_['before']} cp before"
                        + (" (it was under attack there)" if was_attacked else "")
                        + f" and {m_['after']} cp after the move ({m_['change']:+d}).")
                if r["loss"] >= 50 and m_["change"] >= 0:
                    downs = ", ".join(f"{n} {d:+d}" for d, n in mp["own_drops"] if d <= -100)
                    ups = ", ".join(f"{n} +{d}" for d, n in mp["their_rises"] if d >= 100)
                    line += " It gains value, yet the move is an error: " + (f"our {downs} lose value" if downs else "")
                    line += ("; " if downs and ups else "") + (f"the opponent's {ups} gain" if ups else "")
                    if not downs and not ups:
                        line += "the loss is in the opponent's reply, not in our pieces' values"
                    line += "."
                elif mp["own_drops"] and abs(m_["change"]) >= 60:
                    line += " Also changes: " + ", ".join(f"{n} {d:+d}" for d, n in mp["own_drops"]) + "."
                notes.append(line)
    rec = dict(ply=ply, num=ply // 2 + 1, side=side, move=san, verdict=v, loss=r["loss"], head=head,
               opening=opening, notes=notes)
    with open(a.out, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(f"{rec['num']}{'.' if side == 'White' else '...'} {san} {v}", flush=True)
    moved_count[mv.to_square] = moved_count.pop(mv.from_square, 0) + 1
    sans.append(san)
    board.push(mv)
fsf.close()
eng.close()
