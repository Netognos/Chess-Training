"""How to play a position: where each side is stronger and weaker on the board, and its win condition.

Not moves but the idea behind them, read from the board (pawns, pieces, kings, structure) and the evaluation:

    assess(board, white_cp) -> {
        "zones":  {"queenside" | "centre" | "kingside": {"white": score, "black": score, "stronger": "white"|"black"|None,
                                                       "why": "..."}},
        "white":  {"win_condition": "...", "strengths": [...], "weaknesses": [...], "how": [...], "avoid": [...]},
        "black":  {...},
        "marks":  {square: "zw" | "zb" | "weak"},       # board tint: where White / Black is stronger, weak pawns
        "arrows": [...],                                 # key targets
    }
"""
from __future__ import annotations

import chess

from lab import structures as ST

ZONES = {"queenside": (0, 1, 2), "centre": (3, 4), "kingside": (5, 6, 7)}
V = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}
HOME_MINORS = {chess.WHITE: (chess.B1, chess.G1, chess.C1, chess.F1), chess.BLACK: (chess.B8, chess.G8, chess.C8, chess.F8)}
# a minor piece is undeveloped only on its OWN starting square (a bishop on b1 or a knight on f1 has been moved there)
HOME_OF = {chess.KNIGHT: {chess.B1, chess.G1, chess.B8, chess.G8}, chess.BISHOP: {chess.C1, chess.F1, chess.C8, chess.F8}}


def _name(p) -> str:
    if isinstance(p, dict):
        p = p.get("square")
    return chess.square_name(p) if isinstance(p, int) else str(p)


def _zone_of_file(f: int) -> str:
    return next(z for z, fs in ZONES.items() if f in fs)


def material(b, col):
    return sum(V[pt] * (len(b.pieces(pt, col)) - len(b.pieces(pt, not col))) for pt in V)


def undeveloped(b: chess.Board, col: chess.Color) -> list[int]:
    return [s for s in HOME_MINORS[col] if b.piece_at(s) and b.color_at(s) == col
            and b.piece_type_at(s) in (chess.KNIGHT, chess.BISHOP) and s in HOME_OF[b.piece_type_at(s)]]


def castled(b: chess.Board, col: chess.Color) -> bool:
    """The king has castled (or stands safely on a wing on its back rank)."""
    k = b.king(col)
    home = 0 if col == chess.WHITE else 7
    return k is not None and chess.square_rank(k) == home and chess.square_file(k) in (0, 1, 2, 6, 7)


def king_done(b: chess.Board, col: chess.Color) -> bool:
    """The king question is settled: castled, or it can no longer castle."""
    return castled(b, col) or not (b.has_kingside_castling_rights(col) or b.has_queenside_castling_rights(col))


def opening_done(b: chess.Board) -> bool:
    """Development is over: both sides have at most one minor piece at home and the king question settled, or the
    queens are off."""
    if not b.pieces(chess.QUEEN, chess.WHITE) and not b.pieces(chess.QUEEN, chess.BLACK):
        return True
    return all(len(undeveloped(b, c)) <= 1 and king_done(b, c) for c in (chess.WHITE, chess.BLACK))


def _shelter(b, col) -> int:
    """Pawns of `col` in front of its king (the 3 files around it, 2 ranks)."""
    k = b.king(col)
    if k is None:
        return 0
    f, r = chess.square_file(k), chess.square_rank(k)
    d = 1 if col == chess.WHITE else -1
    n = 0
    for ff in (f - 1, f, f + 1):
        for rr in (r + d, r + 2 * d):
            if 0 <= ff <= 7 and 0 <= rr <= 7 and b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, col):
                n += 1
                break
    return n


def _zone_scores(b: chess.Board, end: bool = False):
    out = {}
    for z, files in ZONES.items():
        row = {}
        why = {}
        for col in (chess.WHITE, chess.BLACK):
            them = not col
            # pressure: attacks by pieces (not pawns, not king) on the zone's squares in the opponent's half
            ranks = range(4, 8) if col == chess.WHITE else range(0, 4)
            pressure = 0
            for f in files:
                for r in ranks:
                    sq = chess.square(f, r)
                    for a in b.attackers(col, sq):
                        if b.piece_type_at(a) not in (chess.PAWN, chess.KING):
                            pressure += 1
            pawns = sum(1 for p in b.pieces(chess.PAWN, col) if chess.square_file(p) in files)
            opp_pawns = sum(1 for p in b.pieces(chess.PAWN, them) if chess.square_file(p) in files)
            space = sum(1 for p in b.pieces(chess.PAWN, col) if chess.square_file(p) in files and
                        (chess.square_rank(p) >= 4 if col == chess.WHITE else chess.square_rank(p) <= 3))
            ek = b.king(them)
            king_target = 0
            if not end and ek is not None and chess.square_file(ek) in files and _zone_of_file(chess.square_file(ek)) == z:
                king_target = 3 - _shelter(b, them) + (1 if b.pieces(chess.QUEEN, col) else 0)
            score = pressure / 3 + 1.5 * space + 1.5 * max(0, pawns - opp_pawns) + 2 * king_target
            row["white" if col else "black"] = round(score, 1)
            parts = []
            if pawns > opp_pawns:
                parts.append(f"a pawn majority ({pawns} against {opp_pawns})")
            if space:
                parts.append(f"space ({space} advanced pawn{'s' if space > 1 else ''})")
            if pressure >= 6:
                parts.append("more pieces aimed there")
            if king_target >= 2:
                parts.append("the enemy king is there with a weakened shelter")
            why["white" if col else "black"] = parts
        diff = row["white"] - row["black"]
        stronger = "white" if diff >= 2 else "black" if diff <= -2 else None
        out[z] = dict(row, stronger=stronger, why=", ".join(why[stronger]) if stronger and why[stronger] else "")
    return out


def assess(b: chess.Board, white_cp: float | None = None, phase: str | None = None, trade_override: dict | None = None) -> dict:
    """trade_override: {(side, what): (wants, why)} from the engine-checked trade claims; they replace the structure's
    trade wishes so the card, the long-term steps and the coach say the same."""
    end = phase == "endgame" or not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
    zones = _zone_scores(b, end)
    feats = ST.analyse(b)["features"]
    bal = ST.pawn_balance(b)
    marks, arrows = {}, []
    res = {"zones": zones}
    cp = white_cp or 0
    for col in (chess.WHITE, chess.BLACK):
        side, them = ("white" if col else "black"), not col
        f_me, f_them = feats[col], feats[them]
        if len([q for q in b.piece_map().values() if q.color == col]) == 1:
            pcs_them = [q for q in b.piece_map().values() if q.color == them and q.piece_type not in (chess.KING, chess.PAWN)]
            wc_ = ("only the king is left against pawns: stand in front of the most advanced pawn, inside its square, "
                   "and fight for the opposition" if not pcs_them and b.pieces(chess.PAWN, them) else
                   "only the king is left: stay in the centre and hope for a stalemate mistake")
            res[side] = dict(win_condition=wc_,
                             other_ideas=[], strengths=[], weaknesses=["a bare king"], how=[], avoid=[])
            continue
        if len([q for q in b.piece_map().values() if q.color == them]) == 1 and (b.pieces(chess.QUEEN, col) or b.pieces(chess.ROOK, col)):
            res[side] = dict(win_condition="mate the bare king: box it in with your pieces, bring your king, and avoid stalemate",
                             other_ideas=[], strengths=["the enemy has only its king"], weaknesses=[], how=[], avoid=["stalemate"])
            continue
        mat = material(b, col)
        cps = cp if col else -cp
        strengths, weaknesses, how, avoid, cond = [], [], [], [], []
        # development (still in the opening)
        und = undeveloped(b, col)
        if und or not king_done(b, col):
            items = []
            if und:
                items.append("develop the " + ", ".join(f"{NAME[b.piece_type_at(s)]} on {chess.square_name(s)}" for s in und))
            if not king_done(b, col):
                items.append("castle")
            if end:
                if und:
                    how.append("Activate the " + ", ".join(f"{NAME[b.piece_type_at(s)]} on {chess.square_name(s)}" for s in und)
                               + ": it is still on its first square.")
            else:
                how.append("Finish development first: " + " and ".join(items) + ".")
        dev_lead = len(undeveloped(b, them)) - len(und) + (0 if king_done(b, them) else 1) - (0 if king_done(b, col) else 1)
        # material
        if mat >= 2:
            cond.append((10, "convert the extra material: trade pieces (not pawns), then win with the extra material"))
            strengths.append(f"{mat} points of extra material")
        elif mat <= -2:
            weaknesses.append(f"{-mat} points down in material")
            if any(b.pieces(pt, col) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)):
                avoid.append("trades of pieces: keep pieces for counterplay and trade pawns instead")
        # passed pawns
        for p in f_me["passed"]:
            sq = _name(p)
            cond.append((8, f"the passed pawn on {sq}: support it with the pieces and push it"))
            strengths.append(f"a passed pawn on {sq}")
        for p in f_them["passed"]:
            sq = _name(p)
            weaknesses.append(f"the enemy passed pawn on {sq}")
            no_queens = not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
            blockers = ("the king" if end and no_queens else "") + (" or a knight" if b.pieces(chess.KNIGHT, col) else "") or "a piece"
            how.append(f"Blockade the enemy passed pawn on {sq} ({blockers.strip(' or')} on the square in front of it).")
        # majorities
        no_q_ = not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
        for m in f_me["majorities"]:
            if m["own"] > m["opp"] and (end or no_q_):      # a majority is an endgame plan: not with queens on
                cond.append((5, f"the {m['wing']} pawn majority ({m['own']} against {m['opp']}): advance it to create a "
                                f"passed pawn, typically in the endgame"))
        # enemy weak pawns: targets (labels merged per square, squares with the same labels grouped)
        def grouped(weak):
            by = {}
            for k, lst in weak.items():
                for p in lst:
                    by.setdefault(_name(p), []).append(k)
            groups = {}
            for sq, ks in by.items():
                lab = " ".join(sorted(set(ks), key=["doubled", "isolated", "backward"].index))
                groups.setdefault(lab, []).append(sq)
            return [(lab, sorted(sqs)) for lab, sqs in groups.items()]
        passed_them = {_name(p) for p in f_them["passed"]}
        for lab, sqs in grouped(f_them["weak"]):
            sqs = [q for q in sqs if q not in passed_them] if end else sqs
            if not sqs:
                continue
            for sq in sqs:
                marks[sq] = "weak"
            what = f"the {lab} pawn{'s' if len(sqs) > 1 else ''} on {' and '.join(sqs)}"
            cond.append((6 + len(sqs), f"{what}: attack {'them' if len(sqs) > 1 else 'it'} with pieces and fix "
                                       f"{'them' if len(sqs) > 1 else 'it'} (a piece on the square in front)"))
            strengths.append(f"a target: {what}")
        passed_me = {_name(p) for p in f_me["passed"]}
        for lab, sqs in grouped(f_me["weak"]):
            sqs = [q for q in sqs if q not in passed_me] if end else sqs
            if not sqs:
                continue
            weaknesses.append(f"your {lab} pawn{'s' if len(sqs) > 1 else ''} on {' and '.join(sqs)}")
        # outposts
        for o in (f_me["outposts"] if b.pieces(chess.KNIGHT, col) else []):
            sq = _name(o)
            cond.append((4, f"a knight on the outpost {sq}: no enemy pawn can drive it away"))
        # bishops
        prof = None
        try:
            from lab.plan_play import static_profile
            prof = static_profile(b)["white" if col else "black"]
        except Exception:    # noqa: BLE001
            prof = None
        if prof and prof.get("bishop_pair") and not (len(b.pieces(chess.BISHOP, them)) == 2):
            cond.append((4, "the bishop pair: open the position (exchange pawns) so both bishops get long diagonals"))
            strengths.append("the bishop pair")
        bad = []
        for nm_ in (prof or {}).get("bad_bishops", []):
            bsq = chess.parse_square(nm_)
            # a bishop that holds an attacked pawn of its own has a job: not "bad" for the card
            job = any(b.is_attacked_by(them, t) for t in b.attacks(bsq)
                      if b.piece_at(t) == chess.Piece(chess.PAWN, col))
            if not job:
                bad.append(nm_)
        if prof:
            prof = dict(prof, bad_bishops=bad)
        if prof and prof.get("bad_bishops"):
            weaknesses.append("a bad bishop on " + ", ".join(prof["bad_bishops"]) + " (its own pawns block it)")
            how.append("Improve the bad bishop: put pawns on the other colour, or trade it for an active enemy piece.")
        # files
        fl = feats[col]["files"]["open"] or feats[col]["files"]["half_open"]
        if fl and b.pieces(chess.ROOK, col) and len(fl) <= 3 and not end:
            how.append(f"Put the rooks on the {'open' if feats[col]['files']['open'] else 'half-open'} "
                       f"{'/'.join(fl)}-file{'s' if len(fl) > 1 else ''}.")
        # zones: where to play
        best_zone = max(ZONES, key=lambda z: zones[z]["white"] - zones[z]["black"] if col else zones[z]["black"] - zones[z]["white"])
        for z, v in zones.items():
            if v["stronger"] == side:
                strengths.append(("the centre" if z == "centre" else f"the {z}") + (f": {v['why']}" if v["why"] else ""))
                for f in ZONES[z]:
                    for r in range(8):
                        marks.setdefault(chess.square_name(chess.square(f, r)), "zw" if col else "zb")
            elif v["stronger"] == ("black" if col else "white") and not end:
                weaknesses.append(f"the {z} (the opponent is stronger there)")
                avoid.append(f"opening the position on the {z}, where the opponent is stronger; keep defenders there")
        bz = zones[best_zone]
        if bz["stronger"] == side:
            ek = b.king(them)
            if not end and ek is not None and _zone_of_file(chess.square_file(ek)) == best_zone and zones[best_zone][side] >= 6 \
                    and cps > -50:
                where = "in the centre" if best_zone == "centre" else f"on the {best_zone}"
                cond.append((7, f"an attack on the king {where}: bring more pieces there and open lines"
                                + ((" before it castles" if b.has_castling_rights(them) else ", it cannot castle any more")
                                   if best_zone == "centre" else " with pawn moves")))
            elif not end:
                cond.append((3, f"play on the {best_zone}, where you are stronger"))
        # king safety
        if b.king(col) is not None and castled(b, col) and _shelter(b, col) <= 1 and b.pieces(chess.QUEEN, them):
            weaknesses.append("a weakened king shelter")
            avoid.append("opening lines near your own king")
        if dev_lead >= 2 and b.pieces(chess.QUEEN, them):
            cond.append((7, "the lead in development: open the centre quickly, before the opponent finishes developing"))
        # trades the structure asks for
        by_what = {}
        exists = {"queens": bool(b.pieces(chess.QUEEN, col) and b.pieces(chess.QUEEN, them)),
                  "minor pieces": bool((b.pieces(chess.KNIGHT, col) or b.pieces(chess.BISHOP, col)) and
                                       (b.pieces(chess.KNIGHT, them) or b.pieces(chess.BISHOP, them))),
                  "rooks": bool(b.pieces(chess.ROOK, col) and b.pieces(chess.ROOK, them))}
        for t in bal["trades"].get(side, []):
            if exists.get(t["what"], True):
                by_what.setdefault(t["what"], []).append(t)
        for (sd_, what), (wants, why) in (trade_override or {}).items():
            if sd_ == side and exists.get(what, True):
                by_what[what] = [dict(what=what, want=wants, why=why or "the engine's check of the trade says so")]
        over = {w for (sd_, w) in (trade_override or {}) if sd_ == side}
        for what, ts in by_what.items():
            if mat <= -1 and what not in over:
                ts = [t for t in ts if not t.get("want")] or [dict(what=what, want=False,
                      why="you are down material, so trades help the opponent")]
            yes = [t for t in ts if t.get("want")]
            no = [t for t in ts if not t.get("want")]
            if yes and no:
                how.append(f"Trading {what} cuts both ways: for it, {yes[0]['why'].rstrip('.')}; against it, "
                           f"{no[0]['why'].rstrip('.')}. Decide by the concrete position.")
            elif yes:
                how.append(f"Trade {what}: {yes[0]['why'].rstrip('.')}.")
            else:
                how.append(f"Keep the {what} on: {no[0]['why'].rstrip('.')}.")
        if -250 < cps <= -150:
            cond = [c for c in cond if c[0] >= 8 and "attack on the king" not in c[1]]
            cond.append((9.5, "defend first: you are clearly worse; keep the weak points covered, trade the opponent's "
                              "most active piece and aim for a drawn ending"))
        if cps <= -250:
            cond = [c for c in cond if "attack on the king" not in c[1]]
            nonpawn = len(b.piece_map()) - len(b.pieces(chess.PAWN, True)) - len(b.pieces(chess.PAWN, False))
            ways = ["trades of pawns"] + (["a fortress"] if nonpawn > 3 else [])
            if b.pieces(chess.QUEEN, col) or b.pieces(chess.ROOK, col):
                ways.insert(0, "active pieces and checks")
            if b.pieces(chess.BISHOP, col) and b.pieces(chess.BISHOP, them):
                ways.append("opposite-coloured bishops")
            cond.append((9, "defend: aim for " + ", ".join(ways) + "; make the opponent prove it"))
        cond.sort(key=lambda x: -x[0])
        res[side] = dict(win_condition=cond[0][1] if cond else "no clear target yet: improve the worst-placed piece and keep the balance",
                         other_ideas=[c[1] for c in cond[1:2]], strengths=strengths[:3], weaknesses=weaknesses[:3],
                         how=how[:3], avoid=list(dict.fromkeys(avoid))[:2])
    # a reason about "the better / worse pawn structure" must agree with the weak pawns the cards list
    import re as _re_a
    if "white" in res and "black" in res:
        def _pw(sd):
            return sum(1 for w in res[sd].get("weaknesses", []) if "pawn" in w and not w.startswith("the enemy"))
        for sd in ("white", "black"):
            keep = []
            for h in res[sd].get("how", []):
                mm = _re_a.search(r"(White|Black) has the (better|worse) pawn structure", h)
                if mm:
                    who_, bw = mm.group(1).lower(), mm.group(2)
                    oth = "black" if who_ == "white" else "white"
                    ok = _pw(who_) <= _pw(oth) if bw == "better" else _pw(who_) >= _pw(oth)
                    if not ok:
                        continue
                keep.append(h)
            res[sd]["how"] = keep
    # an open file belongs to one side on the card: the side with the better evaluation fights for it, the other
    # side is told to contest it (so both are never told the same thing)
    rk = {sd: next((h for h in res[sd].get("how", []) if h.startswith("Put the rooks on the open")), None)
          for sd in ("white", "black") if sd in res}
    if len(rk) == 2 and rk["white"] and rk["white"] == rk["black"] and abs(cp) < 100:
        fl_ = rk["white"].split("open ", 1)[1].rstrip(".")
        txt_ = f"Fight for the open {fl_}: the side that gets its rooks there first controls it."
        for sd in ("white", "black"):
            res[sd]["how"] = [txt_ if h == rk[sd] else h for h in res[sd]["how"]]
    elif len(rk) == 2 and rk["white"] and rk["white"] == rk["black"]:
        loser = "black" if cp >= 0 else "white"
        fl_ = rk[loser].split("open ", 1)[1].rstrip(".")
        res[loser]["how"] = [h if h != rk[loser] else f"Contest the {fl_} with a rook, or trade rooks there, so the "
                             f"opponent's rooks cannot use it." for h in res[loser]["how"]]
    res["marks"] = marks
    res["arrows"] = arrows
    return res


def summary(a: dict, side: str) -> str:
    """One paragraph: how to play the position for one side."""
    s = a[side]
    out = [f"Win condition: {s['win_condition']}."]
    if s["strengths"]:
        out.append("Stronger: " + "; ".join(s["strengths"]) + ".")
    if s["weaknesses"]:
        out.append("Weaker: " + "; ".join(s["weaknesses"]) + ".")
    return " ".join(out)
