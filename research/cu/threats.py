"""The threat after every move: what the player who just moved would play if the other side passed (a null move).
Shown as an orange arrow and a line "The threat" in the viewer. Only real threats: the passing side loses at least
1.5 pawns or gets mated, and the threat starts with a capture or a check (a quiet plan is the blue layer's job)."""
from __future__ import annotations

import chess

from .engine import EnginePool

ORANGE = "#e67e22"


def _score(line) -> int | None:
    if line is None:
        return None
    if line.mate is not None:
        return 100_000 - abs(line.mate) if line.mate > 0 else -100_000 + abs(line.mate)
    return line.cp


def jobs_of(boards: list) -> list:
    """[(index, board, board after a pass)] where a pass is possible."""
    jobs = []
    for i, b in enumerate(boards):
        if b.is_check() or i == 0:
            continue                                            # in check there is no "pass"; no threat before the first move
        x = b.copy(stack=False)
        x.push(chess.Move.null())
        if not x.is_valid() or x.is_game_over():
            continue
        jobs.append((i, b, x))
    return jobs


def add(res: dict, pool: EnginePool, nodes: int) -> None:
    plies = res.get("plies") or []
    jobs = jobs_of([chess.Board(p["fen"]) for p in plies])
    if not jobs:
        return
    now = pool.analyse([b.fen() for _, b, _ in jobs], nodes=nodes // 3)
    passed = pool.analyse([x.fen() for _, _, x in jobs], nodes=nodes // 3)
    for (i, b, x), r0, r1 in zip(jobs, now, passed):
        if not r0 or not r1 or not r0.best or not r1.best or not r1.best.pv:
            continue
        s0, s1 = _score(r0.best), _score(r1.best)           # s0: side to move now; s1: the other side after the pass
        if s0 is None or s1 is None:
            continue
        gain = s1 + s0                                      # what the pass would cost the side to move
        u = r1.best.pv[0]
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            continue
        forcing = x.is_capture(m) or x.gives_check(m)
        if not (gain >= 150 and forcing) and not (r1.best.mate is not None and r1.best.mate > 0 and r1.best.mate <= 3):
            continue
        y, moves = x.copy(stack=False), []
        for v in r1.best.pv[:6]:
            mv = chess.Move.from_uci(v)
            if mv not in y.legal_moves:
                break
            moves.append(dict(san=y.san(mv), uci=v))
            y.push(mv)
            moves[-1]["fen"] = y.fen()
        if not moves:
            continue
        p = res["plies"][i]
        what = f"mate in {r1.best.mate}" if r1.best.mate is not None and r1.best.mate > 0 else f"{gain / 100:.1f} pawns"
        p.setdefault("lines", []).append(dict(name=f"The threat: {moves[0]['san']} ({what})", kind="threat", start=x.fen(), moves=moves))
        p.setdefault("arrows", []).append(dict({"from": u[:2], "to": u[2:4]}, color=ORANGE, opacity=0.8, layer="threat"))
