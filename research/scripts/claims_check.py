"""Independent truth check of the long-term (positional) claims in finished reviews.

Deliberately imports NOTHING from cu/: every definition is written again from the rules of chess, so a wrong
definition in the coach shows up here instead of being confirmed by itself.

  python3 scripts/claims_check.py [--show N] review.json ...

FALSE = the statement is wrong on the board it speaks about. EMPTY = true, but it cannot be the point of the move
(an 'attacked' piece that cannot be won, a 'passive' piece with 4+ good squares).
"""
import collections
import json
import re
import sys

import chess

V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
N = {"pawn": 1, "knight": 2, "bishop": 3, "rook": 4, "queen": 5, "king": 6}
SQ = r"([a-h][1-8])"
res = collections.defaultdict(lambda: [0, 0, 0])
bad = []


def see(b, sq, side):
    """Material `side` can win by starting captures on sq (it is allowed to stop)."""
    x = b.copy(stack=False)
    x.turn = side
    ms = [m for m in x.legal_moves if m.to_square == sq and x.is_capture(m)]
    if not ms:
        return 0
    m = min(ms, key=lambda m: V[x.piece_type_at(m.from_square)])
    gain = V.get(x.piece_type_at(sq), 1)
    x.push(m)
    return max(0, gain - see(x, sq, not side))


def file_pawns(b, f):
    return [s for s in b.pieces(1, True) | b.pieces(1, False) if chess.square_file(s) == f]


def heavy(b, f, c):
    return [s for s in b.pieces(4, c) | b.pieces(5, c) if chess.square_file(s) == f]


def passed(b, s):
    c = b.color_at(s)
    d = 1 if c else -1
    r = chess.square_rank(s) + d
    while 0 <= r <= 7:
        for f in range(max(0, chess.square_file(s) - 1), min(7, chess.square_file(s) + 1) + 1):
            if b.piece_at(chess.square(f, r)) == chess.Piece(1, not c):
                return False
        r += d
    return True


def bal(b):
    return sum((1 if p.color else -1) * (V[p.piece_type] if p.piece_type != 6 else 0) for p in b.piece_map().values())


def note(kind, ok, where, text, empty=False):
    r = res[kind]
    r[0] += 1
    if not ok:
        r[1] += 1
        bad.append(("FALSE", kind, where, text))
    elif empty:
        r[2] += 1
        bad.append(("EMPTY", kind, where, text))


def features(b, t, where):
    """Statements about a position."""
    for side, f, deep in re.findall(r"(White|Black) holds the open ([a-h])-file( and uses it to get into the enemy camp)?", t):
        c, fi = side == "White", ord(f) - 97
        h = heavy(b, fi, c)
        ok = not file_pawns(b, fi) and h and not heavy(b, fi, not c)
        if deep:
            ok = ok and any((chess.square_rank(s) if c else 7 - chess.square_rank(s)) >= 5 for s in h)
        note("holds open file", bool(ok), where, t)
    for side, sq, tags in re.findall(r"(White|Black) has a passed pawn on " + SQ + r" \(([^)]*)\)", t):
        s, c = chess.parse_square(sq), side == "White"
        ok = b.piece_at(s) == chess.Piece(1, c) and passed(b, s)
        if ok and "protected" in tags:
            ok = any(b.piece_type_at(a) == 1 for a in b.attackers(c, s))
        lost = ok and see(b, s, not c) >= 1 and b.turn != c
        note("passed pawn", ok, where, t, empty=bool(lost))
    for side, fs in re.findall(r"(White|Black)'s king is stuck in the centre with open lines around it \(([^)]*)\)", t):
        c = side == "White"
        k = b.king(c)
        ok = chess.square_file(k) in (3, 4) and all(
            not [s for s in b.pieces(1, c) if chess.square_file(s) == ord(f) - 97] for f in re.findall(r"([a-h])-file", fs))
        note("king stuck in centre", ok, where, t)
    for side, fs in re.findall(r"(White|Black)'s king has a broken pawn cover \(((?:[^()]|\([^)]*\))*)\)", t):
        c = side == "White"
        k = b.king(c)
        ok = chess.square_file(k) not in (3, 4)
        for f in re.findall(r"([a-h])-file(?! \(d)", fs):
            near = [s for s in b.pieces(1, c) if chess.square_file(s) == ord(f) - 97
                    and (chess.square_rank(s) if c else 7 - chess.square_rank(s)) <= 2]
            ok = ok and not near and abs(ord(f) - 97 - chess.square_file(k)) <= 1
        far = (chess.square_rank(k) if c else 7 - chess.square_rank(k)) >= 2
        note("broken pawn cover", ok, where, t, empty=far)
    for a, pa, sa, x1, d, pd, sd, x2 in re.findall(r"(White|Black)'s (\w+) on " + SQ + r"( \([^)]*\))? is much better than (White|Black)'s (\w+) on "
                                                   + SQ + r"( \([^)]*\))?", t):
        s1, s2 = chess.parse_square(sa), chess.parse_square(sd)
        ok = b.piece_at(s1) == chess.Piece(N[pa], a == "White") and b.piece_at(s2) == chess.Piece(N[pd], d == "White")
        if ok and "outpost" in x1:
            c = a == "White"
            ok = any(b.piece_type_at(q) == 1 for q in b.attackers(c, s1)) and not any(
                abs(chess.square_file(p) - chess.square_file(s1)) == 1 and
                (chess.square_rank(p) - chess.square_rank(s1)) * (1 if c else -1) > 0 for p in b.pieces(1, not c))
        if ok and "bad bishop" in x2:
            c = d == "White"
            light = lambda q: (chess.square_file(q) + chess.square_rank(q)) % 2
            ok = sum(light(p) == light(s2) for p in b.pieces(1, c)) * 2 > len(b.pieces(1, c))
        note("piece much better", ok, where, t, empty=bool(ok and see(b, s1, d == "White") > 0 and b.turn == (d == "White")))
    for a, ka, d, kd in re.findall(r"(White|Black)'s king is active \(" + SQ + r"\), (White|Black)'s is passive \(" + SQ + r"\)", t):
        note("king active", b.king(a == "White") == chess.parse_square(ka) and b.king(d == "White") == chess.parse_square(kd), where, t)
    for side, r, p in re.findall(r"(White|Black)'s rook on " + SQ + r" is tied to stopping the pawn on " + SQ, t):
        c, rs, ps = side == "White", chess.parse_square(r), chess.parse_square(p)
        ok = b.piece_at(rs) == chess.Piece(4, c) and b.piece_at(ps) == chess.Piece(1, not c) and passed(b, ps)
        note("rook tied to pawn", ok, where, t)


def move_claims(b0, m, t, where):
    """Statements about what a move does."""
    b = b0.copy(stack=False)
    b.push(m)
    us = b0.turn
    for p, sq, n, k in re.findall(r"attacks the (\w+) on " + SQ + r" (once|twice|\d+ times) \(defended (\d+) times?\)", t):
        s = chess.parse_square(sq)
        n = {"once": 1, "twice": 2}.get(n) or int(n.split()[0])
        ok = b.piece_at(s) == chess.Piece(N[p], not us) and len(b.attackers(us, s)) == n and len(b.attackers(not us, s)) == int(k)
        note("attacks a target", ok, where, t, empty=ok and see(b, s, us) <= 0)
    for w, f in re.findall(r"(contests|takes) the open ([a-h])-file", t.split("Better: ")[0]):      # what follows is about another move
        fi = ord(f) - 97
        ok = not file_pawns(b, fi) and chess.square_file(m.to_square) == fi and (w == "contests") == bool(heavy(b, fi, not us))
        note("takes/contests file", ok, where, t, empty=ok and see(b, m.to_square, not us) > 0)
    for p, sq, n in re.findall(r"the (\w+) on " + SQ + r" becomes passive \(only (\d+) safe", t):
        ok = b.piece_at(chess.parse_square(sq)) == chess.Piece(N[p], us)
        note("becomes passive", ok, where, t, empty=int(n) >= 4)
    for p, sq in re.findall(r"restricts the (\w+) on " + SQ, t):
        note("restricts", b.piece_at(chess.parse_square(sq)) == chess.Piece(N[p], not us), where, t)
    for p, sq in re.findall(r"it pins the (\w+) on " + SQ, t):
        s = chess.parse_square(sq)
        ok = b.piece_at(s) == chess.Piece(N[p], not us)
        rel = False
        for a in b.attackers(us, s):
            if b.piece_type_at(a) in (3, 4, 5):
                x = b.copy(stack=False)
                x.remove_piece_at(s)
                rel = rel or any(x.piece_at(q) and x.color_at(q) != us and V[x.piece_type_at(q)] > V[N[p]] for q in x.attacks(a) - b.attacks(a))
        note("pins", ok and (b.is_pinned(not us, s) or rel), where, t)
    for side, sq in re.findall(r"(White|Black)'s pawn on " + SQ + r" becomes isolated", t):
        s, c = chess.parse_square(sq), side == "White"
        iso = lambda x, q: not any(abs(chess.square_file(p) - chess.square_file(q)) == 1 for p in x.pieces(1, c))
        note("pawn isolated", b.piece_at(s) == chess.Piece(1, c) and iso(b, s), where, t)
    for side, sq in re.findall(r"(White|Black)'s pawn on " + SQ + r" is left undefended and attacked", t):
        s, c = chess.parse_square(sq), side == "White"
        note("pawn loose", b.piece_at(s) == chess.Piece(1, c) and not b.attackers(c, s) and bool(b.attackers(not c, s)), where, t)
    if "afterwards " in t:
        features(b, t[t.index("afterwards "):], where)


def long_run(q, t, where):
    """'in the long run it ...': must be visible in the shown line after the move played."""
    ln = next((l for l in q.get("lines", []) if l["kind"] == "refutation"), None)
    if "in the long run it " not in t:
        return
    b, ends, sans = chess.Board(q["fen"]), [], []
    for mm in (ln or {}).get("moves", []):
        m = chess.Move.from_uci(mm["uci"])
        sans.append(f"{b.fullmove_number}{'.' if b.turn else '...'}{b.san(m)}")
        b.push(m)
        ends.append(b.copy(stack=False))
    ok = bool(ends)
    r = re.search(r"it gives (White|Black) a passed pawn on the ([a-h])-file", t)
    if r:
        ok = ok and any(passed(e, s) for e in ends[2:] for s in e.pieces(1, r.group(1) == "White") if chess.square_file(s) == ord(r.group(2)) - 97)
    r = re.search(r"it lets (White|Black)'s (\w+) (?:settle on " + SQ + r"|reach the 7th rank) \(([^) ]+)(?: in the line)?\)", t)
    if r:
        c = r.group(1) == "White"
        ok = ok and r.group(4) in sans
        if ok:
            e = ends[-1] if len(ends) - sans.index(r.group(4)) < 3 else ends[sans.index(r.group(4)) + 2]
            sq = [chess.parse_square(r.group(3))] if r.group(3) else [s for s in e.pieces(4, c) if chess.square_rank(s) == (6 if c else 1)]
            ok = any(e.piece_at(s) == chess.Piece(N[r.group(2)], c) for s in sq)
    note("long run", ok, where, t)


def line_notes(q, where):
    """The note on each move of a shown line, read off the board with this script's own rules."""
    for ln in q.get("lines", []):
        b = chess.Board(ln["start"])
        ms = [chess.Move.from_uci(x["uci"]) for x in ln["moves"]]
        for k, x in enumerate(ln["moves"]):
            t, us, m = x.get("note") or "", b.turn, ms[k]
            a = b.copy(stack=False)
            a.push(m)
            w = f"{where} [{ln['kind']} {k + 1} {x['san']}]"
            for p, sq in re.findall(r"(?:attacks|line of .* to|and) the (\w+) on " + SQ, t):
                s = chess.parse_square(sq)
                ok = a.piece_at(s) == chess.Piece(N[p], not us) and a.is_attacked_by(us, s)
                note("note attacks", ok, w, t, empty=ok and see(a, s, us) <= 0)
            r = re.search(r"threatens (\S+#)", t)
            if r:
                z = a.copy(stack=False)
                z.push(chess.Move.null())
                try:
                    z.push(z.parse_san(r.group(1)))
                    ok = z.is_checkmate()
                except ValueError:
                    ok = False
                note("note mate threat", ok, w, t)
            r = re.match(r"wins (?:the|a) (\w+)", t)
            if r:
                mat = lambda y: sum(V[i] * (len(y.pieces(i, us)) - len(y.pieces(i, not us))) for i in range(1, 6))
                z, k2 = b.copy(stack=False), 0
                for m2 in ms[k:k + 4]:
                    z.push(m2)
                    k2 += 1
                note("note wins", k2 < 2 or mat(z) - mat(b) >= 1 or bool(z.turn == us and k2 % 2), w, t)
            r = re.search(r"pins the (\w+) on " + SQ, t)
            if r:
                note("note pin", a.is_pinned(not us, chess.parse_square(r.group(2))), w, t)
            b.push(m)


def game(g, name):
    pl = g["plies"]
    by = {q["num"] + q["san"]: i for i, q in enumerate(pl)}
    B = [chess.Board(q["fen"]) for q in pl]
    after = lambda i: chess.Board(pl[i]["fen_after"]) if pl[i].get("fen_after") else B[i + 1]
    for i, q in enumerate(pl):
        t = re.sub(r"(\S+?)([,:]?(?: which wins [^;.(]*)?) \(it (pins|forks|attacks|opens|traps|discovers)", r"\1\2 (\1 \3", q.get("short") or "")      # 'it' is the move before the bracket
        line_notes(q, name + " " + q["num"] + q["san"])
        r = re.search(r": leaves the (\w+) on " + SQ + " to be taken", t)
        if r:
            b_, s_ = chess.Board(q["fen"]), chess.parse_square(r.group(2))
            b_.push(chess.Move.from_uci(q["uci"]))
            note("hangs a piece", b_.piece_at(s_) == chess.Piece(N[r.group(1)], not b_.turn) and see(b_, s_, b_.turn) >= 3, name + " " + q["num"] + q["san"], t)
        r = re.search(r": there was a forced mate with (\S+) \(mate in one\)", t)
        if r:
            b_ = chess.Board(q["fen"])
            b_.push_san(r.group(1))
            note("mate in one", b_.is_checkmate(), name + " " + q["num"] + q["san"], t)
        long_run(q, t, name + " " + q["num"] + q["san"])
        if " first" in t and re.search(r", and \S+ can wait", t):
            continue                                   # speaks about a third position (the preparing move)
        m = re.search(r"(?:the pawn move )?(\S+) was (?:clearly |a little )?(?:better|more precise): (.*)", t)
        try:
            if m:
                body, _, own = m.group(2).partition(f"; {q['san']} ")
                own = own or (body if body.startswith(q["san"] + " allows") else "")
                if body.startswith(q["san"] + " allows"):
                    move_claims(B[i], chess.Move.from_uci(q["uci"]), body, name + " " + q["num"] + q["san"])
                else:
                    move_claims(B[i], B[i].parse_san(m.group(1)), body, name + " " + q["num"] + q["san"])
            else:
                move_claims(B[i], chess.Move.from_uci(q["uci"]), t, name + " " + q["num"] + q["san"])
        except ValueError:
            pass
    cv = g.get("coach_view") or {}
    for mo in cv.get("moments", []):
        i = mo.get("idx")
        if i is None:
            continue
        w = f"{name} moment {mo['title']}"
        k = mo["text"].find(" Before " + pl[i]["san"] + ": ")
        if k >= 0:
            features(B[i], mo["text"][k:], w)
        r = re.search(r"a pawn race: White's " + SQ + r"-pawn needs (\d+) moves to queen, Black's " + SQ + r"-pawn (\d+); with (White|Black) to move, (White|Black) queens first", mo["text"])
        if r:
            a, nw, d, nb, stm, first = r.groups()
            sa, sd = chess.parse_square(a), chess.parse_square(d)
            tw, tb = 7 - chess.square_rank(sa) - (chess.square_rank(sa) == 1), chess.square_rank(sd) - (chess.square_rank(sd) == 6)
            wf = tw < tb or (tw == tb and stm == "White")
            ok = (tw, tb) == (int(nw), int(nb)) and (first == "White") == wf and passed(B[i], sa) and passed(B[i], sd)
            pcs = sum(len(B[i].pieces(p, c)) for p in (2, 3, 4, 5) for c in (True, False))
            note("pawn race", ok, w, mo["text"][r.start():], empty=pcs >= 3)
        r = re.search(r"In the game the opponent cashed in: .*?, winning material", mo["text"])
        if r:
            last = re.findall(r"(\d+)?\.*([^\s.,]+)(?=, winning)", r.group(0))
            opp = 1 if pl[i]["color"] == "b" else -1
            js = [j for j in range(i + 1, min(len(pl), i + 15)) if last and pl[j]["san"] == last[-1][1]]
            if js:
                j = js[0]
                e = after(min(j + 2, len(pl) - 1)) if j + 2 < len(pl) else after(j)
                note("cashed in", (bal(e) - bal(B[i])) * opp >= 1, w, r.group(0))
    for s in cv.get("story", []):
        r = re.search(r"Around (\d+\.+)(\S+) the main features were: (.*)$", s)
        if r and r.group(1) + r.group(2) in by:
            features(after(by[r.group(1) + r.group(2)]), r.group(3), name + " story")
        if s.startswith("Material: "):
            for r in re.finditer(r"from (\d+\.+)(\S+) (White|Black) had (.+?)(?: for (.+?)| more)(?=;|\.$)", s):
                i = by.get(r.group(1) + r.group(2))
                if i is None:
                    continue
                want = {}
                for g_, sg in ((r.group(4), 1), (r.group(5) or "", -1)):
                    for n, p in re.findall(r"(a|\d+) (pawn|knight|bishop|rook|queen)s?", g_):
                        want[N[p]] = sg * (1 if n == "a" else int(n))
                c = r.group(3) == "White"
                diff = lambda b: {t: len(b.pieces(t, c)) - len(b.pieces(t, not c)) for t in range(1, 6)}
                ok = any({t: v for t, v in diff(after(k)).items() if v} == want for k in range(i, min(i + 9, len(pl))))
                note("material line", ok, name, r.group(0))
            for part in s[10:].split("; "):
                r = re.match(r"(White|Black) was .*? from (\d+\.+)(\S+?)(?: until (\d+\.+)(\S+?))?\.?$", part)
                if not r or r.group(2) + r.group(3) not in by:
                    continue
                i = by[r.group(2) + r.group(3)]
                j = by.get((r.group(4) or "") + (r.group(5) or ""), len(pl))
                sg = 1 if r.group(1) == "White" else -1
                quiet = [k for k in range(i, j) if not (k + 1 < len(pl) and B[k + 1].is_capture(chess.Move.from_uci(pl[k + 1]["uci"])))]
                off = [k for k in quiet if bal(after(k)) * sg <= 0]
                note("material line", not off, name, part)


if __name__ == "__main__":
    av = sys.argv[1:]
    show = 0
    if av and av[0] == "--show":
        show, av = int(av[1]), av[2:]
    n = 0
    for f in av:
        g = json.load(open(f))
        if isinstance(g, dict) and g.get("plies"):
            n += 1
            game(g, f.rsplit("/", 1)[-1][:28])
    tot = [sum(r[k] for r in res.values()) for k in range(3)]
    print(f"{n} games\n{'claim':24}{'n':>6}{'false':>7}{'empty':>7}")
    for k, r in sorted(res.items(), key=lambda kv: -kv[1][0]):
        print(f"{k:24}{r[0]:6}{r[1]:7}{r[2]:7}")
    print(f"{'ALL':24}{tot[0]:6}{tot[1]:7}{tot[2]:7}")
    seen = collections.Counter()
    for x in bad:
        seen[x[:2]] += 1
        if seen[x[:2]] <= show:
            print(*x[:3], "|", x[3][:230])
