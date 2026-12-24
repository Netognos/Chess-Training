"""The pattern behind a mistake: its name, how it works on this board, and how to see it next time.

`detect` looks at a line from the side that profits and names the first pattern that really wins something in it. For a mistake the
line is the opponent's best answer (what the move allows) or the better line (what it misses). Everything is read from the board;
scripts/pattern_check.py checks the sentences again with rules of its own.
"""
from __future__ import annotations

import re

import chess

from .basics import BAD, PN, passed, rk, sn
from .material import outcome
from .positional import safe_squares
from .tactic_words import see_square

P, N, B, R, Q, K = range(1, 7)
W = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 100}

# key: (name, how to see it next time)
NAMES = {
    "backrank": ("Back rank", "A king behind its own unmoved pawns has no way out: count who guards the first rank before a rook or queen leaves it, or give the king a square with h3 or h6."),
    "net": ("Mating net", "When the king has few squares, look at every check first, also the ones that give something up."),
    "hunt": ("Open king", "Against a king without pawns in front of it, checks come first: each one gains a move for the next piece."),
    "fork": ("Double attack", "Look for one move that attacks two things: loose pieces, the king and the queen are the usual targets."),
    "skewer": ("Skewer", "Two pieces on one line, the big one in front: when it steps away, the one behind it falls."),
    "pin": ("Pin", "A pinned piece does not really guard anything: do not count it as a defender."),
    "discovered": ("Discovered attack", "When a piece stands in front of a bishop, rook or queen, ask what opens when it moves away."),
    "guard": ("Removing the guard", "Ask what each enemy piece protects; take or chase that piece, and what it protected falls."),
    "overload": ("Overloaded guard", "One piece with two jobs can do only one of them: make it choose."),
    "trapped": ("Trapped piece", "Before a piece goes deep into the enemy camp, find its way back; when an enemy piece has no way back, attack it."),
    "guardleft": ("The guard walked away", "Before you move a piece, ask what it was protecting."),
    "enprise": ("Moved to a square under attack", "Before you let go of a piece, look at every enemy piece and pawn that can reach that square."),
    "loose": ("Loose piece", "Pieces that nothing protects are the first targets: check yours and the opponent's after every move."),
    "count": ("Count the captures", "Count attackers and guards of the square, and what each of them is worth, before you leave it as it is."),
    "promote": ("The pawn gets through", "A passed pawn close to promotion is worth more than a piece: calculate its run first."),
    "square": ("The square of the pawn", "Draw a square from the pawn to its promotion rank: a king that can step into it catches the pawn, a king outside does not."),
    "opposition": ("The opposition", "With one square between the kings, the side that does not have to move is better off."),
    "tradepawn": ("Trade into a pawn ending", "Pawn endings cannot be repaired: count them out to the end before the last pieces come off."),
    "tworook": ("Two pieces for a rook", "In the opening and middlegame two active minor pieces are usually stronger than a rook and a pawn."),
    "tension": ("Tension between pawns", "When two pawns can take each other, ask at every move what happens if you take, and what happens if the other side does."),
    "order": ("Right idea, wrong order", "When a plan looks good, check whether one move has to come first: usually the check, the capture or the attack."),
    "castle": ("King stuck in the centre", "Keep castling possible until the king is safe; a check that makes the king move costs more than a pawn."),
    "entry": ("Guard the entry square", "Ask which square the enemy piece wants, and cover it before it gets there."),
    "weakpawn": ("Weak pawn", "A pawn that no pawn can protect ties a piece to it: attack it, and avoid having one."),
    "file": ("Open a line for the rooks", "Rooks need open files: look for the pawn trade that opens one."),
    "develop": ("Centre and development", "In the opening every move should bring out a piece, fight for the centre or make the king safe."),
    "active": ("Put the piece to work", "When there is nothing to win, improve the piece that does the least."),
    "protect": ("Protect what is attacked", "Before your own plan, check what the last move of the opponent attacks."),
    "ending": ("Count out the pawn ending", "In a pawn ending calculate to the end: one step decides."),
    "lever": ("Pawn break", "Ask at every move which pawn push opens the position, for you and for the other side."),
    "chase": ("The opponent gains time", "After choosing a move, ask what the other side can attack next: a move that attacks something gives your opponent a free move."),
    "gain": ("Attack with gain of time", "Between two good moves, choose the one that attacks something: the other side has to answer it."),
    "pinmove": ("Moving a pinned piece", "Before you move a piece, look behind it: when an enemy bishop, rook or queen lines up with something more valuable, moving it opens the line."),
    "further": ("Look one move further", "Follow the captures until nobody can take any more, and only then judge the position."),
    "passer": ("Passed pawn", "A passed pawn must be pushed or stopped: ask at every trade who gets one."),
    "tempo": ("Losing time to an attack", "Do not put a piece where a cheaper one can hit it: the opponent makes a useful move and yours has to move again."),
}


def _the(b, s):
    return "the king" if b.piece_type_at(s) == K else f"the {PN[b.piece_type_at(s)]} on {sn(s)}"


def _boards(fen: str, line: list) -> tuple:
    bs, ms = [chess.Board(fen)], []
    for u in line:
        m = chess.Move.from_uci(u)
        if m not in bs[-1].legal_moves:
            break
        x = bs[-1].copy(stack=False)
        x.push(m)
        bs.append(x)
        ms.append(m)
    return bs, ms


def _taken(bs, ms, k: int, who: bool, n: int = 5) -> dict:
    """{square: index} of what `who` captures after move k; a target that moved away is followed."""
    return {ms[i].to_square: i for i in range(len(ms) - 1, k, -1) if i <= k + n and bs[i].turn == who and bs[i].is_capture(ms[i])}


def _pinned(b, d: int, c: bool, t: int) -> int | None:
    """The piece on d (colour c) may not take on t because it is pinned to its king: the pinning piece's square."""
    if not b.is_pinned(c, d) or t in b.pin(c, d):
        return None
    return next((s for s in b.pin(c, d) if b.color_at(s) == (not c) and d in chess.SquareSet.between(s, b.king(c))), None)


def detect(fen: str, line: list, who: bool, moved: chess.Move | None = None, before: chess.Board | None = None) -> tuple:
    """(key, sentence, index of the move that shows it) or (). moved, before: the mistake that allowed the line."""
    bs, ms = _boards(fen, line[:11])
    if not ms or bs[0].turn != who:
        return ()
    foe, net = not who, outcome(fen, line[:11], who).net
    san = [b.san(m) for b, m in zip(bs, ms)]
    last = bs[-1]
    if last.is_checkmate() and last.turn == foe:
        k, m = last.king(foe), ms[-1]
        own = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if last.piece_at(s) == chess.Piece(P, foe) and rk(s, foe) == 2]
        if rk(k, foe) == 1 and rk(m.to_square, foe) == 1 and last.piece_type_at(m.to_square) in (R, Q) and len(own) >= 2:
            pw = [sn(s) for s in own]
            return "backrank", f"{san[-1]} is mate: the pawns on {', '.join(pw[:-1])} and {pw[-1]} leave the king no way out", len(ms) - 1
        out = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if last.color_at(s) != foe]
        return "net", f"{san[-1]} is mate: the king on {sn(k)} " + (f"cannot go to {' or '.join(sn(s) for s in out[:3])}, {'all' if len(out) > 2 else 'both' if len(out) == 2 else 'which is'} covered" if 1 <= len(out) <= 3
                                                                       else "has no square left"), len(ms) - 1
    for k in range(0, min(len(ms), 3 if moved else 5), 2):       # what a mistake allows shows in the answer or the move after it
        b, x, m = bs[k], bs[k + 1], ms[k]
        t, pt = m.to_square, x.piece_type_at(m.to_square)
        got = _taken(bs, ms, k, who)
        cap = b.is_capture(m)
        if m.promotion:
            return "promote", f"{san[k]}: the pawn is through", k
        if net < 1:
            break
        # one piece hits two things and the line takes one of them
        if see_square(x, t, foe) <= 0:
            hit = [s for s in x.attacks(t) if x.color_at(s) == foe and (x.piece_type_at(s) == K or W[x.piece_type_at(s)] > W[pt] or not x.attackers(foe, s))]
            big = [s for s in hit if x.piece_type_at(s) != P or len(hit) > 2]
            if len(big) >= 2 and any(s in got for s in big) and not (k == 0 and moved and t == moved.to_square and cap):
                big.sort(key=lambda s: -W[x.piece_type_at(s)])
                return "fork", f"{san[k]} attacks {_the(x, big[0])} and {_the(x, big[1])} at the same time", k
        # a big piece in front, another behind it
        if pt in (B, R, Q) and k + 2 < len(ms):
            f, z = ms[k + 1], ms[k + 2]
            if z.from_square == t and b.piece_type_at(f.from_square) != P and f.from_square in x.attacks(t) and bs[k + 2].is_capture(z) and f.from_square in chess.SquareSet.between(t, z.to_square) \
                    and x.color_at(z.to_square) == foe and W[x.piece_type_at(f.from_square)] >= W[x.piece_type_at(z.to_square)]:
                return "skewer", f"{san[k]} hits {_the(x, f.from_square)}; when it steps aside, {_the(x, z.to_square)} behind it falls", k
        # a line opens behind the piece that moves
        for s in b.occupied_co[who] and chess.SquareSet(b.occupied_co[who]):
            if s == m.from_square or b.piece_type_at(s) not in (B, R, Q):
                continue
            new = [q for q in x.attacks(s) if q not in b.attacks(s) and x.color_at(q) == foe and x.piece_type_at(q) != P and (x.piece_type_at(q) == K or q in got)]
            if new and (x.piece_type_at(new[0]) != K or got):
                return "discovered", f"{san[k]} opens the line of {_the(x, s)}, which now hits {_the(x, new[0])}", k
        if cap:
            guards = [d for d in b.attackers(foe, t)]
            tied = [(d, _pinned(b, d, foe, t)) for d in guards]
            if guards and all(p is not None for _, p in tied):
                d, p = tied[0]
                return "pin", f"{_the(b, d)} is pinned to its king by {_the(b, p)}, so it cannot take back on {sn(t)}", k
            if b.piece_type_at(t) not in (None, P) and b.is_pinned(foe, t):
                p = next((s for s in b.pin(foe, t) if b.color_at(s) == who), None)
                if p is not None:
                    return "pin", f"{_the(b, t)} is pinned to its king by {_the(b, p)} and cannot get away", k
            # what the captured piece protected falls next
            if k + 2 < len(ms) and bs[k + 2].is_capture(ms[k + 2]) and b.piece_type_at(t):
                y = ms[k + 2].to_square
                if y != t and b.color_at(y) == foe and y in b.attacks(t) and len(b.attackers(foe, y)) == 1 and b.piece_type_at(y) != K and x.piece_at(y) == bs[k + 2].piece_at(y):
                    return "guard", f"{san[k]} takes {_the(b, t)}, the only guard of {_the(b, y)}", k
        if k + 2 < len(ms) and (cap or x.is_check()) and ms[k + 1].to_square == t:
            d, y = ms[k + 1].from_square, ms[k + 2].to_square
            if y != t and bs[k + 2].is_capture(ms[k + 2]) and x.piece_type_at(d) != K and x.color_at(y) == foe and y in x.attacks(d) and len(x.attackers(foe, y)) == 1 and y not in bs[k + 2].attacks(t):
                return "overload", f"{_the(x, d)} guards {sn(t)} and {_the(x, y)}; after {san[k]} it cannot do both", k
        # a piece without a way back is attacked
        for s in got:
            if x.color_at(s) == foe and W[x.piece_type_at(s)] >= 3 and x.piece_type_at(s) != K and s in x.attacks(t) and s not in b.attacks(m.from_square) and not cap and not safe_squares(x, s):
                return "trapped", f"{san[k]} attacks {_the(x, s)}, which has no safe square to go to", k
        if cap and k == 0 and see_square(b, t, who) >= 1 and b.piece_type_at(t):
            if moved and moved.to_square == t and before and before.piece_at(t) and W[before.piece_type_at(t)] >= W[b.piece_type_at(t)]:
                continue                                       # one half of a trade
            v = _the(b, t)
            by = _the(b, m.from_square)
            if moved and moved.to_square == t and b.piece_type_at(t) != P:
                return "enprise", f"{v} went to a square where {by} can take it" + ("" if b.attackers(foe, t) else ", and nothing protects it there"), k
            if moved and before and before.piece_at(t) == b.piece_at(t) and t in before.attacks(moved.from_square) and t not in b.attacks(moved.to_square) and not see_square(before, t, who) >= 1:
                return "guardleft", f"{_the(before, moved.from_square)} protected {v}; without it {by} can take", k
            if not b.attackers(foe, t):
                return "loose", f"nothing protects {v}, and {by} attacks it", k
            a, d = len(b.attackers(who, t)), len(b.attackers(foe, t))
            if W[b.piece_type_at(m.from_square)] < W[b.piece_type_at(t)]:
                return "count", f"{v} is protected, but {by} is worth less: the trade costs material", k
            if a > d:
                return "count", f"{v} is attacked {['', 'once', 'twice'][a] if a < 3 else f'{a} times'} and protected {['', 'once', 'twice'][d] if d < 3 else f'{d} times'}", k
    if sum(bs[i + 1].is_check() for i in range(0, min(8, len(ms)), 2)) >= 3 and bs[0].queens & bs[0].occupied_co[who]:
        n = [san[i] for i in range(0, min(8, len(ms)), 2) if bs[i + 1].is_check()]
        return "hunt", f"one check follows the other ({', '.join(n[:3])})", 0
    return ()


def _square_rule(b: chess.Board, p: int, c: bool) -> bool:
    """The enemy king is outside the square of the free passed pawn p of colour c, with the turn as on the board."""
    q = chess.square(chess.square_file(p), 7 if c else 0)
    n = min(5, 8 - rk(p, c))
    return chess.square_distance(b.king(not c), q) - (b.turn != c) > n and not (chess.SquareSet.between(p, q) & b.occupied)


def _ending(q: dict, a: chess.Board, best: chess.Move, us: bool) -> tuple:
    b = chess.Board(q["fen"])
    x = b.copy(stack=False)
    x.push(best)
    pure = lambda z: z.occupied == z.pawns | z.kings                       # noqa: E731
    m = chess.Move.from_uci(q["uci"])
    if not pure(b):
        ref = _ref(q)
        y = a.copy(stack=False)
        if len(ref) > 1 and b.is_capture(m):
            y.push_uci(ref[1])
        if b.is_capture(m) and (pure(a) or pure(y) and ref[1][2:4] == q["uci"][2:4]) and not pure(x):
            return "tradepawn", f"after {q['san']}" + ("" if pure(a) else f" {a.san(chess.Move.from_uci(ref[1]))}") + " only kings and pawns are left, and that ending is worse than the one before", 0
        return ()
    for p in a.pieces(P, not us):
        if passed(a, p, not us) and _square_rule(a, p, not us) and x.piece_at(p) and not _square_rule(x, p, not us):
            return "square", f"the king can no longer catch the pawn on {sn(p)}; after {b.san(best)} it still could", 0
    for p in b.pieces(P, us):
        if x.piece_at(p) and a.piece_at(p) and passed(b, p, us) and _square_rule(x, p, us) and not _square_rule(a, p, us):
            return "square", f"after {b.san(best)} the enemy king could not catch the pawn on {sn(p)}; now it can", 0
    opp = lambda z: (chess.square_file(z.king(True)) == chess.square_file(z.king(False)) and chess.square_distance(z.king(True), z.king(False)) == 2
                     or chess.square_rank(z.king(True)) == chess.square_rank(z.king(False)) and chess.square_distance(z.king(True), z.king(False)) == 2)      # noqa: E731
    if b.piece_type_at(best.from_square) == K and opp(x) and not opp(a):
        return "opposition", f"{b.san(best)} puts the kings on {sn(x.king(True))} and {sn(x.king(False))} with one square between them and the other side to move", 0
    if opp(a) and b.piece_type_at(m.from_square) == K and not opp(x):
        return ()
    return ()


def _ref(q: dict) -> list:
    r = next((x for x in q.get("lines", []) if x["kind"] == "refutation"), None)
    if not r:
        return []
    u = [m["uci"] for m in r["moves"]]
    return u if u and u[0] == q["uci"] and r["start"] == q["fen"] else [q["uci"]] + u


def _best(q: dict) -> list:
    r = next((x for x in q.get("lines", []) if x["kind"] == "best"), None)
    if r and r["start"] == q["fen"]:
        return [m["uci"] for m in r["moves"]]
    a = (q.get("alternatives") or [{}])[0]
    return [m["uci"] for m in a.get("moves") or []] or [a["uci"]] if a.get("uci") else []


def _two_for_rook(q: dict, ref: list, us: bool) -> tuple:
    bs, _ = _boards(q["fen"], ref[:5])
    if len(bs) < 5:
        return ()
    a, z = bs[0], bs[-1]
    n = lambda x, c, *t: sum(len(x.pieces(y, c)) for y in t)                # noqa: E731
    lost, won = n(a, us, N, B) - n(z, us, N, B), n(a, not us, N, B) - n(z, not us, N, B)
    if (lost, won, n(a, us, R) - n(z, us, R), n(a, not us, R) - n(z, not us, R)) == (2, 0, 0, 1) and n(a, us, Q) - n(z, us, Q) == n(a, not us, Q) - n(z, not us, Q):
        p = n(a, not us, P) - n(z, not us, P) - n(a, us, P) + n(z, us, P)
        return "tworook", f"two minor pieces go for a rook{' and a pawn' if p == 1 else f' and {p} pawns' if p > 1 else ''}", 0
    return ()


def find(q: dict) -> dict | None:
    """{key, name, text, learn, how: allowed | missed} for one mistake."""
    b, us = chess.Board(q["fen"]), q["color"] == "w"
    m, ref, best = chess.Move.from_uci(q["uci"]), _ref(q), _best(q)
    if not best:
        return None
    a, bm = b.copy(stack=False), chess.Move.from_uci(best[0])
    a.push(m)
    if a.is_game_over() or bm not in b.legal_moves:
        return None
    got = []
    z = _ending(q, a, bm, us)
    if z:
        got.append(("allowed", z))
    z = _two_for_rook(q, ref, us)
    if z:
        got.append(("allowed", z))
    miss = detect(q["fen"], best, us)
    if miss and miss[0] not in ("net", "backrank", "promote", "hunt") and outcome(q["fen"], best[:11], us).net - max(0, outcome(q["fen"], ref[:11], us).net) < 1:
        miss = ()
    allow = detect(a.fen(), ref[1:], not us, m, b) if len(ref) > 1 else ()
    if allow and allow[0] not in ("net", "backrank", "promote", "hunt"):           # the better move must not lose the same
        x = b.copy(stack=False)
        x.push(bm)
        if outcome(a.fen(), ref[1:11], not us).net - max(0, outcome(x.fen(), best[1:11], not us).net) < 1:
            allow = ()
    main = (q.get("main_reason") or {}).get("main")              # what the numbers say (cu/main_reason.py), else what the comment says
    says = "misses" in (q.get("short") or "") or "missed" in (q.get("short") or "")
    first = [("missed", miss), ("allowed", allow)] if says and main != "answer" or main == "missed" else [("allowed", allow), ("missed", miss)]
    got += [z for z in first if z[1]]
    if len(ref) > 1:                                           # the moved piece stood in a line (…Nxd5?? Bxd8); same rule as patterns.js
        r = chess.Move.from_uci(ref[1])
        if r in a.legal_moves and a.is_capture(r) and a.piece_type_at(r.from_square) in (B, R, Q) and r.to_square != m.to_square \
                and a.piece_type_at(r.to_square) and W[a.piece_type_at(r.to_square)] > W[b.piece_type_at(m.from_square)] and m.from_square in chess.SquareSet(chess.between(r.from_square, r.to_square)) \
                and (W[a.piece_type_at(r.to_square)] > W[a.piece_type_at(r.from_square)] or not a.is_attacked_by(us, r.to_square)):       # not when it is simply taken back
            got.insert(0, ("allowed", ("pinmove", f"the {PN[b.piece_type_at(m.from_square)]} on {sn(m.from_square)} stood between the {PN[a.piece_type_at(r.from_square)]} on {sn(r.from_square)} and {_the(b, r.to_square)}; after {q['san']}, {a.san(r)} takes it", 0)))
    if not got and b.piece_type_at(bm.from_square) == P and b.is_capture(bm) and len(ref) > 1 and b.piece_type_at(bm.to_square) == P:
        r = chess.Move.from_uci(ref[1])
        if a.is_capture(r) and a.piece_type_at(r.from_square) == P and r.from_square == bm.to_square:
            got.append(("missed", ("tension", f"the pawns on {sn(bm.from_square)} and {sn(bm.to_square)} could take each other; {q['san']} leaves the choice to the other side, which takes first", 0)))
    if not got and len(ref) > 2:
        r = chess.Move.from_uci(ref[1])
        if r in a.legal_moves and not a.is_capture(r):
            y = a.copy(stack=False)
            y.push(r)
            hit = [s for s in y.attacks(r.to_square) if y.color_at(s) == us and y.piece_type_at(s) not in (P, K) and s not in a.attacks(r.from_square) and W[y.piece_type_at(s)] > W[y.piece_type_at(r.to_square)]]
            if hit and chess.Move.from_uci(ref[2]).from_square == hit[0] and hit[0] == m.to_square:
                got.append(("allowed", ("tempo", f"{a.san(r)} attacks {_the(y, hit[0])}, which has only just come there and has to move again", 0)))
    if not got:
        return _quiet(q)
    how, (key, text, at) = got[0]
    sh = q.get("short") or ""
    if key in ("tworook", "backrank", "guardleft") or key == "tempo" and "it attacks the" in sh or key == "tension" and "had to be taken" in sh:
        text = ""                                              # the comment on the move says it already
    if text and at and key not in ("net", "backrank"):         # not at once: say when
        text = f"{'after ' + b.san(bm) if how == 'missed' else 'later in the line'}, {text}"
    return _made(key, how, text)


def _made(key: str, how: str, text: str) -> dict:
    name, learn = NAMES[key]
    if text and not re.match(r"[a-h](?:[1-8]|x)", text):         # a pawn move keeps its small letter
        text = text[0].upper() + text[1:]
    return dict(key=key, name=name, how=how, text=text + "." if text else "", learn=learn)


# mistakes without a trick: the name follows from the reason that was found and checked for the move
QUIET = [("order", r"too early|first, and \S+ can (?:follow|wait)|had its moment"), ("castle", r"can no longer castle|it allows O-O"), ("ending", r"pawn ending"),
         ("entry", r"keeps the (?:knight|bishop|rook|queen) out of"), ("protect", r"(?:better|first)[^;]*: (?:defends|protects)|better: the \w+ has to leave"),
         ("weakpawn", r"which no pawn protects|loose pawn|isolated pawn|doubled pawn|weak pawn"), ("file", r"opens the [a-h]-file"), ("lever", r"pawn lever|pawn break"),
         ("develop", r"develops|occupies the centre|fights for the centre"), ("guardleft", r"takes away the (?:pawn )?guard|no longer guards|stops guarding"), ("trapped", r"\btraps\b"), ("pin", r"\bpins\b"),
         ("further", r"it loses (?:a|an|the|two|far) [^;.]*: .*after|misses \S+, which wins"), ("passer", r"passed pawn"), ("chase", r"allows \S+?,? (?:\(it |which )attacks the|\d\.\S+ attacks the"),
         ("gain", r"better: (?:attacks|threatens)|better[^;]*; after"), ("active", r"does less than|better square \(worth|more active|safe squares?\b")]


def _quiet(q: dict) -> dict | None:
    sh = q.get("short") or ""
    for key, p in QUIET:
        if re.search(p, sh) and not (key == "develop" and chess.Board(q["fen"]).fullmove_number > 14):
            return _made(key, "allowed", "")
    return None


def _true(q: dict, z: dict) -> bool:
    """A reason that was taken back (cu/reasons.honest) takes its pattern with it."""
    sh = q.get("short") or ""
    return not (z["how"] == "missed" and (": it trades " in sh or "holds the draw" in sh and z["key"] in ("loose", "count", "pin", "further")))


def apply(g: dict, views: list) -> None:
    """q["pattern"] for every marked move; the advice only the first time that a pattern comes."""
    told = set()
    for i, q in enumerate(g["plies"]):
        q.pop("pattern", None)
        if q.get("cls") not in BAD:
            continue
        z = find(q)
        if not z or not _true(q, z):
            continue
        if z["key"] in told:
            z["learn"] = ""
        told.add(z["key"])
        q["pattern"] = z
        for v in views:
            for m in v["moments"]:
                if m.get("idx") == i:
                    m["pattern"] = z
