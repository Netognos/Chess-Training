"""Checks what piece_story.js says a move changes elsewhere on the board (swing), why a pawn is weak (pawnWeak) and which pieces
work together (team), with python-chess. The rules are written again from the meaning of the sentences.

  python3 scripts/swing_check.py [--sample 6000] review.json ..."""
import argparse
import collections
import json
import os
import random
import re
import subprocess
import sys
import tempfile

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from story_facts import ROOT, SQ, cheap, is_passed, named, safe, sqs    # noqa: E402

JS = """import {swing,team,pawnWeak} from %s; import fs from "fs";
const I=s=>(+s[1]-1)*8+"abcdefgh".indexOf(s[0]);
const P=f=>{const b=Array(64);f.split(" ")[0].split("/").forEach((r,i)=>{let x=0;for(const c of r)if(/\\d/.test(c))x+=+c;else b[(7-i)*8+x++]=c});return b};
console.log(JSON.stringify(JSON.parse(fs.readFileSync(process.argv[2])).map(([f,s,t])=>{const b=P(f);if(s==="team")return team(b,t==="w").goal?.text||null;if(s==="weak")return pawnWeak(b,I(t));return swing(b,I(s),I(t))})));"""


def shield(b, s):
    """an enemy pawn further up on the same file"""
    w = b.color_at(s)
    return any(chess.square_file(q) == chess.square_file(s) and (q > s) == w for q in b.pieces(1, not w))


def weak(b, s, x):
    w, up = b.color_at(s), 8 if b.color_at(s) else -8
    at, by = b.attackers(not w, s), b.attackers(w, s)
    near = [q for q in b.pieces(1, w) if abs(chess.square_file(q) - chess.square_file(s)) == 1]
    if "nothing protects it" in x:
        return named(b, x) in at and not by
    if m := re.search(r"attacked (\d) times and protected (once|\d times)", x):
        return len(at) == int(m[1]) and len(by) == (1 if m[2] == "once" else int(m[2][0])) and len(at) > len(by)
    if x.startswith("it is isolated"):
        return not near
    if x.startswith("no pawn can protect it, and the "):
        return not near and named(b, x) in at
    if x.startswith("no pawn can protect it"):
        return not near and not shield(b, s)
    if x.startswith("the pawns beside it"):
        return bool(near) and all((chess.square_rank(q) > chess.square_rank(s)) == w and chess.square_rank(q) != chess.square_rank(s) for q in near) and not shield(b, s) and \
            any(b.piece_type_at(q) == 1 for q in b.attackers(not w, s + up)) and sqs(x)[0] == s + up
    return None


def cheap_at(b, q, v):
    """would the man on q be lost on v?"""
    x = b.copy(stack=False)
    x.turn, x.ep_square = b.color_at(q), None
    took = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}.get(b.piece_type_at(v), 0)
    m = chess.Move(q, v)
    if not x.is_legal(m):
        return True
    x.push(m)
    return cheap(x, v, took)


def pinned(b, c, q):
    return b.is_pinned(c, q)


def check(b, m, z):
    """b before, m the move, z {k, good, q, t}: True, False or None (no rule)"""
    y, w, s, t, x, q = b.copy(stack=False), b.turn, m.from_square, m.to_square, z["t"], z["q"]
    y.push(m)
    took = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}.get(b.piece_type_at(t), 0)
    n = [int(v) if v != "no" else 0 for v in re.findall(r"(\d+|\bno\b)(?= safe)", x)] + [int(v) for v in re.findall(r"(?:instead of|it had) (\d+)", x)]
    k = re.sub(r"\d+$", "", z["k"])
    if k == "self":
        return cheap(y, t, took) and named(y, x) in y.attackers(not w, t)
    if k == "out":
        return cheap(b, s) and not cheap(y, t, took)
    if k in ("hang", "left"):
        a = [chess.parse_square(v[1]) for v in re.finditer(rf"the \w+ on ({SQ})", x)]
        ok = cheap(y, q) and q in a and any(v in y.attackers(not w, q) for v in a if v != q) and cheap(b, q) == (k == "left")
        if "no longer protects it" in x:
            ok = ok and s in b.attackers(w, q) and t not in y.attackers(w, q)
        if "line to it is open" in x:
            ok = ok and not any(v in b.attackers(not w, q) for v in a if v != q)
        if "it protects" in x:
            ok = ok and len(y.attackers(w, q)) > len(b.attackers(w, q))
        return ok
    if k == "check":
        return y.is_check()
    if k == "deny":
        return all(v in y.attacks(t) and v in b.attacks(q) and cheap_at(b, q, v) is False and cheap_at(y, q, v) for v in sqs(x)[:-1])
    if k == "castle":
        return b.is_castling(m) and y.piece_type_at(chess.parse_square(re.search(r"comes to (\w\d)", x)[1])) == 4
    if k == "save":
        return cheap(b, q) and not cheap(y, q)
    if k in ("weak", "theirs"):
        return weak(y, q, x.split("weak: ")[1])
    if k in ("pin", "unpin"):
        return pinned(y, w, q) == (k == "pin") and pinned(b, w, q) != (k == "pin")
    if k in ("shut", "open"):
        return n[0] == safe(y, q) and n[1] == safe(b, q)
    if k in ("wake", "tame"):
        return n[0] == safe(y, q) and n[1] == safe(b, q)
    if k == "hit":
        return cheap(y, q) and not cheap(b, q)
    if k == "pass":
        return is_passed(y, q) and not is_passed(b, q)
    if k in ("path", "stop"):
        way = range(q + (-8 if w else 8), -1 if w else 64, -8 if w else 8)
        held = [any(c.color_at(v) == w or c.attackers(w, v) for v in way) for c in (b, y)]
        return is_passed(b, q) and held == ([True, False] if k == "path" else [False, True])
    if k == "hole":
        can = [any(abs(chess.square_file(p) - chess.square_file(q)) == 1 and (chess.square_rank(p) < chess.square_rank(q)) == w and chess.square_rank(p) != chess.square_rank(q) for p in c.pieces(1, w)) for c in (b, y)]
        g = [v for v in y.pieces(2, not w) if q in y.attacks(v)]
        return can == [True, False] and named(y, x) in g
    if k == "king":
        return True if re.search(r"aims? at the squares|open towards|only the king|gives check", x) else None
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--sample", type=int, default=6000)
    ap.add_argument("--show", type=int, default=3)
    a = ap.parse_args()
    jobs = []
    for f in a.reviews:
        for p in json.load(open(f))["plies"]:
            b = chess.Board(p["fen"])
            jobs += [(b, m, [b.fen(), chess.square_name(m.from_square), chess.square_name(m.to_square)]) for m in b.legal_moves if m.promotion in (None, 5)]
            jobs += [(b, None, [b.fen(), "team", c]) for c in "wb"] + [(b, None, [b.fen(), "weak", chess.square_name(s)]) for s in b.pieces(1, True) | b.pieces(1, False)]
    random.seed(11)
    jobs = random.sample(jobs, min(a.sample, len(jobs)))
    with tempfile.TemporaryDirectory() as d:
        open(d + "/x.mjs", "w").write(JS % json.dumps("file://" + os.path.abspath(ROOT + "/piece_story.js")))
        json.dump([j[2] for j in jobs], open(d + "/i.json", "w"))
        out = json.loads(subprocess.run(["node", d + "/x.mjs", d + "/i.json"], capture_output=True, text=True, check=True).stdout)
    n, wrong, none = collections.Counter(), collections.defaultdict(list), collections.Counter()
    for (b, m, j), r in zip(jobs, out):
        if m is None:
            if not r:
                continue
            if j[1] == "weak":
                L = [("weakpawn", r, weak(b, chess.parse_square(j[2]), r))]
            else:
                left, right = r.split(" aim at ")
                q = sqs(right)[0]
                L = [("team", r, all(q in b.attacks(v) and b.color_at(v) == (j[2] == "w") for v in sqs(left)) and ("king" not in right or chess.square_distance(q, b.king(j[2] != "w")) == 1))]
        else:
            L = [(re.sub(r"\d+$", "", z["k"]), z["t"], check(b, m, z)) for z in r["good"] + r["bad"]]
        for k, x, ok in L:
            n[k] += 1
            if ok is None:
                none[k] += 1
            elif not ok:
                wrong[k].append((x, j))
    print(f"{sum(n.values())} sentences about {len(jobs)} moves and pawns: {sum(map(len, wrong.values()))} false, {sum(none.values())} not checked", dict(n))
    for k, l in wrong.items():
        print(k, len(l))
        for x in l[:a.show]:
            print("   ", x)


if __name__ == "__main__":
    main()
