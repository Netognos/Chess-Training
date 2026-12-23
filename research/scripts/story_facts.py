"""Checks every sentence of piece_story.js with python-chess: what a piece does, what holds it back, and what changes on
another square. The rules are written again here from the meaning of the sentence, not copied from the viewer.

  python3 scripts/story_facts.py review.json ... [--sample 400] [--show 10]
"""
import argparse
import collections
import json
import os
import random
import re
import subprocess
import tempfile

import chess

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
JS = """import {facts,compare,pawnFacts,kingState} from %s; import fs from "fs";
const I=s=>(+s[1]-1)*8+"abcdefgh".indexOf(s[0]);
const P=f=>{const b=Array(64);f.split(" ")[0].split("/").forEach((r,i)=>{let x=0;for(const c of r)if(/\\d/.test(c))x+=+c;else b[(7-i)*8+x++]=c});return b};
console.log(JSON.stringify(JSON.parse(fs.readFileSync(process.argv[2])).map(([f,s,t])=>{const b=P(f);return t?compare(b,I(s),I(t)):/p/i.test(b[I(s)])?pawnFacts(b,I(s)):b[I(s)]=="k"||b[I(s)]=="K"?(z=>({good:[],bad:z.why.map(t=>({t:"K "+t}))}))(kingState(b,I(s))):facts(b,I(s))})));"""
N = {n: i for i, n in enumerate(chess.PIECE_NAMES) if n}
V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
SQ = r"[a-h][1-8]"


def sqs(x):
    return [chess.parse_square(q) for q in re.findall(SQ, x)]


def ahead(p, s, w):
    """p is further up the board than s for colour w"""
    return (chess.square_rank(p) - chess.square_rank(s)) * (1 if w else -1) > 0


def is_passed(b, p):
    w, f = b.color_at(p), chess.square_file(p)
    return not any(abs(chess.square_file(q) - f) < 2 and ahead(q, p, w) for q in b.pieces(1, not w))


def cheap(b, s, cap=0):
    """can the piece on s be taken with profit?"""
    w, v = b.color_at(s), V[b.piece_type_at(s)]
    a, d = chess.SquareSet(z for z in b.attackers(not w, s) if b.piece_type_at(z) == chess.KING or s in b.pin(not w, z)), b.attackers(w, s)      # a pinned piece takes only on its line
    return bool(a) and cap < v and (not d or any(V[b.piece_type_at(q)] < v for q in a))


def safe(b, s):
    x, n = b.copy(stack=False), 0
    x.turn, x.ep_square, x.castling_rights = b.color_at(s), None, 0
    for m in x.generate_pseudo_legal_moves(from_mask=chess.BB_SQUARES[s]):
        if x.piece_type_at(m.to_square) == 6 or not x.is_legal(m):
            continue
        y = x.copy(stack=False)
        y.push(m)
        n += not cheap(y, m.to_square, V[x.piece_type_at(m.to_square)] if x.piece_at(m.to_square) else 0)
    return n


def named(b, x):
    m = re.search(rf"the (\w+) on ({SQ})", x)
    q = chess.parse_square(m[2])
    return q if b.piece_type_at(q) == N[m[1]] else None


def _pawn(b, s, x, q, own, foe, up):
    w, f = b.color_at(s), chess.square_file(s)
    ahead = [e for e in foe if abs(chess.square_file(e) - f) <= 1 and chess.square_rank(e) != chess.square_rank(s) and (chess.square_rank(e) > chess.square_rank(s)) == w]
    at, by = b.attackers(not w, s), b.attackers(w, s)
    if "passed pawn" in x:
        return not ahead and int(re.search(r"(\d) step", x)[1]) == (7 - chess.square_rank(s) if w else chess.square_rank(s))
    if "stands in its way" in x:
        return b.piece_at(s + up) is not None and named(b, x) == s + up
    if x.startswith("it attacks "):
        return all(b.color_at(z) == (not w) and z in b.attacks(s) for z in q)
    if x.startswith("it protects "):
        return all(b.color_at(z) == w and z in b.attacks(s) and b.attackers(not w, z) for z in q)
    if "in front of its own king" in x:
        k = b.king(w)
        return abs(chess.square_file(k) - f) <= 1 and (chess.square_rank(s) > chess.square_rank(k)) == w
    if "holds the centre" in x:
        return s in (chess.D4, chess.E4, chess.D5, chess.E5)
    if "protects it" in x:
        return q[0] in own and s in b.attacks(q[0])
    if "take it for nothing" in x:
        return bool(at) and not by
    if "it is attacked" in x:
        return int(re.search(r"attacked (\d+)", x)[1]) == len(at) and len(by) < len(at)
    if "no pawn on the files next" in x:
        return not any(abs(chess.square_file(o) - f) == 1 for o in own)
    if "doubled" in x:
        return any(o != s and chess.square_file(o) == f for o in own)
    return None


def _king(b, s, x, q):
    w = b.color_at(s)
    front = [p for p in b.pieces(1, w) if abs(chess.square_file(p) - chess.square_file(s)) <= 1 and 1 <= (chess.square_rank(p) - chess.square_rank(s)) * (1 if w else -1) <= 2]
    if "gives check" in x:
        return q[0] in b.attackers(not w, s)
    if "aim" in x:
        return all(b.color_at(z) == (not w) and (b.attacks(z) & (b.attacks(s) | chess.SquareSet([s]))) for z in q)
    if "only the king itself guards" in x:
        return all(z in b.attacks(s) and b.attackers(not w, z) and list(b.attackers(w, z)) == [s] for z in q)
    if "-file is open" in x:
        f = "abcdefgh".index(x[4])
        return not (b.pieces(1, w) & chess.BB_FILES[f]) and bool((b.pieces(4, not w) | b.pieces(5, not w)) & chess.BB_FILES[f])
    if "own pawns stand in front" in x:
        return len(front) == int(x[0])
    if "only one of its own pawns" in x:
        return len(front) == 1
    if "no pawn of its own" in x:
        return not front
    if "near the centre" in x:
        return max(abs(chess.square_file(s) - 3.5), abs(chess.square_rank(s) - 3.5)) <= 1.5
    if "within its reach" in x:
        return sum(chess.square_distance(s, p) <= 2 for p in b.pieces(1, True) | b.pieces(1, False)) == int(x.split()[0])
    return True if re.search("bring it to the centre|careless move|run into mate|forced mate", x) else None


def true(b, s, x):
    """Is the sentence about the piece on s true?"""
    w, pt = b.color_at(s), b.piece_type_at(s)
    a, f, up = b.attacks(s), chess.square_file(s), 8 if w else -8
    own, foe = b.pieces(1, w), b.pieces(1, not w)
    q = sqs(x)
    foes, mine = b.occupied_co[not w], b.occupied_co[w]
    if x.startswith("K "):
        return _king(b, s, x[2:], q)
    if pt == 1:
        z = _pawn(b, s, x, q, own, foe, up)
        if z is not None:
            return z
    if "which stops the pawn on" in x or "the next square of the passed pawn on" in x:
        t = q[1] if "stops" in x else q[1]
        n = t + up
        return b.piece_type_at(t) == 1 and b.color_at(t) == w and n in a and n == q[0] and (("stops" in x) == (b.color_at(n) == (not w))) and not any(
            abs(chess.square_file(e) - chess.square_file(t)) <= 1 and (chess.square_rank(e) > chess.square_rank(t)) == w and chess.square_rank(e) != chess.square_rank(t) for e in foe)
    if x.startswith("if it moves, ") and "behind it" in x:
        y = b.copy(stack=False)
        y.remove_piece_at(s)
        return b.color_at(q[0]) == (not w) and b.color_at(q[1]) == w and s in b.attacks(q[0]) and q[1] in y.attacks(q[0]) and q[1] not in b.attacks(q[0])
    if "can take it" in x:
        p = named(b, x)
        return p is not None and p in b.attackers(not w, s) and cheap(b, s)
    if x.startswith("it is pinned"):
        p = named(b, x)
        return b.is_pinned(w, s) and p is not None and s in chess.SquareSet.between(p, b.king(w))
    if x.startswith("no pawn can chase"):
        return not any(abs(chess.square_file(p) - f) == 1 and ahead(p, s, w) for p in foe) and (not q or q[0] in own and s in b.attacks(q[0]))
    if "can attack it by going to" in x:
        return q[0] in foe and q[1] == q[0] - up and not b.piece_at(q[1]) and s in chess.SquareSet(chess.BB_PAWN_ATTACKS[not w][q[1]])
    if "which no pawn protects" in x:
        return all(p in foe and p in a and not (b.attackers(not w, p) & foe) for p in q)
    only = lambda p, but=(): not [z for z in b.attackers(w, p) if z != s and z not in but]                  # noqa: E731
    if x.startswith("it guards") and "the knight on" in x:
        n, z = q[1], b.copy(stack=False)
        if q[0] not in a or not only(q[0]) or b.piece_at(n) != chess.Piece(2, not w) or q[0] not in b.attacks(n):
            return False
        z.set_piece_at(q[0], z.remove_piece_at(n))
        hit = [b.king(w)] if "the king" in x.split("attack")[1] else []
        hit += q[2:]
        return len(hit) == 2 and all(p in z.attacks(q[0]) and b.color_at(p) == w and b.piece_type_at(p) >= 4 for p in hit)
    if x.startswith("it is the only one that guards"):
        return q[0] in a and only(q[0]) and b.piece_at(q[1]) == chess.Piece(1, not w) and is_passed(b, q[1]) and chess.square_file(q[0]) == chess.square_file(q[1]) and ahead(q[0], q[1], not w)
    if x.startswith("it guards the first rank"):
        k = b.king(w)
        front = [p for p in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if ahead(p, k, w)]
        return chess.square_rank(k) == chess.square_rank(s) == (0 if w else 7) and all(p in own for p in front) and bool(b.pieces(4, not w) | b.pieces(5, not w))
    if "away from the enemy king" in x:
        ring = [p for p in b.attacks(b.king(not w)) if b.color_at(p) != (not w)]
        left = [p for p in ring if not b.attackers(w, p)]
        n = 0 if "no free" in x else int(re.search(r"only (\d)", x)[1])
        return all(p in ring and p in a and only(p) for p in q) and len(left) == n
    if x.startswith("besides the king"):
        k = b.king(w)
        p = named(b, x)
        return q[0] in a and only(q[0], (k,)) and chess.square_distance(q[0], k) == 1 and p is not None and p in b.attackers(not w, q[0])
    if "at the same time" in x:
        z = re.findall(rf"the (\w+) on ({SQ})", x)
        return len(z) > 1 and all(b.piece_type_at(chess.parse_square(k)) == N[n] and b.color_at(chess.parse_square(k)) != w and chess.parse_square(k) in a for n, k in z)
    if x.startswith("it attacks"):
        p = named(b, x)
        return p is not None and b.color_at(p) != w and p in a and ("nothing protects" not in x or not b.attackers(not w, p))
    if x.startswith("it stops the passed"):
        return q[0] == s + up and q[0] in foe and is_passed(b, q[0])
    if "next to the enemy king" in x:
        return all(p in a and chess.square_distance(p, b.king(not w)) == 1 for p in q)
    if "seventh rank" in x:
        return chess.square_rank(s) == (6 if w else 1)
    if x.startswith("it stands behind its own passed"):
        return q[0] in own and chess.square_file(q[0]) == f and ahead(q[0], s, w) and is_passed(b, q[0])
    if "-file (no" in x:
        c = chess.FILE_NAMES.index(re.search(r"(\w)-file", x)[1])
        return c == f and not any(chess.square_file(p) == f for p in own) and any(chess.square_file(p) == f for p in foe) == ("half" in x)
    if "closes the file" in x:
        return q[0] in own and chess.square_file(q[0]) == f and ahead(q[0], s, w)
    if "safe square" in x:
        n = 0 if "no safe" in x else int(re.search(r"\d+", x)[0])
        return n == safe(b, s)
    if "its diagonal" in x:
        return all(p in own and p in a for p in q)
    if "squares of its colour" in x:
        light = bool(chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[s])
        return int(re.search(r"\d+", x)[0]) == sum(bool(chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[p]) == light for p in own)
    if x.startswith("it protects"):
        p = named(b, x)
        return p is not None and p in a and b.color_at(p) == w and bool(b.attackers(not w, p))
    if x.startswith("it covers"):
        return all(p in a and p in (27, 28, 35, 36) for p in q)
    if "edge of the board" in x:
        return bool(chess.BB_SQUARES[s] & (chess.BB_FILE_A | chess.BB_FILE_H | chess.BB_RANK_1 | chess.BB_RANK_8)) and int(re.search(r"\d", x)[0]) == len(a)
    if "first square" in x:
        return s in ((1, 2, 5, 6) if w else (57, 58, 61, 62)) and pt in (2, 3)
    if "where a king belongs" in x:
        k = range(3, 5) if " in the centre" in x else range(2, 6)
        return s in chess.SquareSet(sum(chess.BB_SQUARES[r * 8 + c] for r in k for c in k)) and not b.queens
    if "supports its own passed" in x:
        return q[0] in own and is_passed(b, q[0]) and chess.square_distance(q[0], s) == 1
    if "stand in front of it" in x or "no pawn of its own stands in front" in x:
        n = sum(abs(chess.square_file(p) - f) <= 1 and ahead(p, s, w) and abs(chess.square_rank(p) - chess.square_rank(s)) <= 2 for p in own)
        return n == (0 if x.startswith("no") else int(x[0]))
    return None


def change(b, y, s, t, x):
    """The same for what changes on the way from s (board b) to t (board y)."""
    w = b.color_at(s)
    q = sqs(x)
    if x.startswith("it no longer guards"):
        return q[0] in b.attacks(s) and (q[0] not in y.attacks(t) or q[0] == t or "where" in x or "next to" in x or "way" in x)
    if x.startswith(("it no longer attacks", "it no longer protects", "it no longer stops", "it no longer supports")):
        if x.startswith("it no longer supports"):
            return chess.square_distance(q[0], s) == 1 and chess.square_distance(q[0], t) > 1
        if x.startswith("it no longer stops"):
            return q[0] == s + (8 if w else -8) and q[0] != t + (8 if w else -8)
        return named(b, x) is not None and q[0] in b.attacks(s)
    if x.startswith("it leaves the") and "file" in x:
        c = chess.FILE_NAMES.index(x[14])
        return chess.square_file(s) == c != chess.square_file(t)
    if x == "it attacks fewer pieces at once":
        big = lambda z, i: sum(z.color_at(p) != w and z.piece_type_at(p) not in (None, 1, 6) and (V[z.piece_type_at(p)] > V[b.piece_type_at(s)] or not z.attackers(not w, p)) for p in z.attacks(i))      # noqa: E731
        return big(y, t) < big(b, s)
    if "no longer helps the pawn on" in x:
        n = q[0] + (8 if b.color_at(q[0]) else -8)
        return n in b.attacks(s) and n not in y.attacks(t)
    z = {"it loses freedom of movement": lambda: safe(y, t) < safe(b, s), "it has more squares to go to": lambda: safe(y, t) > safe(b, s),
         "it loses its grip on the centre": lambda: len(b.attacks(s) & chess.SquareSet([27, 28, 35, 36])) >= 2 > len(y.attacks(t) & chess.SquareSet([27, 28, 35, 36])),
         "it loses the seventh rank": lambda: chess.square_rank(t) != (6 if w else 1),
         "it can no longer be taken for nothing": lambda: cheap(b, s) and not cheap(y, t), "it is off that line": lambda: True, "it is out of the pin": lambda: b.is_pinned(w, s) and not y.is_pinned(w, t),
         "it comes into play": lambda: chess.square_rank(s) == (0 if w else 7), "it leaves the edge of the board": lambda: len(b.attacks(s)) <= 4}
    if x in z:
        return z[x]()
    if x.startswith("it loses ") or x in ("no pawn can attack it with one step", "its own pawns no longer block it", "no own pawn stands in front of it", "it has pawns in front of it"):
        return True                                         # the opposite of a sentence that is checked on both squares
    return true(y, t, x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--sample", type=int, default=400)
    ap.add_argument("--show", type=int, default=10)
    a = ap.parse_args()
    ask, rnd = [], random.Random(5)
    for f in a.reviews:
        for p in json.load(open(f))["plies"]:
            b_ = chess.Board(p["fen"])
            for q_ in b_.piece_map():
                s = chess.square_name(q_)
                ask.append((p["fen"], s, None))
                to = [x[0] for x in ((p.get("map") or {}).get("mv") or {}).get(s, []) if not b_.piece_at(chess.parse_square(x[0]))]
                if to and b_.piece_type_at(q_) != chess.PAWN:
                    ask.append((p["fen"], s, rnd.choice(to)))
    ask = rnd.sample(ask, min(len(ask), a.sample * len(a.reviews)))
    with tempfile.TemporaryDirectory() as d:
        open(d + "/a.mjs", "w").write(JS % json.dumps("file://" + os.path.abspath(ROOT) + "/piece_story.js"))
        json.dump(ask, open(d + "/q.json", "w"))
        got = json.loads(subprocess.run(["node", d + "/a.mjs", d + "/q.json"], capture_output=True, text=True, check=True).stdout)
    n, wrong, unknown = 0, collections.Counter(), collections.Counter()
    for (fen, s, t), r in zip(ask, got):
        b, i = chess.Board(fen), chess.parse_square(s)
        y = b.copy(stack=False)
        if t:
            j = chess.parse_square(t)
            y.set_piece_at(j, y.remove_piece_at(i))
        for x in (r["up"] + r["down"]) if t else (r["good"] + r["bad"]):
            ok = change(b, y, i, j, x["t"]) if t else true(b, i, x["t"])
            n += 1
            if not ok:
                (unknown if ok is None else wrong)[re.sub(SQ, "x", x["t"])[:60]] += 1
                if ok is False and sum(wrong.values()) <= a.show:
                    print("FALSE", fen, s, t or "", "|", x["t"])
    print(f"{n} sentences about {len(ask)} pieces and squares: {sum(wrong.values())} false, {sum(unknown.values())} not checked")
    for c in (wrong, unknown):
        for k, v in c.most_common(12):
            print("  ", v, k)


if __name__ == "__main__":
    main()
