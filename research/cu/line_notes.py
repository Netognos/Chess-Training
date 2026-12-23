"""One short sentence for every move of a shown line that does something concrete, with arrows for the board.

Every note is read off the board before and after that single move, so it can be checked there. A move without a
concrete effect gets no note: silence is better than filler.
"""
from __future__ import annotations

import re

import chess

from .positional import PN, VAL, safe_squares
from .material import outcome
from .tactic_words import see_square

GREEN, RED, BLUE = "#15781B", "#c0392b", "#1f6fd1"
SIDE = {True: "White", False: "Black"}


def _nm(b: chess.Board, s: int) -> str:
    return f"the {PN[b.piece_type_at(s)]} on {chess.square_name(s)}"


def _arrow(a: int, t: int, color: str) -> dict:
    return {"from": chess.square_name(a), "to": chess.square_name(t), "color": color, "opacity": 0.85}


def _hanging(b: chess.Board, c: chess.Color) -> dict:
    """{square: material the other side can win there} for the pieces of colour c."""
    out = {}
    for s in chess.SquareSet(b.occupied_co[c]):
        if b.piece_type_at(s) != chess.KING and b.is_attacked_by(not c, s):
            v = see_square(b, s, not c)
            if v > 0:
                out[s] = v
    return out


def _mate_threat(b: chess.Board) -> chess.Move | None:
    """b: the opponent is to move. The mate in one the side that just moved now threatens."""
    if b.is_check():
        return None
    x = b.copy(stack=False)
    x.push(chess.Move.null())
    for m in x.legal_moves:
        if x.gives_check(m):
            x.push(m)
            if x.is_checkmate():
                return m
            x.pop()
    return None


def _passed(b: chess.Board, s: int) -> bool:
    from .positional import _passed as P
    return P(b, s)


def note(b: chess.Board, m: chess.Move, prev: chess.Move | None = None, prev_capture: bool = False) -> tuple[str, list, int]:
    """(sentence without the move's name, arrows, weight 0-9). weight >= 3: worth showing in a short summary."""
    c, a = b.turn, b.copy(stack=False)
    pt, to = b.piece_type_at(m.from_square), m.to_square
    a.push(m)
    if a.is_checkmate():
        return "mate", [_arrow(to, a.king(not c), RED)], 9
    if b.is_castling(m):
        return "castles", [], 1
    parts, arrows, w = [], [], 0
    before, after = _hanging(b, not c), _hanging(a, not c)
    mine0 = _hanging(b, c)
    if m.promotion:
        parts.append(f"promotes to a {PN[m.promotion]}")
        w = 8
    elif b.is_capture(m):
        cap = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(to)
        back = see_square(a, to, not c)                 # what the opponent gets by taking back
        gain = VAL[cap] - back
        if prev is not None and prev_capture and prev.to_square == to:
            parts.append("takes back")
            w = 1
        elif gain >= 1:
            parts.append(f"wins the {PN[cap]}" if back <= 0 else f"takes the {PN[cap]}" if cap == pt or VAL[pt] > VAL[cap] else f"wins a {PN[cap]} for a {PN[pt]}")
            w = 5 if gain >= 2 else 3
        elif gain <= -2 and not after:
            parts.append(f"gives the {PN[pt]} for the {PN[cap]}")
            w = 5
        else:
            parts.append(f"trades {'pawns' if cap == pt == chess.PAWN else PN[pt] + 's' if cap == pt else 'the ' + PN[pt] + ' for the ' + PN[cap]}"
                         if back > 0 else f"takes the {PN[cap]}")
            w = 1
    # what is attacked now and was not in danger before
    new = [s for s in after if (s not in before or after[s] > before[s] + 1) and VAL[a.piece_type_at(s)] >= 3]
    if see_square(a, to, not c) > 0:                      # the moved piece itself can simply be taken: no real threat
        new = [s for s in new if to not in a.attackers(c, s)]
    new.sort(key=lambda s: -VAL[a.piece_type_at(s)])
    chk = a.is_check()
    if new:
        direct = [s for s in new if to in a.attackers(c, s)]
        opened = [s for s in new if s not in direct and any(x in b.pieces(chess.ROOK, c) | b.pieces(chess.BISHOP, c) | b.pieces(chess.QUEEN, c)
                                                         and s not in b.attacks(x) for x in a.attackers(c, s))]
        trapped = [s for s in direct if a.piece_type_at(s) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) and not chk and
                   VAL[a.piece_type_at(s)] > VAL[a.piece_type_at(to)] and not safe_squares(a, s)
                   and see_square(a, to, not c) <= 0]
        if trapped:
            parts.append(f"traps {_nm(a, trapped[0])}")
            arrows.append(_arrow(to, trapped[0], RED))
            w = max(w, 8)
        elif direct:
            t = " and ".join(_nm(a, s) for s in direct[:2])
            parts.append(f"{'gives check and attacks' if chk else 'attacks'} {t}" + (" at the same time" if len(direct) > 1 else ""))
            arrows += [_arrow(to, s, RED) for s in direct[:2]]
            w = max(w, 7 if chk or len(direct) > 1 else 5)
            chk = False
        elif opened:
            s = opened[0]
            x = next(x for x in a.attackers(c, s) if x != to and s not in b.attacks(x))
            parts.append(f"opens the line of {_nm(a, x)} to {_nm(a, s)}" + (", with check" if chk else ""))
            arrows.append(_arrow(x, s, RED))
            w, chk = max(w, 7), False
    # a new pin to the king
    if not new:
        for s in a.pieces(chess.KNIGHT, not c) | a.pieces(chess.BISHOP, not c) | a.pieces(chess.ROOK, not c) | a.pieces(chess.QUEEN, not c):
            if a.is_pinned(not c, s) and not b.is_pinned(not c, s) and to in a.pin(not c, s) and see_square(a, to, not c) <= 0:
                parts.append(f"pins {_nm(a, s)} to the king")
                arrows.append(_arrow(to, a.king(not c), RED))
                w = max(w, 5)
                break
    mt = _mate_threat(a)
    if mt is not None and see_square(a, to, not c) <= 0 and _mate_threat_was(b, c) is None:
        x = a.copy(stack=False)
        x.push(chess.Move.null())
        parts.append(f"threatens {x.san(mt)}")
        arrows.append(_arrow(mt.from_square, mt.to_square, RED))
        w = max(w, 7)
    elif chk and not parts:
        parts.append("gives check")
        w = max(w, 1)
    if not parts and pt != chess.PAWN:
        lp = [s for s in after if s not in before and a.piece_type_at(s) == chess.PAWN and to in a.attackers(c, s)]
        if lp and see_square(a, to, not c) <= 0:
            parts.append(f"attacks the loose pawn on {chess.square_name(lp[0])}")
            arrows.append(_arrow(to, lp[0], RED))
            w = max(w, 3)
    # saving something
    if not parts and mine0 and not b.is_check():
        still = _hanging(a, c)
        s = max(mine0, key=lambda q: mine0[q])
        if mine0[s] >= 1 and not still:
            if s == m.from_square:
                parts.append(f"brings the {PN[pt]} to safety")
            elif a.piece_at(s) == b.piece_at(s):
                if to in a.attackers(c, s):
                    parts.append(f"defends {_nm(a, s)}")
                    arrows.append(_arrow(to, s, GREEN))
                else:
                    parts.append(f"covers {_nm(a, s)}")
            w = max(w, 3)
    if pt == chess.PAWN and not m.promotion and _passed(a, to):
        r = chess.square_rank(to) if c else 7 - chess.square_rank(to)
        if m.from_square in b.pieces(chess.PAWN, c) and not _passed(b, m.from_square):
            parts.append(f"makes a passed pawn on {chess.square_name(to)}")
            w = max(w, 5)
        elif r >= 4 and not parts:
            left = 7 - r
            parts.append(f"pushes the passed pawn: {left} step{'s' if left > 1 else ''} from promotion")
            w = max(w, 4)
    if not parts and pt == chess.ROOK and (chess.square_rank(to) if c else 7 - chess.square_rank(to)) == 6 and see_square(a, to, not c) <= 0:
        t = [s for s in a.attacks(to) if a.color_at(s) == (not c) and chess.square_rank(s) == chess.square_rank(to) and a.piece_type_at(s) != chess.KING]
        if t:
            parts.append(f"reaches the 7th rank and attacks {_nm(a, t[0])}")
            arrows.append(_arrow(to, t[0], RED))
            w = max(w, 4)
    return ", ".join(parts[:2]), arrows, w


def _mate_threat_was(b: chess.Board, c: chess.Color) -> chess.Move | None:
    """The mate in one that c already had on the board before the move (then the move did not create it)."""
    for m in b.legal_moves:
        if b.gives_check(m):
            x = b.copy(stack=False)
            x.push(m)
            if x.is_checkmate():
                return m
    return None


def _bal(b: chess.Board, c: chess.Color) -> int:
    return sum(v * (len(b.pieces(t, c)) - len(b.pieces(t, not c))) for t, v in VAL.items() if t != chess.KING)


def _stays_won(b: chess.Board, moves: list) -> bool:
    """The side to move is still ahead by what it won after each of the opponent's next two answers in the line."""
    c, x, start = b.turn, b.copy(stack=False), _bal(b, b.turn)
    for k, y in enumerate(moves[:5]):
        m = chess.Move.from_uci(y["uci"])
        if m not in x.legal_moves:
            break
        x.push(m)
        if k % 2 and _bal(x, c) - start < 1:
            return False
    return True


def annotate(line: dict, plies: int = 12) -> None:
    """Adds note / arrows / w to the moves of a stored line (in place)."""
    b = chess.Board(line["start"])
    prev, pc = None, False
    for k, x in enumerate(line.get("moves", [])):
        for f in ("note", "arrows", "w"):
            x.pop(f, None)
        m = chess.Move.from_uci(x["uci"])
        if m not in b.legal_moves:
            return
        if k < plies:
            t, ar, w = note(b, m, prev, pc)
            if t.startswith("wins ") and not _stays_won(b, line["moves"][k:k + 6]):
                cap = b.piece_type_at(m.to_square) or chess.PAWN       # the line gives it back: no more than a capture
                t, w = re.sub(r"^wins [^,]*", f"takes the {PN[cap]}", t), (w if "," in t else 1)
            if t.startswith("wins ") and k and pc and prev.to_square != m.to_square:
                # the opponent has just taken something elsewhere: this is the other half of an exchange
                y = chess.Board(line["start"])
                y0 = y.copy(stack=False)
                for z in line["moves"][:k - 1]:
                    y.push(chess.Move.from_uci(z["uci"]))
                lost = VAL[y.piece_type_at(prev.to_square) or chess.PAWN]
                if lost >= 3:
                    cap = b.piece_type_at(m.to_square) or chess.PAWN
                    net = outcome(y0.fen(), [z["uci"] for z in line["moves"]], b.turn, plies=k + 1).net
                    t = f"takes the {PN[cap]} in return" + (f", and {'White' if b.turn else 'Black'} is {'a pawn' if net == 1 else 'two pawns' if net == 2 else 'a piece' if net in (3, 4) else 'a rook or more'} ahead" if net >= 1 else "")
                    w = 6 if net >= 2 else 2
            nx = line["moves"][k + 1]["uci"] if k + 1 < len(line["moves"]) else ""
            if "passed pawn on" in t and nx[2:4] == chess.square_name(m.to_square):
                t = re.sub(r"(, )?makes a passed pawn on [a-h][1-8]", "", t)          # it is taken at once
            if t:
                x["note"], x["w"] = t, w
                if ar:
                    x["arrows"] = ar
        prev, pc = m, b.is_capture(m)
        b.push(m)


def summary(line: dict, first: int = 0, most: int = 3, upto: int = 9) -> str:
    """'22...Rd8 attacks the queen on d2; 24.Qc1 brings the queen to safety': the critical moves of a line, in order."""
    b = chess.Board(line["start"])
    got = []
    for k, x in enumerate(line.get("moves", [])[:upto]):
        m = chess.Move.from_uci(x["uci"])
        if m not in b.legal_moves:
            break
        if k >= first and x.get("w", 0) >= 3:
            got.append((k, x["w"], f"{b.fullmove_number}{'.' if b.turn else '...'}{x['san']} {x['note']}"))
        b.push(m)
    best = sorted(sorted(got, key=lambda g: (-g[1], g[0]))[:most])
    return "; ".join(g[2] for g in best)


# ------------------------------------------------------------------ what goes into the review
_BARE = re.compile(r"^[^:]+: (after it .* is [^;]*; with .*|.* was (a little more precise|(clearly )?better)( \([^)]*\))?)\.$")


_RESTATES = re.compile(r"^[^:]+: ((takes|takes back|trades|improves) the \w+( with check)?|check|gives check|gets out of check|"
                       r"it leaves the opponent an isolated pawn on [a-h][1-8])\.$")


def _line(p: dict, kind: str) -> dict | None:
    return next((x for x in p.get("lines", []) if x.get("kind") == kind), None)


def critical(p: dict, missed: bool, said: str = "", most: int = 2) -> str:
    """The critical moves of the line that explains this move, without what the text already says."""
    mover = p["color"] == "w"
    for kind, who in ((("best", mover),) if missed else (("refutation", not mover), ("best", mover))):
        ln = _line(p, kind)
        if not ln:
            continue
        b, got = chess.Board(ln["start"]), []
        for k, x in enumerate(ln["moves"][:9]):
            m = chess.Move.from_uci(x["uci"])
            if m not in b.legal_moves:
                break
            nt = x.get("note", "")
            if b.turn == who and (kind == "best" or k) and x.get("w", 0) >= (3 if k <= 4 else 5) and \
                    not re.search(r"^(covers|defends)|to safety", nt) and nt not in said and \
                    not (k <= 1 and re.search(r"(?<!\w)" + re.escape(x["san"].rstrip("+#")) + r"(?!\w)", said) and re.search(r"loses|wins|mate", said)) and \
                    not any(g[3] == nt for g in got):
                got.append((k, x["w"], f"{b.fullmove_number}{'.' if b.turn else '...'}{x['san']} {nt}", nt))
            b.push(m)
        # the first concrete thing that happens, then the heaviest one after it
        if got:
            keep = [got[0]] + sorted(got[1:], key=lambda g: (-g[1], g[0]))[:most - 1]
            lead = ""
            if keep[0][0] > 1 or (kind == "refutation" and keep[0][0] > 0) or (kind == "best" and not missed and keep[0][0]):
                b = chess.Board(ln["start"])            # from the move itself to the first critical one: nobody has to guess the line
                seq = []
                for k, x in enumerate(ln["moves"][:keep[0][0]]):
                    seq.append((f"{b.fullmove_number}{'.' if b.turn else '...'}" if b.turn or not k else "") + x["san"])
                    b.push(chess.Move.from_uci(x["uci"]))
                lead = f"after {' '.join(seq)}: "
            out, b, pre, last = [], chess.Board(ln["start"]), {}, None
            for k, x in enumerate(ln["moves"][:9]):
                pre[k] = f"{b.fullmove_number}{'.' if b.turn else '...'}{x['san']}"
                b.push(chess.Move.from_uci(x["uci"]))
            for g in sorted(keep):
                gap = last is not None and g[0] - last > 1
                between = [pre[j] if j == last + 1 or "..." not in pre[j] else pre[j].split("...")[1] for j in range(last + 1, g[0])] if gap else []
                txt = g[2] if not (gap and g[0] - last <= 4 and "..." in g[2].split(" ")[0]) else g[2].split("...", 1)[1]
                out.append((f"then {' '.join(between)} and " if gap and g[0] - last <= 4 else "later " if gap else "") + txt)
                last = g[0]
            return lead + "; ".join(out)
    return ""


def ask(p: dict, missed: bool) -> str:
    """The question that would have led to the right move; its answer is in the shown line, never invented."""
    mover = p["color"] == "w"
    you, opp = SIDE[mover], SIDE[not mover]
    best, ref = _line(p, "best"), _line(p, "refutation")
    b = chess.Board(p["fen"])
    if best and best["moves"] and missed:
        x = best["moves"][0]
        m = chess.Move.from_uci(x["uci"])
        nt = x.get("note", "")
        if b.is_castling(m):
            return "Is my king safe enough to start something else?"
        if b.is_capture(m):
            return f"Which of {opp}'s pieces or pawns can {you} take, and what happens after each capture?"
        if b.gives_check(m):
            return f"Which checks does {you} have, and what does each one attack?"
        if "attacks" in nt or "threatens" in nt or "line of" in nt:
            return f"Which quiet move attacks something, so that {opp} has to react?"
        return ""
    if ref and len(ref["moves"]) > 1:
        x = ref["moves"][1]
        nt = x.get("note", "")
        a = b.copy(stack=False)
        a.push(chess.Move.from_uci(p["uci"]))
        r = chess.Move.from_uci(x["uci"])
        if r not in a.legal_moves:
            return ""
        al = (p.get("alternatives") or [{}])[0].get("uci")
        more = ""
        if al and al != p["uci"]:
            from .consequence import prevents
            if prevents(p["fen"], al, [z["uci"] for z in ref["moves"]], [z["uci"] for z in (best or {}).get("moves", [])]):
                more = f" And which move takes that away from {opp} first?"
        if a.gives_check(r):
            return f"After {p['san']}, which checks does {opp} have?" + more
        if a.is_capture(r):
            return f"After {p['san']}, what can {opp} take, and what follows?" + more
        if "attacks" in nt or "threatens" in nt or "line of" in nt or "pins" in nt:
            return f"After {p['san']}, what can {opp} attack with the next move?" + more
        if a.piece_type_at(r.from_square) == chess.PAWN:
            return f"After {p['san']}, which pawn move does {opp} want to play?" + more
    return ""


def easier(p: dict) -> str:
    """A move that people of this level find more easily than the engine's first choice, and that is as good."""
    h, al = p.get("human") or {}, p.get("alternatives") or []
    if not al or not h.get("top") or p.get("cls") not in ("inaccuracy", "mistake", "blunder"):
        return ""
    wp = lambda x: x["eval"]["wp"] if p["color"] == "w" else 100 - x["eval"]["wp"]
    for san, pr in h["top"]:
        if san in (al[0]["san"], p["san"]) or pr < 0.12 or pr < 1.5 * (h.get("best_p") or 0):
            continue
        a = next((x for x in al if x.get("san") == san), None)
        if a and wp(al[0]) - wp(a) <= 4:
            return f"{san} is easier to find (about {round(100 * pr)}% of players rated around {h['elo']} play it) and about as good."
    return ""


def _trap(p: dict, said: str) -> str:
    """'it lets the bishop on b3 be trapped (4...b5 5.Bb3 c4)': when the refutation traps a piece within three moves and wins it."""
    ln = _line(p, "refutation")
    if not ln or "mate" in said or p.get("cls") not in ("mistake", "blunder") or re.search(r"loses (a|the) (rook|queen|knight|bishop)", said):
        return ""
    b, seq = chess.Board(ln["start"]), []
    for k, x in enumerate(ln["moves"][:6]):
        seq.append((f"{b.fullmove_number}{'.' if b.turn else '...'}" if b.turn or not k else "") + x["san"])
        r = re.search(r"traps the (\w+) on ([a-h][1-8])", x.get("note", ""))
        if r and k % 2:
            sq = r[2]
            for y in ln["moves"][k + 1:k + 6]:            # the line must really win it
                if y["uci"][:2] == sq:
                    sq = y["uci"][2:4]
                elif y["uci"][2:4] == sq and "x" in y["san"]:
                    return f"it lets the {r[1]} on {r[2]} be trapped ({' '.join(seq)})"
        b.push(chess.Move.from_uci(x["uci"]))
    return ""


def _plain(t: str, p: dict) -> str:
    """Wording that is true but says it the hard way."""
    t = re.sub(r"allows a forced mate, starting with (\S+#)", r"allows mate in one: \1", t)
    return re.sub(rf"; the \w+ no longer guards {p['uci'][2:4]}(?=[,.;])", "", t)      # the square it just moved to


def _goes(plies: list, p: dict, target: str) -> bool:
    """The piece that moves with p really reaches the target square within its side's next six moves."""
    k = next(j for j, q in enumerate(plies) if q is p)
    s = p["uci"][2:4]
    for q in plies[k + 1:k + 13]:
        if s == target:
            return True
        if q["uci"][:2] == s:
            s = q["uci"][2:4]
        elif q["uci"][2:4] == s:
            return False
    return s == target


def annotate_game(g: dict) -> None:
    for p in g["plies"]:
        for ln in p.get("lines", []):
            if ln.get("kind") in ("best", "refutation", "tactic"):
                annotate(ln)


def decorate(g: dict, views: list) -> None:
    """After the coach view is built: critical moves, the question to ask, an easier move; bare evaluations get a reason."""
    for p in g["plies"]:
        for k in ("easier", "critical"):
            p.pop(k, None)
        r = re.search(r"\b(takes|contests) the open ([a-h])-file", p.get("short") or "")
        if r and f": {r.group(0)}" in p["short"].replace("the rook ", "").replace("it ", ""):     # the move itself: who else is on that file now?
            a = chess.Board(p["fen"])
            a.push(chess.Move.from_uci(p["uci"]))
            f = ord(r.group(2)) - 97
            foe = any(chess.square_file(x) == f for x in a.pieces(chess.ROOK, a.turn) | a.pieces(chess.QUEEN, a.turn))
            p["short"] = p["short"].replace(r.group(0), f"{'contests' if foe else 'takes'} the open {r.group(2)}-file")
        if p.get("cls") not in ("inaccuracy", "mistake", "blunder"):
            r = re.search(r": it sends the \w+ ((?:[a-h][1-8]-)+)([a-h][1-8])", p.get("short") or "")
            if r and not _goes(g["plies"], p, r.group(2)):
                p["short"] = f"{p['san']}."             # an engine route the piece did not follow in the game
            b = chess.Board(p["fen"])
            m0 = chess.Move.from_uci(p["uci"])
            j = g["plies"].index(p)
            pm = chess.Move.from_uci(g["plies"][j - 1]["uci"]) if j else None
            pc = bool(j) and chess.Board(g["plies"][j - 1]["fen"]).is_capture(pm)
            nt, _, nw = note(b, m0, pm, pc)
            p["plain"] = nt                              # what the move does, for the one-move card of the app
            if nw >= 3 and not nt.startswith(("covers", "defends")) and "to safety" not in nt and re.search(r"out of attack\.$", p.get("short") or ""):
                p["short"] = p["short"][:-1] + f" and {nt}."
            if _RESTATES.match(p.get("short") or "") and p.get("symbol") != "!":
                p["short"] = f"{p['san']}."             # the comment only says again what the move is
            continue
        e = easier(p)
        if e:
            p["easier"] = e
        sh = p.get("short") or ""
        # the reply only steps out of an attack: that is no reason
        sh = re.sub(r"it allows (\S+); \1 (?:moves the attacked \w+ to safety|brings the \w+ to safety); ", "", sh)
        a = chess.Board(p["fen"])
        a.push(chess.Move.from_uci(p["uci"]))
        sh = _plain(sh, p)
        if a.is_stalemate():
            al = (p.get("alternatives") or [{}])[0].get("san")
            sh = f"{p['san']}: stalemate! The game is a draw at once" + (f"; {al} still wins." if al and "missed chance" in sh else ".")
        p["short"] = sh
        trap = _trap(p, sh)
        if trap:
            p["short"] = sh = f"{p['san']}{p['symbol'] if p.get('symbol') in ('?', '??', '?!') else ''}: {trap}."
            p["trap"] = trap
        if _BARE.match(sh):
            c = critical(p, False, sh, most=1)
            if c:
                p["short"] = sh[:-1] + "; " + c + "."
    for v in views:
        # how human a move is: only where it matters most, or it becomes a refrain
        hum = sorted((m for m in v["moments"] if m.get("human") and m["kind"] != "good"), key=lambda m: -float(m.get("loss") or 0))
        for m in hum[4:]:
            m["text"] = re.sub(r"\s{2,}", " ", m["text"].replace(m.pop("human"), "")).strip()
        for m in v["moments"]:
            if m["kind"] in ("good", "drift", "plan") or m.get("idx") is None:
                continue
            p = g["plies"][m["idx"]]
            m["text"] = re.sub(r"It allows (\S+); \1 (?:moves the attacked \w+ to safety|brings the \w+ to safety); (\S)", lambda r: r.group(2).upper(), m["text"])
            m["text"] = _plain(m["text"], p)
            if p.get("trap"):
                m["text"] = p["trap"][0].upper() + p["trap"][1:] + "." + (f" {m['better']} was the move." if m.get("better") else "")
            if "stalemate!" in (p.get("short") or ""):
                m["text"] = "S" + p["short"].split(": ", 1)[1][1:]
                continue
            miss = m["kind"] == "missed"
            c = critical(p, miss, m["text"])
            if c and c.split(": ", 1)[-1].split(";")[0] not in m["text"]:
                m["critical"] = c
                # a square count says less than what really happens in the line
                t = re.sub(r" \(it leaves the \w+ on \w\d with (?:\d|no) safe squares?\)", "", m["text"])
                m["text"] = re.sub(r"(was (?:clearly )?better): restricts the [^.;]*?\([^)]*\)", r"\1", t)
            q = ask(p, miss)
            if q:
                m["ask"] = q
                m["rule"] = ""                         # the question replaces the general rule: one of the two is enough
            if p.get("easier") and "players at this level would play" not in m["text"] and "fine too" not in m["text"]:
                m["text"] = m["text"].rstrip() + " " + p["easier"]
            if m.get("puzzle") and q and not miss:
                m["puzzle"]["hint"] = q
