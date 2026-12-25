"""Human move predictions (Maia-3): which moves players of a given rating actually play in a position.

Used to say how natural a move is at the player's level ("about 40% of 1500 players play this here") and how hard
the better move is to find. Loaded lazily; if the model is missing, everything returns None and the
review simply leaves the human figures out.
"""
from __future__ import annotations

import json
import os
import threading

import chess

_LOCK = threading.Lock()
_M = {"model": None, "prep": None, "failed": False}


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ONNX = os.environ.get("MAIA_ONNX") or os.path.join(ROOT, "maia", "maia3.onnx")      # the same file the app uses


def _load() -> bool:
    with _LOCK:
        if _M["model"] is not None:
            return True
        if _M["failed"]:
            return False
        try:
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.log_severity_level = 3
            _M["moves"] = json.load(open(os.path.join(ROOT, "maia", "moves3.json")))
            _M["model"] = ort.InferenceSession(ONNX, o, providers=["CPUExecutionProvider"])
            return True
        except Exception:    # noqa: BLE001
            _M["failed"] = True
            return False


def _planes(b: chess.Board):
    """(64, 12): a1..h8, own P N B R Q K then the other side's. `b` has White to move (mirror it first)."""
    import numpy as np
    t = np.zeros((64, 12), dtype=np.float32)
    for sq, pc in b.piece_map().items():
        t[sq, pc.piece_type - 1 + (0 if pc.color else 6)] = 1
    return t


def _rating(e) -> int:
    return min(2600, max(600, int(e / 50 + 0.5) * 50)) if e else 1500


def predict_many(items: list) -> list:
    """[(fen, own rating, opponent rating)] -> [{uci: probability}] (None where there is no legal move)."""
    if not _load():
        return [None] * len(items)
    import numpy as np
    bs = [chess.Board(f) for f, _, _ in items]
    bs = [b if b.turn else b.mirror() for b in bs]
    lg = _M["model"].run(["logits_move"], dict(tokens=np.stack([_planes(b) for b in bs]),
                                               elo_self=np.array([_rating(a) for _, a, _ in items], dtype=np.float32),
                                               elo_oppo=np.array([_rating(o) for _, _, o in items], dtype=np.float32)))[0]
    out = []
    for (fen, _, _), b, row in zip(items, bs, lg):
        ms = [m.uci() for m in b.legal_moves]
        if not ms:
            out.append(None)
            continue
        x = row[[_M["moves"][m] for m in ms]].astype(float)
        x = np.exp(x - x.max())
        x /= x.sum()
        flip = " b " in fen
        un = lambda u: "".join(c if not c.isdigit() else str(9 - int(c)) for c in u) if flip else u
        out.append(dict(sorted(((un(m), round(float(p), 4)) for m, p in zip(ms, x)), key=lambda y: -y[1])))
    return out


def clamp_elo(e) -> int:
    try:
        e = int(e)
    except (TypeError, ValueError):
        return 1500
    return max(600, min(2600, e))


def annotate(plies: list, headers: dict) -> bool:
    """Add p['human'] = {elo, played, best_p, top: [[san, p], ...]} to every ply. Returns False if Maia is missing."""
    if not _load():
        return False
    we, be = clamp_elo(headers.get("WhiteElo")), clamp_elo(headers.get("BlackElo"))
    todo = [q for q in plies if q.get("cls") != "book"]
    try:
        got = predict_many([(q["fen"], *((we, be) if q["color"] == "w" else (be, we))) for q in todo]) if todo else []
    except Exception:    # noqa: BLE001
        return False
    for q, mp in zip(todo, got):
        b = chess.Board(q["fen"])
        me = we if b.turn == chess.WHITE else be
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
