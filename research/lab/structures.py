"""cu/structures.py plus what only the earlier experiments use: which structure plan a move serves, which levers it stops, how
it changes the structure, and a score for the pawn structures of both sides."""
from __future__ import annotations

import functools    # noqa: F401
import re    # noqa: F401

import chess

from cu import structures as _C

WING_FILES = {"queenside": {0, 1, 2}, "kingside": {5, 6, 7}}

globals().update({k: v for k, v in vars(_C).items() if not k.startswith("__")})      # one module for callers: ST.analyse, ST.pawn_balance, ...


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
