"""Print a review (reviews/*.json) as plain text, move by move, the way the app shows it (for reading and checking).

usage: python research/scripts/review_text.py reviews/GAME.json [OUT.md]
"""
import json
import os
import sys


def esc(x):
    return str(x or "")


def ev(e):
    if e.get("mate") == 0:
        return "mate"
    if e.get("mate") is not None:
        n_ = abs(e['mate'])
        return (f"mate in {n_}" if n_ <= 5 else "forced mate") + f" for {'White' if e['mate'] > 0 else 'Black'}"
    return f"{e['cp'] / 100:+.2f}" if e.get("cp") is not None else "?"


def j(label, xs):
    return f"{label}: {' / '.join(xs)}; " if xs else ""


def _numbered(fen: str, sans: list) -> str:
    """Moves with their numbers, as a player writes them: 26...Rdc8 27.Rbc1 Bb7."""
    import chess
    b = chess.Board(fen)
    out = []
    for i, sn in enumerate(sans):
        if b.turn == chess.WHITE:
            out.append(f"{b.fullmove_number}.{sn}")
        else:
            out.append(f"{b.fullmove_number}...{sn}" if i == 0 else sn)
        try:
            b.push_san(sn)
        except ValueError:
            break
    return " ".join(out)


def main():
    g = json.load(open(sys.argv[1]))
    out = []
    h = g["headers"]
    out.append(f"# {h.get('White')} - {h.get('Black')} {g.get('result')}  ({h.get('Date')})")
    for c in ("white", "black"):
        s = g["summary"][c]
        out.append(f"- {c}: accuracy {s['accuracy']}%, {s['inaccuracies']} ?!, {s['mistakes']} ?, {s['blunders']} ??")
    op = g.get("opening") or {}
    if op.get("name"):
        out.append(f"- opening: {op.get('eco')} {op.get('name')}; theory until ply {op.get('theory_until')}")
    cv = g.get("coach_view")
    lv_ = os.environ.get("REVIEW_LEVEL")
    if cv and lv_ and cv.get("levels", {}).get(lv_):
        cv = cv["levels"][lv_]
    if cv:
        out.append("## Coach view")
        if cv.get("summary"):
            out.append(cv["summary"])
        out.append("### The story of the game")
        out += [f"- {x}" for x in cv["story"]]
        if cv.get("aspects"):
            for sd in ("white", "black"):
                out.append(f"### What went well and what did not: {sd.capitalize()} ({h.get(sd.capitalize())})")
                for x in cv["aspects"][sd]:
                    out.append(f"- **{x['part']}**" + (" Good: " + "; ".join(x["good"]) + "." if x["good"] else "") + (" To improve: " + "; ".join(x["bad"]) + "." if x["bad"] else ""))
        if cv.get("plans"):
            out.append("### The plans in the quiet parts (from several engine lines, with what was played)")
            for w in cv["plans"]:
                out.append(f"- {w['start']} to {w['end']}." + "".join(f" {sd.capitalize()}: {w[sd]}." for sd in ("white", "black") if w[sd]))
        out.append("### Key moments")
        for m in cv["moments"]:
            out.append(f"- **{m['title']}** ({m['side']}{', missed chance' if m['kind'] == 'missed' else ''}): {m['text']}"
                       + (f" Better: {m['better']} ({m['line']})." if m.get("better") else "")
                       + (f" Critical moves: {m['critical']}." if m.get("critical") else "")
                       + (f" Ask yourself: {m['ask']}" if m.get("ask") else "")
                       + (f" Rule: {m['rule']}" if m.get("rule") else ""))
        out.append("### Lessons")
        for sd in ("white", "black"):
            for x in (cv.get("lessons") or {}).get(sd, []):
                out.append(f"- {sd}: {x['text']}")
        if cv.get("endgame_types"):
            out.append("### Endgame types in this game")
            for t in cv["endgame_types"]:
                out.append(f"- {t['text']}")
        if cv.get("technique"):
            out.append("### Endgame technique")
            for t in cv["technique"]:
                out.append(f"- {t['text']}. {t['tip']}")
        out.append("### Exercises from this game")
        exs = cv.get("exercises") or []
        for k, pz in enumerate(exs, 1):
            out.append(f"- Exercise {k} ({pz['side']} to move{', ' + pz['tag'] if pz.get('tag') == 'endgame technique' else ''}): "
                       f"FEN {pz['fen']}. Hint: {pz['hint']}")
        if exs:
            out.append("- Answers: " + "; ".join(f"{k}. {pz['answer']}" + (" (other good moves count too)"
                                                                          if "more than one" in (pz.get("hint") or "") else "")
                                             for k, pz in enumerate(exs, 1)))
    if cv and os.environ.get("REVIEW_VIEW", "short") == "short":
        # the default view of the app: one line per move, the full verdict and line only where something happened
        osu = g.get("opening_summary")
        if osu:
            out.append("## The opening")
            out.append(osu["text"].split(". ")[0].rstrip(".") + ".")
        out.append("## The moves")
        keys = {m["title"].rstrip("?!") for m in cv["moments"]}
        book_, quiet_ = [], []
        for p in g["plies"]:
            mv_ = f"{p['num']}{p['san']}"
            sh_ = p.get("short") or f"{p['san']}."
            sh_ = sh_.split(": ", 1)[1] if ": " in sh_ else ""
            tu_ = (g.get("opening") or {}).get("theory_until")
            if (not sh_ or "a known opening move" in sh_) and isinstance(tu_, int) and p["ply"] <= tu_ and mv_ not in keys:
                book_.append(mv_)
                continue
            if not sh_ and mv_ not in keys and p["cls"] not in ("inaccuracy", "mistake", "blunder"):
                if book_:
                    out.append(f"- **{book_[0]}**" + (f" to **{book_[-1]}**" if len(book_) > 1 else "") + " known opening moves.")
                    book_ = []
                quiet_.append(p["num"] + p["san"] if p["color"] == "w" or not quiet_ else p["san"])
                continue
            if quiet_:
                out.append("- " + " ".join(quiet_))
                quiet_ = []
            if book_:
                out.append(f"- **{book_[0]}**" + (f" to **{book_[-1]}**" if len(book_) > 1 else "") + " known opening moves.")
                book_ = []
            show_ev = mv_ in keys or p["cls"] in ("inaccuracy", "mistake", "blunder") or p.get("symbol") == "!"
            out.append((f"- **{mv_}{p['symbol']}** {sh_}" + (f"  ({ev(p['eval'])} -> {ev(p['eval_after'])})" if show_ev else "")).rstrip())
            if mv_ in keys or p["cls"] in ("mistake", "blunder"):
                missed_ = "(missed chance)" in (p.get("short") or "")
                ln = (next((x for x in p.get("lines", []) if x["kind"] == "best"), None) if missed_ else None) or \
                    next((x for x in p.get("lines", []) if x["kind"] == "refutation"), None) or \
                    next((x for x in p.get("lines", []) if x["kind"] == "best"), None)
                mom_ = next((m for m in cv["moments"] if m["title"].rstrip("?!") == mv_), None)
                why_ = mom_["text"] if mom_ and mom_["kind"] == "good" else p["text"]
                out.append(f"  - Why: {why_}")
                if mom_ and mom_.get("cause") == "pawn_cover" and "walk in" in (mom_.get("text") or ""):
                    k_ = g["plies"].index(p)
                    nx_ = g["plies"][k_ + 1:k_ + 9]
                    if nx_:
                        out.append("  - In the game: " + _numbered(nx_[0]["fen"], [q["san"] for q in nx_]))
                elif ln:
                    n_ = 7
                    while n_ < min(len(ln["moves"]), 15) and "x" in ln["moves"][n_ - 1]["san"]:
                        n_ += 1                    # do not stop in the middle of an exchange
                    out.append(f"  - Line ({ln['name']}): " + _numbered(ln["start"], [m["san"] for m in ln["moves"][:n_]]))
        if quiet_:
            out.append("- " + " ".join(quiet_))
        out.append(f"\nResult: {g.get('result', '')}")
        open(sys.argv[2], "w").write("\n".join(out) + "\n")
        return
    if cv:
        out.append("## Full analysis (details)")
    osu = g.get("opening_summary")
    if osu:
        out.append("## The opening")
        out.append(osu["text"])
        if osu.get("plans"):
            out.append(f"Typical plans for {osu.get('plans_for')}: " + " / ".join(osu["plans"]))
        for sd in ("white", "black"):
            if (osu.get("structure_plans") or {}).get(sd):
                out.append(f"Plans in this structure for {sd}: " + " / ".join(osu["structure_plans"][sd]))
    if g.get("phase_story"):
        out.append("## The game in phases")
        for x in g["phase_story"]:
            out.append("- " + x["text"])
    if g.get("lessons") and not g.get("coach_view"):
        out.append("## Lessons")
        for sd in ("white", "black"):
            for x in g["lessons"].get(sd, []):
                out.append(f"- {sd}: {x['text']}")
    if g.get("story"):
        out.append("## Turning points")
        for x in g["story"]:
            out.append("- " + x["text"])
    out.append("")
    ops = g.get("opening_plans")
    last_eg = [None]
    last_goal, last_coach, last_tip = {}, {}, {}
    for p in g["plies"]:
        out.append(f"## {p['num']} {p['san']}{p['symbol']}  [{p['cls']}]  eval {ev(p['eval'])} -> {ev(p['eval_after'])} (White's view)  phase {p['phase']}")
        if p.get("short"):
            out.append(f"In short: {p['short']}")
        out.append(f"FEN before the move: {p['fen']}")
        out.append(f"Verdict: {p['text']}")
        if p.get("why"):
            out.append(f"Why: {p['why']}")
        if p.get("idea"):
            out.append(f"Idea of the move played: {p['idea']}")
        if p.get("next_moves"):
            out.append("Engine's next moves (blue arrows): " + "; ".join(f"{i + 1}. {x['san']} - {x['purpose']}" for i, x in enumerate(p["next_moves"])))
        for ln in p.get("lines", []):
            out.append(f"Line [{ln['kind']}] {ln['name']}: " + " ".join(m["san"] for m in ln["moves"][:12]))
        if p.get("steps"):
            out.append("Long-term steps (purple)" + (f", after {p['steps_after']}" if p.get("steps_after") else "") + ": " + " | ".join(
                s["text"] + (f" [blue arrow {s['engine_move']}]" if s.get("engine_move") else "") for s in p["steps"]))
        if p.get("opening_plans") and ops:
            out.append(f"PLANS AFTER THE OPENING ({ops.get('name')}" + (f"; structure {ops['structure']}" if ops.get('structure') else "") + "):")
            for sd, v in ops["sides"].items():
                a = v.get("assess") or {}
                f_ = [("win condition", a.get("win_condition") or ""), ("how", " / ".join(a.get("how", []))),
                      ("stronger", " / ".join(a.get("strengths", []))), ("weaker", " / ".join(a.get("weaknesses", []))),
                      ("avoid", " / ".join(a.get("avoid", []))),
                      ("next moves", ", ".join(f"{x['san']} ({x['purpose']})" for x in v.get("next_moves", []))),
                      ("structure ideas", " / ".join(x["text"] for x in v.get("structure_plans", [])))]
                out.append(f"  {sd}: " + "; ".join(f"{k}: {x}" for k, x in f_ if x))     # no empty fields
        elif p.get("card"):
            c = p["card"]
            if c.get("same_as"):
                pass                       # unchanged: nothing to show (the app folds it the same way)
            else:
                for sd in ("white", "black"):
                    x = c[sd]
                    if last_goal.get(sd) == x["goal"]:
                        continue                   # same goal as the last card shown: not repeated
                    if ":" not in x["goal"] and not x["plan"] and not x["watch"]:
                        continue                   # nothing concrete on the card
                    last_goal[sd] = x["goal"]
                    out.append(f"Plan card ({sd}{', after ' + c['after'] if c.get('after') else ', position before the move'}): goal: {x['goal']}" + (f"; plan (engine line): {' / '.join(x['plan'])}" if x["plan"] else "")
                               + (f"; watch out: {' / '.join(x['watch'])}" if x["watch"] else ""))
        elif p.get("assess"):
            a = p["assess"]
            if a.get("same_as"):
                pass
            elif a.get("changed"):
                ch = a["changed"]
                for sd in ("white", "black"):
                    if ch["new"][sd] or ch["gone"][sd]:
                        out.append(f"How to play ({sd}; position before the move), changes since {ch['since']}: " + j("new", ch["new"][sd])
                                   + j("no longer", ch["gone"][sd]))
            else:
                for sd in ("white", "black"):
                    x = a[sd]
                    out.append(f"How to play ({sd}){' after ' + a['after'] if a.get('after') else '; position before the move'}: win condition: {x['win_condition']}; "
                               + j("stronger", x["strengths"]) + j("weaker", x["weaknesses"]) + j("how", x["how"]) + j("avoid", x["avoid"]))
        eg_sig = None
        if p.get("endgame") and not p["endgame"].get("same_as"):
            e_ = p["endgame"]
            eg_sig = repr([(sd, [x["text"] for x in (e_.get(sd) or {}).get("do", [])], [x["text"] for x in (e_.get(sd) or {}).get("dont", [])])
                           for sd in ("white", "black")])
        if p.get("endgame") and (p["endgame"].get("same_as") or eg_sig == last_eg[0]):
            pass                           # the same ideas as before: shown once, not on every move
        elif p.get("endgame"):
            last_eg[0] = eg_sig
            e = p["endgame"]
            if e.get("plan"):
                out.append(f"Endgame plan in the engine line ({e['plan']['line']}): " + " ".join(
                    x for x in (e["plan"]["white"]["text"], e["plan"]["black"]["text"]) if x))
            for sd in ("white", "black"):
                v = dict(e.get(sd) or {})
                for k_ in ("do", "dont"):
                    keep_ = []
                    for x in v.get(k_, []):
                        if x["text"] in last_tip and int(p["ply"]) - last_tip[x["text"]] < 10:
                            continue           # this tip was shown in the last 10 plies
                        last_tip[x["text"]] = int(p["ply"])
                        keep_.append(x)
                    v[k_] = keep_
                if v.get("do") or v.get("dont"):
                    out.append(f"Endgame ideas ({e['type']}, {sd}, {v.get('status')}): " + j("do", [x["text"] for x in v.get("do", [])])
                               + j("don't", [x["text"] for x in v.get("dont", [])]))
        for c in p.get("coach") or []:
            if c["title"] not in ("Long-term plan",):
                if c["text"] in last_coach and int(p["ply"]) - last_coach[c["text"]] < 10:
                    continue                   # the same sentence was shown in the last 10 plies
                last_coach[c["text"]] = int(p["ply"])
                out.append(f"Coach - {c['title']}: {c['text']}")
        out.append("")
    txt = "\n".join(out)
    if len(sys.argv) > 2:
        open(sys.argv[2], "w").write(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
