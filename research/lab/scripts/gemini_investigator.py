"""Gemini adapter for the bridge: function calling loop -> grounded note -> checker -> one retry -> fallback.

Not run in the research environment (no API key). Usage:
  GEMINI_API_KEY=... python lab/scripts/gemini_investigator.py --fen "<FEN>" [--level 1800] [--model gemini-2.0-flash]
"""
import argparse
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lab.bridge import TOOL_SPECS, Session  # noqa: E402
from lab.checker import check  # noqa: E402
from cu.engine import EnginePool  # noqa: E402

SYSTEM = open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "llm", "investigator_prompt.md")).read()


def gemini(model, key, contents):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = dict(system_instruction=dict(parts=[dict(text=SYSTEM)]), contents=contents,
                tools=[dict(function_declarations=TOOL_SPECS)])
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))["candidates"][0]["content"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fen", required=True)
    ap.add_argument("--level", default="1800")
    ap.add_argument("--model", default="gemini-2.0-flash")
    a = ap.parse_args()
    key = os.environ["GEMINI_API_KEY"]
    s = Session(a.fen)
    contents = [dict(role="user", parts=[dict(text=f"Position (FEN, for your tools only): {a.fen}. Player level {a.level}. "
                                                    "Investigate, then write the note.")])]
    with EnginePool(workers=2) as pool:
        for _ in range(s.budget + 2):
            c = gemini(a.model, key, contents)
            contents.append(c)
            calls = [p["functionCall"] for p in c["parts"] if "functionCall" in p]
            if not calls:
                break
            resp = []
            for fc in calls:
                facts = s.call(pool, fc["name"], fc.get("args", {}))
                resp.append(dict(functionResponse=dict(name=fc["name"], response=dict(
                    facts=[dict(id=f.get("id"), text=f["text"]) for f in facts]))))
            contents.append(dict(role="user", parts=resp))
        note = "".join(p.get("text", "") for p in contents[-1]["parts"])
        v = check(note, s.facts)
        if v:
            contents.append(dict(role="user", parts=[dict(text="The checker rejected these sentences: " + json.dumps(v)
                                                          + " Rewrite the note; use only cited facts.")]))
            note = "".join(p.get("text", "") for p in gemini(a.model, key, contents)["parts"])
            v = check(note, s.facts)
    print(note if not v else "[checker failed twice: show the rule-based note instead]\n" + json.dumps(v, indent=1))


if __name__ == "__main__":
    main()
