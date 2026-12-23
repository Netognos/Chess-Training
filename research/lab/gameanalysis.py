"""Lichess-style game analysis on top of the engine pool (no explanations here).

Pass 1: every position, single PV, `nodes` per position (cache + dedupe + reverse-order chunks).
Pass 2: MultiPV on the critical positions only (before every inaccuracy/mistake/blunder, big swings,
        and positions where the played move was the only good move), to get the alternatives.

Output per ply (mover's view where it says "mover"):
  fen, san, uci, eval_white (cp, mates mapped to +-10000), best_uci/best_san, pv_san,
  wp_before/wp_after (mover), drop, accuracy, cls (inaccuracy/mistake/blunder/None),
  critical (bool + reasons), alternatives (pass 2: up to `multipv` lines with eval for the mover)
"""
from __future__ import annotations

import io
import json
import time
from dataclasses import dataclass

import chess
import chess.pgn

from cu.engine import EnginePool, Result
from cu.scoring import MATE_CP, accuracy, classify, win_pct


def move_accuracy(wp_before: float, wp_after: float) -> float:
    """The same from the mover's win% before and after the move."""
    return accuracy(max(0.0, wp_before - wp_after))


def harmonic_mean(xs: list[float]) -> float | None:
    xs = [max(x, 1e-3) for x in xs]
    return len(xs) / sum(1 / x for x in xs) if xs else None


@dataclass
class Settings:
    nodes: int = 300_000          # pass 1, per position
    critical_nodes: int = 1_000_000
    multipv: int = 3
    swing_wp: float = 20.0        # a move that changes the winning chances by this much is critical
    only_move_gap_wp: float = 15.0
    pass2: bool = True


def _white(cp_stm: int, turn: bool) -> int:
    return cp_stm if turn == chess.WHITE else -cp_stm


def game_positions(pgn_text: str):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError("no game in PGN")
    b = game.board()
    fens, moves = [b.fen()], []
    for mv in game.mainline_moves():
        moves.append((b.san(mv), mv.uci(), b.turn))
        b.push(mv)
        fens.append(b.fen())
    return game, fens, moves


def _eval_white(r: Result, fen: str) -> int:
    b = chess.Board(fen)
    if b.is_checkmate():
        return -MATE_CP if b.turn == chess.WHITE else MATE_CP
    if b.is_game_over():
        return 0
    if not r.best:
        return 0
    return _white(r.best.value, b.turn)


def analyse_game(pool: EnginePool, pgn_text: str, s: Settings | None = None) -> dict:
    s = s or Settings()
    t0 = time.perf_counter()
    game, fens, moves = game_positions(pgn_text)
    st0 = dict(pool.stats)
    r1 = pool.analyse(fens, nodes=s.nodes, multipv=1)
    t1 = time.perf_counter()
    ev = [_eval_white(r, f) for r, f in zip(r1, fens)]
    plies = []
    for i, (san, uci, turn) in enumerate(moves):
        sign = 1 if turn == chess.WHITE else -1
        before, after = sign * ev[i], sign * ev[i + 1]
        wpb, wpa = win_pct(before), win_pct(after)
        drop = max(0.0, wpb - wpa)
        b = chess.Board(fens[i])
        best = r1[i].best
        best_uci = best.pv[0] if best else None
        best_san = b.san(chess.Move.from_uci(best_uci)) if best_uci else None
        pv_san = b.variation_san([chess.Move.from_uci(u) for u in (best.pv[:8] if best else [])]) if best else ""
        cls = classify(drop) if best_uci != uci else None
        reasons = []
        if cls in ("mistake", "blunder", "inaccuracy"):
            reasons.append(cls)
        if abs(wpa - wpb) >= s.swing_wp:
            reasons.append("swing")
        played_mates = chess.Board(fens[i + 1]).is_checkmate()
        if best_uci and best_uci != uci and not played_mates:
            tb_ = b.copy()
            tb_.push(chess.Move.from_uci(best_uci))
            if tb_.is_checkmate():
                reasons.append("missed_mate_in_one")
        plies.append(dict(ply=i, fen=fens[i], san=san, uci=uci, mover="white" if turn else "black",
                          eval_white_before=ev[i], eval_white_after=ev[i + 1], wp_before=round(wpb, 1),
                          wp_after=round(wpa, 1), drop=round(drop, 1), accuracy=round(move_accuracy(wpb, wpa), 1),
                          cls=cls, best_uci=best_uci, best_san=best_san, pv_san=pv_san, reasons=reasons,
                          alternatives=None))
    # pass 2: alternatives on critical positions + only-move detection on all positions where the best move was played
    crit = [p["ply"] for p in plies if p["reasons"]] if s.pass2 else []
    cand_only = [p["ply"] for p in plies if not p["reasons"] and p["best_uci"] == p["uci"]
                 and abs(p["eval_white_before"]) < 600] if s.pass2 else []
    r2 = (pool.analyse([fens[i] for i in crit], nodes=s.critical_nodes, multipv=s.multipv) if crit else []) + \
         (pool.analyse([fens[i] for i in cand_only], nodes=s.nodes, multipv=s.multipv) if cand_only else [])
    for i, r in zip(crit + cand_only, r2):
        p = plies[i]
        b = chess.Board(fens[i])
        alts = []
        for ln in r.lines:
            m = chess.Move.from_uci(ln.pv[0])
            alts.append(dict(uci=ln.pv[0], san=b.san(m), eval_mover=ln.value,
                             wp_mover=round(win_pct(ln.value), 1),
                             line=b.variation_san([chess.Move.from_uci(u) for u in ln.pv[:8]])))
        p["alternatives"] = alts
        if len(alts) >= 2 and alts[0]["uci"] == p["uci"] and alts[0]["wp_mover"] - alts[1]["wp_mover"] >= s.only_move_gap_wp:
            p["reasons"].append("only_move")
    t2 = time.perf_counter()
    accs = {"white": [p["accuracy"] for p in plies if p["mover"] == "white"],
            "black": [p["accuracy"] for p in plies if p["mover"] == "black"]}
    summary = {c: dict(accuracy_mean=round(sum(a) / len(a), 1) if a else None,
                       accuracy_harmonic=round(harmonic_mean(a), 1) if a else None,
                       inaccuracies=sum(1 for p in plies if p["mover"] == c and p["cls"] == "inaccuracy"),
                       mistakes=sum(1 for p in plies if p["mover"] == c and p["cls"] == "mistake"),
                       blunders=sum(1 for p in plies if p["mover"] == c and p["cls"] == "blunder"))
               for c, a in accs.items()}
    return dict(headers=dict(game.headers), settings=s.__dict__, plies=plies,
                eval_graph=[round(win_pct(e), 1) for e in ev], summary=summary,
                critical=[p["ply"] for p in plies if p["reasons"]],
                timing=dict(pass1_s=round(t1 - t0, 2), pass2_s=round(t2 - t1, 2), total_s=round(t2 - t0, 2),
                            positions=len(fens), searched=pool.stats["searched"] - st0["searched"],
                            cached=pool.stats["cached"] - st0["cached"]))


def to_json(result: dict) -> str:
    return json.dumps(result, indent=1)
