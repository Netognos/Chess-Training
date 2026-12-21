"""The coach view: the short version of a review that a player reads first.

Built only from facts the review already checked (evaluations, the engine lines, cu.material, tactic motifs):
- story: 3-6 sentences on how the game went (opening result, the swings, the decisive moment, how it ended);
- moments: 5-8 key moments, each with a plain reason, the better move, a short line, a reusable rule and a puzzle;
  repeated misses of the same target are grouped into one moment;
- lessons: up to 3 per player, always including the player's biggest mistake;
- per move: p["short"], one plain sentence shown by default (the details stay in p["text"]).

No sentence here may state material, threats or mates that cu.material / tactic_words did not confirm on the line.
"""
from __future__ import annotations

import re

import chess

from .material import outcome
from .tactic_words import motif

SIDE = {"w": "White", "b": "Black"}
BANDS = [(85, "winning"), (65, "clearly better"), (55, "slightly better"), (45, "about equal"),
         (35, "slightly worse"), (15, "clearly worse"), (-1, "losing")]

RULES = {
    "mate": "Before every move, look at all the opponent's checks: a mate in reply ends the game.",
    "forcing": "Before you move, list the opponent's checks and captures in reply. One of them was the answer here.",
    "tactic": "After your move, look for the opponent's forks, pins and discovered attacks.",
    "missed": "When an enemy piece or pawn is loose, look at the capture first: free material is the first thing to check.",
    "missed_mate": "Look at your own checks first: a forcing line can end the game.",
    "pawn_ending": "Before trading the last pieces, count the pawn ending: once it is lost, nothing can save it.",
    "queen_trade": "Keep the queens on while the enemy king is exposed; trade them when the enemy king is safe.",
    "endgame": "In the endgame every tempo counts: compare the active moves before you choose.",
    "plan": "When nothing is forcing, improve your worst piece before starting play elsewhere.",
    "quiet_threat": "Before you move, ask what the opponent threatens next: a quiet move can win material too.",
    "check_reply": "When you are in check, compare every way out (block, capture, king move) before choosing.",
    "guard": "Before you move a piece, check what it was guarding: a defender that walks away leaves something loose.",
    "opening_queen": "In the opening, keep the queen out of the way until your pieces are out: a queen move can leave something unguarded.",
    "pawn_cover": "A pawn can never move back: before you push one, check which squares it stops guarding and who can use them.",
    "king_centre": "Castle before the centre opens: a king left in the middle gets hit by checks that win time or material.",
    "missed_check": "Look at your checks first: a check can win material.",
    "missed_quiet": "Look for moves that attack something: a quiet attack can win material.",
    "endgame_king": "In the endgame the king is a fighting piece: bring it to the action.",
    "endgame_rook": "In the endgame, put the rook where it is active: behind passed pawns, on open files or the 7th rank.",
    "endgame_pawn": "In the endgame, passed pawns must be pushed; every tempo counts.",
}
HINTS = {
    "mate": "The opponent has a strong check.",
    "forcing": "What does the opponent's best capture or check do here?",
    "tactic": "Look for a fork, pin or discovered attack.",
    "missed": "Something is loose. Look at every capture.",
    "missed_mate": "Start with the checks.",
    "pawn_ending": "Count the pawn ending before you trade.",
    "queen_trade": "Where is the enemy king?",
    "endgame": "Which move is the most active?",
    "plan": "Which of your pieces is worst placed?",
    "quiet_threat": "What does the opponent threaten? Find the move that stops it.",
    "check_reply": "You are in check. Compare every way out.",
    "guard": "One of your pieces is guarding something important. Keep it there.",
    "opening_queen": "Which of your pawns needs the queen as a guard?",
    "pawn_cover": "Which square does each pawn move give away?",
    "king_centre": "Where is your king, and which checks can the opponent give?",
    "missed_check": "Start with the checks.",
    "missed_quiet": "A quiet move wins material. What can you attack?",
    "endgame_king": "Where does your king belong?",
    "endgame_rook": "Where is your rook most active?",
    "endgame_pawn": "Can a pawn move forward?",
}


LEVELS = {
    # min loss for a moment, moments per side, max moments, plies in lines, which causes count, words
    "beginner": dict(min_loss=10, per_side=2, max_moments=5, plies=4, numbers=False,
                     causes={"mate", "forcing", "tactic", "missed", "missed_mate", "missed_check", "pawn_ending", "quiet_threat",
                             "guard", "opening_queen", "king_centre", "pawn_cover"}, big_only=False),
    "club": dict(min_loss=7, per_side=4, max_moments=9, plies=6, numbers=False, causes=None, big_only=False),
    "advanced": dict(min_loss=5, per_side=5, max_moments=12, plies=10, numbers=True, causes=None, big_only=False),
}
RULES_BEGINNER = {
    "mate": "Before every move, look at every check your opponent can give.",
    "forcing": "Before every move, ask: what can my opponent take, and what checks do they have?",
    "tactic": "Before every move, ask: can my opponent attack two things at once?",
    "missed": "Every move, first look at what you can take for free.",
    "missed_mate": "Every move, first look at your checks.",
    "pawn_ending": "Count the pawn ending before you trade the last pieces.",
    "quiet_threat": "Before every move, ask: what does my opponent want to do next?",
    "missed_check": "Every move, first look at your checks.",
    "guard": "Before you move a piece, ask: what was it protecting?",
    "opening_queen": "In the opening, bring out knights and bishops first; the queen comes later.",
    "pawn_cover": "Pawns can't move back. Before you push one, ask: which square does it stop protecting?",
    "king_centre": "Castle early. A king in the middle gets checked.",
}
BIG = re.compile(r"knight|bishop|rook|queen|exchange|mate|promot")


def level_for(elo) -> str:
    try:
        e = int(elo)
    except (TypeError, ValueError):
        return "club"
    return "beginner" if e < 1200 else "club" if e < 1800 else "advanced"


def _band(wp: float) -> str:
    return next(n for lim, n in BANDS if wp >= lim)


def _ev(e) -> dict:
    return e if isinstance(e, dict) else {}


def _mover_wp(p: dict, after: bool) -> float:
    e = _ev(p["eval_after" if after else "eval"])
    w = e.get("wp", 50.0)
    return w if p["color"] == "w" else 100.0 - w


def _line(p: dict, kind: str) -> dict | None:
    return next((x for x in p.get("lines") or [] if x.get("kind") == kind and x.get("moves")), None)


def _ucis(ln: dict | None) -> list[str]:
    return [m["uci"] for m in ln["moves"]] if ln else []


def _sans(ln: dict | None, start_num: str, n: int = 6) -> str:
    """'42...Ra2 43.Kg3 Ra4' style, n plies."""
    if not ln:
        return ""
    b = chess.Board(ln["start"])
    out = []
    for i, m in enumerate(ln["moves"][:n]):
        if b.turn == chess.WHITE:
            out.append(f"{b.fullmove_number}.{m['san']}")
        elif i == 0:
            out.append(f"{b.fullmove_number}...{m['san']}")
        else:
            out.append(m["san"])
        try:
            b.push_uci(m["uci"])
        except ValueError:
            break
    return " ".join(out)


def _piece_name(words: str) -> str:
    return words


def _is_passed(b: chess.Board, sq: int) -> bool:
    col = b.color_at(sq)
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for q in b.pieces(chess.PAWN, not col):
        if abs(chess.square_file(q) - f) <= 1 and ((chess.square_rank(q) > r) if col == chess.WHITE else (chess.square_rank(q) < r)):
            return False
    return True


def _hint(p: dict, f: dict) -> str:
    """The puzzle hint follows the answer: a capture, a check or a quiet move."""
    try:
        b = chess.Board(p["fen"])
        m = b.parse_san(f["better"])
    except (ValueError, KeyError, TypeError):
        return HINTS.get(f.get("cause"), "")
    if f.get("cause") in ("forcing", "tactic", "quiet_threat", "mate") and not f.get("also_missed"):
        return "The opponent has a strong reply to most moves here. What is it, and which move stops it?"
    if b.is_capture(m):
        return "Look at every capture, even the ones that seem to lose material."
    if b.gives_check(m):
        return "Start with the checks."
    return "A quiet move is best here. What can you attack or improve?"


def analyse_move(p: dict, prev: dict | None = None, nxt: list | None = None) -> dict:
    """Plain facts for one marked move: what it gave up (or missed), the better move, the cause and the rule."""
    us = chess.WHITE if p["color"] == "w" else chess.BLACK
    them = not us
    fen = p["fen"]
    best = _line(p, "best")
    ref = _line(p, "refutation")
    best_u, ref_u = _ucis(best), _ucis(ref)
    b = chess.Board(fen)
    out = dict(cause="plan", reason="", better=None, line="", gives="", rule="")
    if best_u:
        try:
            out["better"] = b.san(chess.Move.from_uci(best_u[0]))
        except ValueError:
            pass
    # what the move played gives the opponent (the refutation line starts with the move played)
    oc_ref = outcome(fen, ref_u[:7], them) if ref_u else None   # the immediate consequence only
    oc_best = outcome(fen, best_u[:12], us) if best_u else None
    reply = ref["moves"][1]["san"] if ref and len(ref["moves"]) > 1 else None
    mot_ref = motif(fen, ref_u[:7], them, max_moves=2) if ref_u else None
    mot_best = motif(fen, best_u[:7], us, max_moves=2) if best_u else None
    e1 = _ev(p["eval_after"])
    mated = e1.get("mate") is not None and ((e1["mate"] > 0) == (us == chess.BLACK))
    b_after = chess.Board(p["fen_after"])
    only_pawns = all(q.piece_type in (chess.PAWN, chess.KING) for q in b_after.piece_map().values())
    if b.is_capture(chess.Move.from_uci(p["uci"])) and ref and len(ref["moves"]) > 1:
        # the expected recapture: is it a pawn ending afterwards?
        x = chess.Board(p["fen_after"])
        try:
            x.push_uci(ref["moves"][1]["uci"])
            only_pawns = only_pawns or all(q.piece_type in (chess.PAWN, chess.KING) for q in x.piece_map().values())
        except ValueError:
            pass
    b_rec = b_after.copy(stack=False)
    if ref and len(ref["moves"]) > 1:
        try:
            b_rec.push_uci(ref["moves"][1]["uci"])     # the expected answer (often the recapture)
        except ValueError:
            pass
    queens_off = (not b_rec.pieces(chess.QUEEN, chess.WHITE) and not b_rec.pieces(chess.QUEEN, chess.BLACK)
                  and bool(b.pieces(chess.QUEEN, chess.WHITE) and b.pieces(chess.QUEEN, chess.BLACK)))
    enemy_k_exposed = False
    if best_u:
        try:
            enemy_k_exposed = b.gives_check(chess.Move.from_uci(best_u[0])) or chess.square_rank(
                b.king(them)) in ((2, 3, 4, 5) if True else ())
        except ValueError:
            pass
    wp1 = _mover_wp(p, True)
    drop_cp = None
    e0_ = _ev(p["eval"])
    if e0_.get("cp") is not None and e1.get("cp") is not None:
        drop_cp = ((e0_["cp"] - e1["cp"]) if us == chess.WHITE else (e1["cp"] - e0_["cp"]))
    nb_ = max(0, outcome(fen, best_u[:12], them).net) if best_u else 0
    if oc_ref and oc_ref.gain and not oc_ref.mate and nb_ >= oc_ref.net:
        oc_ref = None                         # the better move loses the same: this move gives nothing extra away
    if mated or (oc_ref and oc_ref.mate):
        out["cause"] = "mate"
        out["reason"] = f"it allows a forced mate, starting with {reply}" if reply else "it allows a forced mate"
    elif only_pawns and wp1 < 35 and _mover_wp(p, False) >= 35:
        out["cause"] = "pawn_ending"
        out["reason"] = "it goes into a pawn ending that is lost"
    elif queens_off and enemy_k_exposed and _mover_wp(p, False) - wp1 >= 8:
        out["cause"] = "queen_trade"
        out["reason"] = (f"it trades queens, which takes the pressure off the enemy king; {out['better']} keeps the "
                         "attack going")
    elif oc_ref and oc_ref.gain:
        rep_mv = None
        try:
            ra_ = chess.Board(p["fen_after"])
            rep_mv = chess.Move.from_uci(ref["moves"][1]["uci"]) if ref and len(ref["moves"]) > 1 else None
            rep_forcing = rep_mv is not None and (ra_.is_capture(rep_mv) or ra_.gives_check(rep_mv))
        except (ValueError, IndexError):
            rep_forcing = True
        out["cause"] = ("tactic" if mot_ref and re.search(r"fork|pin|discover|double", mot_ref) else
                        "forcing" if rep_forcing else "quiet_threat")
        what = oc_ref.words()
        if nb_ >= 1:
            d_ = oc_ref.net - nb_
            what = "a pawn" if d_ == 1 else f"{d_} pawns' worth of material"
        if oc_ref.promoted and not oc_ref.won:
            out["reason"] = f"after {reply}, the opponent's pawn gets through and promotes"
        else:
            it_ = "them" if (" and " in what or re.match(r"(two|three|four) ", what)) else "it"
            out["reason"] = f"it loses {what}: {reply} " + (f"({mot_ref})" if mot_ref and out["cause"] == "tactic"
                                                             else f"wins {it_}")
            # in an endgame, say where the enemy king walks in
            if p.get("phase") == "endgame" and ref:
                kb = chess.Board(ref["start"])
                route = []
                for mm in ref["moves"][:9]:
                    m_ = chess.Move.from_uci(mm["uci"])
                    if kb.turn == them and kb.piece_type_at(m_.from_square) == chess.KING:
                        if not route:
                            route.append(chess.square_name(m_.from_square))
                        route.append(chess.square_name(m_.to_square))
                    kb.push(m_)
                from .explain import _route
                r_ = _route([chess.parse_square(x) for x in route]).split("-") if route else []
                adv = (lambda sq: chess.square_rank(chess.parse_square(sq)) if them == chess.WHITE
                       else 7 - chess.square_rank(chess.parse_square(sq)))
                if len(r_) >= 3 and adv(r_[-1]) > adv(r_[0]):
                    out["reason"] += f", and the {'white' if them else 'black'} king walks in ({'-'.join(r_)})"
        out["gives"] = what
        # the line shows only the first material; when the evaluation drops much more, say so
        from .material import VAL as _V
        if drop_cp is not None and drop_cp >= 250 and drop_cp / 100 >= sum(_V[x] for x in oc_ref.won) - sum(_V[x] for x in oc_ref.lost) + 2:
            out["reason"] += f", and more follows (about {drop_cp / 100:.0f} pawns worse in all)"
        trick = re.search(r"\S+ looks like it gives away [^.]+, but if (\S+?), then ([^.]+)\.", p.get("text") or "")
        if oc_best and oc_best.gain and out["better"] and (mot_best or trick):
            why_ = mot_best or f"if {trick.group(1)}, then {trick.group(2)}"
            out["reason"] += f"; and it misses {out['better']}, which wins {oc_best.words()} ({why_})"
            out["also_missed"] = True
    elif oc_best and (oc_best.mate or (oc_best.gain and oc_best.net - max(0, outcome(fen, ref_u[:13], us).net if ref_u else 0) >= 1)):
        bm_ = chess.Move.from_uci(best_u[0])
        out["cause"] = ("missed_mate" if oc_best.mate else "missed" if b.is_capture(bm_) else
                        "missed_check" if b.gives_check(bm_) else "missed_quiet")
        out["reason"] = (f"it misses {out['better']}, which " + ("forces mate" if oc_best.mate else
                                                                    f"wins {oc_best.words()}")
                         + (f" ({mot_best})" if mot_best and "mate" not in (mot_best or "") else ""))
    elif b.is_check():
        out["cause"] = "check_reply"
        out["reason"] = (f"a poor way out of check: {out['better']} was the better reply" if out["better"]
                         else "a poor way out of check")
    elif p.get("phase") == "endgame":
        pt_ = b.piece_type_at(chess.Move.from_uci(best_u[0]).from_square) if best_u else None
        pl_ = b.piece_type_at(chess.Move.from_uci(p["uci"]).from_square)
        out["cause"] = ("endgame_king" if pt_ == chess.KING and pl_ != chess.KING else
                        "endgame_rook" if pt_ == chess.ROOK and pl_ != chess.ROOK else
                        "endgame_pawn" if pt_ == chess.PAWN and pl_ != chess.PAWN and _is_passed(b, chess.Move.from_uci(best_u[0]).from_square)
                        else "endgame")
        out["reason"] = (f"it loses time; {out['better']} was better, and with it you stay "
                         f"{_band(_mover_wp(p, False))}")
    else:
        out["cause"] = "plan"
        out["reason"] = (f"after it you are {_band(wp1)}; with {out['better']} you would stay "
                         f"{_band(_mover_wp(p, False))}" if out["better"] else f"after it you are {_band(wp1)}")
    mv_ = chess.Move.from_uci(p["uci"])
    if out["cause"] in ("forcing", "quiet_threat", "tactic"):
        from .tactic_words import guard_left, weakened_squares
        gl = guard_left(b, mv_)
        if gl:
            gl = "it " + gl.split(" ", 1)[1]
            out["reason"] = f"{gl}, and {reply} takes it" if reply and out["cause"] == "forcing" else f"{gl}; " + out["reason"]
            qmove = b.piece_type_at(mv_.from_square) == chess.QUEEN and b.fullmove_number <= 10
            out["cause"] = "opening_queen" if qmove else "guard"
        else:
            ws = weakened_squares(b, mv_)
            if ws:
                # who uses the weakened squares: the refutation line or the game itself (next 8 plies)
                used = []
                seqs = [(ref["moves"][1:9] if ref else []), [{"uci": q["uci"], "san": f"{q['num']}{q['san']}"} for q in (nxt or [])[:8]]]
                for seq in seqs:
                    for mm in seq:
                        if chess.parse_square(mm["uci"][2:4]) in ws and mm not in used:
                            used.append(mm)
                    if used:
                        break
                if used:
                    sqn = ", ".join(chess.square_name(q) for q in ws)
                    them_name = "white" if them == chess.WHITE else "black"
                    out["reason"] = (f"it takes away the pawn guard of {sqn}, and the {them_name} pieces use it "
                                     f"({', '.join(x['san'] for x in used[:3])})")
                    if out.get("gives"):
                        out["reason"] += f"; it costs {out['gives']}"
                    out["cause"] = "pawn_cover"
    if out["cause"] in ("forcing", "tactic") and b.king(us) is not None and b.has_castling_rights(us) and \
            chess.square_file(b.king(us)) in (3, 4) and reply and ref and len(ref["moves"]) > 1:
        a2 = chess.Board(p["fen_after"])
        try:
            if a2.gives_check(chess.Move.from_uci(ref["moves"][1]["uci"])):
                out["cause"] = "king_centre"
        except ValueError:
            pass
    out["rule"] = RULES[out["cause"]]
    out["line"] = _sans(best, p["num"], 6)
    out["missed"] = out["cause"] in ("missed", "missed_mate", "missed_check", "missed_quiet")
    return out


def _target(p: dict) -> str | None:
    """The square a mistake is about: the square the better move captures on, or the refutation captures on."""
    for kind, idx in (("best", 0), ("refutation", 1)):
        ln = _line(p, kind)
        if ln and len(ln["moves"]) > idx:
            b = chess.Board(ln["start"])
            try:
                if idx == 1:
                    b.push_uci(ln["moves"][0]["uci"])
                m = chess.Move.from_uci(ln["moves"][idx]["uci"])
                if b.is_capture(m):
                    return chess.square_name(m.to_square)
            except ValueError:
                pass
    return None


def _game_gain(p: dict, later: list) -> int:
    """Material the mover really gained in the game, two plies after the move (after the reply and the next move)."""
    from .material import balance
    col = chess.WHITE if p["color"] == "w" else chess.BLACK
    b0 = balance(chess.Board(p["fen"]), col)
    pts = [q for q in later[:2]]
    if not pts:
        return balance(chess.Board(p["fen_after"]), col) - b0
    return min(balance(chess.Board(q["fen_after"]), col) for q in pts) - b0


def short_line(p: dict, fact: dict | None, later: list | None = None) -> str:
    """One plain sentence for the move, shown by default. Only what happens in the game is stated as fact."""
    s_ = _short_line(p, fact)
    if later is not None and not fact and re.search(r": it wins ", s_) and (
            _game_gain(p, later) < 1 or ("back two" in s_ and _game_gain(p, later) < 2)):
        return f"{p['san']}: " + ("the best move." if p.get("cls") == "best" else "a good move." if p.get("cls") == "good" else "")
    if re.match(r"\S+: (?:it )?brings the (king|rook|knight|bishop|queen) to [a-h][1-8]\.$", s_):
        return f"{p['san']}: " + ("the best move." if p.get("cls") == "best" else "a good move.")
    return s_


def _short_line(p: dict, fact: dict | None) -> str:
    san = p["san"]
    cls = p.get("cls")
    if cls == "book":
        return f"{san}: a known opening move."
    if fact and cls in ("inaccuracy", "mistake", "blunder"):
        sym = {"inaccuracy": "?!", "mistake": "?", "blunder": "??"}[cls]
        if fact.get("missed"):
            sym = "(missed chance)"
        return f"{san}{sym if sym.startswith('?') else ' ' + sym}: {fact['reason']}." + (f" Better: {fact['better']}." if fact.get("better") and
                                                    fact["better"] not in fact["reason"] else "")
    idea = p.get("idea") or ""
    m = re.match(r"The idea of \S+ \([^)]*\): ([^;.]+)", idea)
    if m and not re.match(r"(a quiet|a waiting)", m.group(1)):
        return f"{san}: {m.group(1)}."
    t = p.get("text") or ""
    m2 = re.match(r"\S+ (keeps the win|: the position stays lost)", t)
    if "keeps the win" in t:
        return f"{san}: keeps the win."
    if "stays lost" in t:
        return f"{san}: the position stays lost whatever is played."
    why = re.match(rf"Why {re.escape(san)} \([^)]*\): ([^;.]+)", p.get("why") or "")   # only a reason for THIS move
    if cls in ("best", "good") and why and not re.match(r"(a quiet|a waiting)", why.group(1)):
        return f"{san}: {why.group(1)}."
    if cls == "best":
        return f"{san}: the best move."
    if cls == "good":
        return f"{san}: a good move."
    return f"{san}."


def build_levels(g: dict) -> dict:
    """The coach view at three levels; the club level also sits at the top level for older viewers."""
    out = {lv: build(g, level=lv) for lv in LEVELS}
    club = dict(out["club"])
    club["levels"] = out
    h = g.get("headers", {})
    club["default_level"] = {"white": level_for(h.get("WhiteElo")), "black": level_for(h.get("BlackElo"))}
    return club


def build(g: dict, names: dict | None = None, level: str = "club") -> dict:
    LV = LEVELS[level]
    plies = g["plies"]
    names = names or {"w": g["headers"].get("White", "White"), "b": g["headers"].get("Black", "Black")}
    facts = {}
    for i, p in enumerate(plies):
        if p.get("cls") in ("inaccuracy", "mistake", "blunder"):
            try:
                facts[i] = analyse_move(p, plies[i - 1] if i else None, plies[i + 1:i + 9])
            except Exception:    # noqa: BLE001
                facts[i] = None
    # per-move short text
    for i, p in enumerate(plies):
        p["short"] = short_line(p, facts.get(i), plies[i + 1:i + 3])
        if facts.get(i):
            p["mark"] = "missed" if facts[i]["missed"] else p.get("symbol")
            p["cause"] = facts[i]["cause"]
    # ---- moments: group repeats of the same target by the same side within 6 plies
    groups = []
    for i, f in sorted(facts.items()):
        if not f:
            continue
        p = plies[i]
        loss = float(p.get("loss") or 0)
        if loss < LV["min_loss"]:
            continue
        if LV["causes"] is not None and f["cause"] not in LV["causes"]:
            continue
        if LV["big_only"] and not BIG.search(f.get("reason", "")) and i != (len(plies) + 99):
            continue
        tg = _target(p)
        g_ = next((x for x in groups if x["side"] == p["color"] and tg and x["target"] == tg
                   and i - x["idx"][-1] <= 6), None)
        if g_:
            g_["idx"].append(i)
            g_["loss"] = max(g_["loss"], loss)
        else:
            groups.append(dict(side=p["color"], target=tg, idx=[i], loss=loss))
    # the decisive moment: the last time the eventual loser fell from >= 40% to < 25% and never came back
    res = g["headers"].get("Result", "*")
    loser = "b" if res == "1-0" else "w" if res == "0-1" else None
    decisive = None
    if loser:
        for i, p in enumerate(plies):
            if p["color"] != loser:
                continue
            before = _mover_wp(p, False)
            after = _mover_wp(p, True)
            rest = [(_mover_wp(q, True) if q["color"] == loser else 100 - _mover_wp(q, True)) for q in plies[i:]]
            if before >= 40 and after < 30 and max(rest) < 40:
                decisive = i
                break
    chosen = []
    for side in ("w", "b"):
        gs = sorted([x for x in groups if x["side"] == side], key=lambda x: -x["loss"])
        chosen += gs[:LV["per_side"]]
    if decisive is not None and not any(decisive in x["idx"] for x in chosen):
        p = plies[decisive]
        chosen.append(dict(side=p["color"], target=None, idx=[decisive], loss=float(p.get("loss") or 0)))
    # good moves: the engine's choice when the second-best move is much worse (a real find), not a recapture
    goods = []
    for i, p in enumerate(plies):
        if p.get("cls") != "best" or i < 8:
            continue
        alts = p.get("alternatives") or []
        if len(alts) < 2:
            continue
        sgn = 1 if p["color"] == "w" else -1
        w0 = alts[0]["eval"]["wp"] if sgn > 0 else 100 - alts[0]["eval"]["wp"]
        w1 = alts[1]["eval"]["wp"] if sgn > 0 else 100 - alts[1]["eval"]["wp"]
        b = chess.Board(p["fen"])
        mv = chess.Move.from_uci(p["uci"])
        prev_cap = i > 0 and chess.Board(plies[i - 1]["fen"]).is_capture(chess.Move.from_uci(plies[i - 1]["uci"]))
        if w0 - w1 >= 15 and not (b.is_capture(mv) and prev_cap) and len(list(b.legal_moves)) > 3 and 10 < w0 < 97:
            goods.append((w0 - w1, i))
    goods = sorted(goods, reverse=True)[:1]
    moments = []
    for x in chosen:
        i = x["idx"][0] if x["loss"] == float(plies[x["idx"][0]].get("loss") or 0) else max(
            x["idx"], key=lambda k: float(plies[k].get("loss") or 0))
        p = plies[i]
        f = facts.get(i) or {}
        title = f"{p['num']}{p['san']}{'' if f.get('missed') else p.get('symbol') or ''}"
        rep = [f"{plies[k]['num']}{plies[k]['san']}" for k in x["idx"] if k != i]
        text = f["reason"][0].upper() + f["reason"][1:] + "." if f.get("reason") else ""
        if rep:
            text += f" The same {'chance' if f.get('missed') else 'problem'} came up at {', '.join(rep)}."
        rule_ = RULES_BEGINNER.get(f.get("cause"), f.get("rule")) if level == "beginner" else f.get("rule")
        line_ = " ".join((f.get("line") or "").split()[:LV["plies"]])
        if level == "beginner":
            text = re.sub(r" \((?=(?:[^)]*\d\.){2})[^)]*\)", "", text)   # no move lists (2+ moves) for beginners
        moments.append(dict(ply=p["ply"], idx=i, side=SIDE[p["color"]], kind="missed" if f.get("missed") else
                            ("decisive" if i == decisive else p.get("cls")), title=title, text=text,
                            better=f.get("better"), line=line_, rule=rule_, cause=f.get("cause"),
                            loss=round(float(p.get("loss") or 0), 1),
                            puzzle=dict(fen=p["fen"], side=SIDE[p["color"]], answer=f.get("better"),
                                        hint=_hint(p, f))
                            if f.get("better") and (re.search(r"[x+#]", f["better"]) or f.get("missed") or
                                                     f.get("also_missed") or i == decisive) else None))
    for gap, i in goods:
        p = plies[i]
        idea = re.match(r"The idea of \S+ \([^)]*\): ([^;.]+)", p.get("idea") or "")
        second = (p.get("alternatives") or [{}, {}])[1].get("san")
        moments.append(dict(ply=p["ply"], idx=i, side=SIDE[p["color"]], kind="good", title=f"{p['num']}{p['san']}!",
                            text=(f"A strong move{': ' + idea.group(1) if idea else ''}. The natural-looking "
                                  f"{second} was clearly worse.") if second else "A strong move.",
                            better=None, line="", rule="", cause="good", loss=0.0,
                            puzzle=dict(fen=p["fen"], side=SIDE[p["color"]], answer=p["san"],
                                        hint="Only one move keeps the advantage.")))
    moments.sort(key=lambda m: int(m["ply"]))
    if level == "beginner":
        moments = [m for m in moments if m["kind"] != "good" or len(moments) <= 3]
    if len(moments) > LV["max_moments"]:
        keep = sorted(moments, key=lambda m: (m["kind"] != "decisive", m["kind"] == "good", -m["loss"]))[:LV["max_moments"]]
        moments = sorted(keep, key=lambda m: int(m["ply"]))
    for m in moments:
        if m["kind"] == "decisive":
            m["text"] = "The decisive moment. " + m["text"]
    # ---- lessons: up to 3 per player; the biggest mistake always first
    lessons = {}
    for side in ("w", "b"):
        mine = [(i, f) for i, f in facts.items() if f and plies[i]["color"] == side and float(plies[i].get("loss") or 0) >= 5]
        if not mine:
            continue
        biggest = max(mine, key=lambda x: float(plies[x[0]].get("loss") or 0))
        by_cause = {}
        for i, f in mine:
            by_cause.setdefault(f["cause"], []).append(i)
        order = [biggest[1]["cause"]] + sorted([c for c in by_cause if c != biggest[1]["cause"]],
                                                key=lambda c: -sum(float(plies[k].get("loss") or 0) for k in by_cause[c]))
        out = []
        if level == "beginner":
            order = [c for c in order if c in RULES_BEGINNER]
        for c in order[:2 if level == "beginner" else 3]:
            ks = sorted(by_cause[c])
            mv = ", ".join(f"{plies[k]['num']}{plies[k]['san']}" for k in ks[:4]) + (
                f" and {len(ks) - 4} more" if len(ks) > 4 else "")
            ex = facts[max(ks, key=lambda k: float(plies[k].get("loss") or 0))]
            rr = RULES_BEGINNER.get(c, RULES[c]) if level == "beginner" else RULES[c]
            out.append(dict(cause=c, rule=rr, moves=[plies[k]["ply"] for k in ks],
                            text=f"{rr} In this game: {mv}." + (
                                f" Example, {plies[max(ks, key=lambda k: float(plies[k].get('loss') or 0))]['num']}"
                                f"{plies[max(ks, key=lambda k: float(plies[k].get('loss') or 0))]['san']}: {ex['reason']}."
                                if ex.get('reason') else "")))
        lessons[SIDE[side].lower()] = out
    # ---- story
    story = []
    op = g.get("opening") or {}
    tu = op.get("theory_until")
    if op.get("name"):
        s = f"{op['name']}."
        if isinstance(tu, int) and tu < len(plies):
            q = plies[tu]
            s += f" {SIDE[q['color']]} left the known lines with {q['num']}{q['san']}."
        story.append(s)
    ph_end = next((i for i, p in enumerate(plies) if p.get("phase") != "opening"), None)
    if ph_end:
        w = _ev(plies[ph_end - 1]["eval_after"]).get("wp", 50)
        bd = _band(w)
        story.append("After the opening the position was about equal." if bd == "about equal" else
                     f"After the opening White was {bd}." if w >= 55 else f"After the opening Black was {_band(100 - w)}.")
    swings = sorted([m for m in moments if m["kind"] not in ("good", "decisive") and m["loss"] >= 12],
                    key=lambda m: -m["loss"])[:3]
    swings.sort(key=lambda m: int(m["ply"]))
    for m in swings:
        if m["kind"] == "decisive":
            continue
        other = "Black" if m["side"] == "White" else "White"
        txt = (m["text"][:1].lower() + m["text"][1:]).split(". ")[0].rstrip(".") if m["text"] else ""
        q = plies[m["idx"]]
        w_other = 100 - _mover_wp(q, True)
        verb = (f"gave {other} the advantage" if w_other >= 55 else f"let {other} back into the game")
        story.append(f"{m['title']} {verb}" + (f": {txt}." if txt else "."))
    dm = next((m for m in moments if m["kind"] == "decisive"), None)
    if dm:
        txt = dm["text"].replace("The decisive moment. ", "")
        txt = (txt[:1].lower() + txt[1:]).split(". ")[0].rstrip(".")
        story.append(f"The decisive mistake was {dm['title']}" + (f": {txt}." if txt else "."))
    last = plies[-1] if plies else None
    if last:
        end_b = chess.Board(last["fen_after"])
        winner = "White" if res == "1-0" else "Black" if res == "0-1" else None
        how = ("by checkmate" if end_b.is_checkmate() else "after the opponent resigned" if winner else "")
        if winner:
            story.append(f"{winner} won {how} on move {end_b.fullmove_number if end_b.turn == chess.BLACK else end_b.fullmove_number - 1}.")
        elif res == "1/2-1/2":
            story.append("The game was drawn.")
    if level == "beginner":
        story = [re.sub(r" \((?=(?:[^)]*\d\.){2})[^)]*\)", "", x) for x in story]
    return dict(story=story, moments=moments, lessons=lessons, level=level)
