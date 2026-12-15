"""Pawn structures and the plans that go with them.

    st = analyse(board)            # named structures, generic features and plan items per colour
    m  = move_vs_plans(board, mv)  # which plans a move serves, which opponent levers it stops, how the structure changes

Named structures and their plans come from knowledge/structures/structures.yaml. The generic rules (majorities,
chain bases, weak pawns, passed pawns, open files, outposts, king shelter, available levers) are computed from the
pawns alone, so they also cover positions that have no name. Nothing here uses an engine: callers decide whether a
move that fits a plan is also good (understand.py, bridge.py and game_facts.py combine the two).
"""
from __future__ import annotations

import functools
import os
import re

import chess
import yaml

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "knowledge", "structures"))
QUEENSIDE, KINGSIDE = range(0, 4), range(4, 8)          # a-d and e-h for majorities
WING_FILES = {"queenside": {0, 1, 2}, "kingside": {5, 6, 7}}
SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}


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
    s = re.sub(r"\b([a-h])([1-8])\b", lambda m: m.group(1) + str(9 - int(m.group(2))), s)
    s = s.replace("White", "\0").replace("Black", "White").replace("\0", "Black")
    s = s.replace("white", "\0").replace("black", "white").replace("\0", "black")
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
    if not _feasible(item.get("text", ""), b):
        return False
    return _pawns_exist0(b, col, item)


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
    own, opp = files_of(b, color), files_of(b, not color)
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


def majorities(b: chess.Board, color: chess.Color) -> list[dict]:
    out = []
    own, opp = files_of(b, color), files_of(b, not color)
    for wing, rng in (("queenside", QUEENSIDE), ("kingside", KINGSIDE)):
        n_own = sum(len(own.get(f, [])) for f in rng)
        n_opp = sum(len(opp.get(f, [])) for f in rng)
        if n_own > n_opp and n_opp >= 0 and n_own >= 2:
            # candidate: own pawn on a file with no enemy pawn in front of it, most advanced first
            cands = []
            for f in rng:
                for sq in own.get(f, []):
                    r = chess.square_rank(sq)
                    if not any(chess.square_file(p) == f and ahead(color, r, chess.square_rank(p)) for p in pawns(b, not color)):
                        cands.append(sq)
            cands.sort(key=lambda s: -rel_rank(s, color))
            out.append(dict(wing=wing, own=n_own, opp=n_opp, candidate=cands[0] if cands else None))
    return out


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


def _valid_item(b: chess.Board, c: chess.Color, p: dict, feats: dict) -> bool:
    """A template plan must fit this board: an outpost square not holding an own pawn and safe from enemy pawns,
    a break square a pawn of this side can still reach (own pawn behind it on that file, square not blocked by a pawn)."""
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
        ps = [p for s in named for p in s["plans"][c] if _valid_item(b, c, p, feats[c])]
        ps += _generic_plans(b, c, feats[c], feats[not c])
        plans[c] = ps
    return dict(named=named, features=feats, plans=plans)


# ------------------------------------------------------------------------------------------------ moves against plans
def _attacks_from(b: chess.Board, sq: int) -> set[int]:
    return set(b.attacks(sq))


def _match(b: chess.Board, mv: chess.Move, item: dict) -> str | None:
    """Return a short reason if the move serves this plan item, else None."""
    pt = b.piece_type_at(mv.from_square)
    to, frm = mv.to_square, mv.from_square
    k = item["kind"]
    tsq = {chess.parse_square(s) for s in (item.get("squares") or [])}
    if k in ("break", "majority", "against-majority"):
        if pt != chess.PAWN:
            return None
        if item.get("to") and to == chess.parse_square(item["to"]):
            return "plays the break" if k != "majority" else "advances the majority"
        if any(to == chess.parse_square(v) for v in item.get("via") or []):
            return "prepares the break" if k != "majority" else "advances the majority"
        if k == "majority" and not b.is_capture(mv):
            wing = QUEENSIDE if item["wing"] == "queenside" else KINGSIDE
            if chess.square_file(frm) in wing:
                return "advances the majority"
        return None
    if k == "passed":
        if pt == chess.PAWN and name(frm) in (item.get("squares") or []):
            return "pushes the passed pawn"
        if pt in (chess.ROOK, chess.QUEEN) and tsq:
            p = next(iter(tsq))
            if chess.square_file(to) == chess.square_file(p) and chess.square_file(frm) != chess.square_file(p):
                behind = not ahead(b.turn, chess.square_rank(p), chess.square_rank(to))
                return "puts a heavy piece behind the passed pawn" if behind else "supports the passed pawn from in front"
        return None
    if k in ("outpost", "blockade"):
        if pt not in (chess.PAWN, chess.KING, chess.QUEEN) and to in tsq:
            return "puts a piece on the outpost" if k == "outpost" else "blockades the passed pawn"
        if k == "blockade" and pt == chess.KING and to in tsq:
            return "blockades the passed pawn with the king"
        return None
    if k == "file":
        if pt == chess.ROOK and not b.is_capture(mv) and chess.FILE_NAMES[chess.square_file(to)] in item["files"] \
                and chess.square_file(to) != chess.square_file(frm):
            return f"brings a heavy piece to the {chess.FILE_NAMES[chess.square_file(to)]}-file"
        return None
    if k == "target":
        if not tsq:
            return None
        a = b.copy(stack=False)
        a.push(mv)
        new = {s for s in _attacks_from(a, to) if s in tsq and a.piece_type_at(s) == chess.PAWN and a.color_at(s) != b.turn}
        old = {s for s in _attacks_from(b, frm) if s in tsq} if pt != chess.PAWN else set()
        hit = new - old
        if b.is_capture(mv) and to in tsq:
            if b.move_stack and b.move_stack[-1].to_square == to:
                return None                                # a recapture, not winning a weak pawn
            return f"wins the weak pawn on {name(to)}"
        return f"attacks the weak pawn on {', '.join(name(s) for s in sorted(hit))}" if hit else None
    if k == "attack":
        if pt == chess.PAWN and not b.is_capture(mv) and chess.square_file(frm) in WING_FILES[item["wing"]] \
                and rel_rank(to, b.turn) >= 3:
            return f"advances a pawn on the {item['wing']}"
        return None
    if k == "trade":
        cap = b.piece_type_at(to)
        if cap and cap == pt and pt != chess.PAWN:
            return "trades a piece"
        return None
    return None


def _changes(before: chess.Board, after: chess.Board, us: chess.Color, king_moved: bool = False) -> list[str]:
    out = []
    for c, who in ((us, "own"), (not us, "enemy")):
        wb, wa = weak_pawns(before, c), weak_pawns(after, c)
        fb_d = {chess.square_file(s) for s in wb["doubled"]}
        newd = sorted({chess.square_file(s) for s in wa["doubled"]} - fb_d)
        if newd:
            out.append(f"creates {who} doubled pawns on the {', '.join(chess.FILE_NAMES[f] for f in newd)}-file")
        for k in ("isolated", "backward"):
            new = sorted(set(wa[k]) - set(wb[k]))
            if new:
                out.append(f"creates {who} {k} pawn(s) on {', '.join(name(s) for s in new)}")
        pb = {p["square"] for p in passed_pawns(before, c)}
        pa = {p["square"] for p in passed_pawns(after, c)}
        newp = sorted(pa - pb - {s for s in pa if before.piece_type_at(s) == chess.PAWN and before.color_at(s) == c
                                          and s in {p["square"] for p in passed_pawns(before, c)}})
        if newp:
                out.append(f"gives {who} side a passed pawn on {', '.join(name(s) for s in newp)}")
        sb, sa = king_shelter(before, c), king_shelter(after, c)
        if sa and not king_moved and (not sb or len(sa["holes"]) > len(sb["holes"])):
            out.append(f"weakens the {who} king's shelter ({', '.join(sa['holes'])})")
    fb, fa = files(before, us), files(after, us)
    for k, lab in (("open", "opens"), ("half_open", "half-opens")):
        new = sorted(set(fa[k]) - set(fb[k]) - set(fb["open"]))
        if new:
            out.append(f"{lab} the {', '.join(new)}-file for itself")
    nb = {s["id"] for s in named_structures(before)}
    na = named_structures(after)
    for s in na:
        if s["id"] not in nb:
            out.append(f"turns the position into a {s['name']}")
    return out


def _king_zone(b: chess.Board, color: chess.Color) -> set[int]:
    k = b.king(color)
    return set(chess.SquareSet(chess.BB_KING_ATTACKS[k])) | {k} if k is not None else set()


def _piece_plans(b: chess.Board, a: chess.Board, mv: chess.Move) -> list[tuple[str, str, str]]:
    """Piece plans that do not come from the pawn structure: winning the bishop pair, bringing a piece into the
    attack on the king, planting a piece on an advanced post that no enemy pawn can attack now."""
    us, them = b.turn, not b.turn
    pt = b.piece_type_at(mv.from_square)
    out = []
    if b.piece_type_at(mv.to_square) == chess.BISHOP and len(b.pieces(chess.BISHOP, them)) == 2 \
            and len(a.pieces(chess.BISHOP, us)) == 2 and pt != chess.BISHOP:
        out.append(("wins the bishop pair", "trade", "the bishop pair: two bishops against bishop and knight are "
                    "worth more in an open position"))
    if pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) and not b.is_capture(mv):
        zone = _king_zone(b, them)
        before = len(set(b.attacks(mv.from_square)) & zone)
        after = len(set(a.attacks(mv.to_square)) & zone)
        if after - before >= 2 and ST_shelter_exposed(b, them):
            out.append(("brings a piece into the attack on the king", "attack", "piece attack on the king: more "
                        "pieces aimed at the king zone than the defender can cover"))
    if pt in (chess.KNIGHT, chess.BISHOP) and rel_rank(mv.to_square, us) >= 4 \
            and not (a.attackers_mask(them, mv.to_square) & a.pieces_mask(chess.PAWN, them)) \
            and a.is_attacked_by(us, mv.to_square):
        out.append(("plants a piece on an advanced post", "outpost", "an advanced post: a defended piece deep in "
                    "the opponent's half that no enemy pawn can attack now"))
    return out


def ST_shelter_exposed(b: chess.Board, color: chess.Color) -> bool:
    """The king is castled or on a wing (attack plans make sense) - not in the open centre with queens off."""
    k = b.king(color)
    return k is not None and chess.square_file(k) not in (3, 4) and rel_rank(k, color) <= 1


def move_vs_plans(b: chess.Board, mv: chess.Move) -> dict:
    """How a move relates to the structure: plans it serves, opponent levers it stops, structural changes."""
    us = b.turn
    st = analyse(b)
    serves, seen = [], set()
    for item in st["plans"][us]:
        why = _match(b, mv, item)
        if why and (why, item["source"]) not in seen:
            seen.add((why, item["source"]))
            serves.append(dict(why=why, source=item["source"], plan=item["text"], kind=item["kind"]))
    a = b.copy(stack=False)
    a.push(mv)
    for why, kind, plan in _piece_plans(b, a, mv):
        if (why, "generic:piece") not in seen:
            seen.add((why, "generic:piece"))
            serves.append(dict(why=why, source="generic:piece", plan=plan, kind=kind))
    # opponent's levers: compare with the opponent to move in both positions
    nb = b.copy(stack=False)
    nb.turn = not us
    before = {(lv["frm"], lv["to"]) for lv in levers(nb, not us)}
    after = {(lv["frm"], lv["to"]) for lv in levers(a, not us)}
    stopped = sorted(before - after) if not b.is_capture(mv) else []     # a capture changes structure, it is not prophylaxis
    prevents = [("..." if us == chess.WHITE else "") + name(t) for _, t in stopped]
    is_recapture = bool(b.move_stack) and b.move_stack[-1].to_square == mv.to_square
    pending = b.is_capture(mv) and not is_recapture and bool(a.attackers_mask(not us, mv.to_square))
    changes = [] if pending else _changes(b, a, us, king_moved=b.piece_type_at(mv.from_square) == chess.KING)
    return dict(serves=serves, prevents_levers=prevents, changes=changes, recapture_pending=pending,
                named=[s["name"] for s in st["named"]])


# ------------------------------------------------------------------------------------------------ text
def describe(b: chess.Board, per_side: int = 3) -> str:
    st = analyse(b)
    s = []
    for n in st["named"]:
        s.append(f"{n['name']}: {n['summary']}")
    for c in (chess.WHITE, chess.BLACK):
        items = st["plans"][c]
        named_first = [p for p in items if not p["source"].startswith("generic")] + \
                      [p for p in items if p["source"].startswith("generic")]
        if named_first:
            s.append(f"{SIDE[c]}'s plans: " + "; ".join(p["text"] for p in named_first[:per_side]) + ".")
    return " ".join(s)


def explain_move(b: chess.Board, mv: chess.Move) -> str:
    m = move_vs_plans(b, mv)
    san = b.san(mv)
    s = []
    for x in m["serves"][:2]:
        s.append(f"{san} {x['why']} ({x['plan']}).")
    if m["prevents_levers"]:
        s.append(f"It stops the pawn lever(s) {', '.join(m['prevents_levers'][:2])}.")
    for c in m["changes"][:2]:
        s.append(f"Structurally it {c}.")
    return " ".join(s)


# ------------------------------------------------------------------------------------------------ pawn balance
def islands(b: chess.Board, color: chess.Color) -> list[list[str]]:
    fs = sorted(files_of(b, color))
    out, cur = [], []
    for f in fs:
        if cur and f != cur[-1] + 1:
            out.append(cur)
            cur = []
        cur.append(f)
    if cur:
        out.append(cur)
    return [[chess.FILE_NAMES[f] for f in g] for g in out]


def pawn_profile(b: chess.Board, color: chess.Color) -> dict:
    """Everything about one side's pawns that decides long-term plans."""
    own = files_of(b, color)
    w = weak_pawns(b, color)
    iso_files = {chess.square_file(s) for s in w["isolated"]}
    dbl_files = {chess.square_file(s) for s in w["doubled"]}
    passed = passed_pawns(b, color)
    # a doubled passed pawn counts once: keep the front pawn of each file
    front = {}
    for p in passed:
        f = chess.square_file(p["square"])
        if f not in front or rel_rank(p["square"], color) > rel_rank(front[f]["square"], color):
            front[f] = p
    passed = list(front.values())
    pfiles = {chess.square_file(p["square"]) for p in passed}
    opp_files = set(files_of(b, not color))
    for p in passed:
        f = chess.square_file(p["square"])
        p["connected"] = (f - 1 in pfiles) or (f + 1 in pfiles)
        p["outside"] = bool(opp_files) and min(abs(f - g) for g in opp_files) >= 2 and \
            (f <= 1 or f >= 6 or min(abs(f - g) for g in opp_files) >= 3)
        p["square"] = name(p["square"])
        p["stop"] = name(p["stop"]) if p["stop"] is not None else None
    hanging = [chess.FILE_NAMES[f] + chess.FILE_NAMES[f + 1] for f in range(7)
               if f in own and f + 1 in own and len(own[f]) == 1 and len(own[f + 1]) == 1
               and f - 1 not in own and f + 2 not in own
               and chess.square_rank(own[f][0]) == chess.square_rank(own[f + 1][0])
               and f not in opp_files and f + 1 not in opp_files]
    pass_sq = {name(x["square"]) if isinstance(x["square"], int) else x["square"] for x in passed}
    hanging = [h for h in hanging if not ({f"{h[0]}{r}" for r in range(1, 9)} & pass_sq)]
    maj = majorities(b, color)
    return dict(
        count=len(pawns(b, color)), islands=islands(b, color),
        isolated=[name(s) for s in w["isolated"] if chess.square_file(s) not in dbl_files],
        doubled=[chess.FILE_NAMES[f] for f in sorted(dbl_files - iso_files)],
        doubled_isolated=[chess.FILE_NAMES[f] for f in sorted(dbl_files & iso_files)],
        backward=[name(s) for s in w["backward"]], hanging=hanging, passed=passed,
        candidates=[dict(wing=m["wing"], pawn=name(m["candidate"]) if m["candidate"] is not None else None,
                         own=m["own"], opp=m["opp"]) for m in maj])


def _weakness_score(p: dict) -> float:
    s = 0.5 * max(0, len(p["islands"]) - 1) + 1.0 * len(p["isolated"]) + 0.5 * len(p["doubled"]) \
        + 1.5 * len(p["doubled_isolated"]) + 1.0 * len(p["backward"])
    a = sum(1.0 + 0.5 * x["protected"] + 0.5 * x["outside"] + 0.25 * x["connected"] for x in p["passed"])
    return round(a - s, 2)


def pawn_balance(b: chess.Board) -> dict:
    """Both sides' pawn profiles, the comparison, and the ideas and trade preferences that follow from it.

    Trade preferences are general rules of strategy (who wants simplification and why). They are hypotheses:
    `plan_play.check_trade_ideas` tests each one with the engine.
    """
    P = {c: pawn_profile(b, c) for c in (chess.WHITE, chess.BLACK)}
    sc = {c: _weakness_score(P[c]) for c in P}
    ideas = {chess.WHITE: [], chess.BLACK: []}
    trades = {chess.WHITE: [], chess.BLACK: []}

    def add(c, text, why):
        ideas[c].append(dict(text=text, why=why))

    def want(c, what, wanted, why):
        trades[c].append(dict(what=what, want=wanted, why=why))

    for c in (chess.WHITE, chess.BLACK):
        me, op, S, O = P[c], P[not c], SIDE[c], SIDE[not c]
        # doubled isolated pawns: the clearest long-term weakness
        for f in op["doubled_isolated"]:
            add(c, f"fix and win the doubled isolated {f}-pawns: blockade the square in front, put rooks on the "
                   f"half-open files next to them and attack them with pieces", f"{O} has doubled isolated pawns on the {f}-file")
            want(c, "queens", True, f"every trade brings the endgame closer, where the doubled isolated {f}-pawns are "
                 f"hardest to defend")
        for f in me["doubled_isolated"]:
            add(c, f"stay active: use the half-open files next to the doubled {f}-pawns and play for the initiative "
                   f"before the endgame", f"own doubled isolated pawns on the {f}-file are weak in an endgame")
            want(c, "queens", False, f"the endgame would expose the doubled isolated {f}-pawns")
        # single isolated / backward pawns
        op_passed = {x["square"] for x in op["passed"]}
        for s in [x for x in op["isolated"] + op["backward"] if x not in op_passed]:
            add(c, f"fix the weak pawn on {s} and pile up on it; the square in front of it is an outpost",
                f"{O}'s pawn on {s} cannot be defended by another pawn")
        # passed pawns
        for p in me["passed"]:
            kind = ("protected " if p["protected"] else "") + ("outside " if p["outside"] else "") + \
                   ("connected " if p["connected"] else "")
            add(c, f"push the {kind}passed pawn on {p['square']} when it is safe, with a rook behind it",
                f"{S} has a {kind}passed pawn on {p['square']}")
            opp_best = max((x["rank"] for x in op["passed"]), default=0)
            if (p["protected"] or p["outside"]) and p["rank"] >= opp_best:
                want(c, "minor pieces", True, f"with fewer pieces the {kind.strip()} passed pawn on {p['square']} "
                     f"decides; the opponent's king is tied to it")
                want(c, "queens", True, f"the {kind.strip()} passed pawn on {p['square']} is worth most in an endgame")
        for p in op["passed"]:
            if p["stop"]:
                add(c, f"blockade the passed pawn on {p['square']} on {p['stop']}, ideally with a knight, and keep "
                       f"the blockader", f"{O}'s passed pawn on {p['square']} must be stopped")
            if (p["protected"] or p["outside"]) and p["rank"] >= max((x["rank"] for x in me["passed"]), default=0):
                want(c, "minor pieces", False, f"the opponent's passed pawn on {p['square']} gets stronger with every "
                     f"trade; keep the pieces that can blockade it")
        # majorities: candidate passed pawns
        for m in me["candidates"]:
            if m["pawn"]:
                add(c, f"advance the {m['wing']} majority ({m['own']} against {m['opp']}) led by the {m['pawn']} pawn "
                       f"to create a passed pawn", f"{S} has a {m['wing']} majority")
        # hanging pawns
        for h in me["hanging"]:
            add(c, f"keep the hanging {h[0]}- and {h[1]}-pawns side by side and use their space; advance one only "
                   f"to open lines", "hanging pawns are strong while pieces are on the board")
            want(c, "minor pieces", False, "hanging pawns become targets when pieces are traded")
        for h in op["hanging"]:
            add(c, f"pressure the hanging pawns on the {h[0]}- and {h[1]}-files to force one forward, then blockade",
                "hanging pawns are weak once one has to advance")
    # king exposure: with queens on, an exposed king wants the queens off whatever the pawns say
    if b.pieces(chess.QUEEN, chess.WHITE) and b.pieces(chess.QUEEN, chess.BLACK):
        for c in (chess.WHITE, chess.BLACK):
            k = b.king(c)
            sh = king_shelter(b, c)
            walked = k is not None and rel_rank(k, c) >= 2
            centre = k is not None and chess.square_file(k) in (3, 4) and not b.has_castling_rights(c) and \
                not any(chess.square_file(p) in (3, 4) and rel_rank(p, c) <= 2 for p in pawns(b, c))
            def _aim(col_):
                kk = b.king(col_)
                if kk is None:
                    return 0
                zone = chess.SquareSet(chess.BB_KING_ATTACKS[kk]) | chess.SquareSet.from_square(kk)
                return sum(1 for sq in zone for a_ in b.attackers(not col_, sq)
                           if b.piece_type_at(a_) not in (chess.PAWN, chess.KING))
            # the other king may be the one under fire: then this king's holes are not the story
            if _aim(not c) > _aim(c):
                continue
            if walked or centre or (sh and len(sh["holes"]) >= 2):
                why = ("its king has left the back ranks" if walked else
                       "its king is stuck in an open centre" if centre else
                       "its king's pawn shelter has holes (" + ", ".join(sh["holes"]) + ")")
                want(c, "queens", True, f"{SIDE[c]}'s king is exposed: {why}; without queens it is safe")
                want(not c, "queens", False, f"{SIDE[c]}'s king is exposed: {why}; the queen is the main attacker")
    # overall structure: the better structure wants simplification
    diff = sc[chess.WHITE] - sc[chess.BLACK]
    if abs(diff) >= 1.0:
        good = chess.WHITE if diff > 0 else chess.BLACK
        want(good, "queens", True, f"{SIDE[good]} has the better pawn structure; simplification makes it count")
        want(not good, "queens", False, f"{SIDE[not good]} has the worse pawn structure; it needs pieces and activity")
    # de-duplicate trade wishes per (what, want)
    for c in trades:
        seen, u = set(), []
        for t in trades[c]:
            if (t["what"], t["want"]) not in seen:
                seen.add((t["what"], t["want"]))
                t["conflict"] = (t["what"], not t["want"]) in {(x["what"], x["want"]) for x in trades[c]}
                u.append(t)
        trades[c] = u
    return dict(profile={SIDE[c].lower(): P[c] for c in P}, score={SIDE[c].lower(): sc[c] for c in sc},
                ideas={SIDE[c].lower(): ideas[c] for c in ideas}, trades={SIDE[c].lower(): trades[c] for c in trades})


def describe_balance(bal: dict) -> str:
    s = []
    for side in ("white", "black"):
        p = bal["profile"][side]
        bits = [f"{len(p['islands'])} pawn island{'s' if len(p['islands']) != 1 else ''}"]
        if p["doubled_isolated"]:
            bits.append("doubled isolated pawns on the " + ", ".join(p["doubled_isolated"]) + "-file")
        if p["doubled"]:
            bits.append("doubled pawns on the " + ", ".join(p["doubled"]) + "-file")
        if p["isolated"]:
            bits.append("isolated " + ", ".join(p["isolated"]))
        if p["backward"]:
            bits.append("backward " + ", ".join(p["backward"]))
        if p["hanging"]:
            bits.append("hanging pawns " + ", ".join(p["hanging"]))
        for x in p["passed"]:
            kind = ("protected " if x["protected"] else "") + ("outside " if x["outside"] else "") + \
                   ("connected " if x["connected"] else "")
            art = "an" if (kind or "passed")[0] in "aeiou" else "a"
            bits.append(f"{art} {kind}passed pawn on {x['square']}")
        for m in p["candidates"]:
            if m["pawn"]:
                bits.append(f"a {m['wing']} majority with {m['pawn']} as the candidate")
        s.append(f"{side.capitalize()}: " + ", ".join(bits) + ".")
    for side in ("white", "black"):
        for i in bal["ideas"][side][:3]:
            s.append(f"{side.capitalize()}: {i['text']}.")
        for t in bal["trades"][side][:2]:
            s.append(f"{side.capitalize()} {'wants' if t['want'] else 'should avoid'} trading {t['what']}: {t['why']}.")
    return " ".join(s)
