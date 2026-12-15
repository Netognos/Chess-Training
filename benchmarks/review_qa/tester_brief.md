# Your task: test a chess coach's game review

You are an independent tester. You have never seen this tool. You get:
- the game: /home/claude/agentloop/netognos_sfj1987_2026-12-09.pgn
- the coach's review of it, move by move, as text: /home/claude/agentloop/ROUND/2026-12-09_Netognos_vs_SFJ1987.md
  (each "## move" block shows what the app shows for that move: verdict, "Why", the engine's next moves (blue arrows),
  lines to step through, long-term steps (purple arrows), "how to play this position" for both sides, endgame ideas,
  plans after the opening, and the coach's sections).

Replay the game with the review in hand (python-chess is installed: `import chess, chess.pgn`; you may check claims
with Stockfish at /home/claude/engines/sf17/src/stockfish via chess.engine, at most 1,000,000 nodes per search,
Threads=1, at most 25 searches in total). Read the whole review in chunks; do not skip phases.

Answer for yourself: is this review worth anything to a player who wants to understand the game? Do you understand
the ideas behind the moves better with it? Could you do better? Where is it wrong, misleading, contradictory,
repetitive or unclear?

Write your notes as JSON to /home/claude/agentloop/ROUND/notes_ROLE.json with exactly these keys:
{
 "scores": {"opening": 0-10, "middlegame": 0-10, "endgame": 0-10, "why_explanations": 0-10,
            "how_to_play_cards": 0-10, "plans_and_arrows": 0-10, "tactics": 0-10, "overall_usefulness": 0-10},
 "worth_it": "one paragraph: is it worth using, and why",
 "understood_better": ["ideas you understood better thanks to the review (with move numbers)"],
 "errors": [{"move": "e.g. 23...", "section": "Verdict|Why|How to play|Next moves|Steps|Endgame ideas|Opening plans|Coach",
             "severity": 1-3 (3 = false or harmful), "problem": "...", "fix": "a GENERAL rule the tool should follow"}],
 "unclear": [{"move": "...", "section": "...", "problem": "...", "fix": "..."}],
 "missing": ["what a good coach would add that is absent"],
 "top_fixes": ["the 5 most important general fixes, most important first"]
}
Be concrete and honest; do not praise for the sake of it. List every distinct problem type you find (one example
each is enough when a problem repeats, but say that it repeats). Reply with a 6-line summary.
