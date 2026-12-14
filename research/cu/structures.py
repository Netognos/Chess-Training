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
    return True


def _view(b: chess.Board, color: chess.Color) -> tuple[set[str], set[int]]:
    ps = pawns(b, color)
    return {name(s) for s in ps}, {chess.square_file(s) for s in ps}


def _translate(item: dict, mirrored: bool) -> dict:
    out = dict(item)
    if mirrored:
        for k in ("to",):
            if k in out:
                out[k] = name(chess.square_mirror(chess.parse_square(out[k])))
        for k in ("via", "squares"):
            if k in out:
                out[k] = [name(chess.square_mirror(chess.parse_square(s))) for s in out[k]]
    return out


def named_structures(b: chess.Board) -> list[dict]:
    """Every named structure on the board, from both colours' point of view."""
    found = []
    for mirrored in (False, True):
        bb = b.mirror() if mirrored else b
        wv, bv = _view(bb, chess.WHITE), _view(bb, chess.BLACK)
        for s in load()["named"]:
            m = s["match"]
            if _match_side(*wv, m.get("white", {})) and _match_side(*bv, m.get("black", {})):
                owner = chess.BLACK if mirrored else chess.WHITE          # the colour playing the canonical "white" role
                plans = {owner: [dict(_translate(p, mirrored), source=s["id"]) for p in s["plans"]["white"]],
                         not owner: [dict(_translate(p, mirrored), source=s["id"]) for p in s["plans"]["black"]]}
                found.append(dict(id=s["id"], name=s["name"], owner=SIDE[owner], summary=s["summary"],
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
        P.append(dict(kind="file", files=fl["open"], source="generic:open-file", text=f"open file(s) {', '.join(fl['open'])}: " + g["open-file"]))
    if fl["half_open"]:
        P.append(dict(kind="file", files=fl["half_open"], source="generic:half-open-file",
                      text=f"half-open file(s) {', '.join(fl['half_open'])}: " + g["half-open-file"]))
    if me["outposts"] and minor:
        P.append(dict(kind="outpost", squares=[name(s) for s in me["outposts"]], source="generic:outpost",
                      text=f"outpost(s) {', '.join(name(s) for s in me['outposts'])}: " + g["outpost"]))
    if opp["shelter"] and (heavy or minor):
        P.append(dict(kind="attack", wing=opp["shelter"]["wing"], source="generic:king-shelter",
                      text=f"the enemy king's shelter has holes ({', '.join(opp['shelter']['holes'])}): " + g["king-shelter"]))
    if me["shelter"]:
        P.append(dict(kind="defend-king", wing=me["shelter"]["wing"], source="generic:king-shelter",
                      text=f"own king shelter has holes ({', '.join(me['shelter']['holes'])}): " + g["king-shelter"]))
    return P


def analyse(b: chess.Board) -> dict:
    """Named structures, generic features and plan items for both colours."""
    feats = {c: features(b, c) for c in (chess.WHITE, chess.BLACK)}
    named = named_structures(b)
    plans = {}
    for c in (chess.WHITE, chess.BLACK):
        ps = [p for s in named for p in s["plans"][c]]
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
        if pt in (chess.ROOK, chess.QUEEN) and chess.FILE_NAMES[chess.square_file(to)] in item["files"] \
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


def move_vs_plans(b: chess.Board, mv: chess.Move) -> dict:
    """How a move relates to the structure: plans it serves, opponent levers it stops, structural changes."""
    us = b.turn
    st = analyse(b)
    serves, seen = [], set()
    for item in st["plans"][us]:
        why = _match(b, mv, item)
        if why and (why, item["source"]) not in seen:
            seen.add((why, item["source"]))
            serves.append(dict(why=why, source=item["source"], plan=item["text"]))
    a = b.copy(stack=False)
    a.push(mv)
    # opponent's levers: compare with the opponent to move in both positions
    nb = b.copy(stack=False)
    nb.turn = not us
    before = {(lv["frm"], lv["to"]) for lv in levers(nb, not us)}
    after = {(lv["frm"], lv["to"]) for lv in levers(a, not us)}
    stopped = sorted(before - after)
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
