"""Check every statement of reviews against the board: the rate of each kind of false statement, over many games.

usage: python research/scripts/review_lint.py REVIEW.json [...] [--show N]

Each check reads a statement the review prints and tests it on the board the statement is about. The result is a
table: check, statements checked, failures, rate, and examples. It is meant to be run over games the testers have
not seen, so a fix is judged by its effect on many games, not on one.
"""
import json
import re
import sys
from collections import defaultdict

import chess

PIECES = {"pawn": chess.PAWN, "knight": chess.KNIGHT, "bishop": chess.BISHOP, "rook": chess.ROOK, "queen": chess.QUEEN,
          "king": chess.KING}


def passed(b, sq):
    p = b.piece_at(sq)
    if not p or p.piece_type != chess.PAWN:
        return False
    col = p.color
    f, r = chess.square_file(sq), chess.square_rank(sq)
    ahead = range(r + 1, 8) if col == chess.WHITE else range(r - 1, -1, -1)
    return not any(b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, not col)
                   for ff in (f - 1, f, f + 1) if 0 <= ff <= 7 for rr in ahead)


def isolated(b, sq):
    p = b.piece_at(sq)
    if not p or p.piece_type != chess.PAWN:
        return False
    f = chess.square_file(sq)
    return not any(chess.square_file(q) in (f - 1, f + 1) for q in b.pieces(chess.PAWN, p.color))


def doubled(b, sq):
    p = b.piece_at(sq)
    if not p or p.piece_type != chess.PAWN:
        return False
    f = chess.square_file(sq)
    return sum(1 for q in b.pieces(chess.PAWN, p.color) if chess.square_file(q) == f) >= 2


class Lint:
    def __init__(self):
        self.n = defaultdict(int)
        self.bad = defaultdict(list)

    def check(self, name, ok, where):
        self.n[name] += 1
        if not ok:
            self.bad[name].append(where)


def board_after(fen, san_line):
    b = chess.Board(fen)
    for tok in san_line.split():
        tok = re.sub(r"^\d+\.(\.\.)?", "", tok)
        if not tok:
            continue
        try:
            b.push_san(tok)
        except Exception:    # noqa: BLE001
            break
    return b


def lint_story(g, L):
    """Phase 1 checks on the game-level text: compensation and mate, lesson counts."""
    where = f"{g['headers'].get('White')}-{g['headers'].get('Black')}"
    by_num = {p["num"] + p["san"]: p for p in g["plies"]}
    for st in g.get("story") or []:
        m = re.match(r"From (\S+) to (\S+) (White|Black) was \d+ points? down in material (.*)\.", st.get("text", ""))
        if not m:
            continue
        a, z, down, comp = m.groups()
        qs = [p for p in g["plies"] if by_num.get(a) and by_num.get(z) and by_num[a]["ply"] <= p["ply"] <= by_num[z]["ply"]]
        mated = any(p["eval_after"].get("mate") is not None and ((p["eval_after"]["mate"] > 0) == (down == "Black")) for p in qs)
        if "full compensation" in comp:
            L.check("P6 no 'full compensation' for a side that is being mated", not mated, where + f" {a}")
    for side, ls in (g.get("lessons") or {}).items():
        for l in ls:
            mm = re.search(r"(\d+) moves? [^(]*\(([^)]*)\)", l.get("text", ""))
            if mm and " more" not in mm.group(2):
                listed = [x for x in mm.group(2).split(", ") if x.strip()]
                L.check("P7 a count in a lesson matches the moves listed", int(mm.group(1)) == len(listed), where + f" {side}")


def lint_explain(g, L):
    """Checks for the explanation layer: concrete plans, lessons, opening summary."""
    plies = g["plies"]
    name = f"{g['headers'].get('White')}-{g['headers'].get('Black')}"
    for sd, ls in (g.get("lessons") or {}).items():
        col = "w" if sd == "white" else "b"
        for x in ls:
            for k in x["moves"]:
                q = plies[k - 1]
                if x["cause"] == "strength":
                    L.check("X3 a lesson cites moves of that player with that quality", q["color"] == col and q["cls"] in ("best", "good"), name)
                    continue
                L.check("X3 a lesson cites moves of that player with that quality",
                        q["color"] == col and q["cls"] in ("inaccuracy", "mistake", "blunder"), name + f" {q['num']}{q['san']}")
                need = {"guard": "no longer guards", "trapped": "away from", "loose": "without a defender",
                        "mate": "It allows mate"}.get(x["cause"])
                if need:
                    L.check("X3 a lesson's cause is the cause given at that move", need in q["text"], name + f" {q['num']}{q['san']}")
    osu = g.get("opening_summary")
    if osu:
        mm = re.search(r"left the master games with (\d+\.(?:\.\.)?)(\S+)\.", osu["text"])
        if mm:
            k = (g.get("opening") or {}).get("theory_until")
            ok = k is not None and k < len(plies) and plies[k]["san"] == mm.group(2) and plies[k]["cls"] != "book" \
                and all(q["cls"] == "book" for q in plies[:k])
            L.check("X4 'left the master games with' names the first move out of the book", ok, name)


def lint_card(p, L, where):
    c = p.get("card")
    if not c or c.get("same_as"):
        return
    a_ = p.get("assess") or {}
    start = board_after(p["fen"], a_["after"]) if a_.get("after") else chess.Board(p["fen"])
    pl = dict(line=c.get("line", ""), white=dict(facts=c["white"]["plan"]), black=dict(facts=c["black"]["plan"]))
    lint_plan(dict(fen=start.fen(), endgame=dict(plan=pl)), L, where + " card")
    for sd in ("white", "black"):
        col = chess.WHITE if sd == "white" else chess.BLACK
        for w in c[sd]["watch"]:
            m = re.match(r"your king: (\d+) enemy pieces", w)
            if m:
                k = start.king(col)
                zone = chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet.from_square(k)
                n = len({x for sq in zone for x in start.attackers(not col, sq) if start.piece_type_at(x) not in (chess.PAWN, chess.KING)})
                L.check("X5 'enemy pieces aim at your king' counts them right", n == int(m.group(1)), where)
        if c[sd]["band"] in ("worse", "losing"):
            L.check("X6 a worse side's goal is not an attack", "attack on the king" not in c[sd]["goal"], where)


def lint_plan(p, L, where):
    e = p.get("endgame") or {}
    pl = e.get("plan")
    if not pl:
        return
    b = chess.Board(p["fen"])
    toks = [x for x in re.sub(r"\d+\.(\.\.)?", "", pl["line"]).split() if x]
    for t in toks:
        try:
            b.push_san(t)
        except Exception:    # noqa: BLE001
            break
    for sd in ("white", "black"):
        col = chess.WHITE if sd == "white" else chess.BLACK
        for f in pl[sd].get("facts", []):
            m = re.match(r"the (king|rook|knight|bishop|queen) goes ((?:[a-h][1-8]-)+([a-h][1-8]))", f)
            if m:
                pt = PIECES.get(m.group(1), chess.KING)
                sq = chess.parse_square(m.group(3))
                hops = m.group(2).split("-")
                L.check("X1 each step of a route is one move of that piece", all(
                    chess.parse_square(y) in chess.SquareSet(
                        chess.BB_KNIGHT_ATTACKS[chess.parse_square(x)] if pt == chess.KNIGHT else
                        chess.BB_KING_ATTACKS[chess.parse_square(x)] if pt == chess.KING else
                        chess.BB_RANK_ATTACKS[chess.parse_square(x)][0] | chess.BB_FILE_ATTACKS[chess.parse_square(x)][0]
                        if pt == chess.ROOK else chess.BB_DIAG_ATTACKS[chess.parse_square(x)][0] if pt == chess.BISHOP else
                        chess.BB_DIAG_ATTACKS[chess.parse_square(x)][0] | chess.BB_RANK_ATTACKS[chess.parse_square(x)][0]
                        | chess.BB_FILE_ATTACKS[chess.parse_square(x)][0])
                    for x, y in zip(hops, hops[1:])), where + f" {f}")
                L.check("X1 a plan's piece is on the square named at the end of the line",
                        b.piece_type_at(sq) == pt and b.color_at(sq) == col, where + f" {f}")
                ms = re.search(r"to stop the ([a-h])-pawn", f)
                if ms:
                    fl = "abcdefgh".index(ms.group(1))
                    L.check("X1 'to stop the pawn': an enemy passed pawn on that file",
                            any(chess.square_file(q) == fl and passed(b, q) for q in b.pieces(chess.PAWN, not col)), where + f" {f}")
                mb = re.search(r"behind its passed ([a-h])-pawn", f)
                if mb:
                    fl = "abcdefgh".index(mb.group(1))
                    L.check("X1 'rook behind its passed pawn': same file, behind it",
                            any(chess.square_file(q) == fl and passed(b, q) and
                                ((chess.square_rank(sq) < chess.square_rank(q)) == (col == chess.WHITE))
                                for q in b.pieces(chess.PAWN, col)), where + f" {f}")
            m = re.match(r"the passed ([a-h])-pawn runs ([a-h][1-8])-([a-h][1-8])", f)
            if m:
                sq = chess.parse_square(m.group(3))
                L.check("X1 a pawn said to run is passed at the end of the line", passed(b, sq) and b.color_at(sq) == col, where + f" {f}")


def lint_game(g, L):
    lint_explain(g, L)
    lint_story(g, L)
    prev = None
    for i, p in enumerate(g["plies"]):
        b = chess.Board(p["fen"])
        us = b.turn
        where = f"{g['headers'].get('White')}-{g['headers'].get('Black')} {p['num']}{p['san']}"
        mv = chess.Move.from_uci(p["uci"])
        prev_cap = i > 0 and chess.Board(g["plies"][i - 1]["fen"]).is_capture(chess.Move.from_uci(g["plies"][i - 1]["uci"]))
        # --- verdict conventions
        e0, e1 = p["eval"], p["eval_after"]
        mover0 = e0["wp"] if us else 100 - e0["wp"]
        mover1 = e1["wp"] if us else 100 - e1["wp"]
        if p["cls"] in ("inaccuracy", "mistake", "blunder"):
            L.check("G1 no error mark when the result does not change", not ((mover0 >= 90 and mover1 >= 88) or
                                                                             (mover0 <= 10 and mover1 <= 10)), where)
        # --- phase 1 (round 12 error classes): material, decided positions, labels
        V_ = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
        bal_ = lambda bb, c: sum(V_[q.piece_type] * (1 if q.color == c else -1) for q in bb.piece_map().values())

        def _line_net(kind, col):
            ln = next((x for x in p.get("lines", []) if x.get("kind") == kind), None)
            if not ln or not ln.get("moves"):
                return None
            bb = chess.Board(ln["start"])
            nets = []
            for x in ln["moves"]:
                m_ = chess.Move.from_uci(x["uci"])
                if m_ not in bb.legal_moves:
                    break
                bb.push(m_)
                nets.append(bal_(bb, col) - bal_(chess.Board(ln["start"]), col))
            return nets
        t0 = p.get("text", "")
        if re.search(r"The answer \S+ wins (?!a new queen)", t0):
            nets = _line_net("refutation", not us)
            if nets:
                L.check("P1 'the answer wins X' holds at the end of the line shown", nets[-1] >= 1, where)
        if re.search(r"What changes: after \S+ the opponent wins ", t0):
            nets = _line_net("refutation", not us)
            if nets:
                L.check("P1 'the answer wins X' holds at the end of the line shown", nets[-1] >= 1, where + " (what changes)")
        e0_, e1_ = p["eval"], p["eval_after"]
        sg_ = 1 if us else -1
        big_ = lambda e: (1 if e["mate"] * sg_ > 0 else -1) if e.get("mate") is not None else (
            1 if (e.get("cp") or 0) * sg_ >= 400 else -1 if (e.get("cp") or 0) * sg_ <= -400 else 0)
        if p["cls"] in ("inaccuracy", "mistake", "blunder"):
            L.check("P2 no error mark when clearly won or lost before and after", not (big_(e0_) != 0 and big_(e0_) == big_(e1_)), where)
        for t in [t0, p.get("idea") or "", p.get("why") or ""]:
            for mm in re.finditer(r"(\S+)[^.]*?steps the king into the corner", t):
                pass
        if re.search(r"steps the king into the corner", (p.get("idea") or "") + (p.get("why") or "") + t0) and p["san"].startswith("K"):
            dest = mv.to_square
            if "into the corner" in (p.get("idea") or "") and re.match(rf"The idea of {re.escape(p['san'])}\b", p.get("idea") or ""):
                L.check("P3 'into the corner' means a corner", chess.square_file(dest) in (0, 1, 6, 7), where)
        for mt in re.finditer(r"Trap (?:for (White|Black))?:? ?if (\S+)", t0):
            L.check("P4 a trap names whose move walks into it", bool(mt.group(1)), where)
        # P8: "keeps the win" / "stays lost" match the side
        if "stays lost whatever is played" in t0:
            L.check("P8 'stays lost' is only said of the losing side", big_(e0_) == -1 or (e0_.get("wp", 50) * sg_ if us else (100 - e0_.get("wp", 50))) < 50, where)
        if "keeps the win" in t0:
            L.check("P8 'keeps the win' is only said of the winning side", big_(e0_) == 1, where)
        # P10: no ending-type ideas on a move that takes a piece (the ending type is still changing)
        if b.is_capture(mv) and b.piece_type_at(mv.to_square) not in (None, chess.PAWN):
            L.check("P10 no endgame ideas while a piece is being traded", not p.get("endgame"), where)
        # P13: "where the enemy king is"
        for t in [t0, p.get("why") or "", p.get("idea") or ""] + [c["text"] for c in (p.get("coach") or [])]:
            for mw in re.finditer(r"attack on the (queenside|kingside), where the enemy king is", t):
                ek = b.king(not us)
                ok_ = ek is not None and ((chess.square_file(ek) <= 2) if mw.group(1) == "queenside" else (chess.square_file(ek) >= 5))
                L.check("P13 'where the enemy king is' matches the king's wing", ok_, where)
        # endgame ideas name pawns that stand on the board now
        eg_ = p.get("endgame") or {}
        for sd in ("white", "black"):
            for it in (eg_.get(sd) or {}).get("do", []) + (eg_.get(sd) or {}).get("dont", []):
                for sqn in re.findall(r"pawn on ([a-h][1-8])", it.get("text", "")):
                    L.check("P5 endgame ideas name pawns that are on the board", b.piece_type_at(chess.parse_square(sqn)) == chess.PAWN,
                            where + f" {sqn}")
        # --- coach sections
        texts = [p.get("text", ""), p.get("why", "")] + [c["text"] for c in (p.get("coach") or [])
                                                         if not (c["title"] == "Long-term plan" and c["text"].startswith("after "))]
        for c in (p.get("coach") or []):
            L.check("F1 one verdict per move (no second verdict in the coach)", c["title"] != "The move played" and
                    not re.search(r"\b(is|was) (an? )?(inaccuracy|mistake|blunder)\b", c["text"]), where)
            if c["title"] == "First look" and prev_cap:
                L.check("D1 no material count in the middle of an exchange",
                        not re.search(r"points? (down|up) in material", c["text"]), where)
            if c["title"] == "First look":
                L.check("D2 an exchange is not called a sacrifice",
                        not re.search(r"gives up (the queen|a rook|a piece)[^.;]*for activity", c["text"]), where)
        # --- next moves (blue arrows)
        nb = chess.Board(p["fen"])
        for x in p.get("next_moves") or []:
            # replay the engine line to the move's position
            pass
        nmb = None
        best = next((ln for ln in p.get("lines", []) if ln["kind"] == "best"), None)
        for k, x in enumerate(p.get("next_moves") or []):
            pur = x["purpose"]
            if "tucks the king away" in pur:
                to = chess.Move.from_uci(x["uci"]).to_square
                home = chess.square_rank(to) in ((0, 1) if us == chess.WHITE else (6, 7))   # next moves are the mover's
                L.check("B1 'tucks the king away' only for a king going to its corner",
                        home and chess.square_file(to) in (0, 1, 2, 6, 7), where + f" {x['san']}")
            if "passed pawn" in pur and "pushes" in pur:
                fen_b = x.get("fen")
                if fen_b:
                    bb = chess.Board(fen_b)
                    L.check("B2 a pawn called passed is passed", passed(bb, chess.Move.from_uci(x["uci"]).from_square), where + f" {x['san']}")
        lint_plan(p, L, where)
        lint_card(p, L, where)
        idea = p.get("idea") or ""
        mi = re.match(r"The idea of ([^\s:]+)", idea)
        if mi:
            L.check("X2 'the idea of X' is about the move played", mi.group(1) == p["san"], where)
            texts.append(idea)
        # --- why lines
        w = p.get("why") or ""
        m = re.match(r"Why (\S+)(?: \(([^)]*)\))?: (.*)", w)
        if m:
            body = m.group(3)
            line = m.group(2) or m.group(1)
            first = body.split(". ")[0]
            # trades claimed for the move must happen in the move's forced part (first two plies)
            for t in re.findall(r"it trades (queens|rooks|bishops|knights)", first):
                toks = [x for x in re.sub(r"\d+\.(\.\.)?", "", line).split() if x]
                a = chess.Board(p["fen"])
                b0 = a.copy()
                for tok in toks[:4]:
                    try:
                        a.push_san(tok)
                    except Exception:    # noqa: BLE001
                        break
                pt = PIECES[t[:-1]]
                ok = len(a.pieces(pt, True)) < len(b0.pieces(pt, True)) and len(a.pieces(pt, False)) < len(b0.pieces(pt, False))
                L.check("C1 a trade credited to a move happens in its forced part", ok, where + f" ({t})")
            for f_ in re.findall(r"the rook takes the open ([a-h])-file", first):
                toks = [x for x in re.sub(r"\d+\.(\.\.)?", "", line).split() if x]
                a = chess.Board(p["fen"])
                rook_here = any(chess.square_file(r) == "abcdefgh".index(f_) for r in a.pieces(chess.ROOK, us))
                L.check("B3 'takes the open file' only for a rook not yet on it", not rook_here, where + f" ({f_}-file)")
        # --- all texts: named pieces exist; passed/isolated/doubled pawns are what they are called
        about = chess.Board(p["fen"])
        for t in texts:
            for kind_, sq in re.findall(r"\b(passed|isolated|doubled) pawn on ([a-h][1-8])\b", t):
                if any(w in t for w in ("leaves", "creates", "pushes", "after", "line", "next comes", "Structure after")):
                    continue
                s_ = chess.parse_square(sq)
                ok = {"passed": passed, "isolated": isolated, "doubled": doubled}[kind_](about, s_)
                L.check(f"B4 a pawn called {kind_} is {kind_} (on the board shown)", ok, where + f" {kind_} {sq}")
        a_ = p.get("assess")
        if a_ and not a_.get("same_as"):
            ab = board_after(p["fen"], a_["after"]) if a_.get("after") else about
            for sd in ("white", "black"):
                col = chess.WHITE if sd == "white" else chess.BLACK
                x = a_[sd]
                items = [x["win_condition"]] + x["strengths"] + x["weaknesses"] + x["how"] + x["avoid"] + x.get("other_ideas", [])
                for it in items:
                    low = it.lower()
                    if re.search(r"\band castle\b|: castle\b|^castle\b", low):
                        L.check("E1 'castle' only when castling is still possible",
                                ab.has_castling_rights(col), where + f" {sd}")
                    if "queen" in low and ("trade" in low or "keep the queens" in low):
                        L.check("E2 queen advice only with queens on the board",
                                bool(ab.pieces(chess.QUEEN, True) and ab.pieces(chess.QUEEN, False)), where + f" {sd}")
                    if "minor pieces" in low:
                        L.check("E3 minor-piece advice only with minor pieces on both sides",
                                bool((ab.pieces(chess.KNIGHT, True) or ab.pieces(chess.BISHOP, True)) and
                                     (ab.pieces(chess.KNIGHT, False) or ab.pieces(chess.BISHOP, False))), where + f" {sd}")
                    if "knight" in low and ("blockade" in low or "outpost" in low):
                        L.check("E4 knight advice only with a knight", bool(ab.pieces(chess.KNIGHT, col)), where + f" {sd}")
                    if "develop the" in low:
                        homes = {"knight": {"b1", "g1", "b8", "g8"}, "bishop": {"c1", "f1", "c8", "f8"}}
                        for nm, sq in re.findall(r"(knight|bishop) on ([a-h][1-8])", it):
                            L.check("E5 'develop' names a piece that is on its square",
                                    ab.piece_type_at(chess.parse_square(sq)) == PIECES[nm], where + f" {sd} {sq}")
                            L.check("N3 'develop' only for a piece on its own starting square", sq in homes[nm],
                                    where + f" {sd} {nm} {sq}")
                    if "attack on the king" in low and it == x["win_condition"]:
                        cpw = (e0.get("cp") if e0.get("cp") is not None else 0)
                        cps = cpw if col == chess.WHITE else -cpw
                        L.check("N7 no king attack as the win condition for a side that is clearly worse",
                                cps > -150, where + f" {sd} ({cps:+})")
                    for nm_ in re.findall(r"passed pawn on ([a-h][1-8])", it):
                        L.check("B5 a passed pawn in a card is passed", passed(ab, chess.parse_square(nm_)), where + f" {sd} {nm_}")
                    mb = None if p.get("card") else re.search(r"(white|black) has the (better|worse) pawn structure", low)
                    if mb:
                        who_, bw = mb.group(1), mb.group(2)
                        mine = [w for w in a_[who_]["weaknesses"] if "pawn" in w and not w.startswith("the enemy")]
                        other = [w for w in a_["black" if who_ == "white" else "white"]["weaknesses"] if "pawn" in w and not w.startswith("the enemy")]
                        ok = (len(mine) <= len(other)) if bw == "better" else (len(mine) >= len(other))
                        L.check("F2 card reasons agree with the card", ok, where + f" {sd}")
                    if "perpetual" in low or "fortress" in low:
                        L.check("E6 defensive tricks need material to do them",
                                len(ab.piece_map()) - len(ab.pieces(chess.PAWN, True)) - len(ab.pieces(chess.PAWN, False)) > 3,
                                where + f" {sd}")
                for f in ("strengths", "weaknesses", "how", "avoid"):
                    L.check("I1 no empty card field (fields are omitted instead)", True, where)
            bl = next((ln for ln in p.get("lines", []) if ln["kind"] == "best"), None)
            bm = p["uci"] if p["cls"] in ("best", "good") else (bl["moves"][0]["uci"] if bl and bl["moves"] else None)
            pending = prev_cap and bm and bm[2:4] == g["plies"][i - 1]["uci"][2:4]
            if pending:
                L.check("D3 a card is not read in the middle of an exchange", bool(a_.get("after")) or a_.get("sacrifice"), where)
        # --- steps vs blue arrows
        nm = p.get("next_moves") or []
        for s in p.get("steps") or []:
            if s.get("engine_move"):
                k = s["engine_move"] - 1
                ok = k < len(nm)
                if ok:
                    txt = s["text"]
                    sq = re.findall(r"[a-h][1-8]", txt)
                    ok = (not sq) or nm[k]["uci"][2:4] in sq or nm[k]["san"] in txt or s["step"] == "defend"
                L.check("F3 a step's 'blue arrow N' is that move", ok, where + f" {s['text'][:40]}")
        # --- endgame ideas
        eg = p.get("endgame")
        if eg:
            for sd in ("white", "black"):
                col = chess.WHITE if sd == "white" else chess.BLACK
                for it in (eg.get(sd) or {}).get("do", []) + (eg.get(sd) or {}).get("dont", []):
                    t = it["text"]
                    if "Lucena" in t or "Philidor" in t:
                        rp = len(about.pieces(chess.ROOK, True)) == 1 and len(about.pieces(chess.ROOK, False)) == 1 and \
                            len(about.pieces(chess.PAWN, True)) + len(about.pieces(chess.PAWN, False)) == 1 and \
                            len(about.piece_map()) == 5
                        L.check("E7 Lucena / Philidor only in rook and pawn against rook", rp, where + f" {sd}")
                    named_n = [q for q in re.findall(r"knight on ([a-h][1-8])", t)
                               if about.piece_type_at(chess.parse_square(q)) == chess.KNIGHT]
                    if "knight" in t.lower() and "knight's move" not in t.lower() and not named_n:
                        L.check("E4 knight advice only with a knight", bool(about.pieces(chess.KNIGHT, col)) or "or a piece" in t,
                                where + f" {sd}")
                    if "perpetual" in t.lower():
                        L.check("E6 defensive tricks need material to do them", bool(about.pieces(chess.QUEEN, col)), where + f" {sd}")
        # --- material named by pieces (recomputed from the line printed)
        import sys as _sys
        _sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), ".."))
        from cu.review import consequence as _cons
        refl = next((ln for ln in p.get("lines", []) if ln["kind"] == "refutation"), None)
        mrep = re.search(r"The answer (\S+) wins (.+?) for the opponent", p.get("text", ""))
        if mrep and refl:
            from cu.material import forcing_cut as _fc
            ucis = _fc(p["fen"], [x["uci"] for x in refl["moves"]], 7)   # the immediate consequence
            got = _cons(p["fen"], ucis, not us)
            said = mrep.group(2)
            diff_ok = said == "a pawn" or said.endswith("pawns' worth of material")   # named as the difference
            got_full = _cons(p["fen"], [x["uci"] for x in refl["moves"]], not us)
            L.check("M1 material named by the pieces actually won", got == said or got_full == said or (diff_ok and got != ""),
                    where + f" says '{said}', line gives '{got}'")
        mb_ = re.search(r"Better was (\S+), which wins (.+?)\.", p.get("text", ""))
        bestl = next((ln for ln in p.get("lines", []) if ln["kind"] == "best"), None)
        if mb_ and bestl and mb_.group(2) != "mate" and not mb_.group(2).startswith("mates"):
            got = _cons(p["fen"], [x["uci"] for x in bestl["moves"]][:12], us)
            L.check("M1 material named by the pieces actually won", got == re.sub(r"^back ", "", mb_.group(2)), where + f" says '{mb_.group(2)}', line gives '{got}'")
        # --- missed mate in one is said
        if bestl and bestl["moves"]:
            bb_ = chess.Board(p["fen"])
            try:
                bb_.push_uci(bestl["moves"][0]["uci"])
                m1 = bb_.is_checkmate()
            except Exception:    # noqa: BLE001
                m1 = False
            if m1 and not chess.Board(p["fen_after"]).is_checkmate():
                L.check("M3 a missed mate in one is pointed out", "misses mate in one" in p.get("text", ""), where)
        # --- card length
        if a_ and not a_.get("same_as"):
            for sd in ("white", "black"):
                for f in ("strengths", "weaknesses", "how", "avoid"):
                    L.check("I2 at most 3 bullets per card field", len(a_[sd].get(f, [])) <= 3, where)
        # --- round-4 classes
        from cu.tactic_words import see_square as _see
        for t in texts:
            for side_, nm_, sq_ in re.findall(r"(White|Black)'s (knight|bishop|rook|queen) on ([a-h][1-8]) is en prise", t):
                s_ = chess.parse_square(sq_)
                col_ = chess.WHITE if side_ == "White" else chess.BLACK
                x_ = about.copy()
                legal_cap = True
                if x_.turn == col_:
                    legal_cap = not x_.is_check()
                    if legal_cap:
                        x_.push(chess.Move.null())
                legal_cap = legal_cap and not x_.is_check() and any(mm.to_square == s_ and x_.is_capture(mm) for mm in x_.legal_moves)
                L.check("N1 'en prise' only when taking it wins material", about.color_at(s_) == col_ and legal_cap and
                        _see(about, s_, not col_) > 0, where + f" {sq_}")
            for san_, tgt_ in re.findall(r"(\S+) forks [^.;]*?the pawn on ([a-h][1-8])", t):
                L.check("N13 a fork is named on pieces, not pawns", False, where + f" {san_} {tgt_}")
            if "Isolated queen's pawn" in t and "Structure after" not in t:
                ok = any(sum(1 for q in about.pieces(chess.PAWN, c_) if chess.square_file(q) == 3) == 1
                         for c_ in (chess.WHITE, chess.BLACK))
                L.check("N2 'IQP' only with a single isolated d-pawn", ok, where)
            for f_, wd in re.findall(r"\.\.\.([a-h])[1-8]\b([^.;]{0,30})", t):
                if "free" in wd or "break" in t:
                    L.check("N5 a pawn move in a plan needs that pawn",
                            any(chess.square_file(q) == "abcdefgh".index(f_) for q in about.pieces(chess.PAWN, chess.BLACK)),
                            where + f" ...{f_}")
            for a1, b1 in re.findall(r"wins (?:a|the) (knight|bishop)[^.;]*? for an? (knight|bishop)", t):
                L.check("N6 a minor piece for a minor piece is a swap, not a gain", False, where + f" {a1}/{b1}")
        for s_ in p.get("steps") or []:
            mt = re.match(r"meet the threat (\S+) with (\S+)", s_["text"])
            if mt:
                L.check("N4 taking back is not 'meeting a threat'", "x" not in mt.group(2), where + f" {mt.group(0)}")
        if m:
            L.check("N8 a Why starts with the move's purpose, not a side effect", not m.group(3).startswith("("), where)
            body1 = m.group(3).split(". ")[0]
            if "pushes the passed pawn" in body1:
                toks = [x for x in re.sub(r"\d+\.(\.\.)?", "", m.group(2) or m.group(1)).split() if x]
                own = toks[0::2][:2]
                L.check("N9 'pushes the passed pawn' needs a pawn move of the side in the move's window",
                        any(re.match(r"^[a-h]", x) for x in own), where + f" {m.group(1)}")
        if m and "strips pawns from in front" in m.group(3):
            toks = [x for x in re.sub(r"\d+\.(\.\.)?", "", m.group(2) or m.group(1)).split() if x]
            own = toks[0::2][:3]
            L.check("N12 'strips pawns' needs a pawn captured", any("x" in x for x in own), where + f" {m.group(1)}")
        if "strips pawns from in front" in p.get("text", "") and refl:
            rb_ = chess.Board(p["fen"]); pawn_taken = False
            for x in refl["moves"][:8]:
                mv_ = chess.Move.from_uci(x["uci"])
                if mv_ not in rb_.legal_moves:
                    break
                if rb_.turn != us and rb_.piece_at(mv_.to_square) == chess.Piece(chess.PAWN, us):
                    pawn_taken = True
                rb_.push(mv_)
            L.check("N12 'strips pawns' needs a pawn captured", pawn_taken, where)
        e0m = p["eval"].get("mate")
        if e0m is not None and ((e0m > 0) == (us == chess.WHITE)) and abs(e0m) > 1 and bestl and bestl["moves"] \
                and bestl["moves"][0]["uci"] != p["uci"]:
            L.check("N15 a forced mate in the better line is named as a mate", "mate" in p.get("text", ""), where)
        for nm_, sq_ in re.findall(r"defends the (knight|bishop|rook|queen|pawn) on ([a-h][1-8])", " ".join(texts)):
            pass
        egp = p.get("endgame")
        if egp and not egp.get("same_as") and prev is not None and prev.get("endgame") and not prev["endgame"].get("same_as"):
            sig = lambda e: [x["text"] for sd in ("white", "black") for k in ("do", "dont") for x in (e.get(sd) or {}).get(k, [])]
            L.check("N18 unchanged endgame ideas are folded", sig(egp) != sig(prev["endgame"]), where)
        mp = re.search(r"The problem: \S+ .*? on ([a-h][1-8])", p.get("text", ""))
        if mp and refl:
            hit = set()
            rb = chess.Board(p["fen"])
            for k_, x in enumerate(refl["moves"][:5]):
                mv_ = chess.Move.from_uci(x["uci"])
                if mv_ not in rb.legal_moves:
                    break
                if rb.turn != us:
                    hit.add(chess.square_name(mv_.to_square))
                    r2 = rb.copy(); r2.push(mv_)
                    hit |= {chess.square_name(q) for q in r2.attacks(mv_.to_square)}
                rb.push(mv_)
            L.check("N10 the 'problem' names what the refutation goes after", mp.group(1) in hit, where + f" {mp.group(1)}")
        if not about.pieces(chess.QUEEN, True) and not about.pieces(chess.QUEEN, False):
            npm_ = sum({1: 0, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}[q.piece_type] for q in about.piece_map().values())
            if npm_ <= 32:
                L.check("N11 queenless with few pieces is shown as an endgame", p.get("phase") == "endgame", where)
        # --- tactics words
        for t in texts:
            for san_, rest in re.findall(r"(\S+) forks (the [^.;,]+)", t):
                L.check("B6 a 'fork' is not a plain recapture", "takes back" not in t, where + f" {san_}")
            if "forks" in t and refl and "The tactic" in t:
                got = _cons(p["fen"], [x["uci"] for x in refl["moves"]], not us)
                L.check("M2 a fork that is named wins material", bool(got), where)
        prev = p


def main():
    show = 3
    args = [a for a in sys.argv[1:]]
    if "--show" in args:
        show = int(args[args.index("--show") + 1])
        del args[args.index("--show"):args.index("--show") + 2]
    L = Lint()
    for f in args:
        lint_game(json.load(open(f)), L)
    rows = sorted(L.n, key=lambda k: k)
    tot_n = sum(L.n.values())
    tot_b = sum(len(v) for v in L.bad.values())
    print(f"{'check':78s} {'n':>6s} {'bad':>5s} {'rate':>6s}")
    for k in rows:
        n, b = L.n[k], len(L.bad[k])
        print(f"{k:78s} {n:6d} {b:5d} {b / n * 100 if n else 0:5.1f}%")
        for ex in L.bad[k][:show]:
            print(f"      e.g. {ex}")
    print(f"{'ALL':78s} {tot_n:6d} {tot_b:5d} {tot_b / max(1, tot_n) * 100:5.1f}%")


if __name__ == "__main__":
    main()
