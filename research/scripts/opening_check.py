"""Checks the opening comparison (cu/opening_depth): every statement about a move with python-chess, written again from the
meaning of the sentence, and the numbers and names against each other.

  python3 scripts/opening_check.py review.json ...
"""
import collections
import json
import re
import sys

import chess

SQ = r"\b[a-h][1-8]\b"
N = {n: i for i, n in enumerate(chess.PIECE_NAMES) if n}
CEN = {27, 28, 35, 36}


def ok(b, m, x):
    """Is 'the move ...' true? None: a sentence this check does not know."""
    c, a = b.turn, b.copy()
    a.push(m)
    q = [chess.parse_square(z) for z in re.findall(SQ, x)]
    pt, t, now, was = b.piece_type_at(m.from_square), m.to_square, a.attacks(m.to_square), b.attacks(m.from_square)
    own = lambda p, k=None: b.color_at(p) == c and (k is None or b.piece_type_at(p) == k)      # noqa: E731
    foe = lambda p, k=None: a.piece_at(p) is not None and a.color_at(p) != c and (k is None or a.piece_type_at(p) == k)      # noqa: E731
    who = re.search(rf"the (\w+) on ({SQ})", x)
    pawn = lambda p, k: a.piece_at(p) == chess.Piece(1, k)      # noqa: E731
    if x.startswith("aims at ") or x.startswith("attacks f7 next") or x.startswith("attacks f2 next"):
        n = re.search(r"with (\d+)", x)
        k = a.attackers(not c, q[0])
        return q[0] in now and pawn(q[0], not c) and ("only the king" not in x or list(k) == [a.king(not c)]) and (not n or int(n[1]) == len(a.attackers(c, q[0])))
    if x.startswith("goes for the knight"):
        return foe(q[0], 2) and q[0] in now and q[0] not in was and pawn(q[1], not c) and q[1] in a.attacks(q[0])
    if x.startswith("attacks the centre pawn"):
        return pt == 1 and chess.square_file(t) in (2, 5) and pawn(q[0], not c) and q[0] in CEN and q[0] in now
    if x.startswith("makes it costly"):
        return pt == 1 and q[0] in now and a.piece_at(q[0]) is None and pawn(chess.D7 if c else chess.D2, not c)
    if x.startswith("answers the centre from the side"):
        return pt == 1 and chess.D4 in now and pawn(chess.E4, True) and pawn(chess.D2, True)
    if x.startswith("puts two pawns side by side"):
        z = (chess.D4, chess.E4) if c else (chess.D5, chess.E5)
        return t in z and all(pawn(p, c) and not any(pawn(s, not c) for s in a.attackers(not c, p)) for p in z)
    if x.startswith("closes the line of the"):
        return any(b.piece_type_at(s) in (3, 5) and t in chess.SquareSet.between(s, q[0]) for s in b.attackers(not c, q[0]))
    if x.startswith("chases the knight"):
        return pt == 1 and foe(q[0], 2) and q[0] in now
    if x.startswith("asks the bishop"):
        return pt == 1 and foe(q[0], 3) and q[0] in now and (len(q) < 2 or a.piece_type_at(q[1]) == 2 and q[1] in a.attacks(q[0]))
    if x.startswith(("keeps the bishop away", "takes the square")):
        w = [3] if x.startswith("keeps") else [N[z] for z in re.findall(r"knight|bishop", x)]
        return q[0] in now and all(any(q[0] in b.attacks(s) for s in b.pieces(k, not c)) for k in w)
    if x.startswith("gives up the square"):
        r = chess.square_rank(q[0])
        g = lambda z: any(abs(chess.square_file(p) - chess.square_file(q[0])) == 1 and (chess.square_rank(p) < r if c else chess.square_rank(p) > r) for p in z.pieces(1, c))      # noqa: E731
        return pt == 1 and g(b) and not g(a)
    if x.startswith("trades a side pawn"):
        return pt == 1 and b.is_capture(m) and chess.square_file(m.from_square) in (2, 5) and chess.square_file(t) in (3, 4)
    if x.startswith("puts the pawn on"):
        return pt == 3 and pawn(q[0], not c) and q[0] in now
    if x.startswith("lets ") and "centre pawns first" in x:
        return pt == 3 and any(pawn(p, not c) for p in CEN) and not any(pawn(p, c) for p in CEN)
    if x.startswith("brings the king to safety"):
        return b.is_castling(m)
    if x == "gives check":
        return a.is_check()
    if x.startswith("takes the"):
        return b.is_capture(m) and (b.piece_type_at(t) or 1) == N[who[1]] and q[0] == t and ("tension" not in x or pt == 1 and N[who[1]] == 1)
    if "before the e-pawn shuts it in" in x:
        e = chess.E2 if c else chess.E7
        return pt == 3 and own(e, 1) and chess.square_rank(m.from_square) in (0, 7) and m.from_square in (chess.C1, chess.C8) and chess.square_file(t) > 3
    if "long diagonal" in x:
        return pt == 3 and all(p in chess.BB_DIAG_MASKS[t] and p in CEN if isinstance(chess.BB_DIAG_MASKS[t], (list, set)) else chess.BB_SQUARES[p] & chess.BB_DIAG_MASKS[t] and p in CEN for p in q)
    if re.match(r"brings the (knight|bishop) out", x):
        return pt == N[x.split()[2]] and chess.square_rank(m.from_square) == (0 if c else 7) and all(p in now and p in CEN for p in q)
    if x.startswith("stands in front of its own c-pawn"):
        return pt == 2 and chess.square_file(t) == 2 and a.piece_at(t - 8 if c else t + 8) == chess.Piece(1, c)
    if x.startswith("attacks the"):
        return foe(q[0], N[who[1]]) and q[0] in now
    if x.startswith("pins the knight"):
        big = [p for p in chess.SQUARES if foe(p) and a.piece_type_at(p) == (6 if "king" in x else 5)]
        return pt == 3 and foe(q[0], 2) and q[0] in now and any(set(chess.SquareSet.between(t, p)) & set(chess.SquareSet(a.occupied)) == {q[0]} and chess.SquareSet.ray(t, p) for p in big)
    if x.startswith("puts pressure on the knight"):
        return pt == 3 and foe(q[0], 2) and q[0] in now
    if x.startswith("puts a pawn on"):
        return pt == 1 and q[0] == t and t in CEN
    if x.startswith("covers"):
        return pt == 1 and all(p in now and p in CEN for p in q) and ("side" not in x or chess.square_file(t) in (2, 5))
    if "be taken for now" in x:
        return pt == 1 and q[0] == t and any(z.to_square == t for z in a.legal_moves) and not a.attackers(c, t)
    if x.startswith(("protects the pawn", "gives the pawn")):
        return all(own(p, 1) and p in now and p not in was and bool(b.attackers(c, p)) == ("extra" in x) for p in q)
    if x.startswith("makes room for the bishop"):
        return q[0] == m.from_square and a.piece_at(chess.square(5 if chess.square_file(q[0]) == 6 else 2, 0 if c else 7)) == chess.Piece(3, c)
    if x.startswith("opens the way for the bishop"):
        return own(q[0], 3) and len(a.attacks(q[0])) > len(b.attacks(q[0]))
    if "behind its own pawns" in x:
        return own(q[0], 3) and any(a.piece_at(p) == chess.Piece(1, c) and p == t for p in chess.SquareSet(chess.BB_DIAG_MASKS[q[0]]) if p) | (t in (chess.E3, chess.E6))
    if x == "brings the queen out early":
        return pt == 5 and b.fullmove_number <= 15
    if x.startswith("keeps the tension"):
        return all(z.piece_at(p) and z.piece_type_at(p) == 1 for p in q for z in (a, b)) and a.color_at(q[0]) == c != a.color_at(q[1]) and q[1] in a.attacks(q[0])
    if x.startswith("brings no piece out"):
        return pt == 1 and chess.square_file(t) in (0, 1, 6, 7) and not set(now) & CEN
    return None


def main():
    n, bad, unknown = 0, collections.Counter(), collections.Counter()
    for f in sys.argv[1:]:
        for p in json.load(open(f))["plies"]:
            d = p.get("compare")
            if not d:
                continue
            b = chess.Board(p["fen"])
            rows = {r["san"]: r for r in d["rows"]}
            for r in d["rows"]:
                for x in r["does"]:
                    n += 1
                    v = ok(b, chess.Move.from_uci(r["uci"]), x)
                    if not v:
                        (unknown if v is None else bad)[f"{p['fen']} {r['san']}: {x}"] += 1
                x = b.copy()
                for s in re.sub(r"\d+\.+", " ", r["line"]).split():
                    x.push_san(s)                              # raises when the line is not legal
            top = max(d["rows"], key=lambda r: r["games"])
            for t in d["text"]:
                for s, sh in re.findall(r"(?<!as )(?<!than )(?<!\S)(\S+) \((?:less than )?(\d+)%", t):
                    if s in rows and abs(rows[s]["share"] - int(sh)) > 1:
                        bad[f"share {s} {t[:80]}"] += 1
                for s in re.findall(r"^(\S+) is the main move|^$(\S)", t):
                    if (s[0] or s[1]) != top["san"] and rows[s[0] or s[1]]["games"] < top["games"]:
                        bad[f"main {s} {t[:80]}"] += 1
                m = re.search(r"The engine prefers (\S+) by", t)
                if m and rows[m[1]]["ev"] <= min(r["ev"] for r in d["rows"] if "ev" in r):
                    bad[f"engine {t[-60:]}"] += 1
                m = re.search(r"(?:^|\. )(\S+) has given", t)
                if m and any(r["score"] is not None and r["score"] >= rows[m[1]]["score"] + 3 and r["kind"] in ("main", "second") for r in d["rows"] if r["san"] in t.split(".")[0]):
                    bad[f"score {t[-60:]}"] += 1
                n += 1
    print(f"{n} statements about openings: {sum(bad.values())} false, {sum(unknown.values())} not checked")
    for c in (bad, unknown):
        for k, v in c.most_common(10):
            print("  ", v, k)


if __name__ == "__main__":
    main()
