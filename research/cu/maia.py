"""Human move predictions (Maia-2): which moves players of a given rating actually play in a position.

Used to say how natural a move is at the player's level ("about 40% of 1500 players play this here") and how hard
the better move is to find. Loaded lazily; if Maia-2 or its weights are missing, everything returns None and the
review simply leaves the human figures out.
"""
from __future__ import annotations

import json
import os
import threading

import chess

_LOCK = threading.Lock()
_M = {"model": None, "prep": None, "failed": False}


ONNX = os.environ.get("MAIA_ONNX") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "maia2_rapid.onnx")


def export() -> None:
    """Write the model once as an ONNX file: it then loads in a fraction of the time and takes positions in batches."""
    import contextlib
    import io
    import torch
    from maia2 import model
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        m = model.from_pretrained(type="rapid", device="cpu").eval()
        os.makedirs(os.path.dirname(ONNX), exist_ok=True)
        tmp = ONNX + ".tmp"
        torch.onnx.export(m, (torch.zeros(2, 18, 8, 8), torch.zeros(2, dtype=torch.long), torch.zeros(2, dtype=torch.long)), tmp, dynamo=False,
                          input_names=["boards", "own", "opp"], output_names=["moves", "side", "value"], opset_version=17,
                          dynamic_axes={k: {0: "n"} for k in ("boards", "own", "opp", "moves", "side", "value")})
    os.replace(tmp, ONNX)


def _all_moves() -> dict:
    """The model's move list: queen and knight moves from every square, then the pawn promotions."""
    out = []
    for sq in range(64):
        for pt in (chess.QUEEN, chess.KNIGHT):
            b = chess.Board(None)
            b.set_piece_at(sq, chess.Piece(pt, chess.WHITE))
            out += [m.uci() for m in b.legal_moves]
    from maia2.utils import generate_pawn_promotions
    return {m: i for i, m in enumerate(out + generate_pawn_promotions())}


def _load() -> bool:
    with _LOCK:
        return _load0()


def _load0() -> bool:
    if _M["model"] is not None:
        return True
    if _M["failed"]:
        return False
    try:
        if not os.path.exists(ONNX):
            export()
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        mv = os.path.join(os.path.dirname(ONNX), "maia2_moves.json")
        if not os.path.exists(mv):
            json.dump(_all_moves(), open(mv, "w"))
        _M["moves"] = json.load(open(mv))
        _M["model"] = ort.InferenceSession(ONNX, o, providers=["CPUExecutionProvider"])
        return True
    except Exception:    # noqa: BLE001
        _M["failed"] = True
        return False


def _planes(b: chess.Board):
    import numpy as np
    t = np.zeros((18, 8, 8), dtype=np.float32)
    for sq, pc in b.piece_map().items():
        t[pc.piece_type - 1 + (0 if pc.color else 6), sq // 8, sq % 8] = 1
    t[12] = 1
    for i, has in enumerate((b.has_kingside_castling_rights(True), b.has_queenside_castling_rights(True),
                             b.has_kingside_castling_rights(False), b.has_queenside_castling_rights(False))):
        if has:
            t[13 + i] = 1
    if b.ep_square is not None:
        t[17, b.ep_square // 8, b.ep_square % 8] = 1
    return t


def _bucket(e: int) -> int:
    return 0 if e < 1100 else 10 if e >= 2000 else (e - 1000) // 100


def predict_many(items: list) -> list:
    """[(fen, own rating, opponent rating)] -> [{uci: probability}] (None where there is no legal move)."""
    if not _load():
        return [None] * len(items)
    import numpy as np
    bs = [chess.Board(f) for f, _, _ in items]
    bs = [b if b.turn else b.mirror() for b in bs]
    lg = _M["model"].run(["moves"], dict(boards=np.stack([_planes(b) for b in bs]), own=np.array([_bucket(a) for _, a, _ in items]),
                                         opp=np.array([_bucket(o) for _, _, o in items])))[0]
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


def predict(fen: str, elo_self: int, elo_opp: int) -> dict | None:
    """{uci: probability} for the side to move at that rating, or None."""
    if not _load():
        return None
    try:
        return predict_many([(fen, elo_self, elo_opp)])[0]
    except Exception:    # noqa: BLE001
        return None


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
