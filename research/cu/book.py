"""Opening theory for the coach review.

Two sources, both offline:
* the master book knowledge/openings/masters.bin (Polyglot format, built by scripts/build_master_book.py from KingBase
  2017, both players rated 2200+, first 30 plies, moves played at least 3 times; weight = games, learn = wins of the side
  to move << 16 | draws);
* the Lichess opening list in book.js (named lines with ECO codes), as used by the app.

A move is theory when it belongs to an opening that has a name: a named line or one of its named sidelines, also when the
engine dislikes it and also by transposition. How often masters played it says nothing about that.
"""
from __future__ import annotations

import json
import os

import chess
import chess.polyglot

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MASTERS = os.path.join(ROOT, "knowledge", "openings", "masters.bin")
NAMED = os.path.join(ROOT, "book.js")
_named = None
_reader = None


def _key(b: chess.Board) -> str:
    return " ".join(b.fen().split(" ")[:3]) + " " + (chess.square_name(b.ep_square) if b.ep_square and
                                                       b.has_legal_en_passant() else "-")


def named() -> dict:
    global _named
    if _named is None:
        _named = {}
        if os.path.exists(NAMED):
            s = open(NAMED, encoding="utf-8").read()
            i = s.index("BOOK = ") + 7
            _named = json.loads(s[i:].strip().rstrip(";"))
    return _named


def reader():
    global _reader
    if _reader is None and os.path.exists(MASTERS):
        _reader = chess.polyglot.open_reader(MASTERS)
    return _reader


def master_moves(b: chess.Board) -> list[dict]:
    """Moves masters played here: [{uci, san, games, score (side to move, %)}], most played first."""
    r = reader()
    if r is None:
        return []
    out = []
    for e in r.find_all(b):
        w, d = e.learn >> 16, e.learn & 0xFFFF
        n = e.weight
        m = e.move
        if m not in b.legal_moves:
            continue
        capped = n >= 65535 or w + d / 2 > n          # counts above 65535 are capped in the file: no score then
        out.append(dict(uci=m.uci(), san=b.san(m), games=n, capped=capped,
                        score=None if capped or not n else round(100 * (w + d / 2) / n)))
    out.sort(key=lambda x: -x["games"])
    return out


def counted(b: chess.Board) -> list[dict]:
    """master_moves with the capped counts repaired: there the games of the position after the move are added up (score for the
    side that moves, %), most played first."""
    ms = master_moves(b)
    for z in ms:
        if not z["capped"]:
            continue
        x = b.copy(stack=False)
        x.push_uci(z["uci"])
        ch = master_moves(x)
        k = [y for y in ch if y["score"] is not None]
        z["games"] = max(z["games"], sum(y["games"] for y in ch))
        if k and not any(y["capped"] for y in ch):
            z["score"] = round(100 - sum(y["games"] * y["score"] for y in k) / sum(y["games"] for y in k))
    ms.sort(key=lambda z: -z["games"])
    return ms


def opening_name(b: chess.Board) -> tuple[str | None, str | None]:
    v = named().get(_key(b))
    return (v[0], v[1]) if v else (None, None)


def named_moves(b: chess.Board) -> set[str]:
    v = named().get(_key(b))
    if not v or not v[2]:
        return set()
    return {x.split(",")[0] for x in v[2].split(";") if x}


def theory(b: chess.Board, mv: chess.Move) -> dict:
    """Is the move theory here? {book: bool, games, score, total, alternatives, named}"""
    ms = counted(b)
    total = sum(x["games"] for x in ms)
    hit = next((x for x in ms if x["uci"] == mv.uci()), None)
    a = b.copy(stack=False)
    a.push(mv)
    in_named = mv.uci() in named_moves(b) or _key(a) in named()     # on a named line, or transposing into one
    games = hit["games"] if hit else 0
    return dict(book=in_named, games=games, score=hit["score"] if hit else None, total=total,
                capped=bool(hit and hit["capped"]),
                named=in_named, alternatives=[x for x in ms if x["uci"] != mv.uci()][:3])
