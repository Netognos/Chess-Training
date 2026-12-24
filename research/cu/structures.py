"""Pawn structures and the plans that go with them.

    st = analyse(board)            # named structures, generic features and plan items per colour

Named structures and their plans come from knowledge/structures/structures.yaml. The generic rules (majorities,
chain bases, weak pawns, passed pawns, open files, outposts, king shelter, available levers) are computed from the
pawns alone, so they also cover positions that have no name. Nothing here uses an engine: callers decide whether a
move that fits a plan is also good (cu/briefing.py tests them). Which plan a move serves: lab/structures.py.
"""
from __future__ import annotations

import functools
import os
import re

import chess
import yaml

from .basics import SIDE

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "knowledge", "structures"))
QUEENSIDE, KINGSIDE = range(0, 4), range(4, 8)          # a-d and e-h for majorities
@functools.lru_cache(maxsize=1)
def load() -> dict:
    data = yaml.safe_load(open(os.path.join(ROOT, "structures.yaml")))
    named = [d for d in data if isinstance(d, dict) and "id" in d]
    generic = next((d["generic"] for d in data if isinstance(d, dict) and "generic" in d), None)
    if generic is None:     # the generic block is a top-level mapping key after the list in the YAML file
        raise ValueError("structures.yaml: generic block missing")
    return dict(named=named, generic=generic)


# ------------------------------------------------------------------------------------------------ helpers
def rel_rank(sq: int, color: chess.Color) -> int:
    """0..7 from the colour's own side."""
    r = chess.square_rank(sq)
    return r if color == chess.WHITE else 7 - r


def ahead(color: chess.Color, r1: int, r2: int) -> bool:
    """Is rank r2 in front of rank r1 for this colour?"""
    return r2 > r1 if color == chess.WHITE else r2 < r1


def pawns(b: chess.Board, color: chess.Color) -> list[int]:
    return list(b.pieces(chess.PAWN, color))


def files_of(b: chess.Board, color: chess.Color) -> dict[int, list[int]]:
    d: dict[int, list[int]] = {}
    for sq in pawns(b, color):
        d.setdefault(chess.square_file(sq), []).append(sq)
    return d


def name(sq: int) -> str:
    return chess.square_name(sq)


# ------------------------------------------------------------------------------------------------ named structures
def _match_side(squares: set[str], files: set[int], pat: dict) -> bool:
    for need in pat.get("has", []):
        if not any(alt in squares for alt in str(need).split("|")):
            return False
    for f in pat.get("lacks", []):
        if chess.FILE_NAMES.index(f) in files:
            return False
    for s in pat.get("not", []):
        if s in squares:
            return False
    for f in pat.get("single", []):        # exactly one pawn on the file (an isolated pawn is not a doubled pair)
        if sum(1 for q in squares if q[0] == f) != 1:
            return False
    return True


def _view(b: chess.Board, color: chess.Color) -> tuple[set[str], set[int]]:
    ps = pawns(b, color)
    return {name(s) for s in ps}, {chess.square_file(s) for s in ps}


def _mirror_text(s: str) -> str:
    """Plan text written for White, rewritten for Black: squares mirrored, White/Black swapped, '...' dropped."""
    s = re.sub(r"(?<![0-9])([a-h])([1-8])(?![0-9a-z])", lambda m: m.group(1) + str(9 - int(m.group(2))), s)
    s = s.replace("White", "\0").replace("Black", "White").replace("\0", "Black")
    s = s.replace("white", "\0").replace("black", "white").replace("\0", "black")
    s = re.sub(r"\bdark(?=-|\b)", "\0", s)                      # the colours of the squares change too
    s = re.sub(r"\blight(?=-|\b)", "dark", s).replace("\0", "light")
    return s.replace("...", "")


def _translate(item: dict, mirrored: bool) -> dict:
    out = dict(item)
    if mirrored and "text" in out:
        out["text"] = _mirror_text(out["text"])
    if mirrored:
        for k in ("to",):
            if k in out:
                out[k] = name(chess.square_mirror(chess.parse_square(out[k])))
        for k in ("via", "squares"):
            if k in out:
                out[k] = [name(chess.square_mirror(chess.parse_square(s))) for s in out[k]]
    return out


def _pawns_exist(b: chess.Board, col: chess.Color, item: dict) -> bool:
    from .explain import _feasible
    if not _feasible(item.get("text", ""), b) or not _men_exist(b, col, item.get("text", "")):
        return False
    return _pawns_exist0(b, col, item)


def _men_exist(b: chess.Board, col: chess.Color, t: str) -> bool:
    """The pieces and pawn moves a plan speaks of are there: no 'knight on e5' without a knight, no 'attack with g4' without a g-pawn."""
    for w, pt in (("knight", chess.KNIGHT), ("bishop", chess.BISHOP), ("rook", chess.ROOK), ("queen", chess.QUEEN)):
        for m in re.finditer(rf"\b{w}s?\b", t):
            theirs = re.search(r"\b(against|trade off|chase|enemy|opposing|opponent's|White's|Black's)\b[^,;]*$", t[:m.start()])
            if not b.pieces(pt, not col if theirs else col):
                return False
    for m in re.finditer(r"(?:^|\bwith |\bor |\band |, )(?:[a-h][1-8]-)?([a-h])([1-8])\b(?!-)", t):
        f, r = "abcdefgh".index(m[1]), int(m[2]) - 1
        if re.search(r"\b(on|at|against|of|to|in|over|via|square|squares|hole)\s+(?:the\s+)?(?:[a-h][1-8](?:,| and| or)\s*)*$", t[:m.start()] + m[0][:-2]):
            continue                                           # a square, not a pawn move
        s = chess.square(f, r)
        mine = [p for p in b.pieces(chess.PAWN, col) if chess.square_file(p) == f and (chess.square_rank(p) < r if col else chess.square_rank(p) > r)]
        if not mine or b.color_at(s) == (not col):
            return False
    return True


def _pawns_exist0(b: chess.Board, col: chess.Color, item: dict) -> bool:
    """A break plan needs the pawns it moves: every file in `via` and the `to` file must hold a pawn of `col`.
    A minority attack needs a minority: fewer queenside pawns than the opponent."""
    if "minority attack" in item.get("text", "") and item.get("kind") == "break":
        qs = lambda c: sum(1 for q in b.pieces(chess.PAWN, c) if chess.square_file(q) <= 2)
        if qs(col) >= qs(not col):
            return False
    if item.get("kind") != "break":
        return True
    files = {chess.square_file(chess.parse_square(q)) for q in list(item.get("via", [])) + ([item["to"]] if item.get("to") else [])}
    have = {chess.square_file(q) for q in b.pieces(chess.PAWN, col)}
    return files <= have


def named_structures(b: chess.Board) -> list[dict]:
    """Every named structure on the board, from both colours' point of view."""
    found = []
    for mirrored in (False, True):
        bb = b.mirror() if mirrored else b
        wv, bv = _view(bb, chess.WHITE), _view(bb, chess.BLACK)
        for s in load()["named"]:
            m = s["match"]
            if s.get("owner") == "white" and mirrored:
                continue                  # a system named for White's set-up is not given to Black's mirror image
            if _match_side(*wv, m.get("white", {})) and _match_side(*bv, m.get("black", {})):
                owner = chess.BLACK if mirrored else chess.WHITE          # the colour playing the canonical "white" role
                plans = {owner: [dict(_translate(p, mirrored), source=s["id"]) for p in s["plans"]["white"]
                                 if _pawns_exist(b, owner, _translate(p, mirrored))],
                         not owner: [dict(_translate(p, mirrored), source=s["id"]) for p in s["plans"]["black"]
                                     if _pawns_exist(b, not owner, _translate(p, mirrored))]}
                found.append(dict(id=s["id"], name=_mirror_text(s["name"]) if mirrored else s["name"], owner=SIDE[owner], summary=s["summary"],
                                  suppresses=s.get("suppresses", []),
                                  endgame=s["plans"].get("endgame"), plans=plans, sources=s.get("sources", [])))
    # a symmetric structure matches from both sides; keep one
    # the more specific structure wins; "id@Black" only suppresses that structure when Black owns it
    gone = {x for f in found for x in f["suppresses"]}
    found = [f for f in found if f["id"] not in gone and f"{f['id']}@{f['owner']}" not in gone]
    seen, uniq = set(), []
    for f in found:
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    return uniq


# ------------------------------------------------------------------------------------------------ generic features
def weak_pawns(b: chess.Board, color: chess.Color) -> dict:
    own = files_of(b, color)
    isolated, backward, doubled = [], [], []
    for f, sqs in own.items():
        if len(sqs) > 1:
            doubled += sqs
        for sq in sqs:
            if f - 1 not in own and f + 1 not in own:
                isolated.append(sq)
                continue
            r = chess.square_rank(sq)
            support = [p for ff in (f - 1, f + 1) for p in own.get(ff, [])
                       if not ahead(color, r, chess.square_rank(p))]          # level or behind can still support
            stop = sq + (8 if color == chess.WHITE else -8)
            if not support and 0 <= stop < 64 and b.attackers_mask(not color, stop) & b.pieces_mask(chess.PAWN, not color):
                if not any(chess.square_file(p) == f and ahead(color, r, chess.square_rank(p)) for p in pawns(b, not color)):
                    backward.append(sq)                                          # only counts on a half-open file
    return dict(isolated=isolated, backward=backward, doubled=sorted(set(doubled)))


def passed_pawns(b: chess.Board, color: chess.Color) -> list[dict]:
    out = []
    for sq in pawns(b, color):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        blockers = [p for p in pawns(b, not color) if abs(chess.square_file(p) - f) <= 1 and ahead(color, r, chess.square_rank(p))]
        if not blockers:
            protected = any(sq in chess.SquareSet(chess.BB_PAWN_ATTACKS[color][p]) for p in pawns(b, color))
            stop = sq + (8 if color == chess.WHITE else -8)
            out.append(dict(square=sq, protected=protected, rank=rel_rank(sq, color) + 1,
                            stop=stop if 0 <= stop < 64 else None))
    return out


def wing_of(sq: int) -> str:
    return "queenside" if chess.square_file(sq) <= 3 else "kingside"


def majorities(b: chess.Board, color: chess.Color) -> list[dict]:
    """Groups of pawns that can make a passed pawn by themselves: more of them than there are enemy pawns that can stop or take them.
    An enemy pawn on the file next to the group counts too: against e-f-g-h a white d-pawn helps f, g and h, so 4 against 3 is really
    4 against 4. Doubled pawns count once, and an enemy pawn that has already been passed does not count."""
    own, out = sorted(files_of(b, color)), []
    groups = []
    for f in own:
        if groups and f - groups[-1][-1] <= 2:                 # one empty file in between: they still work together
            groups[-1].append(f)
        else:
            groups.append([f])
    parts = []
    for g in groups:                                           # a chain over the whole board: each wing by itself
        parts += [g] if g[-1] - g[0] <= 3 else [[f for f in g if f in QUEENSIDE], [f for f in g if f in KINGSIDE]]
    mine, foes = files_of(b, color), pawns(b, not color)
    for g in parts:
        if len(g) < 2:
            continue
        ps = [p for f in g for p in mine[f]]
        stop = [e for e in foes if g[0] - 1 <= chess.square_file(e) <= g[-1] + 1
                and any(abs(chess.square_file(e) - chess.square_file(p)) <= 1 and ahead(color, chess.square_rank(p), chess.square_rank(e)) for p in ps)]
        if len(g) <= len(stop):
            continue
        # the candidate: no enemy pawn in front of it; with as few enemy pawns beside its way as possible, then the most advanced one
        free = [p for p in ps if not any(chess.square_file(e) == chess.square_file(p) and ahead(color, chess.square_rank(p), chess.square_rank(e)) for e in foes)]
        free.sort(key=lambda p: (-rel_rank(p, color), sum(abs(chess.square_file(e) - chess.square_file(p)) == 1 for e in stop)))
        mid = sum(g) / len(g)
        out.append(dict(wing="queenside" if mid < 3 else "kingside" if mid > 4 else "centre", own=len(ps), opp=len(stop), candidate=free[0] if free else None, files=(g[0], g[-1])))
    return out


def held(b: chess.Board, color: chess.Color) -> dict | None:
    """A wing with more pawns that is no real majority, because an enemy pawn beside it helps: {wing, own, opp, by}."""
    real = {m["wing"] for m in majorities(b, color)}
    for wing, rng in (("queenside", QUEENSIDE), ("kingside", KINGSIDE)):
        x, y = ([p for p in pawns(b, c) if chess.square_file(p) in rng] for c in (color, not color))
        by = [e for e in pawns(b, not color) if chess.square_file(e) == (4 if rng is QUEENSIDE else 3)]
        if any(p["square"] in x for p in passed_pawns(b, color)):
            continue
        if wing not in real and len(x) > len(y) >= 1 and by and len({chess.square_file(p) for p in x}) > len(y):
            return dict(wing=wing, own=len(x), opp=len(y), by=by[0])
    return None


def chains(b: chess.Board, color: chess.Color) -> list[dict]:
    """Locked pawn chains: two or more pawns defending each other diagonally whose head is blocked by an enemy pawn."""
    own = set(pawns(b, color))
    defended_by = {sq: [p for p in own if sq in chess.SquareSet(chess.BB_PAWN_ATTACKS[color][p])] for sq in own}
    out, used = [], set()
    for head in sorted(own, key=lambda s: -rel_rank(s, color)):
        if head in used:
            continue
        stop = head + (8 if color == chess.WHITE else -8)
        if not (0 <= stop < 64) or b.piece_type_at(stop) != chess.PAWN or b.color_at(stop) == color:
            continue
        members, cur = [head], head
        while defended_by.get(cur):
            nxt = sorted(defended_by[cur], key=lambda s: rel_rank(s, color))[0]
            if nxt in members or (rel_rank(nxt, color) < 3 and len(members) >= 2):
                break                                      # supporting pawns near home are not the base
            cur = nxt
            members.append(cur)
        if len(members) >= 2:
            used.update(members)
            base = members[-1]
            points = "kingside" if chess.square_file(head) > chess.square_file(base) else "queenside"
            out.append(dict(head=head, base=base, members=members, points=points))
    return out


def files(b: chess.Board, color: chess.Color) -> dict:
    own, opp = files_of(b, color), files_of(b, not color)
    open_ = [chess.FILE_NAMES[f] for f in range(8) if f not in own and f not in opp]
    half = [chess.FILE_NAMES[f] for f in range(8) if f not in own and f in opp]
    return dict(open=open_, half_open=half)


def outposts(b: chess.Board, color: chess.Color) -> list[int]:
    out = []
    opp = pawns(b, not color)
    for sq in chess.SQUARES:
        f, rr = chess.square_file(sq), rel_rank(sq, color)
        if rr not in (3, 4, 5) or f in (0, 7) or b.piece_type_at(sq) == chess.PAWN:
            continue
        r = chess.square_rank(sq)
        if any(abs(chess.square_file(p) - f) == 1 and ahead(color, r, chess.square_rank(p)) for p in opp):
            continue                                       # an enemy pawn can still come to attack it
        if b.attackers_mask(color, sq) & b.pieces_mask(chess.PAWN, color):
            out.append(sq)
    return out


def king_shelter(b: chess.Board, color: chess.Color) -> dict | None:
    k = b.king(color)
    if k is None or rel_rank(k, color) > 1:
        return None
    kf = chess.square_file(k)
    if kf in (3, 4):
        return None                                        # king in the centre: shelter rule does not apply
    own = files_of(b, color)
    holes = []
    for f in range(max(0, kf - 1), min(7, kf + 1) + 1):
        ps = own.get(f, [])
        if not ps or min(rel_rank(p, color) for p in ps) > 2:
            holes.append(chess.FILE_NAMES[f] + "-file")
        elif len(ps) > 1:
            holes.append(chess.FILE_NAMES[f] + "-file (doubled)")
    wing = "kingside" if kf >= 4 else "queenside"
    return dict(wing=wing, holes=holes) if holes else None


def levers(b: chess.Board, color: chess.Color) -> list[dict]:
    """Pawn moves available now (ignoring checks) that would attack an enemy pawn."""
    out = []
    occ = b.occupied
    step = 8 if color == chess.WHITE else -8
    for sq in pawns(b, color):
        targets = []
        one = sq + step
        if 0 <= one < 64 and not (occ & chess.BB_SQUARES[one]):
            targets.append(one)
            two = one + step
            if rel_rank(sq, color) == 1 and 0 <= two < 64 and not (occ & chess.BB_SQUARES[two]):
                targets.append(two)
        for t in targets:
            hit = [p for p in chess.SquareSet(chess.BB_PAWN_ATTACKS[color][t]) if b.piece_type_at(p) == chess.PAWN and b.color_at(p) != color]
            if hit:
                out.append(dict(frm=sq, to=t, attacks=hit))
    return out


def features(b: chess.Board, color: chess.Color) -> dict:
    return dict(weak=weak_pawns(b, color), passed=passed_pawns(b, color), majorities=majorities(b, color),
                chains=chains(b, color), files=files(b, color), outposts=outposts(b, color),
                shelter=king_shelter(b, color), levers=levers(b, color))


# ------------------------------------------------------------------------------------------------ plans
def simplified(b: chess.Board) -> bool:
    """Majorities and passed pawns matter most once queens are off or most pieces are traded."""
    vals = {chess.QUEEN: 9, chess.ROOK: 5, chess.BISHOP: 3, chess.KNIGHT: 3}
    mat = sum(v * len(b.pieces(pt, c)) for pt, v in vals.items() for c in (chess.WHITE, chess.BLACK))
    return mat <= 40 or not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))


def _generic_plans(b: chess.Board, color: chess.Color, me: dict, opp: dict) -> list[dict]:
    g = load()["generic"]
    P = []
    endgameish = simplified(b)
    for m in (me["majorities"] if endgameish else []):
        if m["opp"] == 0:
            continue
        c = m["candidate"]
        to = [name(c + (8 if color else -8) * k) for k in (1, 2) if c is not None and 0 <= c + (8 if color else -8) * k < 64]
        P.append(dict(kind="majority", wing=m["wing"], to=to[0] if to else None, via=to[1:],
                      squares=[name(c)] if c is not None else [], source="generic:majority",
                      text=f"{m['wing']} majority ({m['own']} against {m['opp']}): " + g["majority"]
                      + (f" Candidate pawn: {name(c)}." if c is not None else "")))
    for m in (opp["majorities"] if endgameish else []):
        if m["opp"] == 0:
            continue
        lev = [lv for lv in me["levers"] if chess.square_file(lv["to"]) in (QUEENSIDE if m["wing"] == "queenside" else KINGSIDE)]
        P.append(dict(kind="against-majority", wing=m["wing"], to=name(lev[0]["to"]) if lev else None,
                      squares=[name(m["candidate"])] if m["candidate"] is not None else [], source="generic:against-majority",
                      text=f"the opponent has a {m['wing']} majority: " + g["against-majority"]))
    for ch in opp["chains"]:
        hits = [lv for lv in me["levers"] if ch["base"] in lv["attacks"]]
        P.append(dict(kind="break", to=name(hits[0]["to"]) if hits else None, squares=[name(ch["base"])],
                      source="generic:chain-base",
                      text=f"the opponent's chain {'-'.join(name(s) for s in reversed(ch['members']))}: " + g["chain-base"]
                      + f" Base: {name(ch['base'])}."))
    for lv in me["levers"]:
        P.append(dict(kind="break", to=name(lv["to"]), source="generic:lever",
                      text=f"pawn lever {name(lv['frm'])}-{name(lv['to'])} against "
                           f"{', '.join(name(s) for s in lv['attacks'])}: a pawn break opens lines; play it when the "
                           f"pieces are ready for the lines it opens"))
    for ch in me["chains"]:
        P.append(dict(kind="attack", wing=ch["points"], source="generic:chain-points",
                      text=f"own chain points to the {ch['points']}: " + g["chain-points"]))
    for pp in me["passed"]:
        P.append(dict(kind="passed", squares=[name(pp["square"])], source="generic:passed-pawn",
                      text=f"passed pawn on {name(pp['square'])}" + (" (protected)" if pp["protected"] else "") + ": " + g["passed-pawn"]))
    for pp in opp["passed"]:
        if pp["stop"] is not None:
            P.append(dict(kind="blockade", squares=[name(pp["stop"])], source="generic:blockade",
                          text=f"enemy passed pawn on {name(pp['square'])}: " + g["blockade"]))
    weak = opp["weak"]
    tg = sorted(set(weak["isolated"]) | set(weak["backward"]) | set(weak["doubled"]))
    if tg:
        kinds = []
        for k in ("isolated", "backward", "doubled"):
            if weak[k]:
                kinds.append(f"{k} {', '.join(name(s) for s in weak[k])}")
        P.append(dict(kind="target", squares=[name(s) for s in tg], source="generic:weak-pawn",
                      text="enemy pawn weaknesses (" + "; ".join(kinds) + "): " + g["weak-pawn"]))
    fl = me["files"]
    heavy = bool(b.pieces(chess.ROOK, color) or b.pieces(chess.QUEEN, color))
    minor = bool(b.pieces(chess.KNIGHT, color) or b.pieces(chess.BISHOP, color))
    if not heavy:
        fl = dict(open=[], half_open=[])
    if fl["open"]:
        P.append(dict(kind="file", files=fl["open"], source="generic:open-file",
                      text=f"open {'files' if len(fl['open']) > 1 else 'file'} {', '.join(fl['open'])}: " + g["open-file"]))
    if fl["half_open"]:
        P.append(dict(kind="file", files=fl["half_open"], source="generic:half-open-file",
                      text=f"half-open {'files' if len(fl['half_open']) > 1 else 'file'} {', '.join(fl['half_open'])}: "
                           + g["half-open-file"]))
    if me["outposts"] and minor:
        P.append(dict(kind="outpost", squares=[name(s) for s in me["outposts"]], source="generic:outpost",
                      text=f"{'outposts' if len(me['outposts']) > 1 else 'outpost'} {', '.join(name(s) for s in me['outposts'])}: "
                           + g["outpost"]))
    if opp["shelter"] and (heavy or minor):
        P.append(dict(kind="attack", wing=opp["shelter"]["wing"], source="generic:king-shelter",
                      text=f"the enemy king's shelter has holes ({', '.join(opp['shelter']['holes'])}): " + g["king-shelter"]))
    if me["shelter"]:
        P.append(dict(kind="defend-king", wing=me["shelter"]["wing"], source="generic:king-shelter",
                      text=f"own king shelter has holes ({', '.join(me['shelter']['holes'])}): " + g["king-shelter"]))
    return P


def _valid_item(b: chess.Board, c: chess.Color, p: dict) -> bool:
    """A template plan must fit this board: an outpost square not holding an own pawn and safe from enemy pawns,
    a break square a pawn of this side can still reach (own pawn behind it on that file, square not blocked by a pawn)."""
    for t in re.findall(r"knight (?:on|to) ([a-h][1-8])", p.get("text") or ""):
        if b.attackers_mask(not c, chess.parse_square(t)) & b.pieces_mask(chess.PAWN, not c):
            return False
    if p["kind"] == "outpost" and p.get("squares"):
        ok = [s for s in p["squares"] if not (b.piece_type_at(chess.parse_square(s)) == chess.PAWN
                                              and b.color_at(chess.parse_square(s)) == c)
              and not (b.attackers_mask(not c, chess.parse_square(s)) & b.pieces_mask(chess.PAWN, not c))]
        if not ok:
            return False
        p["squares"] = ok
    if p["kind"] == "break" and p.get("to"):
        to = chess.parse_square(p["to"])
        if b.piece_type_at(to) == chess.PAWN:
            return False
        f = chess.square_file(to)
        ok = False
        for s in b.pieces(chess.PAWN, c):
            if chess.square_file(s) != f or not ahead(c, chess.square_rank(s), chess.square_rank(to)):
                continue
            dist = abs(chess.square_rank(to) - chess.square_rank(s))
            between = [chess.square(f, r) for r in range(min(chess.square_rank(s), chess.square_rank(to)) + 1,
                                                          max(chess.square_rank(s), chess.square_rank(to)))]
            limit = 3 if p.get("via") else 2              # a staged break (b4 then b5) may start further back
            if dist <= limit and not any(b.piece_type_at(x) == chess.PAWN for x in between):
                ok = True
        if not ok:
            return False
    return True


def analyse(b: chess.Board) -> dict:
    """Named structures, generic features and plan items for both colours."""
    feats = {c: features(b, c) for c in (chess.WHITE, chess.BLACK)}
    named = named_structures(b)
    plans = {}
    for c in (chess.WHITE, chess.BLACK):
        ps = [p for s in named for p in s["plans"][c] if _valid_item(b, c, p)]
        ps += _generic_plans(b, c, feats[c], feats[not c])
        plans[c] = ps
    return dict(named=named, features=feats, plans=plans)
