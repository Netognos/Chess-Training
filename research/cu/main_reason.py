"""Which of the true reasons is the main one?

A mistake can be bad for three kinds of reason, and the engine's numbers say how much each explains:
  answer: the opponent has one strong reply. Without it, how much of the loss would remain? (best reply against the second best)
  missed: there was one strong move. Would the second best move have been nearly as good? (best move against the second best)
  move:   whatever both sides play, the position itself got worse (a weakness, a trade, a piece on a bad square)
Everything is measured in winning chances (0 to 100) for the side that made the mistake.
"""
from __future__ import annotations

import re

import chess

from . import move_order as MO

from .basics import BAD
from .material import outcome
from .scoring import win_pct


def wp(e: dict, white: bool) -> float | None:
    if not e:
        return None
    if e.get("mate") is not None:
        w = 100.0 if e["mate"] > 0 else 0.0
    elif e.get("cp") is not None:
        w = win_pct(e["cp"])
    else:
        return None
    return w if white else 100 - w


def measure(q: dict, nx: dict | None) -> dict | None:
    """{loss, answer, missed, main}: shares of the loss from 0 to 1."""
    us = q["color"] == "w"
    a0 = [z for z in q.get("alternatives") or [] if wp(z.get("eval"), us) is not None]
    if not a0:
        return None
    best = wp(a0[0]["eval"], us)
    now = wp(q.get("eval_after"), us)
    if best is None or now is None or best - now < 3:
        return None
    loss = best - now
    others = [wp(z["eval"], us) for z in a0[1:] if z["san"] != q["san"]]
    missed = min(1.0, max(0.0, (best - max(others)) / loss)) if others else None
    r = [z for z in (nx or {}).get("alternatives") or [] if wp(z.get("eval"), us) is not None]
    answer = min(1.0, max(0.0, (wp(r[1]["eval"], us) - wp(r[0]["eval"], us)) / loss)) if len(r) > 1 else None
    a, m = answer or 0, missed or 0
    main = "answer" if a >= 0.5 and a >= m else "missed" if m >= 0.6 else "answer" if a >= 0.35 else "move"
    return dict(loss=round(loss, 1), answer=None if answer is None else round(answer, 2), missed=None if missed is None else round(missed, 2), main=main)


def _does(nx: dict, z: dict) -> str:
    """What the answer does, when the board says so with a verb that needs no more explanation."""
    from .review import move_purpose
    t = move_purpose(chess.Board(nx["fen"]), chess.Move.from_uci(z["uci"])).split(";")[0].strip(" .")
    return t if t and len(t) < 90 and re.match(r"(?:attacks|defends|protects|threatens|takes|wins|blocks|opens|gives|pins|develops|covers|guards|puts|stops|prevents|makes|brings|keeps|challenges|frees|supports)\b", t) else ""


def quiet_loss(q: dict, nx: dict | None) -> str:
    """The game is already decided, so the move gets no mark, but a piece was given or left: say it all the same."""
    us, a0 = q["color"] == "w", (q.get("alternatives") or [None])[0]
    r = ((nx or {}).get("alternatives") or [None])[0]
    now, sh = wp(q.get("eval_after"), us), q.get("short") or ""
    if now is None or q.get("cls") in BAD or not a0 or not r or not r.get("moves") or not a0.get("moves") or 25 < now < 75:
        return ""
    best = [m["uci"] for m in a0["moves"]]
    own = outcome(q["fen"], best[:11], us).net if len(best) > 3 else 0
    b = chess.Board(nx["fen"])
    m = chess.Move.from_uci(r["uci"])
    if b.is_capture(m) and b.piece_type_at(m.to_square) not in (None, chess.PAWN) and r["san"] not in sh:
        lost = outcome(nx["fen"], [z["uci"] for z in r["moves"]][:11], not us).net
        was_taking = chess.Board(q["fen"]).is_capture(chess.Move.from_uci(q["uci"]))
        if lost >= 2.5 and own > -1 and not was_taking and "to be taken" not in sh and "under attack" not in sh:
            return f"It leaves the {chess.piece_name(b.piece_type_at(m.to_square))} on {chess.square_name(m.to_square)}: {r['san']} takes it. The game was already decided, so it gets no mark"
    x = chess.Board(q["fen"])
    m = chess.Move.from_uci(a0["uci"])
    then = outcome(nx["fen"], [z["uci"] for z in r["moves"]][:11], us).net if len(r["moves"]) > 3 else 0
    if a0["san"] != q["san"] and x.is_capture(m) and x.piece_type_at(m.to_square) not in (None, chess.PAWN) and own >= 2.5 and own - then >= 2.5 and not x.is_capture(chess.Move.from_uci(q["uci"])) and a0["san"] not in sh:
        return f"{a0['san']} was there for the taking and wins the {chess.piece_name(x.piece_type_at(m.to_square))}; the game was already decided, so it gets no mark"
    return ""


def _place(sh: str, best: str) -> str:
    """The words in the comment that 'X was the one good move' replaces; nothing when the comment names X in another way."""
    for old in (f"Better: {best}.", f"{best} was clearly better", f"{best} was better"):
        if sh.count(best) == 1 and old in sh:
            return old
    return ""


def sentence(q: dict, nx: dict | None, m: dict) -> str:
    """One short sentence that says where the mistake lies, or nothing when the comment says it already."""
    us, sh = q["color"] == "w", q.get("short") or ""
    al = [z for z in q.get("alternatives") or [] if wp(z.get("eval"), us) is not None]
    if m["main"] == "missed" and m["missed"] >= 0.7 and al[0]["san"] != q["san"]:
        rest = [wp(z["eval"], us) for z in al[1:] if z["san"] != q["san"]]
        if rest and wp(al[0]["eval"], us) - max(rest) >= 10 and _place(sh, al[0]["san"]):
            return f"{al[0]['san']} was the one good move"
    if m["main"] == "answer" and m["answer"] >= 0.6 and m["answer"] * m["loss"] >= 9:      # smaller gaps change with the depth
        r = [z for z in nx["alternatives"] if wp(z.get("eval"), us) is not None]
        left = wp(al[0]["eval"], us) - wp(r[1]["eval"], us)
        if q["uci"][2:4] == (r[0].get("uci") or "")[2:4]:            # taking back is no discovery
            return ""
        if left < 7 and r[0]["san"] not in sh and "only " not in sh:
            why = _does(nx, r[0])
            return f"Only {r[0]['san']} punishes it" + (f": it {why}" if why else "")
    return ""


def order(g: dict, views: list) -> None:
    """q["main_reason"] for every mistake: patterns.find reads which side comes first."""
    plies = g["plies"]
    for i, q in enumerate(plies):
        q.pop("main_reason", None)
        if q.get("cls") in BAD:
            m = measure(q, plies[i + 1] if i + 1 < len(plies) else None)
            if m:
                q["main_reason"] = m


BARE = re.compile(r"((?:the pawn move )?(\S+) was (?:clearly )?better)(?= \(|[;.]|$)(?!: )")


def _other(q: dict, x: tuple) -> tuple:
    return ("", None) if x[0] and MO.fits_both(q, x[0]) else x


def _point(q: dict) -> str:
    """What the better move does, for a comment that only names it."""
    from .teacher import _purpose, tell_line
    best = q["alternatives"][0]
    t = _purpose(q["fen"], best["uci"])
    if t and not re.match(r"improves|takes back", t) and t != _purpose(q["fen"], q["uci"]) and not MO.fits_both(q, t):          # a reason that fits both moves is none
        return t
    s, _ = _other(q, tell_line(q["fen"], [m["uci"] for m in best.get("moves") or []], q["color"] == "w", 1, 4))
    return s


def apply(g: dict, views: list) -> None:
    ps = g["plies"]
    for q in ps:
        if q.get("cls") in BAD and q.get("alternatives") and q["alternatives"][0]["san"] != q["san"]:
            m = BARE.search(q.get("short") or "")
            if m and m[2] == q["alternatives"][0]["san"] and f"{m[2]} {''}" and not re.search(re.escape(m[1]) + r"[^.;]*: ", q["short"]):
                t = _point(q)
                if t:
                    q["short"] = q["short"][:m.end(1)] + ": " + ("it " if not t[0].isdigit() and not t.startswith("after") else "") + t + q["short"][m.end(1):]
    for i, q in enumerate(ps):
        z = quiet_loss(q, ps[i + 1] if i + 1 < len(ps) else None)
        if z:
            sh = (q.get("short") or q["san"]).rstrip(" .")
            q["short"] = f"{q['san']}: {z[0].lower() + z[1:] if z.startswith('It') else z}." if sh == q["san"] else f"{sh}. {z}."
        m = q.get("main_reason")
        s = sentence(q, ps[i + 1] if i + 1 < len(ps) else None, m) if m and q.get("short") else ""
        if not s:
            continue
        t = q["short"].rstrip()
        old = _place(t, q["alternatives"][0]["san"]) if "one good move" in s else ""
        q["short"] = t.replace(old, s + "." * old.endswith(".")) if old else t.rstrip(".") + ". " + s + "."
        for v in views:
            for x in v["moments"]:
                if x.get("idx") == i and x.get("text") and s not in x["text"]:
                    x["text"] = x["text"].rstrip().rstrip(".") + ". " + s + "."
    for i, q in enumerate(ps):                                  # last: no better move without its reason
        t = with_reason(q)
        if t:
            q["short"] = t[0]
            for v in views:
                for x in v["moments"]:
                    if x.get("idx") == i and x.get("text") and t[1] in x["text"] and t[3] not in x["text"]:
                        x["text"] = x["text"].replace(t[1], t[2], 1)


# reasons that tell nothing: the better move does it, but so would others
DULL = re.compile(r"^(?:it )?(?:improves the|a \w+ move back|in the end|\(|check\b|brings the \w+ closer to the action|takes back|starts a sequence|gets the \w+ out of check|trades|a double check|takes the \w+$)")


def because(q: dict) -> str:
    """What the better move does, from the comment on its line that was checked before: "attacks the rook on b8"."""
    m = re.match(r"Why (\S+) \([^)]*\)[:;] (.*)", q.get("why") or "", re.S)
    if not m or m[1].rstrip("+#") != q["alternatives"][0]["san"].rstrip("+#"):
        return ""
    found = []
    for x in re.split(r";\s*", re.split(r"next comes|The move played|(?<=[a-z0-9])\. [A-Z]", m[2])[0]):
        x = re.sub(r"\s*\([^)]*$", "", x.strip()).rstrip(" .:")
        if len(x) > 8 and not DULL.match(x):
            return x
        found.append(x)
    for x in found:                                             # nothing better: a plain fact is still more than nothing
        k = re.match(r"in the end the king walks in to ([a-h][1-8])$", x)
        if k:
            return f"it brings the king to {k[1]} in time"
        if re.match(r"(?:it )?(?:trades|takes) ", x):
            return x
    return ""


def with_reason(q: dict) -> tuple | None:
    """(new comment, old words, new words, reason) when the comment names the better move without saying what it does."""
    sh = q.get("short") or ""
    if q.get("cls") not in BAD or not q.get("alternatives") or q["alternatives"][0]["san"] == q["san"]:
        return None
    best = q["alternatives"][0]["san"]
    x = because(q)
    if not x or x in sh or MO.fits_both(q, x):
        return None
    say = f", which {x[3:]}" if x.startswith("it ") else f": {x}" if x.startswith("the ") else f", which {x}"
    for old, new in ((f"Better: {best}.", f"Better: {best}{say}."), (f"{best} was clearly better (", f"{best} was clearly better{say.replace(', which ', ': it ')} ("),
                     (f"{best} was the one good move.", f"{best} was the one good move{say.replace(', which ', ': it ')}."), (f"{best} was the better reply.", f"{best} was the better reply{say.replace(', which ', ': it ')}."),
                     (f"{best} was better.", f"{best} was better{say.replace(', which ', ': it ')}."), (f"{best} was clearly better.", f"{best} was clearly better{say.replace(', which ', ': it ')}.")):
        if old in sh:
            return sh.replace(old, new, 1), old, new, x
    return None
