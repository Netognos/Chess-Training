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

import os
import re

import chess

from .material import forcing_cut, outcome
from .tactic_words import motif

SIDE = {"w": "White", "b": "Black"}
BANDS = [(78, "winning"), (60, "clearly better"), (55, "slightly better"), (45, "about equal"),
         (40, "slightly worse"), (22, "clearly worse"), (-1, "losing")]

RULES = {
    "mate": "Before every move, look at all the opponent's checks: a mate in reply ends the game.",
    "forcing": "Before you move, list the opponent's checks and captures in reply: the answer is often among them.",
    "tactic": "After your move, look for the opponent's forks, pins and discovered attacks.",
    "missed": "When an enemy piece or pawn is loose, look at the capture first: free material is the first thing to check.",
    "missed_defended": "A defended piece or pawn can still be won: look at what the recapture allows (a fork, a check, a mate threat).",
    "order": "The right move at the wrong moment can be a mistake: check which move order works before you play.",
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
    "missed_defended": "Can you take a defended pawn because the recapture walks into something?",
    "order": "Right idea, wrong moment.",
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
    "club": dict(min_loss=7, per_side=5, max_moments=11, plies=6, numbers=False, causes=None, big_only=False),
    "advanced": dict(min_loss=5, per_side=5, max_moments=12, plies=10, numbers=True, causes=None, big_only=False),
}
RULES_BEGINNER = {
    "mate": "Before every move, look at every check your opponent can give.",
    "forcing": "Before every move, ask: what can my opponent take, and what checks do they have?",
    "tactic": "Before every move, ask: can my opponent attack two things at once?",
    "missed": "Every move, first look at what you can take for free.",
    "missed_defended": "Before you call a pawn safe, ask what happens after it is taken and taken back.",
    "order": "Good idea, but check the order of your moves first.",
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
        from .material import VAL
        tk_, mv_p = b.piece_type_at(m.to_square) or chess.PAWN, b.piece_type_at(m.from_square)
        if not b.attackers(not b.turn, m.to_square):
            return "Something is free here: look at every capture."
        if VAL.get(tk_, 0) >= VAL.get(mv_p, 0):
            return "Look at the captures: which exchange helps you most?"
        return "Look at every capture, even the ones that seem to lose material."
    if b.gives_check(m):
        return "Start with the checks." if f.get("missed") else "A check keeps the attack going here: which one?"
    return "A quiet move is best here. What can you attack or improve?"


def analyse_move(p: dict, prev: dict | None = None, nxt: list | None = None) -> dict:
    """Plain facts for one marked move: what it gave up (or missed), the better move, the cause and the rule."""
    us = chess.WHITE if p["color"] == "w" else chess.BLACK
    side_ = "White" if us == chess.WHITE else "Black"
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
    oc_ref = outcome(fen, forcing_cut(fen, ref_u, 7), them) if ref_u else None   # the immediate consequence only
    oc_best = outcome(fen, best_u[:12], us) if best_u else None
    if oc_best and oc_best.gain and not oc_best.mate and (outcome(fen, best_u[:9], us).net < 1 or
                                                         _concrete_loss(fen, chess.Move.from_uci(best_u[0]), best_u, us, "") == "GIVEN"):
        oc_best = None                        # not won by force: late in the line, or pawns pushed into the capture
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
    if oc_ref and oc_ref.gain and not oc_ref.mate and drop_cp is not None and drop_cp < 60 * min(oc_ref.net, 3):
        oc_ref = None                         # the eval does not show that much material lost: the loss is elsewhere
    if oc_ref and oc_ref.gain and not oc_ref.mate and ref_u:
        full_ = outcome(fen, ref_u, them)
        if full_.net < 1:
            oc_ref = None                     # the line shown gives it back
        elif full_.gain and not oc_ref.promoted and (drop_cp is None or drop_cp >= 60 * min(full_.net, 3)):
            oc_ref = full_                    # one count per move: the amount at the end of the line shown
    if oc_ref and oc_ref.gain and not oc_ref.mate and ref_u and best_u:
        lost_sq = _won_squares(fen, forcing_cut(fen, ref_u, 7), them)
        if lost_sq and lost_sq <= _won_squares(fen, best_u[:12], them):
            oc_ref = None                     # the same material falls after the better move too
    if oc_ref and oc_ref.gain and not oc_ref.mate and ref_u and \
            _concrete_loss(fen, chess.Move.from_uci(p["uci"]), ref_u, them, "") == "GIVEN":
        oc_ref = None                         # only pawns their owner pushed into the capture: nothing lost by this move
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
            win_mv_ = _winning_capture(fen, forcing_cut(fen, ref_u, 7), them)
            if mot_ref and out["cause"] == "tactic":
                tail_ = f"({mot_ref})"
            elif win_mv_ and win_mv_ != reply:
                tail_ = f"starts a sequence that wins {it_}"
            else:
                tail_ = f"wins {it_}"
            out["reason"] = f"it loses {what}: {reply} " + tail_
            conc_ = _concrete_loss(fen, chess.Move.from_uci(p["uci"]), ref_u, them, reply)
            if conc_ and conc_ != "GIVEN" and not (mot_ref and out["cause"] == "tactic"):
                out["reason"] = f"it loses {what}: {conc_}"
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
            out["reason"] += f"; and it misses {out['better']}, which wins {'back ' if oc_best.back() else ''}{oc_best.words()} ({why_})"
            out["also_missed"] = True
            out["cause"] = "missed"               # the missed tactic is the bigger lesson than the quiet threat
    elif oc_best and (oc_best.mate or (oc_best.gain and oc_best.net - max(0, outcome(fen, ref_u[:13], us).net if ref_u else 0) >= 1)):
        bm_ = chess.Move.from_uci(best_u[0])
        out["cause"] = ("missed_mate" if oc_best.mate else "missed" if b.is_capture(bm_) else
                        "missed_check" if b.gives_check(bm_) else "missed_quiet")
        out["reason"] = (f"it misses {out['better']}, which " + ("forces mate" if oc_best.mate else
                                                                    f"wins {'back ' if oc_best.back() else ''}{oc_best.words()}")
                         + (f" ({mot_best})" if mot_best and "mate" not in (mot_best or "") else ""))
    elif b.is_check():
        out["cause"] = "check_reply"
        rp_ = (ref["moves"][1]["san"] if ref and len(ref.get("moves") or []) > 1 else "")
        wh_ = _why_check_hurts(fen, ref_u) if ref_u and len(ref_u) > 1 else ""
        out["reason"] = ("a poor way out of check: " + (f"it allows {rp_}" + (f" ({mot_ref or wh_})" if (mot_ref or wh_) else "") + "; " if rp_ else "")
                         + (f"{out['better']} was the better reply" if out["better"] else "")).rstrip("; ")
    elif p.get("phase") == "endgame":
        pt_ = b.piece_type_at(chess.Move.from_uci(best_u[0]).from_square) if best_u else None
        pl_ = b.piece_type_at(chess.Move.from_uci(p["uci"]).from_square)
        out["cause"] = ("endgame_king" if pt_ == chess.KING and pl_ != chess.KING else
                        "endgame_rook" if pt_ == chess.ROOK and pl_ != chess.ROOK else
                        "endgame_pawn" if pt_ == chess.PAWN and pl_ != chess.PAWN and _is_passed(b, chess.Move.from_uci(best_u[0]).from_square)
                        else "endgame")
        what_ = {"endgame_king": "brings the king into play", "endgame_rook": "makes the rook active",
                 "endgame_pawn": "pushes the passed pawn"}.get(out["cause"], "was more precise")
        if out["cause"] == "endgame_pawn" and out.get("better"):
            try:
                bb_ = chess.Board(fen); mb_ = bb_.parse_san(out["better"])
                rk_ = chess.square_rank(mb_.to_square) if bb_.turn == chess.WHITE else 7 - chess.square_rank(mb_.to_square)
                if rk_ == 6:
                    what_ = (f"was clearly better: it pushes the passed pawn to {chess.square_name(mb_.to_square)}, "
                             "one step from queening, so the opponent has to deal with it at once")
                    rfx_ = (ref["moves"][1]["san"] if ref and len(ref.get("moves") or []) > 1 else "")
                    if rfx_ and ref_u and len(ref_u) > 1:
                        wyx_ = _seventh(fen, ref_u) or _why_check_hurts(fen, ref_u)
                        if wyx_:
                            what_ += f"; {p['san']} instead allows {rfx_} ({wyx_})"
            except Exception:    # noqa: BLE001
                pass
        if what_ == "was more precise" and p.get("cls") in ("mistake", "blunder"):
            what_ = "was clearly better"
        bw_ = _why_better(p, out["better"]) if out["better"] else ""
        if not bw_ and out["better"] and p.get("cls") == "inaccuracy":
            bw_ = _better_does(p, out["better"])
        if bw_ and what_ in ("was more precise", "was clearly better"):
            what_ = f"was {'clearly ' if 'clearly' in what_ else ''}better: {bw_}"
        rp3_ = (ref["moves"][1]["san"] if ref and len(ref.get("moves") or []) > 1 else "")
        if ":" not in what_ and rp3_ and p.get("cls") in ("mistake", "blunder"):
            wh3_ = (_why_check_hurts(fen, ref_u) or _seventh(fen, ref_u) or _why_reply(fen, ref_u, best_u) or _reply_threat(fen, ref_u)) if ref_u and len(ref_u) > 1 else ""
            wb3_ = "" if (mot_ref or wh3_) else (_why_bad(p) or (f"{rp3_} {_reply_does(fen, ref_u)}" if _reply_does(fen, ref_u) else ""))
            what_ = f"was clearly better: {p['san']} allows {rp3_}" + (f" ({mot_ref or wh3_})" if (mot_ref or wh3_) else
                                                                      f"; {wb3_}" if wb3_ else
                                                                      f", and then {side_} is {_band(_mover_wp(p, True))}")
        out["reason"] = (f"{_mv_name(out['better'])} {what_}" + ("" if ":" in what_ else f"; with it {side_} stays {_band(_mover_wp(p, False))}")
                         if out["better"] else f"{side_} is now {_band(wp1)}")
    else:
        out["cause"] = "plan"
        bw_ = _why_better(p, out["better"]) if out["better"] else ""
        bn_ = _mv_name(out["better"]) if out["better"] else ""
        rp2_ = (ref["moves"][1]["san"] if ref and len(ref.get("moves") or []) > 1 else "")
        if not bw_ and rp2_ and p.get("cls") in ("mistake", "blunder"):
            bw_ = ""
            wh2_ = (_why_check_hurts(fen, ref_u) or _seventh(fen, ref_u) or _why_reply(fen, ref_u, best_u) or _reply_threat(fen, ref_u)) if ref_u and len(ref_u) > 1 else ""
            wb2_ = "" if (mot_ref or wh2_) else (_why_bad(p) or (f"{rp2_} {_reply_does(fen, ref_u)}" if _reply_does(fen, ref_u) else ""))
            out["reason"] = (f"it allows {rp2_}" + (f" ({mot_ref or wh2_})" if (mot_ref or wh2_) else "")
                             + (f"; {wb2_}" if wb2_ else f", and {side_} is then {_band(wp1)}" if _band(wp1) != _band(_mover_wp(p, False)) else "")
                             + (f"; {bn_} was clearly better" + (f" ({side_} would stay {_band(_mover_wp(p, False))})"
                                                                 if _band(wp1) != _band(_mover_wp(p, False)) else "") if bn_ else ""))
        if not bw_ and out["better"] and p.get("cls") == "inaccuracy":
            bw_ = _better_does(p, out["better"])
        if bw_ and rp2_ and p.get("cls") in ("mistake", "blunder") and "allows" not in bw_:
            wy_ = _seventh(fen, ref_u) or _why_reply(fen, ref_u, best_u) if ref_u and len(ref_u) > 1 else ""
            if wy_:
                out["reason"] = f"it allows {rp2_} ({wy_}); {bn_} was better: {bw_}"
                bw_ = ""
        out["reason"] = out.get("reason") if (not bw_ and rp2_ and p.get("cls") in ("mistake", "blunder")) else (f"{bn_} was better: {bw_}" if bw_ else
                         (f"{bn_} was a little more precise ({side_} is {_band(wp1)} either way)"
                          if _band(wp1) == _band(_mover_wp(p, False)) else
                          f"after it {side_} is {_band(wp1)}; with {bn_} {side_} would stay "
                          f"{_band(_mover_wp(p, False))}") if out["better"] else f"after it {side_} is {_band(wp1)}")
    if out["cause"] in ("plan", "endgame", "endgame_king", "endgame_rook", "endgame_pawn") and best_u and ref_u:
        try:
            from .consequence import long_term
            lt_ = long_term(fen, ref_u, best_u) if 12 < _mover_wp(p, False) < 95 and wp1 > 4 else ""
        except Exception:    # noqa: BLE001
            lt_ = ""
        if lt_:
            r_ = out["reason"]
            if re.match(r"(after it \w+ is|.{2,20} was a little more precise)", r_):
                r_ = f"{_mv_name(out['better'])} was better" if out.get("better") else r_
            out["reason"] = f"{r_}; in the long run it {lt_}" if r_.startswith("it ") else f"in the long run it {lt_}; {r_}"
            out["long_term"] = lt_
    mv_ = chess.Move.from_uci(p["uci"])
    if out["cause"] in ("forcing", "quiet_threat", "tactic", "plan", "endgame", "endgame_king", "endgame_rook",
                        "endgame_pawn"):
        from .tactic_words import guard_left, weakened_squares
        gl = guard_left(b, mv_) if out["cause"] in ("forcing", "quiet_threat", "tactic") else None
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
                seqs = [(ref["moves"][1:4] if ref else [])]     # the start of the line shown: a direct use, not a late one
                for seq in seqs:
                    for mm in seq:
                        # only a move of the opponent uses the square (the line starts with the opponent's reply)
                        if chess.parse_square(mm["uci"][2:4]) in ws and mm not in used and seq.index(mm) % 2 == 0:
                            used.append(mm)
                    if used:
                        break
                ek_ = b.king(them)
                near_ = [q for q in ws if ek_ is not None and chess.square_distance(ek_, q) <= 2]
                if not used and near_ and p.get("phase") == "endgame":
                    q_ = near_[0]
                    a3_ = chess.Board(p["fen_after"])
                    rt_ = _king_route(a3_, ek_, q_, us)
                    them_name = "white" if them == chess.WHITE else "black"
                    if rt_:
                        out["reason"] = (f"it takes away the pawn guard of {chess.square_name(q_)}, and the {them_name} king "
                                         f"can walk in there ({'-'.join(chess.square_name(x) for x in rt_)})"
                                         + (f"; it costs {out['gives']}" if out.get("gives") else ""))
                        out["cause"] = "pawn_cover"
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
    if out["cause"] in ("pawn_cover", "plan", "endgame", "endgame_king", "endgame_rook", "endgame_pawn") and best_u:
        own_later = [best_u[2]] if len(best_u) > 2 else []     # the mover's very next move in the best line
        if p["uci"] in own_later and out.get("better") and p.get("cls") in ("mistake", "blunder") and _mover_wp(p, False) >= 35 and float(p.get("loss") or 0) >= 10:
            out["cause"] = "order"
            k_ = own_later.index(p["uci"])
            out["reason"] = (f"the move itself is fine, but too early: {_mv_name(out['better'])} first"
                             + (f" ({_why_better(p, out['better'])})" if _why_better(p, out["better"]) else "")
                             + f", and {p['san']} can follow {'a move later' if k_ == 0 else 'later'}")
    if out["cause"] == "missed" and out.get("better"):
        try:
            bm2_ = b.parse_san(out["better"])
            if b.is_capture(bm2_) and b.attackers(them, bm2_.to_square):
                out["cause"] = "missed_defended"    # the unit was defended: the lesson is about the recapture
        except ValueError:
            pass
    out["rule"] = RULES[out["cause"]]
    out["line"] = _sans(best, p["num"], 6)
    out["missed"] = out["cause"] in ("missed", "missed_mate", "missed_check", "missed_quiet", "missed_defended") \
        and not out.get("also_missed")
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
    e0_ = _ev(p.get("eval"))
    e1_ = _ev(p.get("eval_after"))
    if e1_.get("mate") is not None and (e1_["mate"] > 0) != (p["color"] == "w") and abs(e1_["mate"]) == 1 and \
            not (e0_.get("mate") is not None and abs(e0_["mate"]) <= 2) and "mate" not in s_:
        b_ = chess.Board(p["fen"]); b_.push(chess.Move.from_uci(p["uci"]))
        for m_ in list(b_.legal_moves):
            c_ = b_.copy(stack=False); c_.push(m_)
            if c_.is_checkmate():
                return f"{p['san']}: walks into mate in one ({b_.san(m_)})."
    if not fact and e0_.get("mate") is None and _mover_wp(p, False) < 6 and not re.search(r"x|=|#", p["san"]):
        return f"{p['san']}: the position is already lost; nothing changes that."
    if e0_.get("mate") is not None and e0_["mate"] != 0 and not fact:
        mine_ = (e0_["mate"] > 0) == (p["color"] == "w")
        pr_ = _plain_reason(p)
        if pr_ in ("checkmate",) or (pr_ and re.search(r"x|=", p["san"])):
            return f"{p['san']}: {pr_}."
        qq_ = _quiet_reason(p) if mine_ else ""
        if qq_:
            return f"{p['san']}: {qq_}."
        kp_ = all(pc_.piece_type in (chess.KING, chess.PAWN) for pc_ in chess.Board(p["fen"]).piece_map().values())
        if kp_:                                  # a pawn ending: the pawn queens, the mate is far away
            return f"{p['san']}: " + ("keeps the win on track: the pawn will queen." if mine_ else "the pawn can no longer be stopped.")
        return f"{p['san']}: " + ("keeps the forced mate going." if mine_ else "the mate can no longer be stopped.")
    if later is not None and not fact and re.search(r": it wins ", s_) and (
            _game_gain(p, later) < 1 or ("back two" in s_ and _game_gain(p, later) < 2)):
        return _fallback(p)
    if re.match(r"\S+: (?:it )?brings the (king|rook|knight|bishop|queen) to [a-h][1-8]\.$", s_) or \
            re.search(r": (?:it )?(?:brings the king closer to the action|a king move back \(it waits or defends\))\.$", s_):
        return _fallback(p)
    if not fact or p.get("cls") in ("best", "good"):
        # a capture or a promotion is described by what it does on the board, not by the engine line's idea
        if re.search(r"x|=", p["san"]) and _plain_reason(p) and "mate" not in s_.split(": ", 1)[-1][:12]:
            return _fallback(p)
        # "next comes X" describes a later move, not this one
        s2_ = re.sub(r"(?:; |: )?next comes [^;.]+(?:\([^)]*\))?", "", s_).strip()
        if s2_ != s_:
            s_ = s2_ if re.search(r": \S", s2_) else _fallback(p)
            if not s_.endswith("."):
                s_ += "."
    return s_


def _own_idea(p: dict) -> str:
    """The concrete first reason of the engine's own idea for a move that was the best move."""
    m = re.match(rf"The idea of {re.escape(p['san'])} \([^)]*\): ([^;.]+)", p.get("idea") or "")
    if not m:
        return ""
    r_ = m.group(1).strip()
    if not re.match(r"(?:it )?(?:attacks|threatens|takes|castles|opens|stops|defends|forks|pins|traps|"
                    r"creates a passed|promotes|forces|cuts|blockades|protects|guards|covers)", r_):
        return ""                              # 'wins X' from an engine line is not said for a move in the game
    return r_[3:] if r_.startswith("it ") else r_


def _fallback(p: dict) -> str:
    oi_ = _own_idea(p) if p.get("cls") in ("best", "good") else ""
    if oi_:
        return f"{p['san']}: {oi_}."
    pr_ = _plain_reason(p)
    if pr_:
        return f"{p['san']}: {pr_}."
    return f"{p['san']}."                     # nothing to say beyond the move: say nothing


def _short_line(p: dict, fact: dict | None) -> str:
    san = p["san"]
    cls = p.get("cls")
    if cls == "book":
        return f"{san}: a known opening move."
    if fact and cls in ("inaccuracy", "mistake", "blunder"):
        sym = {"inaccuracy": "?!", "mistake": "?", "blunder": "??"}[cls]
        if fact.get("missed"):
            sym = sym.replace("??", "?") + " (missed chance)"         # the same symbol as everywhere else, with the kind of error
        return f"{san}{sym}: {fact['reason']}." + (f" Better: {fact['better']}." if fact.get("better") and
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
    plain = _plain_reason(p)
    if plain and cls in ("best", "good"):
        return f"{san}: {plain}."
    return f"{san}."


_PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}


_PH_NEXT = {"opening": "middlegame", "middlegame": "endgame"}


def _phase_line(plies: list, phase: str, plan_ev: list | None = None) -> str:
    """One sentence per phase: its moves, what each side was aiming at (the most frequent concrete target on the
    plan cards), and how it ended."""
    from collections import Counter
    qs = [q for q in plies if q.get("phase") == phase]
    if len(qs) < 4:
        return ""
    tg = {}
    for sd in ("white", "black"):
        c_ = Counter()
        for q in qs:
            gl = ((q.get("card") or {}).get(sd) or {}).get("goal") or ""
            parts = gl.split(": ")
            if len(parts) >= 2 and len(parts[1]) < 60 and re.match(r"(?:the|a|an) ", parts[1]) \
                    and re.search(r"pawn|file", parts[1]) and "only" not in parts[1] and "outpost" not in parts[1]:
                c_[parts[1]] += 1
        if c_:
            t_, n_ = c_.most_common(1)[0]
            if n_ >= max(3, len(qs) // 2):         # a target for most of the phase, not for a moment
                q0_ = next((q for q in qs if f": {t_}" in (((q.get("card") or {}).get(sd) or {}).get("goal") or "")), None)
                tg[sd] = t_ + ""
    w_end = _ev(qs[-1].get("eval_after")).get("wp", 50)
    e_end = _ev(qs[-1].get("eval_after"))
    end_ = ("White is winning" if e_end.get("mate", 0) and e_end["mate"] > 0 else
            "Black is winning" if e_end.get("mate", 0) and e_end["mate"] < 0 else
            "the position was about equal" if _band(w_end) == "about equal" else
            f"White was {_band(w_end)}" if w_end >= 55 else f"Black was {_band(100 - w_end)}")
    aims = []
    idx0 = plies.index(qs[0])
    idx1 = plies.index(qs[-1])
    pe_ = [e for e in (plan_ev or []) if idx0 <= e["start"] <= idx1]
    for col_ in (True, False):
        mine_ = [e["text"] for e in pe_ if e["side"] == col_][:2]
        aims += mine_
    if not aims:
        if tg.get("white"):
            aims.append(f"White's asset was {tg['white']}" if "passed pawn" in tg["white"] else f"White aimed at {tg['white']}")
        if tg.get("black"):
            aims.append(f"Black's asset was {tg['black']}" if "passed pawn" in tg["black"] else f"Black aimed at {tg['black']}")
    span = f"{qs[0]['num']}{qs[0]['san']} to {qs[-1]['num']}{qs[-1]['san']}"
    return (f"The {phase} ({span}): " + ("; ".join(aims) + ". " if aims else "") + f"At its end {end_}.")


def _quiet_reason(p: dict) -> str:
    """A plain reason for a quiet move that has no other note (king and rook moves in the endgame)."""
    try:
        b = chess.Board(p["fen"]); m = chess.Move.from_uci(p["uci"]); us = b.turn
        pt = b.piece_type_at(m.from_square)
        a = b.copy(stack=False); a.push(m)
        from .material import VAL as _V
        ek_ = b.king(not us)
        if pt == chess.KING and ek_ is not None and all(b.piece_at(x).color == us for x in b.piece_map() if x != ek_) \
                and (b.pieces(chess.QUEEN, us) or b.pieces(chess.ROOK, us)) and \
                chess.square_distance(m.to_square, ek_) < chess.square_distance(m.from_square, ek_):
            return "the king comes closer to help with the mate"
        if pt == chess.KING and not b.pieces(chess.QUEEN, True) and not b.pieces(chess.QUEEN, False):
            def passed(c):
                out = []
                for sq in b.pieces(chess.PAWN, c):
                    f, r = chess.square_file(sq), chess.square_rank(sq)
                    ahead = [x for x in b.pieces(chess.PAWN, not c) if abs(chess.square_file(x) - f) <= 1
                             and (chess.square_rank(x) > r if c else chess.square_rank(x) < r)]
                    if not ahead:
                        out.append(sq)
                return out
            for sq in passed(not us):
                if chess.square_distance(m.to_square, sq) < chess.square_distance(m.from_square, sq):
                    return f"the king goes after the passed pawn on {chess.square_name(sq)}"
            for sq in passed(us):
                fw = 1 if us == chess.WHITE else -1
                if chess.square_file(m.to_square) in (chess.square_file(sq) - 1, chess.square_file(sq), chess.square_file(sq) + 1) \
                        and 0 < (chess.square_rank(m.to_square) - chess.square_rank(sq)) * fw <= 2 and \
                        not b.pieces(chess.ROOK, True) | b.pieces(chess.ROOK, False) | b.pieces(chess.KNIGHT, True) | \
                        b.pieces(chess.KNIGHT, False) | b.pieces(chess.BISHOP, True) | b.pieces(chess.BISHOP, False):
                    return f"the king goes in front of its pawn on {chess.square_name(sq)} and clears the way"
                if chess.square_distance(m.to_square, sq) < chess.square_distance(m.from_square, sq):
                    return f"the king supports the passed pawn on {chess.square_name(sq)}"
            ep_ = [x for x in b.pieces(chess.PAWN, not us) if not b.attackers(not us, x)]   # only unguarded pawns are targets
            if ep_:
                dn = min(chess.square_distance(m.to_square, x) for x in ep_)
                do = min(chess.square_distance(m.from_square, x) for x in ep_)
                if dn < do and dn <= 3:
                    tg = min(ep_, key=lambda x: chess.square_distance(m.to_square, x))
                    return f"the king heads for the enemy pawn on {chess.square_name(tg)}"
            ctr = lambda q: max(abs(chess.square_file(q) - 3.5), abs(chess.square_rank(q) - 3.5))
            heavy_ = len(b.pieces(chess.ROOK, True)) + len(b.pieces(chess.ROOK, False))
            if ctr(m.to_square) < ctr(m.from_square) and (heavy_ <= 2 or p.get("phase") == "endgame") \
                    and chess.square_rank(m.to_square) not in (0, 7):
                return "the king comes towards the centre"
        if pt in (chess.QUEEN, chess.ROOK) and len(a.piece_map()) <= 4 and not a.pieces(chess.PAWN, not us) \
                and len(a.pieces(chess.KING, not us)) and all(a.piece_at(x).color == us or a.piece_type_at(x) == chess.KING
                                                              for x in a.piece_map()):
            n0 = sum(1 for x in chess.SquareSet(b.attacks(b.king(not us))) if not b.is_attacked_by(us, x))
            n1 = sum(1 for x in chess.SquareSet(a.attacks(a.king(not us))) if not a.is_attacked_by(us, x))
            if n1 < n0:
                return f"the {chess.piece_name(pt)} takes squares from the enemy king (the box gets smaller)"
        if pt == chess.ROOK:
            new = [t for t in a.attacks(m.to_square) if a.piece_at(t) and a.piece_at(t).color != us
                   and a.piece_type_at(t) == chess.PAWN and t not in b.attacks(m.from_square)]
            if new:
                return f"the rook attacks the pawn on {chess.square_name(new[0])}"
    except Exception:    # noqa: BLE001
        return ""
    return ""



def _example(cause: str, t: str) -> str:
    """The part of a reason that shows the lesson: for a missed chance, the chance (not the other damage)."""
    k = (t or "").find("it misses ")
    return t[k:].rstrip(".") if cause.startswith("missed") and k > 0 else _gist(t)


def _gist(t: str) -> str:
    """The first part of a reason, cut at a '; ' outside brackets."""
    dep, i0 = 0, None
    for i, ch in enumerate(t or ""):
        dep += (ch == "(") - (ch == ")")
        if dep == 0 and t[i:i + 2] == "; ":
            i0 = i
            break
    return (t[:i0] if i0 else t or "").rstrip(".")


def _reply_threat(fen: str, ref_u: list) -> str:
    """What the opponent's reply threatens (when it is not a capture or check): 'it threatens Rg3, trapping ...'."""
    try:
        from .line_effect import _threat_after
        b = chess.Board(fen); b.push(chess.Move.from_uci(ref_u[0]))
        m = chess.Move.from_uci(ref_u[1])
        if b.is_capture(m) or b.gives_check(m):
            return ""
        t = _threat_after(b, m)
        return t.replace("it threatens", "it threatens", 1) if t and t.startswith("it threatens") else ""
    except Exception:    # noqa: BLE001
        return ""


def _why_reply(fen: str, ref_u: list, best_u: list) -> str:
    try:
        from .consequence import why_reply
        return why_reply(fen, ref_u, best_u)
    except Exception:    # noqa: BLE001
        return ""


def _reply_does(fen: str, ref_u: list) -> str:
    """What the opponent's reply does, read from the board (a last resort for 'it allows X')."""
    try:
        from .review import move_purpose
        b = chess.Board(fen); b.push(chess.Move.from_uci(ref_u[0]))
        m = chess.Move.from_uci(ref_u[1])
        if m.to_square == chess.Move.from_uci(ref_u[0]).to_square:
            return ""                              # a recapture says nothing about why the move was bad
        t = move_purpose(b, m)
        if t and not re.match(r"^(takes|trades|check|improves|brings the king|gets out|activates the king|a rook to|play on|pressure on a weak|stops|prepares)", t):
            return t
    except Exception:    # noqa: BLE001
        pass
    return ""


def _better_does(p: dict, better: str) -> str:
    """What the better move does on the board, for small inaccuracies with no other reason."""
    try:
        from .review import move_purpose
        b = chess.Board(p["fen"]); m = b.parse_san(better)
        t = move_purpose(b, m)
        if t and len(t) < 90 and not re.search(r"^(improves the|play on the|a rook to an open|pressure on a weak|stops |prepares |takes the|trades the|takes back)", t):
            return t
    except Exception:    # noqa: BLE001
        pass
    return ""


def _seventh(fen: str, ref_u: list) -> str:
    """After the played move: a reply pawn that lands on the 7th rank threatens to queen (and may fork)."""
    try:
        b = chess.Board(fen); b.push(chess.Move.from_uci(ref_u[0]))
        m = chess.Move.from_uci(ref_u[1]); them = b.turn
        if b.piece_type_at(m.from_square) != chess.PAWN or m.promotion or \
                chess.square_rank(m.to_square) != (6 if them == chess.WHITE else 1):
            return ""
        b.push(m)
        qs = chess.square(chess.square_file(m.to_square), 7 if them == chess.WHITE else 0)
        hit = [t for t in b.attacks(m.to_square) if b.piece_at(t) and b.piece_at(t).color != them
               and b.piece_type_at(t) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
        return (f"the pawn threatens to queen on {chess.square_name(qs)}"
                + (f" and attacks the {chess.piece_name(b.piece_type_at(hit[0]))} on {chess.square_name(hit[0])}" if hit else ""))
    except Exception:    # noqa: BLE001
        return ""


def _why_check_hurts(fen: str, ref_u: list) -> str:
    """After the played move and a checking reply: why the checking piece cannot simply be taken
    (a pinned defender, a covered square for the king)."""
    try:
        b = chess.Board(fen)
        b.push(chess.Move.from_uci(ref_u[0]))
        r = chess.Move.from_uci(ref_u[1])
        if not b.gives_check(r):
            return ""
        b.push(r)
    except Exception:    # noqa: BLE001
        return ""
    to = r.to_square
    me = b.turn
    out = []
    for sq in b.attackers(me, to):
        pc = b.piece_at(sq)
        mv = chess.Move(sq, to)
        if mv in b.legal_moves:
            return ""                          # it can be taken: nothing to explain
        if pc.piece_type == chess.KING:
            out.append(f"the king cannot take on {chess.square_name(to)}: the square is covered")
        elif b.is_pinned(me, sq):
            out.append(f"the {_PN.get(pc.piece_type, 'piece')} on {chess.square_name(sq)} cannot take: it is pinned")
    return "; ".join(out[:2])


def _mv_name(san: str) -> str:
    """A pawn move next to piece moves reads like a square: say 'the pawn move b6'."""
    return f"the pawn move {san}" if san and san[0] in "abcdefgh" and "x" not in san else san


def _pos_idea(p: dict, uci: str, line: list, want: str, later: bool = False, compare: list | None = None) -> str:
    """The long-term idea of a move from the network's piece values (cu/positional), or ''."""
    if os.environ.get("REVIEW_POSITIONAL", "1") == "0":
        return ""
    try:
        from . import positional as POS
        xs = POS.ideas(p["fen"], uci, line, want=want, later=later, compare=compare)
        if not xs:
            return ""
        t = xs[0]["text"]
        return t[3:] if t.startswith("it ") else t
    except Exception:    # noqa: BLE001
        return ""


def _why_better(p: dict, better: str) -> str:
    """The first reason the engine's move is given ('Why Rc7 (...): it attacks ...') - only a concrete one.
    Without one, the long-term idea of the move (positional) is given if the network sees one."""
    r_ = _why_better0(p, better)
    st_ = re.match(r"stops (\S+)", r_ or "")
    pr_ = re.match(r"prepares (\S+)", r_ or "")
    if pr_:
        bl0_ = next((l for l in p.get("lines", []) if l.get("kind") == "best"), None)
        if not any(x["san"].rstrip("+") == pr_.group(1).rstrip(".,;+") for x in (bl0_ or {}).get("moves", [])[2::2]):
            r_ = ""
    if st_:
        rl_ = next((l for l in p.get("lines", []) if l.get("kind") == "refutation"), None)
        if not any(x["san"].rstrip("+") == st_.group(1).rstrip("+") for x in (rl_ or {}).get("moves", [])[1:6]):
            r_ = ""
    if r_:
        return r_
    bl_ = next((l for l in p.get("lines", []) if l.get("kind") == "best"), None)
    if bl_ and bl_.get("moves") and bl_["moves"][0]["san"] == better:
        rf_ = next((l for l in p.get("lines", []) if l.get("kind") == "refutation"), None)
        cmp_ = [x["uci"] for x in rf_["moves"]] if rf_ and rf_.get("moves") else [p["uci"]]
        return _pos_idea(p, bl_["moves"][0]["uci"], [x["uci"] for x in bl_["moves"][1:]], "good", compare=cmp_)
    return ""


def _why_bad(p: dict) -> str:
    """The long-term damage of the move played (positional), seen along the refutation line."""
    rf_ = next((l for l in p.get("lines", []) if l.get("kind") == "refutation"), None)
    if not rf_ or not rf_.get("moves"):
        return ""
    bl_ = next((l for l in p.get("lines", []) if l.get("kind") == "best"), None)
    cmp_ = [x["uci"] for x in bl_["moves"]] if bl_ and bl_.get("moves") else None
    return _pos_idea(p, p["uci"], [x["uci"] for x in rf_["moves"][1:]], "bad", compare=cmp_)


def _why_better0(p: dict, better: str) -> str:
    m = re.match(r"Why (\S+) \([^)]*\): ([^;.]+)", p.get("why") or "")
    if not m or m.group(1) != better:
        return ""
    r_ = m.group(2).strip()
    if re.search(r"out of attack|to safety", r_):
        return ""                              # saving a piece: the move played usually does that too
    if re.match(r"(?:it )?wins", r_):
        bl_ = next((l for l in p.get("lines", []) if l.get("kind") == "best"), None)
        us_ = chess.WHITE if p["color"] == "w" else chess.BLACK
        if not bl_:
            return ""
        bu_ = [x["uci"] for x in bl_["moves"]]
        if outcome(p["fen"], bu_[:9], us_).net < 1 or _concrete_loss(p["fen"], chess.Move.from_uci(bu_[0]), bu_, us_, "") == "GIVEN":
            return ""                          # not won by force inside the line
    # only a concrete reason: material, a threat, an attack, safety - not a route, a label or a general idea
    if not re.match(r"(?:it )?(?:wins|attacks|threatens|takes|castles|opens the diagonal|stops|defends|forks|pins|traps|"
                    r"moves the attacked|keeps the|creates a passed|promotes|forces)", r_) or "where the enemy king is" in r_:
        return ""
    return r_[3:] if r_.startswith("it ") else r_


def _king_route(b: chess.Board, frm: int, to: int, enemy: chess.Color, max_steps: int = 4) -> list:
    """Shortest king walk from `frm` to `to` that avoids squares the `enemy` pawns attack or occupied squares."""
    bad = set()
    for p_ in b.pieces(chess.PAWN, enemy):
        bad |= set(b.attacks(p_))
    prev, frontier = {frm: None}, [frm]
    for _ in range(max_steps):
        nxt = []
        for sq in frontier:
            for t in chess.SquareSet(chess.BB_KING_ATTACKS[sq]):
                if t in prev or t in bad or (b.piece_at(t) and (t != to or b.color_at(t) != enemy)):
                    continue
                prev[t] = sq
                if t == to:
                    path = [t]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return path[::-1]
                nxt.append(t)
        frontier = nxt
    return []


def _net_units(caps_c: list, caps_u: list) -> list:
    rest = list(caps_c)
    for v, _pt, sq_u, *_ in sorted(caps_u, key=lambda x: -x[0]):
        k_ = next((i_ for i_, x in enumerate(rest) if x[0] == v and x[2] == sq_u), None)   # taken back on that square
        if k_ is None:
            k_ = next((i_ for i_, x in enumerate(rest) if x[0] == v and
                       not any(y[2] == x[2] for y in caps_u)), None)
        if k_ is None:
            k_ = next((i_ for i_, x in enumerate(rest) if x[0] == v), None)
        if k_ is not None:
            rest.pop(k_)
    return [x for x in rest if x[0] >= 1]


def _concrete_loss(fen: str, mv: chess.Move, pv: list, col: chess.Color, reply: str) -> str:
    """Say on the board what is lost: 'after Qxd4 Nxf6+ gxf6, the pawn on d4 is gone' style. Captures of equal value
    on both sides cancel (trades); what is left of `col`'s captures is the material won. Also say when the move itself
    took away a guard of that square."""
    from .material import VAL
    b = chess.Board(fen)
    caps_c, caps_u, hist = [], [], []
    for u in pv:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        mover, sn = b.turn, b.san(m)
        cap = b.piece_type_at(m.to_square) if b.is_capture(m) else (chess.PAWN if b.is_en_passant(m) else None)
        b.push(m)
        hist.append(sn)
        if cap:
            (caps_c if mover == col else caps_u).append((VAL.get(cap, 0), cap, m.to_square, sn, len(hist)))
    # a unit its owner moved on purpose in the line (a4-a5, ...f4) is given, not lost by the move
    b2 = chess.Board(fen)
    moved_to = set()
    for u in pv:
        m = chess.Move.from_uci(u)
        if m not in b2.legal_moves:
            break
        if b2.turn != col and not b2.is_capture(m) and len(moved_to) < 99 and b2.move_stack:
            moved_to.add(m.to_square)
        b2.push(m)
    had_ = _net_units(caps_c, caps_u)
    caps_c = [x for x in caps_c if x[2] not in moved_to]
    rest = _net_units(caps_c, caps_u)[:2]
    if not rest:
        return "GIVEN" if had_ else ""         # what falls was pushed forward by its owner: not lost by this move
    names = [f"the {_PN.get(x[1], 'piece')} on {chess.square_name(x[2])}" for x in rest]
    sans = [x[3] for x in rest]
    first = rest[0][4]
    before = hist[1:first - 1]                  # moves between the played move and the first winning capture
    lead = ("after " + " ".join(before) + ", " if 0 < len(before) <= 4 else
            f"after {before[0]} and the exchanges that follow, " if before and any("x" in x for x in before) else
            f"after {before[0]}, a few moves later " if before else "")
    txt = (f"{lead}{sans[0]} takes {names[0]}" if len(rest) == 1 else
           (f"{lead}{sans[0]} and {sans[1]} take the {_PN.get(rest[0][1], 'piece')}s on "
            f"{chess.square_name(rest[0][2])} and {chess.square_name(rest[1][2])}" if rest[0][1] == rest[1][1] else
            f"{lead}{sans[0]} and {sans[1]} take {names[0]} and {names[1]}"))
    a = chess.Board(fen)
    if rest[0][2] in a.attacks(mv.from_square):
        a.push(mv)
        if rest[0][2] not in a.attacks(mv.to_square):
            txt += f"; the {_PN.get(a.piece_type_at(mv.to_square), 'piece')} no longer guards {chess.square_name(rest[0][2])}"
    return txt


def _won_squares(fen: str, pv: list, col: chess.Color) -> set:
    """Squares where `col` captures material along the line, beyond plain recaptures of an equal piece."""
    b = chess.Board(fen)
    out, last_lost = set(), None
    for u in pv:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        if b.is_capture(m):
            pt = b.piece_type_at(m.to_square) or chess.PAWN
            if b.turn == col:
                out.add(m.to_square)
        b.push(m)
    return out


def _winning_capture(fen: str, pv: list, col: chess.Color) -> str:
    """The capture by `col` that leaves it ahead in material for good (its SAN), or ''."""
    from .material import balance
    b = chess.Board(fen)
    base = balance(b, col)
    best_, san_ = None, ""
    for u in pv:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        mover = b.turn
        sn = b.san(m)
        cap = b.is_capture(m)
        b.push(m)
        if cap and mover == col and balance(b, col) - base >= 1 and san_ == "":
            san_ = sn
        elif san_ and balance(b, col) - base < 1:
            san_ = ""                         # given back: not the winning capture
    return san_


def _lc(t: str) -> str:
    """Lower-case the first letter of a sentence, but never a piece letter of a move (Bxc3, Nf3, O-O)."""
    if re.match(r"[KQRBN][a-h1-8x]|O-O", t or ""):
        return t
    return t[:1].lower() + t[1:]


def _unique(p: dict, gap: float = 10) -> bool:
    """A puzzle needs one answer: the engine's move is clearly better than its second choice."""
    alts = p.get("alternatives") or []
    if len(alts) < 2:
        return True
    sg = 1 if p["color"] == "w" else -1
    w = [(a["eval"]["wp"] if sg > 0 else 100 - a["eval"]["wp"]) for a in alts[:2]]
    return w[0] - w[1] >= gap and w[1] < 85      # when the second move still wins easily, there is no puzzle


def _plain_reason(p: dict) -> str:
    """A plain fact about the move itself, when nothing better is known: mate, a recapture, a capture, a check,
    castling, a promotion, or the only good move."""
    try:
        b = chess.Board(p["fen"])
        m = chess.Move.from_uci(p["uci"])
    except Exception:    # noqa: BLE001
        return ""
    a = b.copy(stack=False)
    a.push(m)
    if a.is_checkmate():
        return "checkmate"
    if m.promotion:
        return f"the pawn promotes to a {_PN.get(m.promotion, 'queen')}"
    alts = p.get("alternatives") or []
    only_ = False
    if p.get("cls") == "best" and len(alts) >= 2:
        sg = 1 if p["color"] == "w" else -1
        w0 = alts[0]["eval"]["wp"] if sg > 0 else 100 - alts[0]["eval"]["wp"]
        w1 = alts[1]["eval"]["wp"] if sg > 0 else 100 - alts[1]["eval"]["wp"]
        only_ = w0 - w1 >= 15 and 10 < w0 < 97 and w1 < 60   # not 'only' when the other move still wins
    if b.is_castling(m):
        return "castles: the king is safe and the rook joins the game"
    if b.is_capture(m):
        cap = b.piece_type_at(m.to_square) or chess.PAWN
        back = False
        if b.move_stack == [] and p.get("_prev_to") == m.to_square:
            back = True
        txt = f"takes {'back ' if back else ''}the {_PN.get(cap, 'piece')}"
        if back and p.get("_prev_fen"):
            from .material import balance as _bl
            gain_ = _bl(a, b.turn) - _bl(chess.Board(p["_prev_fen"]), b.turn)
            if p.get("_end_fen"):
                gain_ = min(gain_, _bl(chess.Board(p["_end_fen"]), b.turn) - _bl(chess.Board(p["_prev_fen"]), b.turn))
            if gain_ >= 1 and _mover_wp(p, True) >= 25:   # no 'wins' when the trade leaves a lost position
                txt = f"takes the {_PN.get(cap, 'piece')}, and wins {'a pawn' if gain_ == 1 else 'material'} in the exchange"
        if a.is_check():
            txt += " with check"
        if b.legal_moves.count() == 1:
            return "the only legal move"
        if txt in ("takes the pawn", "takes back the pawn", f"takes back the {_PN.get(cap, 'piece')}") and not only_:
            return ""                              # only restates the move
        return txt + (" (the only good move)" if only_ and not back else "")
    if b.legal_moves.count() == 1:
        return "the only legal move"
    if b.is_check():
        qr_ = _quiet_reason(p) if b.piece_type_at(m.from_square) == chess.KING else ""
        return (f"gets out of check: {qr_}" if qr_ else "gets out of check") + (" (the only good move)" if only_ else "")
    if a.is_check():
        return "gives check" + (" (the only good move)" if only_ else "")
    from .material import VAL
    mp_ = b.piece_type_at(m.from_square)
    for t in a.attacks(m.to_square):
        pc_ = a.piece_at(t)
        if pc_ and pc_.color != b.turn and pc_.piece_type not in (chess.PAWN, chess.KING) and t not in b.attacks(m.from_square) \
                and (VAL.get(pc_.piece_type, 0) > VAL.get(mp_, 0) or not a.attackers(not b.turn, t)):
            return f"attacks the {_PN.get(pc_.piece_type, 'piece')} on {chess.square_name(t)}" + (" (the only good move)" if only_ else "")
    return "the only good move here" if only_ else ""


def build_levels(g: dict) -> dict:
    """The coach view at three levels; the club level also sits at the top level for older viewers."""
    from . import plans as PL
    try:
        g["plans"] = [{k: v for k, v in e.items()} for e in PL.find(g["plies"])]    # read once, used by every level
    except Exception:    # noqa: BLE001
        g["plans"] = []
    from . import opening_rules as OR
    try:
        g["opening_principles"] = OR.annotate(g["plies"])          # master counts and golden rules, read once
        g["opening_principles_text"] = OR.summary_text(g["opening_principles"]) if chess.Board(g["plies"][0]["fen"]).board_fen() == chess.STARTING_BOARD_FEN else []
    except Exception:    # noqa: BLE001
        g["opening_principles_text"] = []
    from . import line_notes as LN
    try:
        LN.annotate_game(g)
    except Exception:    # noqa: BLE001
        pass
    g.pop("_facts", None)
    out = {lv: build(g, level=lv) for lv in LEVELS}
    g.pop("_facts", None)
    from . import long_view as LV_
    from . import gates as GT_
    for step_ in (LN.decorate, LV_.apply, GT_.apply):
        try:
            step_(g, list(out.values()))
        except Exception as e_:    # noqa: BLE001
            g.setdefault("coach_errors", []).append(f"{step_.__name__}: {e_}")
    if isinstance(g.get("summary"), dict):
        for col_, key_ in (("w", "white"), ("b", "black")):
            if key_ in g["summary"]:
                qs_ = [q for q in g["plies"] if q["color"] == col_]
                g["summary"][key_].update(inaccuracies=sum(q.get("cls") == "inaccuracy" for q in qs_),
                                          mistakes=sum(q.get("cls") == "mistake" for q in qs_),
                                          blunders=sum(q.get("cls") == "blunder" for q in qs_))
    from . import aspects as AS_
    g["coach_view"] = out["club"]
    try:
        AS_.apply(g, list(out.values()))
        from . import follow as FO_
        FO_.apply(g)
    except Exception as e_:    # noqa: BLE001
        g.setdefault("coach_errors", []).append(f"aspects: {e_!r}")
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
                import copy
                if i not in g.setdefault("_facts", {}):          # the same for all three levels: worked out once
                    g["_facts"][i] = analyse_move(p, plies[i - 1] if i else None, plies[i + 1:i + 9])
                facts[i] = copy.deepcopy(g["_facts"][i])
            except Exception:    # noqa: BLE001
                facts[i] = None
    # per-move short text
    mate_seen = {}
    from . import plans as PL
    plan_ev = g.get("plans")
    if plan_ev is None:
        try:
            plan_ev = PL.find(plies)
        except Exception:    # noqa: BLE001
            plan_ev = []
    plan_short = PL.short_for(plies, plan_ev)
    for i, p in enumerate(plies):
        if i:
            pm_ = chess.Move.from_uci(plies[i - 1]["uci"])
            if chess.Board(plies[i - 1]["fen"]).is_capture(pm_):
                p["_prev_to"] = pm_.to_square     # "takes back" only after a capture on that square
                k_ = i - 1                            # the exchange starts with the first capture of the chain
                while k_ > 0 and chess.Board(plies[k_ - 1]["fen"]).is_capture(chess.Move.from_uci(plies[k_ - 1]["uci"])) \
                        and k_ > i - 6:
                    k_ -= 1
                p["_prev_fen"] = plies[k_]["fen"]
                j_ = i + 1                            # the game's own exchange must stay won
                while j_ < len(plies) and j_ < i + 7:
                    bj_ = chess.Board(plies[j_]["fen"]); mj_ = chess.Move.from_uci(plies[j_]["uci"])
                    if not (bj_.is_capture(mj_) or mj_.promotion):
                        break
                    j_ += 1
                p["_end_fen"] = plies[j_]["fen"] if j_ < len(plies) else None
        p["short"] = short_line(p, facts.get(i), plies[i + 1:i + 3])
        if "in the line shown" in p["short"]:
            p["short"] = _fallback(p)              # no line is shown next to the one-liner
        op_ = (p.get("opening") or {}).get("text")
        if op_ and not facts.get(i) and (p["short"] == f"{p['san']}." or "known opening move" in p["short"]):
            p["short"] = f"{p['san']}: {op_}."
        if p["short"] == f"{p['san']}." and i in plan_short:
            p["short"] = f"{p['san']}: {plan_short[i]}."   # a quiet move that belongs to a plan says so
        if "starts a sequence in which" in p["short"]:
            al0_ = (p.get("alternatives") or [{}])[0].get("moves") or []
            if not (i + 1 < len(plies) and len(al0_) > 1 and al0_[1].get("uci") == plies[i + 1]["uci"]):
                p["short"] = _fallback(p)          # an engine line the game did not follow
        if "+" in p["san"] and "takes the open" in p["short"]:
            p["short"] = f"{p['san']}: {_plain_reason(p) or 'check'}."   # a check is about the king, not the file
        if p["short"] == f"{p['san']}.":
            qr_ = _quiet_reason(p)
            if qr_:
                p["short"] = f"{p['san']}: {qr_}."
        if (p["short"] == f"{p['san']}." or re.search(r": (improves the |play on the |a rook to an open|an attack on the |"
                                                      r"advances the pawn majority)", p["short"])) \
                and p.get("cls") in ("best", "good"):
            al_p = (p.get("alternatives") or [{}])[0]
            if al_p.get("uci") == p["uci"]:       # the engine's move: its idea from the network's piece values
                pi_ = _pos_idea(p, p["uci"], [x["uci"] for x in (al_p.get("moves") or [])[1:]], "good")
                if pi_:
                    p["short"] = f"{p['san']}: {pi_}."
        if i >= 2 and p["short"].split(": ", 1)[-1] == (plies[i - 2].get("short") or "").split(": ", 1)[-1] \
                and not facts.get(i) and not re.search(r"mate|lost|known opening", p["short"]):
            p["short"] = _fallback(p)             # the same sentence twice in a row says nothing new
        p.pop("_prev_to", None)
        p.pop("_prev_fen", None)
        p.pop("_end_fen", None)
        if re.search(r": (keeps the forced mate going|the mate can no longer be stopped|the position is already lost)", p["short"]):
            k_ = (p["color"], p["short"].split(": ", 1)[1])
            mate_seen[k_] = mate_seen.get(k_, 0) + 1
            if mate_seen[k_] > 2:
                p["short"] = f"{p['san']}."     # said twice already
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
        if b.is_capture(mv) and not b.is_en_passant(mv):     # taking a loose or bigger piece is no 'strong move'
            from .material import VAL as _VG
            vt_g = _VG.get(b.piece_type_at(mv.to_square), 1); vf_g = _VG.get(b.piece_type_at(mv.from_square), 1)
            if (not b.is_attacked_by(not b.turn, mv.to_square) and vt_g >= 3) or vt_g - vf_g >= 2:
                continue
        kept_ = abs(_mover_wp(p, False) - _mover_wp(p, True)) <= 6
        if w0 - w1 >= 15 and kept_ and not (b.is_capture(mv) and prev_cap) and len(list(b.legal_moves)) > 3 and 10 < w0 < 97:
            goods.append((w0 - w1, i, "gap"))
        elif not prev_cap and 15 < w0 < 88 and i + 10 < len(plies):
            # a winning shot: the game itself wins two points of material or more within three moves
            from .material import balance as _bl
            col_ = chess.WHITE if p["color"] == "w" else chess.BLACK
            g_ = min(_bl(chess.Board(plies[i + k]["fen"]), col_) for k in (9, 10)) - _bl(b, col_)
            alts_ = p.get("alternatives") or []
            if g_ >= 2 and not b.is_check() and alts_ and alts_[0].get("san") == p["san"] and _unique(p, 8):
                goods.append((40 + 2 * g_, i, "shot"))   # the move that won the material, and clearly the best
    # a run of winning moves (Ba4 ... Bxb3+): credit the first one, where the idea started
    shots = sorted(i for sc, i, k in goods if k == "shot")
    drop_ = {j for a_, j in zip(shots, shots[1:]) if j - a_ <= 8 and plies[j]["color"] == plies[a_]["color"]}
    goods = [x for x in goods if x[1] not in drop_]
    best_shot = sorted([x for x in goods if x[2] == "shot"], reverse=True)[:1]
    best_gap = sorted([x for x in goods if x[2] == "gap"], reverse=True)[:1]
    goods = (best_shot or best_gap) if level == "beginner" else best_shot + best_gap
    goods = [(sc, i, k) for sc, i, k in goods]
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
            ear_ = [r_ for r_, k in zip(rep, [k for k in x["idx"] if k != i]) if k < i]
            lat_ = [r_ for r_, k in zip(rep, [k for k in x["idx"] if k != i]) if k > i]
            if ear_:
                same_ = [(plies[k].get("alternatives") or [{}])[0].get("uci") for k in x["idx"]]
                mate1_ = next((plies[k] for k in x["idx"] if k != i and (plies[k].get("eval") or {}).get("mate") in (1, -1)
                               and ((plies[k]["eval"]["mate"] > 0) == (plies[k]["color"] == "w")) and f.get("missed")), None)
                if mate1_:
                    text += f" Even worse, {mate1_['num']}{mate1_['san']} missed mate in one: {mate1_['alternatives'][0]['san']}."
                elif len(set(same_)) == 1:
                    text += f" The same {'chance' if f.get('missed') else 'problem'} was already there at {', '.join(ear_)}."
                else:
                    text += f" A similar {'chance' if f.get('missed') else 'problem'} came before it at {', '.join(ear_)}."
            if lat_:
                text += f" It came up again at {', '.join(lat_)}."
            text += " (See the move list.)"
        rule_ = RULES_BEGINNER.get(f.get("cause"), f.get("rule")) if level == "beginner" else f.get("rule")
        if f.get("cause") in ("plan", "endgame", "endgame_king", "endgame_rook", "endgame_pawn"):
            rule_ = ""                         # a general rule would not fit this move: say only what the move does
        line_ = " ".join((f.get("line") or "").split()[:LV["plies"]])
        if level == "beginner":
            text = re.sub(r" \((?=(?:[^)]*\d\.){2})[^)]*\)", "", text)   # no move lists (2+ moves) for beginners
        moments.append(dict(ply=p["ply"], idx=i, side=SIDE[p["color"]], kind="missed" if f.get("missed") else
                            ("decisive" if i == decisive else p.get("cls")), title=title, text=text,
                            better=f.get("better"), line=line_, rule=rule_, cause=f.get("cause"),
                            loss=round(float(p.get("loss") or 0), 1),
                            puzzle=dict(fen=p["fen"], side=SIDE[p["color"]], answer=f.get("better"),
                                        hint=_hint(p, f))
                            if f.get("better") and _unique(p, 8 if f.get("missed") else 10) and (re.search(r"[x+#]", f["better"]) or f.get("missed") or
                                                     f.get("also_missed") or i == decisive or level == "beginner") else None))
        if f.get("missed") and p.get("symbol") == "??":
            p["symbol"] = "?"                  # a missed win is a big miss, but nothing was lost: no '??'
            p["cls"] = "mistake"
            p["text"] = (p.get("text") or "").replace(" is a blunder", " is a mistake")
            moments[-1]["title"] = moments[-1]["title"].replace("??", "?")
    for gap, i, kind_ in goods:
        p = plies[i]
        idea = re.match(r"The idea of \S+ \([^)]*\): ([^;.]+)", p.get("idea") or "")
        alt2 = (p.get("alternatives") or [{}, {}])[1]
        second = alt2.get("san")
        rep2 = (alt2.get("moves") or [None, None])[1] if len(alt2.get("moves") or []) > 1 else None
        rep2 = rep2.get("san") if isinstance(rep2, dict) else rep2
        if kind_ == "shot":
            from .material import balance as _bl, name_trade as _nt
            col_ = chess.WHITE if p["color"] == "w" else chess.BLACK
            k_ = next((k for k in range(i + 1, min(i + 11, len(plies)))
                       if _bl(chess.Board(plies[k]["fen"]), col_) - _bl(chess.Board(p["fen"]), col_) >= 2), None)
            seq_ = " ".join((f"{plies[k]['num']}" if (plies[k]["color"] == "w" or k == i) else "") + plies[k]["san"]
                            for k in range(i, k_)) if k_ else ""
            text_ = (f"It starts the sequence that wins material in the game ({seq_})." if seq_ else "A strong move.")
        else:
            own_ = _why_better(p, p["san"]) or _plain_reason(p)
            sg_ = 1 if p["color"] == "w" else -1
            w2_ = (alt2.get("eval") or {}).get("wp", 50)
            w2_ = w2_ if sg_ > 0 else 100 - w2_
            nat_ = ("natural-looking " if any(t_[0] == second and t_[1] >= 0.15 for t_ in ((p.get("human") or {}).get("top") or []))
                    else "alternative ")
            fails_ = bool(rep2) and re.search(r"[x+#]", rep2 or "") and _mover_wp(p, False) - w2_ >= 15
            text_ = (f"A strong move{': ' + (idea.group(1) if idea else own_) if (idea or own_) else ''}. "
                     + (f"The {nat_}{second} fails to {rep2}." if second and fails_ else
                        f"The {nat_}{second} was clearly worse." if second else ""))
        moments.append(dict(ply=p["ply"], idx=i, side=SIDE[p["color"]], kind="good", title=f"{p['num']}{p['san']}!",
                            text=text_.strip(),
                            better=None, line="", rule="", cause="good", loss=0.0,
                            puzzle=dict(fen=p["fen"], side=SIDE[p["color"]], answer=p["san"],
                                        hint=("Find the move that starts winning material." if kind_ == "shot"
                                              else ("Find the most precise move." if len(p.get("alternatives") or []) > 1
                                                    and (p["alternatives"][1]["eval"]["wp"] if p["color"] == "w"
                                                         else 100 - p["alternatives"][1]["eval"]["wp"]) >= 60
                                                    else "Only one move keeps the advantage." if _mover_wp(p, False) >= 60
                                                    else "Only one move keeps the balance.")))
                            if kind_ == "shot" or _unique(p, 15) else None))
        if not p.get("symbol"):
            p["symbol"] = "!"                  # the same mark in the move list as in the key moments
    # a drift: several small errors by one side in a row that together decide the game
    seen_ = {m["idx"] for m in moments}
    def _cpl(q):
        e0, e1 = _ev(q.get("eval")), _ev(q.get("eval_after"))
        if e0.get("mate") is not None or e1.get("mate") is not None:
            return 0
        d_ = (e0.get("cp") or 0) - (e1.get("cp") or 0)
        return max(0, d_ if q["color"] == "w" else -d_)
    for col_ in ("w", "b"):
        own = [i for i, q in enumerate(plies) if q["color"] == col_]
        k = 0
        while k < len(own):
            run, tot, j = [], 0, k
            while j < len(own) and (not run or own[j] - run[-1] <= 6):
                q = plies[own[j]]
                if run and any(plies[x].get("cls") in ("mistake", "blunder") and plies[x]["color"] != col_
                               for x in range(run[-1] + 1, own[j])):
                    break                          # the opponent gave it back in between: no drift
                if q.get("cls") in ("inaccuracy", "mistake") and not (facts.get(own[j]) or {}).get("missed"):
                    run.append(own[j]); tot += _cpl(q)
                elif run and own[j] - run[-1] > 4:
                    break
                j += 1
            if len(run) >= 2 and tot >= 150 and not (set(run) & seen_) and 10 < _mover_wp(plies[run[0]], False) < 90:
                mv_s = ", ".join(f"{plies[x]['num']}{plies[x]['san']}{plies[x].get('symbol', '')}" for x in run)
                moments.append(dict(ply=plies[run[0]]["ply"], idx=run[0], side=SIDE[col_], kind="drift",
                                    title=f"{plies[run[0]]['num']}{plies[run[0]]['san']}-{plies[run[-1]]['num']}{plies[run[-1]]['san']}",
                                    text=f"{SIDE[col_]} drifted: {mv_s} together cost about {tot / 100:.1f} pawns. "
                                         + "Better: " + ", ".join(f"{(plies[x]['alternatives'] or [{'san': '?'}])[0]['san']} instead of {plies[x]['san']}" for x in run[:3]) + ".",
                                    better=None, line="", rule="",
                                    cause="drift", loss=float(max(float(plies[x].get("loss") or 0) for x in run)), puzzle=None))
                seen_ |= set(run)
                k = own.index(run[-1]) + 1
            else:
                k += 1
    moments.sort(key=lambda m: int(m["ply"]))
    if level == "beginner":
        moments = [m for m in moments if m["kind"] != "good" or len(moments) <= 3]
    if len(moments) > LV["max_moments"]:
        keep = sorted(moments, key=lambda m: (m["kind"] != "decisive", m["kind"] == "good", -m["loss"]))[:LV["max_moments"]]
        moments = sorted(keep, key=lambda m: int(m["ply"]))
    for m in moments:
        try:
            if plies[m["idx"]].get("phase") == "endgame" and "pawn race" not in m["text"]:
                from . import positional as POS
                rc_ = POS.race(plies[m["idx"]]["fen"])
                if rc_:
                    m["text"] += f" The position is {rc_}."
        except Exception:    # noqa: BLE001
            pass
        if m["kind"] == "decisive":
            m["text"] = "The decisive moment. " + m["text"]
            try:                                   # a natural-looking move after a trap set by the opponent
                q_ = plies[m["idx"]]; h_ = q_.get("human") or {}
                if m["idx"] > 0 and q_.get("cls") == "blunder" and h_.get("played", 0) >= 0.12 \
                        and q_["uci"][2:4] == plies[m["idx"] - 1]["uci"][2:4] and "x" in q_["san"]:
                    pq_ = plies[m["idx"] - 1]
                    m["text"] = (m["text"].replace("The decisive moment. ", "The decisive moment. "
                                 f"{pq_['num']}{pq_['san']} offered a trade, and taking with {q_['san']} loses "
                                 f"(about {int(round(100 * h_['played']))}% of players at this level take). ", 1))
            except Exception:    # noqa: BLE001
                pass
            try:                                   # how the opponent cashed in, in the game itself
                from .material import balance as _blg
                i0_ = m["idx"]; opp_ = chess.BLACK if plies[i0_]["color"] == "w" else chess.WHITE
                base_ = _blg(chess.Board(plies[i0_]["fen"]), opp_)
                for k in range(i0_ + 1, min(len(plies), i0_ + 14)):
                    bk_ = chess.Board(plies[k]["fen"]); bk_.push(chess.Move.from_uci(plies[k]["uci"]))
                    e_ = plies[min(k + 3, len(plies) - 1)]["fen"]
                    if _blg(bk_, opp_) - base_ >= 2 and _blg(chess.Board(e_), opp_) - base_ >= 2 and plies[k]["color"] == ("w" if opp_ == chess.WHITE else "b"):
                        seq_ = " ".join((plies[j]["num"] if (plies[j]["color"] == "w" or j == i0_ + 1) else "") + plies[j]["san"]
                                        for j in range(i0_ + 1, k + 1))
                        m["text"] += f" In the game the opponent cashed in: {seq_}, winning material."
                        break
            except Exception:    # noqa: BLE001
                pass
    # ---- lessons: up to 3 per player; the biggest mistake always first
    lessons = {}
    for side in ("w", "b"):
        mine = [(i, f) for i, f in facts.items() if f and plies[i]["color"] == side and float(plies[i].get("loss") or 0) >= 5]
        if not mine:
            continue
        biggest = max(mine, key=lambda x: float(plies[x[0]].get("loss") or 0))
        by_cause = {}
        for i, f in mine:
            if f["cause"] in ("plan", "endgame", "endgame_king", "endgame_rook", "endgame_pawn"):
                continue                       # no general lesson fits these: they stay in the move list
            by_cause.setdefault(f["cause"], []).append(i)
        if not by_cause:
            lessons[SIDE[side].lower()] = []
            continue                           # the plan lessons below still apply
        # the lessons follow the key moments of this player first (one ranked list), then the other causes
        mc_ = []
        for m_ in sorted([m for m in moments if m["side"] == SIDE[side] and m["kind"] != "good" and m.get("cause")],
                         key=lambda m: -m["loss"]):
            if m_["cause"] in by_cause and m_["cause"] not in mc_:
                mc_.append(m_["cause"])
        if not mc_:
            mc_ = [biggest[1]["cause"]] if biggest[1]["cause"] in by_cause else \
                [max(by_cause, key=lambda c: sum(float(plies[k].get("loss") or 0) for k in by_cause[c]))]
        order = mc_ + sorted([c for c in by_cause if c not in mc_],
                             key=lambda c: -sum(float(plies[k].get("loss") or 0) for k in by_cause[c]))
        out = []
        if level == "beginner":
            order = [c for c in order if c in RULES_BEGINNER]
        for c in order[:2 if level == "beginner" else 3]:
            ks = sorted(by_cause[c])
            mv = ", ".join(f"{plies[k]['num']}{plies[k]['san']}" for k in ks[:4]) + (
                f" and {len(ks) - 4} more" if len(ks) > 4 else "")
            kx_ = max(ks, key=lambda k: float(plies[k].get("loss") or 0))
            ex = facts[kx_]
            rr = RULES_BEGINNER.get(c, RULES[c]) if level == "beginner" else RULES[c]
            out.append(dict(cause=c, rule=rr, moves=[plies[k]["ply"] for k in ks],
                            text=f"{rr} In this game: {mv}." + (
                                f" Example, {plies[kx_]['num']}{plies[kx_]['san']}: {_example(c, ex['reason'])}."
                                if ex.get('reason') else "")))
        lessons[SIDE[side].lower()] = out
    # converting an advantage: a big edge that leaked away over several smaller errors
    for side in ("w", "b"):
        top_ = None
        for k, q in enumerate(plies):
            if q["color"] != side:
                continue
            w_ = _mover_wp(q, False)
            if top_ is None or w_ > top_[1]:
                top_ = (k, w_)
            if top_ and top_[1] >= 75:
                break
        if not top_ or top_[1] < 65:
            continue
        leak_ = [k for k in range(top_[0], len(plies)) if plies[k]["color"] == side
                 and plies[k].get("cls") in ("inaccuracy", "mistake") and _mover_wp(plies[k], True) >= 45]
        lo_ = min((_mover_wp(plies[k], True) for k in leak_), default=100)
        if len(leak_) >= 3 and lo_ < 60:
            mvs_ = ", ".join(f"{plies[k]['num']}{plies[k]['san']}" for k in leak_[:4])
            lessons.setdefault(SIDE[side].lower(), []).insert(0, dict(
                cause="conversion", rule="When you are ahead, keep it simple: no loose pawns, no pawn races you have not calculated, "
                                         "and check the opponent's counterplay before every move.",
                moves=[plies[k]["ply"] for k in leak_],
                text=(f"{SIDE[side]} was {'winning' if top_[1] >= 75 else 'clearly better'} after {plies[max(0, top_[0] - 1)]['num']}{plies[max(0, top_[0] - 1)]['san']} but let the edge leak "
                      f"away with several small errors ({mvs_}). When you are ahead, keep it simple: no loose pawns, no pawn "
                      f"races you have not calculated, and check the opponent's counterplay before every move.")))
    dmm = next((m for m in moments if m["kind"] == "decisive"), None)
    if dmm:
        key_ = dmm["side"].lower()
        if not any(dmm["title"].rstrip("?!") in x.get("text", "") for x in lessons.get(key_, [])):
            lessons.setdefault(key_, []).insert(0, dict(cause="decisive", rule=dmm.get("rule") or "", moves=[dmm["ply"]],
                                                        text=f"The decisive mistake, {dmm['title']} (see the key moment)."
                                                             + (f" {dmm['rule']}" if dmm.get("rule") else
                                                                "")))
    # lessons against the opponent's plans that worked, for both players
    from . import plans as PL2
    for side_c in ("w", "b"):
        key_ = SIDE[side_c].lower()
        res_ = (g.get("result") or g.get("headers", {}).get("Result") or "")
        winner_ = True if res_.startswith("1-0") else False if res_.startswith("0-1") else None
        def _has_rook(e, defender_white):
            q_ = plies[min(e["end"], len(plies) - 1)]
            return bool(chess.Board(q_["fen"]).pieces(chess.ROOK, defender_white))
        ev_ = [e for e in (g.get("plans") or []) if e["kind"] != "break" and (winner_ is None or e["side"] == winner_)
               and (e["kind"] != "file" or _has_rook(e, side_c == "w"))]
        for x in PL2.lessons_against(ev_, side_c == "w", plies):
            if len(lessons.get(key_, [])) >= (2 if level == "beginner" else 4):
                break
            lessons.setdefault(key_, []).append(dict(cause=x["cause"], rule=x["rule"], moves=[],
                                                     text=f"{x['rule']} In this game: {x['example']}"))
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
    # the story follows the evaluation: every real mistake, in game order, with who it helped
    cap_ = LV["max_moments"]                     # the story covers every key moment, to the end of the game
    # the same moments as the key moments list, so the two never disagree
    errs = sorted({m["idx"] for m in moments if m["kind"] != "good" or m["text"].startswith("It starts the sequence")})[:cap_]
    good_txt = {m["idx"]: m["text"] for m in moments if m["kind"] == "good"}
    ph_end = next((i for i, p in enumerate(plies) if p.get("phase") != "opening"), None)
    if ph_end and not any(k < ph_end for k in errs):
        w = _ev(plies[ph_end - 1]["eval_after"]).get("wp", 50)
        bd = _band(w)
        story.append("After the opening the position was about equal." if bd == "about equal" else
                     f"After the opening White was {bd}." if w >= 55 else f"After the opening Black was {_band(100 - w)}.")
    try:
        we_, be_ = int((g.get("headers") or {}).get("WhiteElo")), int((g.get("headers") or {}).get("BlackElo"))
        if abs(we_ - be_) >= 400:
            hi_ = "White" if we_ > be_ else "Black"
            story.append(f"A big rating gap ({we_} against {be_}): for {hi_} the job is to convert without risk - keep pieces "
                         f"on, avoid trading into pawn races, take free material and do not give counterplay.")
    except (TypeError, ValueError):
        pass
    if g.get("opening_principles_text") and level != "beginner":
        op_ = [x for x in g["opening_principles_text"] if "broke a golden rule" in x or "had not castled" in x]
        if op_:
            story.append("Opening principles: " + " ".join(op_))
    dm = next((m for m in moments if m["kind"] == "decisive"), None)
    last_ph_ = ["opening"]
    done_ph_ = set()
    for k in errs:
        q = plies[k]
        me, other = SIDE[q["color"]], ("Black" if q["color"] == "w" else "White")
        for ph0_ in ("opening", "middlegame", "endgame"):     # each phase summary once, after the phase has ended
            ends_ = [j for j, qq in enumerate(plies) if qq.get("phase") == ph0_]
            if ph0_ not in done_ph_ and ends_ and ends_[-1] < k:
                done_ph_.add(ph0_)
                ps_ = "" if ph0_ == "opening" and any(x.startswith("After the opening") for x in story) else \
                    _phase_line(plies, ph0_, plan_ev)
                if ps_:
                    story.append(ps_)
        dr_ = next((m for m in moments if m["kind"] == "drift" and m["idx"] == k), None)
        if dr_:
            story.append(dr_["text"].strip())
            continue
        if k in good_txt:
            seq_ = re.search(r"\(([^)]*)\)", good_txt[k])
            story.append(f"{q['num']}{q['san']}! was the winning idea: it starts a sequence that wins material"
                         + (f" ({seq_.group(1)})." if seq_ else "."))
            continue
        w0, w1 = _mover_wp(q, False), _mover_wp(q, True)
        if max(abs(w0 - 50), abs(w1 - 50)) < 14:
            verb = (f"gave {other} a {'clear' if _band(100 - w1) == 'clearly better' else 'small'} edge"
                    if w1 < 47 and _band(w1) != "about equal" else
                    f"gave away {me}'s {'clear' if _band(w0) == 'clearly better' else 'slight'} edge" if w0 > 53 else "was inaccurate")
        elif w1 >= 55:
            verb = f"let some of {me}'s advantage slip"
        elif w0 >= 55 and w1 < 45:
            verb = f"threw away {me}'s advantage" + (f", and now {other} is better" if w1 < 40 else ": the position is level again")
        elif w0 >= 60:
            verb = f"let {other} back into the game"
        elif w0 >= 55:
            verb = f"gave away {me}'s slight edge"
        elif w0 >= 45 and w1 < 45:
            verb = f"gave {other} the advantage"
        else:
            verb = f"made {me}'s position worse"
        if dm and dm["idx"] == k:
            verb = "was the decisive mistake"
        f_ = facts.get(k) or {}
        txt = _lc(f_.get("reason") or "").split(". ")[0].split("; and it misses")[0].rstrip(".")
        txt = re.sub(r"^it misses ", f"{me} missed ", txt)
        txt = re.sub(r"^it ", "the move ", txt)
        if txt and not txt.startswith(("the move", me)) and "allows" not in txt and q.get("cls") in ("mistake", "blunder"):
            rf_ = next((ln for ln in q.get("lines") or [] if ln.get("kind") == "refutation"), None)
            if rf_ and len(rf_.get("moves") or []) > 1:   # say first why the move played fails, then the better move
                ru_ = [mm_["uci"] for mm_ in rf_["moves"]]
                wy_ = _seventh(q["fen"], ru_) or _why_check_hurts(q["fen"], ru_)
                txt = f"the move allows {rf_['moves'][1]['san']}" + (f" ({wy_})" if wy_ else "") + f"; {txt}"
        ph_ = q.get("phase")
        if verb != "was the decisive mistake" and txt:
            dep_, cut_ = 0, None                   # the story keeps the gist; the key moment has the full reason
            for ci_, ch_ in enumerate(txt):
                dep_ += (ch_ == "(") - (ch_ == ")")
                if dep_ == 0 and txt[ci_:ci_ + 2] == "; ":
                    cut_ = ci_
                    break
            txt = txt[:cut_] if cut_ else txt
        story.append(f"{q['num']}{q['san']}{q.get('symbol', '')} {verb}" + (f": {txt}." if txt else "."))
    for ph0_ in ("opening", "middlegame", "endgame"):
        if ph0_ not in done_ph_ and any(q.get("phase") == ph0_ for q in plies):
            done_ph_.add(ph0_)
            ps_ = "" if ph0_ == "opening" and any(x.startswith("After the opening") for x in story) else \
                _phase_line(plies, ph0_, plan_ev)
            if ps_:
                story.append(ps_)
    last = plies[-1] if plies else None
    if last:
        end_b = chess.Board(last["fen_after"])
        winner = "White" if res == "1-0" else "Black" if res == "0-1" else None
        how = ("by checkmate" if end_b.is_checkmate() else "on time" if winner and "time" in str((g.get("headers") or {}).get("Termination", "")).lower() else "after the opponent resigned" if winner else "")
        if winner:
            story.append(f"{winner} won {how} on move {end_b.fullmove_number if end_b.turn == chess.BLACK else end_b.fullmove_number - 1}.")
        elif res == "1/2-1/2":
            story.append("The game was drawn.")
    # a better move that keeps coming back: one idea the player should learn to look for
    try:
        from collections import defaultdict as _dd
        rec_ = _dd(list)
        for q in plies:
            if q.get("cls") in ("mistake", "blunder") and (q.get("alternatives") or []):
                rec_[(q["color"], q["alternatives"][0]["uci"])].append(f"{q['num']}{q['san']}")
        for (c_, u_), at_ in sorted(rec_.items(), key=lambda kv: -len(kv[1])):
            san_ = next(q["alternatives"][0]["san"] for q in plies if (q.get("alternatives") or [{}])[0].get("uci") == u_
                        and q["color"] == c_)
            if len(at_) >= 3:
                story.append(f"A recurring idea: {san_} was the better move for {SIDE[c_]} {len(at_)} times "
                             f"(instead of {', '.join(at_[:4])}). When the same position type comes back, look for it first.")
                break
    except Exception:    # noqa: BLE001
        pass
    if level == "beginner":
        story = [re.sub(r" \((?=(?:[^)]*\d\.){2})[^)]*\)", "", x) for x in story]
    # how human the moves are (Maia-2 at the player's rating): a natural mistake, a hard-to-find move
    for m_ in moments:
        q = plies[m_["idx"]] if m_.get("idx") is not None and m_["idx"] < len(plies) else None
        h = (q or {}).get("human")
        if not h or m_["kind"] == "drift":
            continue
        pc = lambda x: max(1, int(round(100 * x)))
        hdr_ = (g.get("headers") or {}).get("WhiteElo" if q["color"] == "w" else "BlackElo")
        try:
            low_ = int(hdr_) < 600
        except (TypeError, ValueError):
            low_ = False
        h = dict(h, elo=f"{h['elo']} (the lowest level the model knows)" if low_ else h["elo"])
        notes = []
        if m_["kind"] == "good":
            if h.get("played", 1) <= 0.15:
                notes.append(f"Only about {pc(h['played'])}% of players rated around {h['elo']} find this move.")
        else:
            if h.get("played", 0) >= 0.2 and m_.get("better") and (h.get("best_p") or 0) >= 0.35:
                bad_ = q.get("cls") in ("mistake", "blunder") and _mover_wp(q, True) < 45
                notes.append(f"Players rated around {h['elo']} split between {q['san']} (about {pc(h['played'])}%) "
                             f"and {m_['better']} (about {pc(h['best_p'])}%)"
                             + (": both look natural, only one works." if bad_ else f"; {m_['better']} was the more accurate one."))
            elif h.get("played", 0) >= 0.2:
                notes.append(f"A natural mistake: about {pc(h['played'])}% of players rated around {h['elo']} play {q['san']} here.")
            if h.get("played", 0) >= 0.2 and (h.get("best_p") or 0) >= 0.35:
                pass
            elif m_.get("better") and h.get("best_p") is not None and h["best_p"] <= 0.12 and "x" not in m_["better"] \
                    and _unique(q, 8):
                notes.append(f"{m_['better']} is hard to find: only about {pc(h['best_p'])}% of players at this level play it.")
            elif m_.get("better") and h.get("best_p") is not None and h["best_p"] >= 0.35:
                notes.append(f"{m_['better']} was the natural move at this level too (about {pc(h['best_p'])}% play it).")
        top_ = (h.get("top") or [[None, 0]])[0]
        if m_["kind"] != "good" and top_[0] and top_[0] != q["san"] and top_[0] != m_.get("better") and top_[1] >= 0.25:
            al_ = next((a for a in (q.get("alternatives") or []) if a.get("san") == top_[0]), None)
            if al_ and (q.get("alternatives") or [None])[0]:
                sg_ = 1 if q["color"] == "w" else -1
                b0_ = q["alternatives"][0]["eval"]["wp"] if sg_ > 0 else 100 - q["alternatives"][0]["eval"]["wp"]
                t0_ = al_["eval"]["wp"] if sg_ > 0 else 100 - al_["eval"]["wp"]
                notes.append(f"{'Most' if top_[1] >= 0.5 else 'Many'} players at this level would play {top_[0]} here ({pc(top_[1])}%)"
                             + ("." if t0_ - _mover_wp(q, True) >= 10 else ", but it is no better." if b0_ - t0_ >= 10 else ", and that move was fine too." if b0_ - t0_ < 5 else "."))
        if notes:
            m_["human"] = " ".join(notes)
            m_["text"] = (m_["text"].rstrip() + " " + " ".join(notes)).strip()
    # endgame technique: the standard methods, where they were used or missed - also as exercises
    from . import technique as TQ
    try:
        tech = TQ.find(plies)
    except Exception:    # noqa: BLE001
        tech = []
    tech = tech[:2 if level == "beginner" else 6]
    exercises = []
    def _free_take(fen_, san_):               # taking a loose piece: too easy to train above beginner level
        try:
            bb_ = chess.Board(fen_); mm_ = bb_.parse_san(san_)
            if not bb_.is_capture(mm_) or bb_.is_en_passant(mm_):
                return False
            from .material import VAL as _V
            vt_ = _V.get(bb_.piece_type_at(mm_.to_square), 1); vf_ = _V.get(bb_.piece_type_at(mm_.from_square), 1)
            return (not bb_.is_attacked_by(not bb_.turn, mm_.to_square) and vt_ >= 3) or vt_ - vf_ >= 2
        except Exception:    # noqa: BLE001
            return False
    for m_ in moments:
        if m_.get("puzzle") and level != "beginner" and _free_take(m_["puzzle"]["fen"], m_["puzzle"]["answer"]):
            m_.pop("puzzle", None)                # too easy to be a puzzle at this level
        if m_.get("puzzle"):
            exercises.append(dict(fen=m_["puzzle"]["fen"], side=m_["puzzle"]["side"], answer=m_["puzzle"]["answer"],
                                  hint=m_["puzzle"]["hint"], why=m_.get("text", ""), rule=m_.get("rule", ""),
                                  tag=m_.get("cause") or "tactic", ply=m_["ply"], line=m_.get("line", "")))
    # each side's own mistakes as "find the better move" exercises, where the better move is clearly the one
    have_ = {e_["fen"] for e_ in exercises}
    for side_x in ("w", "b"):
        n_ = sum(1 for e_ in exercises if (e_["side"] or "")[:1].lower() == side_x)
        cand_ = sorted([k for k, q in enumerate(plies) if q["color"] == side_x and q.get("cls") in ("mistake", "blunder")
                        and q["fen"] not in have_ and (q.get("alternatives") or [])],   # the app grades any good answer
                       key=lambda k: -float(plies[k].get("loss") or 0))
        for k in cand_[:max(0, 3 - n_)]:
            q = plies[k]; ans_ = q["alternatives"][0]["san"]
            if level != "beginner" and _free_take(q["fen"], ans_):
                continue
            f_ = facts.get(k) or {}
            exercises.append(dict(fen=q["fen"], side=SIDE[side_x], answer=ans_,
                                  hint=f"In the game {q['san']} was played here and it was a {q['cls']}. Find a better move (more than one can be right).",
                                  why=(f_.get("reason") or "")[:1].upper() + (f_.get("reason") or "")[1:] + ".",
                                  rule=f_.get("rule", ""), tag=f_.get("cause") or "mistake", ply=q["ply"], line=""))
    for t in tech:
        q = plies[t["idx"]]
        if not t["played"] or _unique(q, 8):
            exercises.append(dict(fen=q["fen"], side=t["side"], answer=t["best"], hint=t["hint"], why=t["text"] + ".",
                                  rule=t["tip"], tag="endgame technique", ply=q["ply"], line=""))
    seen_ex_, ex2_ = set(), []
    for e_ in sorted(exercises, key=lambda e_: e_.get("ply") or 0):   # game order, one exercise per answer and side
        k_ = (e_["side"], e_["answer"])
        if k_ in seen_ex_:
            continue
        seen_ex_.add(k_); ex2_.append(e_)
    exercises = ex2_
    from . import endgame_types as ET
    try:
        etypes = ET.through_game(plies)[:4]
    except Exception:    # noqa: BLE001
        etypes = []
    for t in etypes:
        q = plies[t["idx"]]
        t["move"] = f"{q['num']}{q['san']}"
        t["text"] = (f"From {t['move']} it was a {t['name'][0].lower() + t['name'][1:]} (usually: {t['result'].replace(' (usually)', '').replace('usually a ', '')}). "
                     f"Plan for {t['stronger']}: {t['attack']}" + (f" For the defender: {t['defend']}" if t["defend"] else ""))
    try:                                           # material: who was ahead, from when until when
        from .material import balance as _blm
        bal_ = []
        for k0, q in enumerate(plies):
            bq_ = chess.Board(q["fen"]); bq_.push(chess.Move.from_uci(q["uci"]))
            nxt_ = plies[k0 + 1] if k0 + 1 < len(plies) else None
            if nxt_ and bq_.is_capture(chess.Move.from_uci(nxt_["uci"])) and bal_:
                bal_.append(bal_[-1])              # in the middle of an exchange: keep the settled count
            else:
                bal_.append(_blm(bq_, chess.WHITE))
        runs_, k = [], 0
        while k < len(bal_):
            j = k
            while j + 1 < len(bal_) and bal_[j + 1] == bal_[k]:
                j += 1
            if bal_[k] != 0 and j - k >= 7:
                runs_.append((k, j, bal_[k]))
            k = j + 1
        mg_ = []
        for r_ in runs_:                         # the same lead, interrupted by an exchange, is one run
            if mg_ and r_[2] == mg_[-1][2] and r_[0] - mg_[-1][1] <= 5:
                mg_[-1] = (mg_[-1][0], r_[1], r_[2])
            else:
                mg_.append(r_)
        runs_ = mg_
        if runs_:
            def has_(b_, c_):                      # what one side has more than the other: 'a rook', 'a bishop and 2 pawns'
                x_ = []
                for t_ in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
                    n_ = len(b_.pieces(t_, c_)) - len(b_.pieces(t_, not c_))
                    if n_ > 0:
                        x_.append(f"a {chess.piece_name(t_)}" if n_ == 1 else f"{n_} {chess.piece_name(t_)}s")
                return " and ".join([", ".join(x_[:-1]), x_[-1]] if len(x_) > 1 else x_)
            parts_ = []
            for a, b, d in sorted(sorted(runs_, key=lambda r_: r_[0] - r_[1])[:2]):
                e_ = next((k for k in range(a, b + 1) if not (k + 1 < len(plies) and chess.Board(plies[k + 1]["fen"]).is_capture(
                    chess.Move.from_uci(plies[k + 1]["uci"])))), a)
                bq_ = chess.Board(plies[e_]["fen"]); bq_.push(chess.Move.from_uci(plies[e_]["uci"]))
                up_, dn_ = has_(bq_, d > 0), has_(bq_, d < 0)
                if up_:
                    parts_.append(f"from {plies[a]['num']}{plies[a]['san']} {'White' if d > 0 else 'Black'} had "
                                  + (f"{up_} for {dn_}" if dn_ else f"{up_} more"))
            if parts_:
                t_ = "; ".join(parts_)
                story.insert(len(story) - 1 if story else 0, "Material: " + t_ + ".")
    except Exception:    # noqa: BLE001
        pass
    if etypes and level != "beginner":
        pass                                      # shown in their own section, not repeated in the story
    if tech:
        story.insert(len(story) - 1 if story else 0,
                     "Endgame technique: " + "; ".join(t["text"] for t in tech[:3]) + ".")
    return dict(story=story, moments=moments, lessons=lessons, level=level, technique=tech, exercises=exercises,
                endgame_types=etypes)
