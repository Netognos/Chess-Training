"""Print a review (reviews/*.json) as plain text, in the order and words of the app (for reading and checking).

usage: python research/scripts/review_text.py reviews/GAME.json [OUT.md]        (REVIEW_LEVEL=beginner|club|advanced)
"""
import json
import re
import os
import sys

import chess

BAD = ("inaccuracy", "mistake", "blunder")
SIDES = ("white", "black")


def ev(e):
    if e.get("mate") == 0:
        return "mate"
    if e.get("mate") is not None:
        n = abs(e["mate"])
        return (f"mate in {n}" if n <= 5 else "forced mate") + f" for {'White' if e['mate'] > 0 else 'Black'}"
    return f"{e['cp'] / 100:+.2f}" if e.get("cp") is not None else "?"


def numbered(fen: str, sans: list) -> str:
    """Moves with their numbers, as a player writes them: 26...Rdc8 27.Rbc1 Bb7."""
    b, out = chess.Board(fen), []
    for i, sn in enumerate(sans):
        out.append(f"{b.fullmove_number}.{sn}" if b.turn else f"{b.fullmove_number}...{sn}" if i == 0 else sn)
        try:
            b.push_san(sn)
        except ValueError:
            break
    return " ".join(out)


def first_page(cv, h) -> list:
    """The page that the app opens with (cu/teacher.py); the rest of the coach view is closed there under 'More detail'."""
    T = cv["teach"]
    out = ["## First page", "### The story of the game", " ".join(T["story"])]
    if T.get("opening"):
        out += ["### The opening in this game", T["opening"]]
    if T["moments"]:
        out.append(f"### The {['', 'moment', 'two moments', 'three moments'][len(T['moments'])]} that decided it")
    for m in T["moments"]:
        out.append(f"- **{m['title']}** ({m['turn']})")
        out += [f"  - {k}: {m[f]}" for k, f in (("What goes wrong", "what"), ("What happened", "used"), ("Better", "better")) if m[f]]
    for k, t, f in (("aims", "What to aim for when the middlegame starts", lambda x: x["text"]), ("habits", "Take with you", lambda x: x["rule"] + " " + x["here"] + " [button: try it on the board]")):
        if T.get(k):
            out += [f"### {t}"] + [f"- {sd.capitalize()} ({h.get(sd.capitalize())}): {f(T[k][sd])}" for sd in SIDES if sd in T[k]]
    return out


def coach_view(g, cv, h) -> list:
    if cv.get("teach") and not os.environ.get("REVIEW_ALL"):
        return first_page(cv, h)
    out = ["## Coach view", cv.get("summary") or ""] + (["### The story of the game", cv["main_story"]] if cv.get("main_story") else [])
    out.append("### The game, phase by phase")
    for p in cv.get("phases") or []:
        out.append(f"**{p['title']}**")
        out += [f"- {x}" for x in p["lines"]]
    for sd in SIDES:
        out.append(f"### What went well and what did not: {sd.capitalize()} ({h.get(sd.capitalize())})")
        for x in (cv.get("aspects") or {}).get(sd, []):
            out.append(f"- **{x['part']}**" + (" Good: " + "; ".join(x["good"]) + "." if x["good"] else "") + (" To improve: " + "; ".join(x["bad"]) + "." if x["bad"] else ""))
    three = [m for m in cv["moments"] if m.get("main")]
    out.append("### The moments that decided the game" if three else "### Key moments")
    for m in three or cv["moments"]:
        out.append(f"- **{m['title']}** ({m['side']}{', missed chance' if m['kind'] == 'missed' else ''}): {m['text']}"
                   + (f" {'The line' if re.search(r'(?<!\w)' + re.escape(m['better'].rstrip('+#')) + r'(?!\w)', m['text']) else 'Better: ' + m['better']}: {m['line']}." if m.get("better") else "")
                   + (f" **Pattern: {m['pattern']['name']}.** {' '.join(x for x in (m['pattern']['text'], m['pattern']['learn']) if x)}" if m.get("pattern") else "")
                   + (f" Critical moves: {m['critical']}." if m.get("critical") else "")
                   + (f" Ask yourself: {m['ask']}" if m.get("ask") else "")
                   + (f" Rule: {m['rule']}" if m.get("rule") else ""))
    rest = [m for m in cv["moments"] if three and not m.get("main")]
    if rest:                                               # one line each: the details stand with the move
        out.append("Other moments: " + "; ".join(f"{m['title']}" + (f" ({m['pattern']['name'].lower()})" if m.get("pattern") else "") for m in rest) + ".")
    if any((cv.get("lessons") or {}).get(sd) for sd in SIDES):
        out.append("### Lessons")
        out += [f"- {sd}: {x['text']}" for sd in SIDES for x in (cv.get("lessons") or {}).get(sd, [])]
    if cv.get("endgame_types"):
        out.append("### Endgame types in this game")
        out += [f"- {t['text']}" for t in cv["endgame_types"]]
    exs = cv.get("exercises") or []
    if exs:
        out.append("### Exercises from this game")
        out += [f"- Exercise {k} ({x['side']} to move): FEN {x['fen']}. Hint: {x['hint']}" for k, x in enumerate(exs, 1)]
        out.append("- Answers: " + "; ".join(f"{k}. {x['answer']}" + (" (other good moves count too)" if "more than one" in (x.get("hint") or "") else "")
                                         for k, x in enumerate(exs, 1)))
    return out


MORE = ("Second target", "Outposts", "Strongest piece", "Weakest piece", "Good trade")          # behind a button in the app


def briefing(c) -> list:
    """The big lines at the start of a phase."""
    out = [f"### The {c['phase']} starts here", f"({c['start']}) {c['stand']}"]
    if c.get("kings"):
        out.append(f"- **The kings.** {c['kings']}")
    if c["structure"]["text"]:
        out.append(f"- **Pawn structure{': ' + c['structure']['name'] if c['structure']['name'] else ''}.** {c['structure']['text']}")
    if c.get("type"):
        t = c["type"]
        out.append(f"- **Type of ending: {t['name']}** {'' if 'depends' in str(t['result']) else f" (usually: {str(t['result']).removeprefix('usually ')})"}. For {t['stronger']}: {t['attack']}" + (f" For the defender: {t['defend']}" if t["defend"] else ""))
    for sd in SIDES:
        out += [f"- {sd.capitalize()}. **{r['k']}:** {r['t']}" for r in c["sides"].get(sd) or [] if r["k"] not in MORE]
    return out + ["### The moves go on"]


def moves(g, cv) -> list:
    out, book, quiet = [], [], []
    keys = {m["ply"]: m for m in cv["moments"]}
    cards = {c["ply"]: c for c in g.get("briefing") or []}
    tu = (g.get("opening") or {}).get("theory_until")

    def flush():
        if quiet:
            out.append("- " + " · ".join(quiet))
            quiet.clear()
        if book:
            out.append(f"- **{book[0]}**" + (f" to **{book[-1]}** known opening moves." if len(book) > 1 else " a known opening move."))
            book.clear()

    for i, p in enumerate(g["plies"]):
        if i in cards:
            flush()
            out += briefing(cards[i])
        mv, m = f"{p['num']}{p['san']}", keys.get(p["ply"])
        sh = p.get("short") or ""
        sh = sh.split(": ", 1)[1] if ": " in sh else ""
        plan = p.get("plan_now") if (p.get("plan_now") and not p["plan_now"].get("same") and i + 1 not in cards) else None
        cmp_ = p.get("compare")
        if cmp_ and p["cls"] == "book" and not m:
            flush()
            out.append(f"- **{mv}** {sh}")
            if not cmp_["rows"][0]["played"] and " is also common" not in " ".join(cmp_["text"]):              # the main move needs no comparison here; the app shows it
                out += [f"  - {t}" for t in cmp_["text"] if not t.startswith("A rarer try")]
            continue
        if (not sh or "a known opening move" in sh) and isinstance(tu, int) and p["ply"] <= tu and not m:
            book.append(mv)
            continue
        if not sh and not m and not plan and not p.get("structure_now") and p["cls"] not in BAD:
            quiet.append(mv if p["color"] == "w" or not quiet else p["san"])
            continue
        if not m and not plan and not p.get("structure_now") and p["cls"] not in BAD and not p.get("symbol"):
            quiet.append(f"**{mv}** {sh}".rstrip("."))
            if len(quiet) >= 6:
                flush()
            continue
        flush()
        show = m or p["cls"] in BAD or p.get("symbol") == "!"
        if m and p["cls"] in BAD:
            sh = "(explained above)" if m.get("main") or not any(x.get("main") for x in cv["moments"]) else sh
        out.append((f"- **{mv}{p['symbol']}** {sh}" + (f"  ({ev(p['eval'])} -> {ev(p['eval_after'])})" if show else "")).rstrip())
        if p["cls"] in ("mistake", "blunder") or m and m["kind"] not in ("plan", "good"):
            kinds = ("best", "refutation") if "(missed chance)" in (p.get("short") or "") else ("refutation", "best")
            ln = next((x for k in kinds for x in p.get("lines", []) if x["kind"] == k), None)
            if ln:
                n = 7
                while n < min(len(ln["moves"]), 15) and "x" in ln["moves"][n - 1]["san"]:
                    n += 1                             # do not stop in the middle of an exchange
                out.append(f"  - Line ({ln['name']}): " + numbered(ln["start"], [z["san"] for z in ln["moves"][:n]]))
        if cmp_:
            out += [f"  - {t}" for t in cmp_["text"] if not t.startswith("A rarer try")]        # behind "other tries" in the app
        sn = p.get("structure_now")
        if sn:
            out.append(f"  - **{sn['title']}.** {sn['text']}" + "".join(f" For {sd.capitalize()}: {'; '.join(sn[sd])}." for sd in SIDES if sn[sd]))
        if plan:
            out.append(f"  - {plan['side']}'s plan from here: {plan['goal']}. " + " ".join(f"{s['n']}. {s['move']} ({s['why']})." for s in plan["steps"]))
    flush()
    return out


def main():
    g = json.load(open(sys.argv[1]))
    h, out = g["headers"], []
    out.append(f"# {h.get('White')} - {h.get('Black')} {g.get('result')}  ({h.get('Date')})")
    for c in SIDES:
        s = g["summary"][c]
        out.append(f"- {c}: accuracy {s['accuracy']}% (100% = every move as good as the engine's), {s['inaccuracies']} ?!, {s['mistakes']} ?, {s['blunders']} ??")
    cv = g.get("coach_view") or {}
    lv = os.environ.get("REVIEW_LEVEL")
    cv = (cv.get("levels") or {}).get(lv, cv) if lv else cv
    out += coach_view(g, cv, h)
    osu = g.get("opening_summary")
    if osu:
        out += ["## The opening in general", osu["text"]] + [f"Typical plans for {w}: {'; '.join(ps)}." for w, ps in osu["plans"].items()] + ([f"Remember: {osu['rule']}"] if osu.get("rule") else [])
    out += ["## The moves"] + moves(g, cv) + [f"\nResult: {g.get('result', '')}"]
    txt = "\n".join(out) + "\n"
    if len(sys.argv) > 2:
        open(sys.argv[2], "w").write(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
