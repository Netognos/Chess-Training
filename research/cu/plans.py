"""Plans read from the game itself: what each side actually did over several moves.

Only what the moves show is reported (a pawn storm that was pushed, a file that was taken and used, a king that
walked up, a passed pawn that ran), so every plan sentence can be checked against the move list.
"""
from __future__ import annotations

import chess

SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}
PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
      chess.KING: "king"}


def _mv(q: dict) -> str:
    return f"{q['num']}{q['san']}"


def _is_passed(b: chess.Board, sq: int, col: chess.Color) -> bool:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for p in b.pieces(chess.PAWN, not col):
        pf, pr = chess.square_file(p), chess.square_rank(p)
        if abs(pf - f) <= 1 and ((pr > r) if col == chess.WHITE else (pr < r)):
            return False
    return True


def find(plies: list) -> list:
    """Plan events: dict(side, kind, idx=[ply indices], text, start, end)."""
    ev = []
    by = {chess.WHITE: [], chess.BLACK: []}
    for i, q in enumerate(plies):
        by[chess.WHITE if q["color"] == "w" else chess.BLACK].append(i)

    for col, own in by.items():
        # 1. pawn storm: 3+ pawn pushes on the wing of the enemy king within 8 own moves (queens on)
        for wing, files in (("kingside", (5, 6, 7)), ("queenside", (0, 1, 2))):
            run = []
            for i in own:
                q = plies[i]
                b = chess.Board(q["fen"])
                m = chess.Move.from_uci(q["uci"])
                ek = b.king(not col)
                if (b.piece_type_at(m.from_square) == chess.PAWN and chess.square_file(m.from_square) in files
                        and not b.is_capture(m) and ek is not None and chess.square_file(ek) in files
                        and b.pieces(chess.QUEEN, col)):
                    if run and own.index(i) - own.index(run[-1]) > 4:
                        run = []
                    run.append(i)
                    if len(run) >= 3 and not any(e["kind"] == "storm" and e["side"] == col and set(run) & set(e["idx"]) for e in ev):
                        ev.append(dict(side=col, kind="storm", idx=list(run),
                                       text=f"{SIDE[col]} pushed the pawns at the enemy king on the {wing} "
                                            f"({', '.join(_mv(plies[k]) for k in run)})"))
                    elif len(run) > 3:
                        ev[-1]["idx"] = list(run)
                        ev[-1]["text"] = (f"{SIDE[col]} pushed the pawns at the enemy king on the {wing} "
                                          f"({', '.join(_mv(plies[k]) for k in run)})")
        # 2. file taken and used: a rook (or queen) comes to a file that has no own pawn, and later a heavy piece
        #    goes down that file into the enemy half (7th/6th rank or deeper)
        for i in own:
            q = plies[i]
            b = chess.Board(q["fen"])
            m = chess.Move.from_uci(q["uci"])
            pt = b.piece_type_at(m.from_square)
            if pt not in (chess.ROOK, chess.QUEEN) or b.is_capture(m):
                continue                          # a recapture does not "take" a file
            f = chess.square_file(m.to_square)
            if chess.square_file(m.from_square) == f:
                continue
            a = b.copy(stack=False)
            a.push(m)
            if any(chess.square_file(p) == f for p in a.pieces(chess.PAWN, col)):
                continue
            later = [k for k in own if k > i and own.index(k) - own.index(i) <= 8]
            here = m.to_square                     # follow this piece: the one that took the file must use it
            for k in later:
                qk = plies[k]
                bk = chess.Board(qk["fen"])
                mk = chess.Move.from_uci(qk["uci"])
                if bk.piece_at(here) is None or bk.piece_at(here).color != col:
                    break                          # the piece was traded or taken
                if mk.from_square != here:
                    continue
                here = mk.to_square
                if chess.square_file(mk.to_square) == f and chess.square_file(mk.from_square) == f:
                    rk = chess.square_rank(mk.to_square)
                    deep = rk >= 5 if col == chess.WHITE else rk <= 2
                    if deep and qk.get("cls") in ("inaccuracy", "mistake", "blunder"):
                        continue                  # an invasion that was a mistake is not a plan that worked
                    if bk.is_capture(mk) and k + 1 < len(plies) and plies[k + 1]["uci"][2:4] == qk["uci"][2:4]:
                        continue                  # a trade on the file is no way in
                    if deep and not any(e["kind"] == "file" and e["side"] == col and e.get("file") == f
                                        and abs(e["idx"][0] - i) < 20 for e in ev):
                        fn = chess.FILE_NAMES[f]
                        op_ = "open" if not any(chess.square_file(p) == f for p in a.pieces(chess.PAWN, not col)) else "half-open"
                        ev.append(dict(side=col, kind="file", file=f, idx=[i, k], open=op_,
                                       text=f"{SIDE[col]} took the {op_} {fn}-file ({_mv(q)}) and used it to get "
                                            f"into the enemy camp ({_mv(qk)})"))
                        break
        # 3. king march: 3+ king moves toward the centre or forward within 6 own moves, queens off
        run = []
        for i in own:
            q = plies[i]
            b = chess.Board(q["fen"])
            m = chess.Move.from_uci(q["uci"])
            if b.piece_type_at(m.from_square) != chess.KING or b.pieces(chess.QUEEN, chess.WHITE) or \
                    b.pieces(chess.QUEEN, chess.BLACK) or b.is_check():
                continue
            fwd = (chess.square_rank(m.to_square) - chess.square_rank(m.from_square)) * (1 if col == chess.WHITE else -1)
            cen = lambda s: max(abs(chess.square_file(s) - 3.5), abs(chess.square_rank(s) - 3.5))
            if not (fwd > 0 or cen(m.to_square) < cen(m.from_square)):
                continue
            if run and own.index(i) - own.index(run[-1]) > 3:
                run = []
            run.append(i)
        if len(run) >= 3:
            ev.append(dict(side=col, kind="king", idx=list(run),
                           text=f"{SIDE[col]} brought the king forward "
                                f"({', '.join(_mv(plies[k]) for k in run[:4])})"))
        # 4. passed pawn run: 2+ pushes of the same passed pawn
        runs = {}
        for i in own:
            q = plies[i]
            b = chess.Board(q["fen"])
            m = chess.Move.from_uci(q["uci"])
            if b.piece_type_at(m.from_square) != chess.PAWN or b.is_capture(m):
                continue
            if not _is_passed(b, m.from_square, col):
                continue
            key = chess.square_file(m.from_square)
            runs.setdefault(key, []).append(i)
        for f, ks in runs.items():
            if len(ks) >= 2:
                blk_ = False                       # did the defender put a piece in front of it at some point?
                for k in range(ks[0], min(len(plies), ks[-1] + 2)):
                    bb_ = chess.Board(plies[k]["fen"])
                    for sq in bb_.pieces(chess.PAWN, col):
                        if chess.square_file(sq) == f:
                            fr_ = sq + (8 if col == chess.WHITE else -8)
                            if 0 <= fr_ < 64 and bb_.piece_at(fr_) and bb_.piece_at(fr_).color != col:
                                blk_ = True
                ev.append(dict(side=col, kind="passer", idx=ks, blockaded=blk_,
                               text=f"{SIDE[col]} ran with the passed {chess.FILE_NAMES[f]}-pawn "
                                    f"({', '.join(_mv(plies[k]) for k in ks[:4])})"))
        # 5. pawn break: a pawn capture that opens a file next to the enemy king or in the centre (first 40 moves)
        for i in own:
            q = plies[i]
            b = chess.Board(q["fen"])
            m = chess.Move.from_uci(q["uci"])
            if b.piece_type_at(m.from_square) != chess.PAWN or not b.is_capture(m) or not 8 <= b.fullmove_number <= 40:
                continue
            if i and chess.Move.from_uci(plies[i - 1]["uci"]).to_square == m.to_square:
                continue                          # a recapture is not a pawn break
            if b.piece_type_at(m.to_square) != chess.PAWN:
                continue
            f0 = chess.square_file(m.from_square)
            a = b.copy(stack=False)
            a.push(m)
            if not any(chess.square_file(p) == f0 for p in a.pieces(chess.PAWN, col)):
                ev.append(dict(side=col, kind="break", idx=[i],
                               text=f"{SIDE[col]} opened the {chess.FILE_NAMES[f0]}-file{'' if not any(chess.square_file(p) == f0 for p in a.pieces(chess.PAWN, not col)) else ' for the rooks (half-open)'} with the pawn break {_mv(q)}"))
    for e in ev:
        e["start"], e["end"] = min(e["idx"]), max(e["idx"])
    ev.sort(key=lambda e: e["start"])
    ev = [e for e in ev if not (e["kind"] == "file" and e.get("idx") and
                                plies[e["idx"][0]].get("cls") in ("inaccuracy", "mistake", "blunder"))]
    def real(e):                               # checks in a decided game are no file plan, nor is a rook that was already in
        if e["kind"] != "file":
            return True
        q0, q1 = plies[e["idx"][0]], plies[e["idx"][-1]]
        wp = (q0.get("eval") or {}).get("wp", 50)
        b = chess.Board(q0["fen"])
        m = chess.Move.from_uci(q0["uci"])
        r = chess.square_rank(m.from_square) if b.turn else 7 - chess.square_rank(m.from_square)
        return 8 <= wp <= 92 and not ("+" in q0["san"] and "+" in q1["san"]) and r < 5

    ev = [e for e in ev if real(e)]
    return ev   # a file plan whose first move was an error is not praised


def short_for(plies: list, events: list) -> dict:
    """One-liners for moves that belong to a plan: the first move says what starts, the last what it reached."""
    out = {}
    for e in events:
        first, last = e["idx"][0], e["idx"][-1]
        word = {"storm": "the pawn storm", "file": "the file plan", "king": "the king march",
                "passer": "the passed pawn run", "break": "the pawn break"}[e["kind"]]
        if e["kind"] == "file":
            out.setdefault(first, f"takes the {e.get('open', 'open')} {chess.FILE_NAMES[e['file']]}-file")
            out.setdefault(last, "goes down the file into the enemy camp")
        elif e["kind"] == "break":
            out.setdefault(first, e["text"].split(" with the pawn break")[0].replace(f"{SIDE[e['side']]} opened", "opens"))
        else:
            out.setdefault(first, f"starts {word}")
            if last != first:
                out.setdefault(last, f"continues {word}")
    return out


AGAINST = {
    "file": "When the opponent takes a file, put your own rook on it or cover the entry squares before the rooks get in.",
    "storm": "When the pawns come at your king, hit back in the centre or on the other wing at once.",
    "passer": "Stop a passed pawn early: put a piece on the square in front of it.",
    "king": "In the endgame the king fights: bring yours forward too, before the enemy king gets in.",
    "break": "Before the opponent's pawn break comes, get your pieces ready for the file it opens.",
}


def lessons_against(events: list, side: bool, plies: list | None = None) -> list:
    """Lessons for `side` from the opponent's plans that worked: what to do against them."""
    out, seen = [], set()
    for e in events:
        if e["side"] == side or e["kind"] in seen or (e["kind"] == "passer" and e.get("blockaded")):
            continue
        if plies:                                 # a plan that cost this side nothing teaches nothing
            w = lambda k, key: ((plies[k].get(key) or {}).get("wp") or 0.0) if side else 100 - ((plies[k].get(key) or {}).get("wp") or 0.0)
            if w(max(0, e["start"] - 1), "eval") - w(min(len(plies) - 1, e["end"] + 2), "eval_after") < 10:
                continue
        seen.add(e["kind"])
        out.append(dict(cause=f"against_{e['kind']}", rule=AGAINST[e["kind"]], example=e["text"] + "."))
    return out[:2]

