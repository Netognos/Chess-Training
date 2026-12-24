"""The explanation layer of the coach review: what a human coach adds on top of the engine's verdicts.

    played_idea(board, move, after_result)      the idea of the move that was actually played (its own line)
    line_plan(fen, pv)                          what each side's pawns, king and pieces do along the engine line,
                                                as a concrete plan ("the a-pawn runs a5-a7; the king goes to d5 to stop
                                                the e-pawn; the rook gets behind the a-pawn")
    opening_summary(eco, name, ...)             what the opening is about in general: idea and plans from the knowledge base

Every sentence is built from a fact that can be checked on a board (a pawn that moved, a square reached, a piece
captured); nothing is said that the line or the board does not show.
"""
from __future__ import annotations

import functools
import re
from pathlib import Path
from types import SimpleNamespace

import chess

from .basics import PN, SIDE, passed as _passed



# ------------------------------------------------------------------------------------------------ the played move
def played_idea(b: chess.Board, mv: chess.Move, after, base_fen: str | None = None) -> str | None:
    """'The idea of Rd3: ...' — the move's own purpose and what its line does, read from the engine's best line after
    the move (so it is the idea the move really carries, not the one the player may have had in mind)."""
    from .line_effect import why_best
    pv = [mv.uci()] + (list(after.lines[0].pv) if after and after.lines and after.lines[0].pv else [])
    if after and after.lines:
        l0 = after.lines[0]
        cp = -(l0.cp or 0) if l0.mate is None else None
        mate = -l0.mate if l0.mate is not None else None
    else:
        cp, mate = 0, None
    fake = SimpleNamespace(pv=pv, cp=cp if cp is not None else 0, mate=mate, depth=0)
    w = why_best(b, [fake], base_fen=base_fen)
    if not w:
        return None
    return re.sub(r"^Why ", "The idea of ", w, count=1)


# ------------------------------------------------------------------------------------------------ concrete plan
def _path_front(sq: int, col: chess.Color) -> list[int]:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    rng = range(r + 1, 8) if col == chess.WHITE else range(r - 1, -1, -1)
    return [chess.square(f, rr) for rr in rng]


def _route(path: list[int]) -> str:
    """a-b-c-b-d -> a-b-d: cut the loops out of a route, so a back-and-forth is not printed as a plan."""
    out = []
    for sq in path:
        if sq in out:
            out = out[:out.index(sq) + 1]
        else:
            out.append(sq)
    return "-".join(chess.square_name(x) for x in out)


def line_plan(fen: str, pv: list[str], plies: int = 16, base_fen: str | None = None) -> dict:
    """{'white': {'text': ..., 'facts': [...], 'arrows': [...]}, 'black': {...}} — what each side does in the line."""
    b0 = chess.Board(fen)
    b = b0.copy(stack=False)
    pawns = {c: {sq: [sq] for sq in b0.pieces(chess.PAWN, c)} for c in (chess.WHITE, chess.BLACK)}
    kings = {c: [b0.king(c)] for c in (chess.WHITE, chess.BLACK)}
    pieces = {}            # start square -> path, for knights, bishops, rooks, queens
    for sq, p in b0.piece_map().items():
        if p.piece_type not in (chess.PAWN, chess.KING):
            pieces[sq] = [sq]
    where = {sq: sq for sq in b0.piece_map()}   # current square -> start square
    taken = {chess.WHITE: [], chess.BLACK: []}  # what each side captured
    king_took = {chess.WHITE: 0, chess.BLACK: 0}
    checks = {chess.WHITE: 0, chess.BLACK: 0}
    promoted = {}
    castled = {chess.WHITE: None, chess.BLACK: None}
    n = 0
    for u in pv[:plies]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        col = b.turn
        cap = b.piece_at(m.to_square)
        if b.is_en_passant(m):
            ep = chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square))
            cap = b.piece_at(ep)
            where.pop(ep, None)
        if cap:
            taken[col].append(cap.piece_type)
            if b.piece_type_at(m.from_square) == chess.KING and cap.piece_type == chess.PAWN:
                king_took[col] += 1
            where.pop(m.to_square, None)
        if b.gives_check(m):
            checks[col] += 1
        start = where.pop(m.from_square, m.from_square)
        pt = b.piece_type_at(m.from_square)
        castle = b.is_castling(m)
        if castle:
            castled[col] = "kingside" if b.is_kingside_castling(m) else "queenside"
            # the rook's start square follows it
            rf = chess.H1 if col and castled[col] == "kingside" else chess.A1 if col else chess.H8 if castled[col] == "kingside" else chess.A8
            rt = chess.F1 if col and castled[col] == "kingside" else chess.D1 if col else chess.F8 if castled[col] == "kingside" else chess.D8
            if rf in where:
                where[rt] = where.pop(rf)
                if where[rt] in pieces:
                    pieces[where[rt]].append(rt)
        b.push(m)
        n += 1
        where[m.to_square] = start
        if pt == chess.PAWN and start in pawns[col]:
            pawns[col][start].append(m.to_square)
            if m.promotion:
                promoted[start] = m.to_square
        elif pt == chess.KING:
            if castle:
                kings[col] = [m.to_square if b.king(col) is None else b.king(col)]
            else:
                kings[col].append(m.to_square)
        elif start in pieces:
            pieces[start].append(m.to_square)
    out = {}
    for col in (chess.WHITE, chess.BLACK):
        them = not col
        facts, arrows = [], []
        # pawns that ran (two squares or more, or promoted)
        for s0, path in pawns[col].items():
            if len(path) < 2:
                continue
            end = path[-1]
            if b.piece_at(end) != chess.Piece(chess.PAWN, col) and s0 not in promoted:
                continue
            dist = abs(chess.square_rank(end) - chess.square_rank(s0))
            fl = chess.FILE_NAMES[chess.square_file(end)]
            fl = chess.FILE_NAMES[chess.square_file(s0)] if chess.square_file(s0) == chess.square_file(end) else fl
            if s0 in promoted:
                facts.append((10, f"the {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)} and promotes"))
            elif dist >= 2 and _passed(b, end) and chess.square_file(end) == chess.square_file(s0):
                # "passed" only if it is passed now; one that becomes passed in the line is said to become passed
                facts.append((8, f"the passed {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)}"
                              if _passed(b0, s0) else
                              f"the {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)} and becomes passed"))
            elif dist >= 2 or chess.square_file(end) != chess.square_file(s0):
                facts.append((4, f"the {chess.FILE_NAMES[chess.square_file(s0)]}-pawn goes "
                                 f"{'-'.join(chess.square_name(x) for x in path)}"
                                 + (" (capturing)" if chess.square_file(end) != chess.square_file(s0) else "")))
            else:
                continue
            arrows.append({"from": chess.square_name(s0), "to": chess.square_name(end), "dash": True, "opacity": 0.7})
        # the king's job
        kp = kings[col]
        if len(kp) >= 2 and kp[-1] is not None and chess.square_distance(kp[0], kp[-1]) >= 2:
            k = kp[-1]
            job = ""
            enemy_passers = [sq for sq in b.pieces(chess.PAWN, them) if _passed(b, sq)]
            own_passers = [sq for sq in b.pieces(chess.PAWN, col) if _passed(b, sq)]
            stop = [sq for sq in enemy_passers if any(chess.square_distance(k, f) <= 1 for f in _path_front(sq, them)[:3])]
            escort = [sq for sq in own_passers if chess.square_distance(k, sq) <= 1]
            hit = [t for t in b.attacks(k) if b.piece_at(t) == chess.Piece(chess.PAWN, them)]
            if checks[them] >= 2:
                job = " (out of the checks)"
            elif stop:
                job = f" to stop the {chess.FILE_NAMES[chess.square_file(stop[0])]}-pawn"
            elif escort:
                job = f" to escort the {chess.FILE_NAMES[chess.square_file(escort[0])]}-pawn"
            elif hit:
                job = f" to attack the pawn on {chess.square_name(hit[0])}"
            elif king_took[col]:
                job = " to collect pawns"
            facts.append((7, f"the king goes {_route(kp)}{job}"))
            arrows.append({"from": chess.square_name(kp[0]), "to": chess.square_name(k), "dash": True, "opacity": 0.7})
        # pieces: where they end up, and why it matters
        for s0, path in pieces.items():
            if len(path) < 2 or path[-1] == s0 or b.color_at(path[-1]) != col or where.get(path[-1]) != s0:
                continue
            end = path[-1]
            pt = b.piece_type_at(end)
            role = ""
            if pt == chess.ROOK:
                fl = chess.square_file(end)
                have_now = lambda c: any(chess.square_file(q) == fl for q in b0.pieces(chess.PAWN, c))
                own_p = [sq for sq in b.pieces(chess.PAWN, col) if chess.square_file(sq) == fl and _passed(b, sq)
                         and _passed(b0, next(q for q in b0.pieces(chess.PAWN, col) if chess.square_file(q) == fl))] \
                    if have_now(col) else []
                en_p = [sq for sq in b.pieces(chess.PAWN, them) if chess.square_file(sq) == fl and _passed(b, sq)] \
                    if have_now(them) else []
                behind = lambda sq, c: (chess.square_rank(end) < chess.square_rank(sq)) == (c == chess.WHITE)
                if own_p and behind(own_p[0], col):
                    role = f" behind its passed {chess.FILE_NAMES[fl]}-pawn"
                elif en_p and behind(en_p[0], them):
                    role = f" behind the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif en_p:
                    role = f" in front of the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif chess.square_rank(end) == (6 if col == chess.WHITE else 1) and \
                        chess.square_rank(s0) != chess.square_rank(end):
                    role = " on the 7th rank"
                elif not any(b.piece_type_at(chess.square(fl, r)) == chess.PAWN for r in range(8)):
                    now_open = not any(b0.piece_type_at(chess.square(fl, r)) == chess.PAWN for r in range(8))
                    role = (f" on the open {chess.FILE_NAMES[fl]}-file" if now_open
                            else f" on the {chess.FILE_NAMES[fl]}-file, which opens in the line")
            if not role and len(path) < 3:
                continue
            if path[-1] == path[0] or _route(path).count("-") == 0:
                continue
            route = _route(path)
            facts.append((5 if role else 2, f"the {PN[pt]} goes {route}{role}"))
            arrows.append({"from": chess.square_name(s0), "to": chess.square_name(end), "dash": True, "opacity": 0.7})
        if castled[col]:
            facts.append((3, f"castles {castled[col]}"))
        if checks[col] >= 3:
            facts.append((6, f"{checks[col]} checks keep the enemy king busy"))
        # material won along the line (net, by pieces)
        from .material import outcome as _oc
        oc_ = _oc(fen, pv, col, plies=min(plies, n), base_fen=base_fen)
        if oc_.mate:
            facts.append((9, "it mates"))
        elif oc_.gain and oc_.words():
            facts.append((9, ("it wins back " if oc_.back() else "it wins ") + oc_.words()))
        facts.sort(key=lambda x: -x[0])
        txt = [f for _, f in facts[:3]]
        out["white" if col else "black"] = dict(facts=txt, arrows=arrows[:4], plies=n,
                                                text=(f"{SIDE[col]}: " + "; ".join(txt) + ".") if txt else "")
    return out


# ------------------------------------------------------------------------------------------------ lessons
# ------------------------------------------------------------------------------------------------ opening summary
@functools.lru_cache(maxsize=None)
def _profiles(name: str = "profiles.yaml") -> list[dict]:
    import yaml
    p = Path(__file__).resolve().parents[2] / "knowledge" / "openings" / name
    return yaml.safe_load(p.read_text()) if p.exists() else []


def _eco_in(eco: str, spec: str) -> bool:
    for part in re.split(r",\s*", str(spec)):
        m = re.match(r"([A-E])(\d\d)(?:[–-]([A-E])?(\d\d))?", part.strip())
        if not m:
            continue
        lo = (m.group(1), int(m.group(2)))
        hi = (m.group(3) or m.group(1), int(m.group(4))) if m.group(4) else lo
        e = (eco[0], int(eco[1:3]))
        if lo <= e <= hi:
            return True
    return False


def profile_for(eco: str | None, name: str | None = None) -> dict | None:
    """What is known about this opening: {idea, plans: {"White": [...], "Black": [...]}, rule}. A profile of the ECO range, or the
    family with the longest name that fits (`families.yaml`). A family goes first when it is written for this very variation, or when
    the ECO range belongs to another opening."""
    own = [(len(m), f) for f in _profiles("families.yaml") for m in f["match"] if (name or "").startswith(m)]
    fam = max(own, key=lambda z: z[0]) if own else None
    hits = [p for p in _profiles() if eco and re.match(r"[A-E]\d\d", eco) and _eco_in(eco, p.get("eco", ""))]
    if fam and fam[1].get("use"):
        hits, fam = [p for p in _profiles() if p["id"] == fam[1]["use"]], None
    known = hits and any(re.split(r"\W", p["name"])[0] in name for p in hits) if fam else False       # is the profile about this opening?
    if fam and (not known or ":" in max((m for m in fam[1]["match"] if name.startswith(m)), key=len)):
        return dict(idea=fam[1]["idea"], plans={"White": fam[1].get("white", []), "Black": fam[1].get("black", [])}, rule=fam[1].get("rule", ""))
    if not hits:
        return None

    def width(p):
        m = re.findall(r"[A-E](\d\d)", str(p.get("eco", "")))
        return (int(m[-1]) - int(m[0])) if len(m) >= 2 else 0
    p = min(hits, key=lambda p: (re.split(r"\W", p["name"])[0] not in (name or ""), width(p)))       # by its name, then the most specific
    return dict(idea=p.get("idea", ""), plans={"White" if p.get("side") == "w" else "Black": p.get("plans", [])}, rule="")


_BLACK_MOVE = re.compile(r"\.\.\.([a-h])(x[a-h])?([1-8])(?![0-9])")
_WHITE_CAP = re.compile(r"(?<![.A-Za-z])([a-h])x([a-h])([1-8])(?![0-9])")
_LEVER = re.compile(r"(?<![A-Za-z.])([a-h][1-8])-([a-h][1-8])(?![0-9])")


def _pawn_move_ok(b: chess.Board, col: chess.Color, f: int, to: int, capture: bool) -> bool:
    if b.piece_at(to) == chess.Piece(chess.PAWN, col):
        return True                                   # already there
    own = [q for q in b.pieces(chess.PAWN, col) if chess.square_file(q) == f]
    if not own:
        return False
    if not any((chess.square_rank(q) < chess.square_rank(to)) == (col == chess.WHITE) for q in own):
        return False
    if capture and b.color_at(to) != (not col):
        return False
    return True


def _castling_ok(text: str, b: chess.Board) -> bool:
    """A plan that castles (O-O-O, 'castle long') is only kept while that side can still castle that way; 'castling
    on opposite sides' only while the kings are not on the same wing."""
    t = text.replace("0-0", "O-O")
    if "opposite sides" in t:
        kw, kb = b.king(chess.WHITE), b.king(chess.BLACK)
        if kw is not None and kb is not None and (chess.square_file(kw) >= 4) == (chess.square_file(kb) >= 4) \
                and chess.square_file(kw) != 4 and chess.square_file(kb) != 4:
            return False
    for col, pre in ((chess.WHITE, ""), (chess.BLACK, "...")):
        if pre + "O-O-O" in t or (col == chess.WHITE and "O-O-O" in t and "...O-O-O" not in t):
            if not b.has_queenside_castling_rights(col):
                return False
    return True


_PIECE_MOVE = re.compile(r"(\.\.\.)?\b([NBRQ])x?([a-h][1-8])\b")
_BISHOP_TO = re.compile(r"(light|dark)-squared bishop[^.;]*?\b(?:to|on) ([a-h][1-8])(?:/([a-h][1-8]))?")


def _reach(b: chess.Board, col: chess.Color, pt: int, target: int, steps: int = 2,
           only: set | None = None) -> bool:
    """A piece of type pt and colour col stands on target or gets there in `steps` moves on this board (other pieces
    standing still; own pieces block, enemy pieces can be taken)."""
    starts = [sq for sq in b.pieces(pt, col) if only is None or sq in only]
    if target in starts:
        return True
    frontier = set(starts)
    seen = set(starts)
    for _ in range(steps):
        nxt = set()
        for sq in frontier:
            x = b.copy(stack=False)
            x.remove_piece_at(sq)
            x.set_piece_at(sq, chess.Piece(pt, col))
            for t in x.attacks(sq):
                if x.color_at(t) == col:
                    continue
                if t == target:
                    return True
                if t not in seen and x.piece_at(t) is None:
                    nxt.add(t)
        seen |= nxt
        frontier = nxt
    return False


def _pieces_ok(text: str, b: chess.Board) -> bool:
    """Piece moves named in a plan ('...Bf5', 'Nf3') must still be reachable: the piece is there or gets there in two
    moves. A bishop shut in by its own pawns ('...e6' in front of the c8-bishop) no longer 'gets out to f5'."""
    for m in _PIECE_MOVE.finditer(text):
        col = chess.BLACK if m.group(1) else chess.WHITE
        pt = {"N": chess.KNIGHT, "B": chess.BISHOP, "R": chess.ROOK, "Q": chess.QUEEN}[m.group(2)]
        if not b.pieces(pt, col):
            return False
        if not _reach(b, col, pt, chess.parse_square(m.group(3))):
            return False
    for m in re.finditer(r"([Kk]night|[Bb]ishop|[Rr]ook)[^.;]*?\b([a-h][1-8])-([a-h][1-8])", text):      # a route starts where the piece stands
        pc = b.piece_at(chess.parse_square(m.group(2)))
        if pc is None or chess.piece_name(pc.piece_type) != m.group(1).lower():
            return False
    for m in _BISHOP_TO.finditer(text):
        sqs = [chess.parse_square(x) for x in m.groups()[1:] if x]
        light = m.group(1) == "light"
        ok = False
        home = {chess.C1, chess.F1, chess.C8, chess.F8}
        shade = [(col, {q for q in b.pieces(chess.BISHOP, col)
                        if ((chess.square_file(q) + chess.square_rank(q)) % 2 == 1) == light}) for col in chess.COLORS]
        # a bishop still at home is the one the sentence is about ("gets out to f5"): judge that one
        stuck = [(col, {q for q in m_ if q in home}) for col, m_ in shade if any(q in home for q in m_)]
        for col, mine in (stuck or shade):
            if mine and any(_reach(b, col, chess.BISHOP, t, 2, mine) for t in sqs):
                ok = True
        if not ok:
            return False
    return True


def _feasible(text: str, b: chess.Board) -> bool:
    """A plan sentence that names pawn moves ('...dxc4 and ...b5', 'exd5', 'c4-c5') is kept only if every such pawn
    move is still possible: a pawn of that side on the file, behind the target, and for a capture something to take.
    Plain squares ('the pawn on d6') are not moves and are not checked here."""
    text = text.replace("–", "-").replace("—", "-")
    if not _castling_ok(text, b):
        return False
    if not _pieces_ok(text, b):
        return False
    for m in _BLACK_MOVE.finditer(text):
        f = "abcdefgh".index(m.group(1))
        to = chess.square("abcdefgh".index(m.group(2)[1]) if m.group(2) else f, int(m.group(3)) - 1)
        if not _pawn_move_ok(b, chess.BLACK, f, to, bool(m.group(2))):
            return False
    for m in _WHITE_CAP.finditer(text):
        f = "abcdefgh".index(m.group(1))
        to = chess.square("abcdefgh".index(m.group(2)), int(m.group(3)) - 1)
        if not _pawn_move_ok(b, chess.WHITE, f, to, True):
            return False
    for m in _LEVER.finditer(text):
        fr, to = chess.parse_square(m.group(1)), chess.parse_square(m.group(2))
        if chess.square_file(fr) != chess.square_file(to):
            continue                                  # a chain like d4-e5, not a move
        col = chess.WHITE if chess.square_rank(to) > chess.square_rank(fr) else chess.BLACK
        if not _pawn_move_ok(b, col, chess.square_file(fr), fr, False):
            return False
    # a wing attack on the enemy king needs the enemy king on that wing (castled long changes the plans)
    for m in re.finditer(r"(White|Black)[^.;]*?\b(storms?|attacks?|pawn storm|pushes)[^.;]*?\b(kingside|queenside)", text):
        att = chess.WHITE if m.group(1) == "White" else chess.BLACK
        ek = b.king(not att)
        if ek is not None and not b.has_castling_rights(not att):
            on_k = chess.square_file(ek) >= 5
            on_q = chess.square_file(ek) <= 2
            if (m.group(3) == "kingside" and on_q) or (m.group(3) == "queenside" and on_k):
                return False
    ms_ = re.search(r"\b(kingside|queenside) (pawn )?storm|storm(s)? (on|against) the (kingside|queenside)", text)
    if ms_ and not re.search(r"\b(White|Black)\b", text):
        wing_ = ms_.group(1) or ms_.group(5)
        att = chess.BLACK if "..." in text else chess.WHITE
        ek = b.king(not att)
        if ek is not None and not b.has_castling_rights(not att):
            if (wing_ == "kingside" and chess.square_file(ek) <= 2) or (wing_ == "queenside" and chess.square_file(ek) >= 5):
                return False
    # "the c5 break" / "the ...c5 break": some pawn of that file must still exist for the side (or either side if
    # the side is not marked)
    for m in re.finditer(r"(\.\.\.)?\b([a-h])([1-8]) break", text):
        f = "abcdefgh".index(m.group(2))
        cols = [chess.BLACK] if m.group(1) else [chess.WHITE, chess.BLACK]
        if not any(any(chess.square_file(q) == f for q in b.pieces(chess.PAWN, c)) for c in cols):
            return False
    return True


def opening_summary(eco: str | None, name: str | None, structure: str | None = None, board: chess.Board | None = None,
                    early: chess.Board | None = None) -> dict | None:
    """{name, eco, text, plans: {"White": [...], "Black": [...]}, rule}: only what still fits the board at the end of the opening."""
    prof = profile_for(eco, name)
    if not (prof or name):
        return None
    if prof and re.search(r"French.*Exchange", name or ""):    # no chain and no e5 pawn: the family text is about another position
        prof = dict(prof, idea="Both sides trade in the centre, so the pawns are symmetric and the e-file is open: development, active pieces and the open file decide.",
                    plans={"White": ["castle early and bring a rook to the e-file", "active bishops: Bd3 and Bg5"], "Black": ["castle early and bring a rook to the e-file", "active bishops: ...Bd6 and ...Bg4"]}, rule="")
    lines = [f"{name}" + (f" ({eco})" if eco else "") + "."] if name else []
    plans: dict = {}
    if prof:
        if board is not None and "Gambit" in (name or "") and "gambit" not in (prof["idea"] + str(prof.get("name", ""))).lower():      # the family text does not fit a gambit inside it
            n = [len((early or board).pieces(chess.PAWN, c)) for c in (True, False)]
            if n[0] != n[1]:
                gives, takes = ("White", "Black") if n[0] < n[1] else ("Black", "White")
                return dict(name=name, eco=eco, text=" ".join(lines + [f"{gives} gives a pawn to bring the pieces out faster" + (f" and to attack before {takes} has castled." if (early or board).king(takes == "White") in (chess.E1, chess.E8) else ".")]),
                            plans={gives: ["quick development and threats against the weak point next to the king: every quiet move makes the pawn count more"], takes: ["finish development and castle first; giving the pawn back is fine if it ends the attack"]}, rule="In a gambit time counts more than material: ask at every move who is ahead in development.")
        idea = prof["idea"].strip()
        if board is not None:
            sents = re.split(r"(?<=[.;])\s+", idea)
            idea = " ".join(x for n, x in enumerate(sents) if (n == 0 or _feasible(x, board)) and not (
                re.match(r"In (the )?[A-Z]", x) and not all(w in (name or "") for w in re.findall(r"[A-Z][a-z]+", x.split("(")[0]) if w not in ("In", "The"))))
        lines.append(idea)
        named = ["Carlsbad", "IQP", "isolated", "Maroczy", "Hedgehog", "Stonewall", "hanging pawns", "minority attack", "French chain", "King's Indian"]
        # a plan named after another variation or system ("Tartakower (...b6) or Lasker (...Ne4) systems") only belongs to that variation
        ctx = f"{name or ''} {structure or ''}"
        for who, ps in prof["plans"].items():
            got = [x for x in ps if board is None or _feasible(x, board) and not any(n.lower() in x.lower() and n.lower() not in (structure or "").lower() for n in named)
                   and all(any(z.piece_type_at(chess.parse_square(q)) == chess.PAWN for z in (board, early or board)) for q in re.findall(r"\bthe ([a-h][1-8]) pawn", x))
                   and all(w in ctx for w in re.findall(r"\b[A-Z][a-z]{3,}\b", x[1:]) if w not in ("White", "Black"))]
            if got:
                plans[who] = got[:3]
    return dict(name=name, eco=eco, text=" ".join(x for x in lines if x), plans=plans, rule=(prof or {}).get("rule", ""))


def opening_of(g: dict) -> dict | None:
    """`opening_summary` for a review: the ECO of the game file when it has one, the board where the opening ended."""
    from . import structures as ST
    plies, op, h = g["plies"], g.get("opening") or {}, g.get("headers") or {}
    eco = h["ECO"] if re.match(r"[A-E]\d\d$", h.get("ECO") or "") else op.get("eco")
    i = min((v for v in (g.get("phase_start") or {}).values() if v is not None), default=len(plies))
    b = chess.Board(plies[min(i, len(plies) - 1)]["fen"])
    if i >= len(plies):
        b.push(chess.Move.from_uci(plies[-1]["uci"]))
    names = ST.named_structures(b)
    tu = op.get("theory_until")
    early = chess.Board(plies[min(tu, len(plies) - 1)]["fen"]) if isinstance(tu, int) else b
    return opening_summary(eco, op.get("name"), names[0]["name"] if names else None, b, early)
