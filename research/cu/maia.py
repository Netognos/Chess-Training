"""Human move predictions (Maia-2): which moves players of a given rating actually play in a position.

Used to say how natural a move is at the player's level ("about 40% of 1500 players play this here") and how hard
the better move is to find. Loaded lazily; if Maia-2 or its weights are missing, everything returns None and the
review simply leaves the human figures out.
"""
from __future__ import annotations

import chess

_M = {"model": None, "prep": None, "failed": False}


def _load() -> bool:
    if _M["model"] is not None:
        return True
    if _M["failed"]:
        return False
    try:
        import contextlib
        import io
        from maia2 import inference, model
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            _M["model"] = model.from_pretrained(type="rapid", device="cpu")
            _M["prep"] = inference.prepare()
        _M["inference"] = inference
        return True
    except Exception:    # noqa: BLE001
        _M["failed"] = True
        return False


def clamp_elo(e) -> int:
    try:
        e = int(e)
    except (TypeError, ValueError):
        return 1500
    return max(600, min(2600, e))


def predict(fen: str, elo_self: int, elo_opp: int) -> dict | None:
    """{uci: probability} for the side to move at that rating, or None."""
    if not _load():
        return None
    try:
        mp, _wp = _M["inference"].inference_each(_M["model"], _M["prep"], fen, elo_self, elo_opp)
        return dict(mp)
    except Exception:    # noqa: BLE001
        return None


def annotate(plies: list, headers: dict) -> bool:
    """Add p['human'] = {elo, played, best_p, top: [[san, p], ...]} to every ply. Returns False if Maia is missing."""
    if not _load():
        return False
    we, be = clamp_elo(headers.get("WhiteElo")), clamp_elo(headers.get("BlackElo"))
    for q in plies:
        b = chess.Board(q["fen"])
        me, opp = (we, be) if b.turn == chess.WHITE else (be, we)
        mp = predict(q["fen"], me, opp)
        if not mp:
            continue
        top = sorted(mp.items(), key=lambda x: -x[1])[:3]
        alts = q.get("alternatives") or []
        best_uci = None
        if alts:
            try:
                best_uci = b.parse_san(alts[0]["san"]).uci()
            except ValueError:
                best_uci = None
        san = lambda u: b.san(chess.Move.from_uci(u)) if chess.Move.from_uci(u) in b.legal_moves else u
        q["human"] = dict(elo=me, played=round(mp.get(q["uci"], 0.0), 3),
                          best_p=round(mp.get(best_uci, 0.0), 3) if best_uci else None,
                          top=[[san(u), round(p, 3)] for u, p in top])
    return True
