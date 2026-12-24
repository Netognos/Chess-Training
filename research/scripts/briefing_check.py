"""Checks what the report says about phases, plans and squares, without using the code that wrote it.

  python3 scripts/briefing_check.py review.json ...                 the board: every fact in the texts
  STOCKFISH=... python3 scripts/briefing_check.py --engine 2000000 review.json ...   and the engine's part, searched much deeper

Reads the sentences of the big lines (start of the middlegame and the endgame) and of the piece notes ("a better square"), takes
the facts out again and tests them on the board with python-chess only. Prints every false statement and the totals.
"""
import json
import re
import sys

import chess

PN = {"pawn": 1, "knight": 2, "bishop": 3, "rook": 4, "queen": 5, "king": 6}
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
SQ = r"[a-h][1-8]"
fl, rk, ps = chess.square_file, chess.square_rank, chess.parse_square
bad, seen = [], {}


def ok(kind, cond, where, text):
    seen[kind] = seen.get(kind, 0) + 1
    if not cond:
        bad.append((kind, where, text))


def rel(s, c):
    return rk(s) + 1 if c else 8 - rk(s)


def chase(b, s, c):
    """Can a pawn of the other side ever attack s?"""
    return any(abs(fl(p) - fl(s)) == 1 and rel(p, c) > rel(s, c) for p in b.pieces(1, not c))


def passed(b, p):
    c = b.color_at(p)
    return not any(abs(fl(q) - fl(p)) <= 1 and rel(q, c) > rel(p, c) for q in b.pieces(1, not c))


def moved(b, s, t):
    x = b.copy(stack=False)
    x.set_piece_at(t, x.remove_piece_at(s))
    return x


def safe(b, s):
    """Squares the piece on s can go to without being taken for less than it is worth (own count)."""
    pc, n = b.piece_at(s), 0
    x = b.copy(stack=False)
    x.turn = pc.color
    for m in x.pseudo_legal_moves:
        if m.from_square != s or not x.is_legal(m):
            continue
        y = x.copy(stack=False)
        gain = VAL[b.piece_type_at(m.to_square)] if b.piece_at(m.to_square) else 0
        y.push(m)
        a = [VAL[y.piece_type_at(q)] for q in y.attackers(not pc.color, m.to_square)]
        if not a or gain >= VAL[pc.piece_type] or min(a) >= VAL[pc.piece_type] and y.attackers(pc.color, m.to_square):
            n += 1
    return n


def hops(b, path, where, text):
    """Every step of a route is a move of that piece over empty squares."""
    pc, x = b.piece_at(path[0]), b.copy(stack=False)
    for a, t in zip(path, path[1:]):
        good = x.piece_at(a) == pc and t in x.attacks(a) and x.piece_at(t) is None if pc and pc.piece_type != 1 else pc is not None and fl(a) == fl(t)
        ok("route", good, where, text)
        if not good:
            return
        x.set_piece_at(t, x.remove_piece_at(a))


def facts(b, c, s, t, clause, where):
    """The reason given for the piece on s standing on t (t = s: where it is)."""
    x = moved(b, s, t) if s != t else b
    att, foe = x.attacks(t), not c
    r = re.search(rf"no pawn can chase it away(?: and the pawn on ({SQ}) protects it)?", clause)
    if r:
        ok("no pawn can chase it", not chase(x, t, c), where, clause)
        if r[1]:
            ok("pawn protects it", x.piece_at(ps(r[1])) == chess.Piece(1, c) and t in x.attacks(ps(r[1])), where, clause)
    for r in re.finditer(rf"attacks the pawns? on ({SQ})(?: and ({SQ}))?, which no pawn protects", clause):
        for q in filter(None, r.groups()):
            ok("attacks an unprotected pawn", ps(q) in att and x.piece_at(ps(q)) == chess.Piece(1, foe) and not any(x.piece_type_at(z) == 1 for z in x.attackers(foe, ps(q))), where, clause)
    r = re.search(rf"attacks the (knight|bishop|rook|queen) on ({SQ})", clause)
    if r:
        ok("attacks a piece", ps(r[2]) in att and x.piece_at(ps(r[2])) == chess.Piece(PN[r[1]], foe), where, clause)
    r = re.search(rf"aims at the squares? ((?:{SQ}(?:, )?)+) next to the enemy king", clause)
    if r:
        ok("aims at the king", all(ps(q) in att and chess.square_distance(ps(q), x.king(foe)) == 1 for q in r[1].split(", ")), where, clause)
    r = re.search(r"(?:has|takes) the (open|half-open) ([a-h])-file", clause)
    if r:
        f = ord(r[2]) - 97
        own, his = (any(fl(p) == f for p in x.pieces(1, z)) for z in (c, foe))
        ok("file", fl(t) == f and not own and his == (r[1] == "half-open"), where, clause)
    r = re.search(r"has (\d+)(?: safe)? squares to go to(?: instead of (\d+))?", clause)
    if r:
        ok("squares to go to", abs(safe(x, t) - int(r[1])) <= 1 and (not r[2] or abs(safe(b, s) - int(r[2])) <= 1), where, f"{clause} [own count {safe(x, t)}, {safe(b, s)}]")
    r = re.search(rf"covers ({SQ})(?: and ({SQ}))? in the centre", clause)
    if r:
        ok("covers", all(ps(q) in att for q in r.groups() if q), where, clause)
    r = re.search(rf"stops the passed pawn on ({SQ})", clause)
    if r:
        q = ps(r[1])
        ok("stops a passed pawn", x.piece_at(q) == chess.Piece(1, foe) and passed(x, q) and fl(q) == fl(t) and rel(t, foe) == rel(q, foe) + 1, where, clause)
    r = re.search(rf"behind (?:its own|the) passed pawn on ({SQ})", clause)
    if r:
        q = ps(r[1])
        ok("behind a passed pawn", x.piece_at(q) is not None and x.piece_type_at(q) == 1 and passed(x, q) and fl(q) == fl(t), where, clause)
    if "seventh rank" in clause:
        ok("seventh rank", rel(t, c) == 7, where, clause)
    r = re.search(r"open diagonal \((\d+) squares\)", clause)
    if r:
        ok("open diagonal", len(att) == int(r[1]), where, clause)


def majority(b, c, x, y):
    """Some stretch of files holds x own pawns, and only y enemy pawns stand there or one file beside it with an own pawn still before them."""
    own, foe = list(b.pieces(1, c)), list(b.pieces(1, not c))
    for lo in range(8):
        for hi in range(lo + 1, 8):
            ps_ = [p for p in own if lo <= fl(p) <= hi]
            if len(ps_) == x and fl(min(ps_, key=fl)) == lo and fl(max(ps_, key=fl)) == hi and not (lo and any(fl(p) == lo - 1 for p in own) and hi - lo < 3):
                st = [e for e in foe if lo - 1 <= fl(e) <= hi + 1 and any(abs(fl(e) - fl(p)) < 2 and rel(e, c) > rel(p, c) for p in ps_)]
                if len(st) == y and len({fl(p) for p in ps_}) > y:
                    return True
    return False


MAN = {"pawn": 1, "knight": 2, "bishop": 3, "rook": 4, "queen": 5, "king": 6}


def men(t):
    return {(MAN[z[1]], ps(z[2])) for z in re.finditer(rf"the (pawn|knight|bishop|rook|queen|king) on ({SQ})", t)}


def plan(b, c, t, w):
    """The sentences of cu/how.py: who attacks, who guards, which squares are soft, can the pieces go there."""
    for z in re.finditer(rf"pawn on ({SQ}): (?:it is )?attacked by (.*?)(?: and|,) guarded by (.*?)\.", t):
        s = ps(z[1])
        for txt, side in ((z[2], not b.color_at(s)), (z[3], b.color_at(s))):
            ok("attackers and guards", men(txt) == {(b.piece_type_at(a), a) for a in b.attackers(side, s)}, w, t)
    for z in re.finditer(rf"([Nn]othing guards|only the king guards|[Oo]nly the king guards) ({SQ})", t):
        g = [b.piece_type_at(a) for a in b.attackers(not c, ps(z[2]))]
        ok("entry square", g == ([] if "othing" in z[1] else [6]), w, t)
    for z in re.finditer(rf"((?:[NBRQK])?)({SQ}(?:-{SQ})+)", t):
        path, x = [ps(q) for q in z[2].split("-")], b.copy(stack=False)
        kind = {"": 1, "N": 2, "B": 3, "R": 4, "Q": 5, "K": 6}[z[1]]
        if x.piece_type_at(path[0]) != kind:
            ok("way", False, w, t)
            continue
        good = True
        for p, q in zip(path, path[1:]):
            x.turn, x.ep_square = x.color_at(p), None
            good = good and x.is_pseudo_legal(chess.Move(p, q))
            x.set_piece_at(q, x.remove_piece_at(p))
        ok("way", good, w, t)
    z = re.search(rf"passed pawn on ({SQ}), (\d) steps? from", t)
    if z:
        ok("passed pawn", passed(b, ps(z[1])) and rel(ps(z[1]), c) + int(z[2]) in (7, 8), w, t)


def structure(b, t, where):
    for r in re.finditer(rf"(White|Black) has (?:a passed pawn|passed pawns) on ({SQ})(?: and ({SQ}))?", t):
        for q in filter(None, r.groups()[1:]):
            ok("passed pawn", b.piece_at(ps(q)) == chess.Piece(1, r[1] == "White") and passed(b, ps(q)), where, t)
    for r in re.finditer(rf"(White|Black)'s pawns? on ({SQ})(?: and ({SQ}))? (?:is|are) (isolated|backward)", t):
        c = r[1] == "White"
        for q in filter(None, (r[2], r[3])):
            s = ps(q)
            near = [p for p in b.pieces(1, c) if abs(fl(p) - fl(s)) == 1]
            ok(r[4] + " pawn", b.piece_at(s) == chess.Piece(1, c) and (not near if r[4] == "isolated" else all(rel(p, c) > rel(s, c) for p in near)), where, t)
    for r in re.finditer(r"(White|Black) has doubled pawns on the ([a-h])-file", t):
        ok("doubled pawns", sum(fl(p) == ord(r[2]) - 97 for p in b.pieces(1, r[1] == "White")) >= 2, where, t)
    for r in re.finditer(r"(White|Black) has (\d) pawns against (\d) (?:on|in) the (queenside|kingside|centre)", t):
        ok("majority", majority(b, r[1] == "White", int(r[2]), int(r[3])), where, t)
    for r in re.finditer(r"The ([a-h])-file is open", t):
        ok("open file", not any(fl(p) == ord(r[1]) - 97 for p in b.pieces(1, True) | b.pieces(1, False)), where, t)
    for r in re.finditer(r"(White|Black) has the half-open ([a-h])-file", t):
        f, c = ord(r[2]) - 97, r[1] == "White"
        ok("half-open file", not any(fl(p) == f for p in b.pieces(1, c)) and any(fl(p) == f for p in b.pieces(1, not c)), where, t)
    if "The centre is open" in t:
        ok("open centre", not any(fl(p) in (3, 4) for p in b.pieces(1, True) | b.pieces(1, False)), where, t)
    r = re.search(rf"pawns on ({SQ}) and ({SQ}) can take each other", t)
    if r:
        ok("tension", ps(r[2]) in b.attacks(ps(r[1])) and b.piece_type_at(ps(r[1])) == b.piece_type_at(ps(r[2])) == 1 and b.color_at(ps(r[1])) != b.color_at(ps(r[2])), where, t)


def rows(b, c, card, where):
    foe = not c
    for r in card["sides"].get("white" if c else "black") or []:
        k, t, w = r["k"], r["t"], f"{where} {'White' if c else 'Black'} {r['k']}"
        if k in ("Plan", "Second target", "Watch out"):
            plan(b, c, t, w)
            continue
        for z in re.finditer(r"(open|half-open) ([a-h])-file", t) if k == "Where to play" else []:
            f = ord(z[2]) - 97
            ok("file", not any(fl(p) == f for p in b.pieces(1, c)) and any(fl(p) == f for p in b.pieces(1, foe)) == (z[1] == "half-open"), w, t)
        for z in re.finditer(rf"(isolated|backward) pawn on ({SQ})", t) if k == "Where to play" else []:
            s = ps(z[2])
            near = [p for p in b.pieces(1, foe) if abs(fl(p) - fl(s)) == 1]
            ok("weak pawn", b.piece_at(s) == chess.Piece(1, foe) and (not near if z[1] == "isolated" else all(rel(p, foe) > rel(s, foe) for p in near)), w, t)
        z = re.search(rf"the passed pawn on ({SQ})", t) if k == "Where to play" else None
        if z:
            ok("passed pawn", b.piece_at(ps(z[1])) == chess.Piece(1, c) and passed(b, ps(z[1])), w, t)
        z = re.search(r"majority of (two|three|four) pawns against (none|one|two|three)", t)
        if z:
            n = {"none": 0, "one": 1, "two": 2, "three": 3, "four": 4}
            ok("majority", majority(b, c, n[z[1]], n[z[2]]), w, t)
        z = re.search(r"at which (two|three|four|five|six|seven) pieces already aim", t)
        if z:
            ring = [s for s in chess.SQUARES if chess.square_distance(s, b.king(foe)) == 1]
            n = len({a for s in ring for a in b.attackers(c, s) if b.piece_type_at(a) not in (1, 6)})
            ok("pieces aim at the king", n == ["two", "three", "four", "five", "six", "seven"].index(z[1]) + 2, w, t)
        if "king in the centre" in t:
            ok("king in the centre", fl(b.king(foe)) in (3, 4), w, t)
        if k == "Key pawn break":
            z = re.match(rf"({SQ})-({SQ}): it attacks the pawns? on ({SQ})(?: and ({SQ}))?", t)
            if z:
                a, e = ps(z[1]), ps(z[2])
                x = moved(b, a, e) if b.piece_at(a) else b
                ok("break", b.piece_at(a) == chess.Piece(1, c) and fl(a) == fl(e) and all(ps(q) in x.attacks(e) and b.piece_at(ps(q)) == chess.Piece(1, foe) for q in (z[3], z[4]) if q), w, t)
                y = re.search(r"the ([a-h])-file opens for the rooks", t)
                if y:
                    ok("break opens a file", ord(y[1]) - 97 == fl(a) and sum(fl(p) == fl(a) for p in b.pieces(1, c)) == 1, w, t)
                y = re.search(rf"gives the bishop on ({SQ}) a diagonal", t)
                if y:
                    q = b.copy(stack=False)
                    q.remove_piece_at(a)
                    ok("break frees a bishop", b.piece_at(ps(y[1])) == chess.Piece(3, c) and len(q.attacks(ps(y[1]))) > len(b.attacks(ps(y[1]))), w, t)
        if k == "Outposts" and t.startswith("None"):
            free = [(q, z) for q in b.pieces(2, c) for z in b.attacks(q) if b.piece_at(z) is None and 5 <= rel(z, c) <= 6 and 1 <= fl(z) <= 6 and not chase(b, z, c)
                    and any(b.piece_type_at(p) == 1 for p in b.attackers(c, z)) and not b.is_pinned(c, q)]
            ok("no outpost", not free, w, f"{t} [{[chess.square_name(q) + chess.square_name(z) for q, z in free]}] {b.fen()}")
        elif k == "Outposts":
            for part in t.rstrip(".").split("; "):
                z = re.match(rf"({SQ}): ", part)
                s = ps(z[1]) if z else s
                if "pawn can attack it" in part:
                    ok("outpost", not chase(b, s, c), w, part)
                if "and a pawn protects it" in part:
                    ok("outpost protected", any(b.piece_at(q) == chess.Piece(1, c) for q in b.attackers(c, s)), w, part)
                z = re.search(rf"the (knight|bishop) on ({SQ}) gets there in (one move|two moves|three moves)(?: \(([a-h1-8-]+)\))?", part)
                if z:
                    path = [ps(z[2])] + ([ps(q) for q in z[4].split("-")] if z[4] else [s])
                    ok("outpost reached", path[-1] == s and len(path) - 1 == ["one move", "two moves", "three moves"].index(z[3]) + 1, w, part)
                    hops(b, path, w, part)
        if k == "Next moves":
            for part in re.split(r"; (?=\d\. )|\. Longer plan[^:]*: ", t.rstrip(".")):
                z = re.match(rf"\d\. ([NBRQK]?)((?:{SQ}-)+{SQ})(?: \((.*)\))?$", part)
                if z and z[1]:
                    path = [ps(q) for q in z[2].split("-")]
                    ok("plan piece", b.piece_at(path[0]) == chess.Piece(chess.PIECE_SYMBOLS.index(z[1].lower()), c), w, part)
                    if (z[3] or "").startswith("there ") and b.piece_at(path[-1]) is None and part.startswith("1.") and len(path) == 2 and not t.startswith("Against"):      # later moves are played on another board
                        facts(b, c, path[0], path[-1], z[3], w)
        if k in ("Strongest piece", "Weakest piece"):
            if t.startswith("None stands out"):
                continue
            z = re.match(rf"(?:None is really weak; t|T)he (\w+) on ({SQ}) \(worth", t)
            if "still has to come into play" in t:
                ok("undeveloped", bool(z) and rel(ps(z[2]), c) == 1, w, t)
            ok("piece", bool(z) and b.piece_at(ps(z[2])) == chess.Piece(PN[z[1]], c), w, t)
            if z and k == "Strongest piece":
                facts(b, c, ps(z[2]), ps(z[2]), t, w)
            if z and k == "Weakest piece":
                s = ps(z[2])
                y = re.search(rf"on ({SQ}), (one move|two moves|three moves) away(?: \(([a-h1-8-]+)\))?.*?because (.*)$", t)
                if y:
                    path = [s] + ([ps(q) for q in y[3].split("-")] if y[3] else [ps(y[1])])
                    ok("way to a better square", len(path) - 1 == ["one move", "two moves", "three moves"].index(y[2]) + 1 and path[-1] == ps(y[1]), w, t)
                    hops(b, path, w, t)
                    facts(b, c, s, ps(y[1]), y[4], w)
                for y in re.finditer(rf"own pawns? on ({SQ})(?: and ({SQ}))? blocks? it", t):
                    ok("blocked by pawns", all(ps(q) in b.attacks(s) and b.piece_at(ps(q)) == chess.Piece(1, c) for q in y.groups() if q), w, t)


def told(q, j):
    """Is this piece note the one in the comment (at a mistake the comment speaks of the better move)?"""
    t = q.get("short") or ""
    m = re.search(r"the (\w+) (?:gets its best|gets a better|is on its way to) ?(\w\d)?", t)
    marked = q["cls"] in ("inaccuracy", "mistake", "blunder")
    return bool(m) and (j["who"] == "better") == marked and (not m[2] or m[2] == j["u"])


def engine(games, nodes):
    from cu.engine import EnginePool        # only the search itself is shared
    jobs = []
    for f, g in games:
        for d in g.get("briefing_tests") or []:
            b = chess.Board(g["plies"][d["at"]]["fen"])
            card = next((c for c in g.get("briefing") or [] if c["ply"] == d["at"]), None)
            if not card or not card["sides"]:
                continue
            for c, sd in ((True, "white"), (False, "black")):
                for r in card["sides"][sd]:
                    w = f"{f} {d['phase']} {sd} {r['k']}"
                    z = re.search(r"for the \w+ on ([a-h][1-8]).*without these two pieces \w+ is ([\d.]+ pawns|clearly) better off", r["t"])
                    y = re.match(r"The \w+ on ([a-h][1-8])", r["t"], re.I)
                    if z and y:
                        x = b.copy(stack=False)
                        x.remove_piece_at(ps(y[1]))
                        x.remove_piece_at(ps(z[1]))
                        x.castling_rights = x.clean_castling_rights()
                        x.ep_square = None
                        jobs.append(("trade helps", c, b.fen(), x.fen(), 5, w, r["t"]))
                    if r["k"] == "Key pawn break" and "at once" in r["t"]:
                        for e in d["breaks"][sd]:
                            if r["t"].startswith(e["san"]) or f"-{e['uci'][2:4]}:" in r["t"][:8]:
                                x = chess.Board(e["fen"])
                                x.push_uci(e["uci"])
                                jobs.append(("break is ready", c, e["fen"], x.fen(), -45, w, r["t"]))
                                break
        for j in g.get("journeys") or []:
            q = g["plies"][j["i"]]
            if not told(q, j):
                continue
            to = j["u"] if "its way to" in q["short"] and j["u"] else j["t"]
            b = chess.Board(q["fen"])
            c = b.turn
            o = b.copy(stack=False)
            o.turn, o.ep_square = not c, None
            x = moved(o, ps(j["s"]), ps(to))
            x.castling_rights = x.clean_castling_rights()
            if o.is_valid() and x.is_valid():
                jobs.append(("better square", c, o.fen(), x.fen(), 10, f"{f} {q['num']}{q['san']}", q["short"]))
    fens = list(dict.fromkeys(z for j in jobs for z in j[2:4]))
    with EnginePool() as pool:
        res = dict(zip(fens, pool.analyse(fens, nodes=nodes)))

    def cp(f, c):
        r = res[f]
        if not r.best:
            return 0
        v = r.best.cp if r.best.mate is None else 2000 if r.best.mate > 0 else -2000
        return max(-1200, min(1200, v if (" w " in f) == c else -v))
    for kind, c, f0, f1, least, w, t in jobs:
        ok("engine: " + kind, cp(f1, c) - cp(f0, c) >= least, w, f"{t} [deep: {(cp(f1, c) - cp(f0, c)) / 100:+.2f}]")


def main():
    a = sys.argv[1:]
    nodes = int(a[a.index("--engine") + 1]) if "--engine" in a else 0
    files = [x for k, x in enumerate(a) if x.endswith(".json") and not x.endswith("index.json")]
    games = [(x.split("/")[-1][:18], json.load(open(x))) for x in files]
    for f, g in games:
        for card in g.get("briefing") or []:
            q = g["plies"][card["ply"]]
            b, w = chess.Board(q["fen"]), f"{f} {card['phase']} ({q['num']}{q['san']})"
            structure(b, card["structure"]["text"], w)
            for c in (True, False):
                rows(b, c, card, w)
        for j in g.get("journeys") or []:
            q = g["plies"][j["i"]]
            r = re.search(r"(?:better square|best square)(?: \([^)]*\))?: ([^;]*?)\.?$", q.get("short") or "")
            if r and told(q, j):
                b = chess.Board(q["fen"])
                facts(b, b.turn, ps(j["s"]), ps(j["u"] if "its way to" in q["short"] and j["u"] else j["t"]), r[1], f"{f} {q['num']}{q['san']}")
    if nodes:
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        engine(games, nodes)
    for k, w, t in bad:
        print(f"FALSE {k} | {w} | {t}")
    print(f"{sum(seen.values())} facts, {len(bad)} false: " + ", ".join(f"{k} {n}" for k, n in sorted(seen.items(), key=lambda z: -z[1])))


if __name__ == "__main__":
    main()
