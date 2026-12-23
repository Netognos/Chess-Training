"""Which of the true reasons is the main one?

A mistake can be bad for three kinds of reason, and the engine's numbers say how much each explains:
  answer: the opponent has one strong reply. Without it, how much of the loss would remain? (best reply against the second best)
  missed: there was one strong move. Would the second best move have been nearly as good? (best move against the second best)
  move:   whatever both sides play, the position itself got worse (a weakness, a trade, a piece on a bad square)
Everything is measured in winning chances (0 to 100) for the side that made the mistake.
"""
from __future__ import annotations

from .basics import BAD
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
            return f"Only {r[0]['san']} punishes it"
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


def apply(g: dict, views: list) -> None:
    ps = g["plies"]
    for i, q in enumerate(ps):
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
