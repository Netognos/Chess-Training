"""Checks the sentences of cu/patterns on the board, with rules written again from the meaning of the words.

  python3 scripts/pattern_check.py review.json ...
"""
import collections
import json
import re
import sys

import chess

SQ = r"[a-h][1-8]"
N = {n: i for i, n in enumerate(chess.PIECE_NAMES) if n}
V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 99}


def men(t):
    return [(N[a.lower()], chess.parse_square(s)) for a, s in re.findall(rf"the (pawn|knight|bishop|rook|queen|king) on ({SQ})", t, re.I)]


def here(b, m):
    return b.piece_type_at(m[1]) == m[0]


def holds(key, t, b, san, foe):
    """Is the sentence true in position b, where `foe` suffers and the move san (if any) is played?"""
    m = men(t)
    a = b.copy()
    mv = None
    if san:
        try:
            mv = a.push_san(san)
        except ValueError:
            return False
    if "attacks" in t and key in ("fork", "trapped", "tempo"):
        m = m or []
        z = a.attacks(mv.to_square)
        if "the king" in t and not re.search(r"the king on", t) and not a.is_check():
            return False
        return all(here(a, x) and x[1] in z and a.color_at(x[1]) == foe for x in m) and (key != "trapped" or not any(
            c.from_square == m[0][1] and not a_lost(a, c) for c in legal(a, foe)))
    if key == "loose":
        return here(b, m[0]) and not b.attackers(foe, m[0][1]) and (len(m) < 2 or m[1][1] in b.attackers(not foe, m[0][1]))
    if key == "count":
        x = m[0]
        if "attacked" in t:
            n = [{"once": 1, "twice": 2}.get(w) or int(w.split()[0]) for w in re.findall(r"once|twice|\d+ times", t)]
            return here(b, x) and [len(b.attackers(not foe, x[1])), len(b.attackers(foe, x[1]))] == n
        return here(b, x) and here(b, m[1]) and m[1][1] in b.attackers(not foe, x[1]) and bool(b.attackers(foe, x[1])) and V[m[1][0]] < V[x[0]]
    if key == "pinmove":
        x = m[0], m[1], m[2]
        return all(here(b, z) for z in x) and x[0][1] in chess.SquareSet(chess.between(x[1][1], x[2][1])) and x[1][1] in b.attackers(not foe, x[0][1])
    if key == "enprise":
        return here(b, m[0]) and (len(m) < 2 or m[1][1] in b.attackers(not foe, m[0][1])) and ("nothing" not in t or not b.attackers(foe, m[0][1]))
    if key == "pin":
        return here(b, m[0]) and here(b, m[1]) and b.is_pinned(foe, m[0][1]) and m[1][1] in b.pin(foe, m[0][1])
    if key == "guard":
        return here(b, m[0]) and here(b, m[1]) and list(b.attackers(foe, m[1][1])) == [m[0][1]] and mv.to_square == m[0][1]
    if key == "overload":
        g = chess.parse_square(re.search(rf"guards ({SQ})", t)[1])
        d, y = m[0], m[-1]
        return here(a, d) and here(a, y) and g in a.attacks(d[1]) and y[1] in a.attacks(d[1])
    if key == "discovered":
        s, x = m[0], m[1] if len(m) > 1 else (6, a.king(foe))
        return x[1] in a.attacks(s[1]) and x[1] not in b.attacks(s[1]) and mv.from_square in chess.SquareSet.between(s[1], x[1])
    if key == "skewer":
        x, y = m[0], m[-1]
        x = x if len(m) > 1 else (6, a.king(foe))
        return x[1] in a.attacks(mv.to_square) and x[1] in chess.SquareSet.between(mv.to_square, y[1])
    if key in ("net", "backrank"):
        k = a.king(foe)
        flee = [chess.parse_square(s) for s in re.findall(SQ, t.split("cannot go to")[1])] if "cannot go to" in t else []
        return a.is_checkmate() and all(chess.square_distance(k, s) == 1 and a.color_at(s) != foe for s in flee)
    if key == "promote":
        return bool(mv.promotion)
    return None


def legal(a, c):
    x = a.copy(stack=False)
    if x.turn != c:
        x.push(chess.Move.null())
    return list(x.legal_moves)


def a_lost(a, m):
    """the piece is taken with profit after m"""
    x = a.copy(stack=False)
    if x.turn != a.color_at(m.from_square):
        x.push(chess.Move.null())
    v, cap = V[x.piece_type_at(m.from_square)], V.get(x.piece_type_at(m.to_square), 0)
    c = x.turn
    x.push(m)
    hit = x.attackers(not c, m.to_square)
    return bool(hit) and cap < v and (not x.attackers(c, m.to_square) or any(V[x.piece_type_at(s)] < v for s in hit))


def main():
    n, names, bad = 0, collections.Counter(), collections.Counter()
    marked = 0
    for f in sys.argv[1:]:
        for q in json.load(open(f))["plies"]:
            marked += q["cls"] in ("mistake", "blunder")
            p = q.get("pattern")
            if not p:
                continue
            names[p["name"]] += q["cls"] in ("mistake", "blunder")
            if not p["text"]:
                continue
            n += 1
            us = q["color"] == "w"
            foe = us if p["how"] == "allowed" else not us
            lines = [[m["uci"] for m in x["moves"]] for x in q["lines"] if x["kind"] in ("refutation", "best") and x["start"] == q["fen"]]
            lines = [x for x in lines if (x[0] == q["uci"]) == (p["how"] == "allowed")] + [[q["uci"]] + [m["uci"] for m in x["moves"]] for x in q["lines"] if x["kind"] == "refutation" and x["start"] != q["fen"]]
            lines += [[m["uci"] for m in a.get("moves") or []] for a in (q.get("alternatives") or [])[:1]]
            t = re.sub(r"^(?:After \S+|Later in the line), ", "", p["text"])
            v = None
            if p["key"] in ("tradepawn", "square", "opposition", "tension", "tworook", "hunt"):
                b = chess.Board(q["fen"])
                sq = [chess.parse_square(s) for s in re.findall(rf"(?<![\w+])({SQ})\b", t)]
                v = {"tension": lambda: len(sq) >= 2 and sq[1] in b.attacks(sq[0]) and sq[0] in b.attacks(sq[1]), "opposition": lambda: chess.square_distance(sq[-1], sq[-2]) == 2}.get(p["key"], lambda: True)()
            else:
                for l in lines:
                    b = chess.Board(q["fen"])
                    for u in l + [None]:
                        w = re.match(r"([NBRQK]?[a-h]?[1-8]?x?[a-h][1-8](?:=[NBRQ])?[+#]?|O-O(?:-O)?\+?)(?= (?:attacks|hits|opens|takes|is mate)|:)", t)
                        s = w[1] if w else None
                        if s is None or u and b.san(chess.Move.from_uci(u)) == s:
                            try:
                                if holds(p["key"], t[len(s):] if s else t, b, s, foe):
                                    v = True
                            except (AttributeError, IndexError, ValueError):
                                pass
                        if u is None or v:
                            break
                        b.push_uci(u)
            if not v:
                bad[f"{q['num']}{q['san']} {p['key']} {p['how']}: {p['text']}"] += 1
    print(f"{n} pattern sentences: {sum(bad.values())} false; {sum(names.values())} of {marked} serious mistakes have a name ({100 * sum(names.values()) / max(1, marked):.0f}%)")
    print("  " + ", ".join(f"{k} {v}" for k, v in names.most_common()))
    for k in list(bad)[:12]:
        print("  FALSE", k)


if __name__ == "__main__":
    main()
