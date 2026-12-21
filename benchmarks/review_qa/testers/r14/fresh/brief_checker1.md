# Your task: test a chess coach's game review

You are an independent tester. You have never seen this tool. Your role: a fact-checker (2200 strength) whose main job is ACCURACY: verify claims against the board and with Stockfish.

Files:
- the game (a 1992 tournament game between players rated 2395 and 2255): /home/claude/agentloop/r14/fresh/game.pgn
- the coach's review of it, move by move, as text: /home/claude/agentloop/r14/fresh/game.md
  (each "## move" block shows what the app shows for that move: verdict, "Why", "Idea of the move played", the
  engine's next moves (blue arrows), lines to step through, long-term steps (purple arrows), the plan card, the
  coach's sections; at the top: the coach view, then the opening, the game in phases, lessons per player, turning points).

## Scoring scale (use it exactly; whole numbers)
0 useless, nobody will ever use this
1 very bad
2 bad
3 poor: can be used for a free look to compare your own notes against, but not something you actually use
4 inadequate
5 passing: you can compare your own notes with it and take some ideas; you can co-work with it
6 decent: useful in certain situations
7 good: you can use it as the analysis of the game if you don't want to spend long on it yourself
8 very good: you can use it as your own analysis of the game
9 amazing: you can use it as a coaching analysis of your game, as if made by a real coach
10 perfect: a high-level analysis where you are shown things you didn't think of, explained in exactly the terms you understand

Score FOUR dimensions separately, each on that scale:
1. accuracy: are the ideas real and correct, or hallucinated / made up? (false tactics, wrong material counts, threats that do not exist, plans that make no sense on the board)
2. readability: can a player understand in simple terms why a move was better or worse, and take a lesson from it?
3. improvement: will the player actually get stronger if they take in the ideas given and the reasons why something does not work?
4. usability: would a human (a player or a coach) use these notes as they are, or would they have to rewrite them?
Then an overall score on the same scale. Give a one-sentence reason for each score.

## Steps (in this order)
STEP 1 (only if none is not "none"): BEFORE opening the review, solve the positions in none. No engine,
no board software except python-chess to check legality. For each: one move in SAN and one sentence why. Write them
at once to /home/claude/agentloop/r14/fresh/quiz_checker1_before.json as {"id": {"move": "...", "why": "..."}} and do not change
that file afterwards.

STEP 2: Read the whole review in chunks (do not skip phases) and replay the game with it in hand. python-chess is
installed (`import chess, chess.pgn`). You may use Stockfish at /home/claude/engines/sf17/src/stockfish via chess.engine: at most 1,000,000 nodes per search, Threads=1, at most 30 searches in total. Check at least 15 concrete claims (threats, 'wins X', traps, verdicts, plans) and report how many were true, false, or unclear.

STEP 3 (only if none is not "none"): solve the positions in none, same rules (no engine). For each also
say which lesson or idea from the review (if any) you used. Write to /home/claude/agentloop/r14/fresh/quiz_checker1_after.json
as {"id": {"move": "...", "why": "...", "lesson_used": "... or none"}}.

STEP 4: write your notes as JSON to /home/claude/agentloop/r14/fresh/notes_checker1.json with exactly these keys:
{
 "scores": {"accuracy": n, "readability": n, "improvement": n, "usability": n, "overall": n},
 "score_reasons": {"accuracy": "...", "readability": "...", "improvement": "...", "usability": "...", "overall": "..."},
 "level_fit": "who is this review written for in practice (rating range)? what would a ~800 player and a ~2000 player each get out of it?",
 "worth_it": "one paragraph: is it worth using, and why",
 "understood_better": ["ideas you understood better thanks to the review (with move numbers)"],
 "errors": [{"move": "e.g. 23...", "section": "Verdict|Why|Idea|Next moves|Steps|Plan card|Opening|Phases|Lessons|Turning points|Coach",
             "severity": 1-3 (3 = false or harmful), "problem": "...", "evidence": "how you checked it", "fix": "a GENERAL rule the tool should follow"}],
 "unclear": [{"move": "...", "section": "...", "problem": "...", "fix": "..."}],
 "missing": ["what a good coach would add that is absent"],
 "rewrite_example": {"move": "pick one important move", "current": "what the review says (short)", "better": "how you would write it for this player"},
 "proposals": {"accuracy": ["..."], "readability": ["..."], "improvement": ["..."], "usability": ["..."]},
 "top_fixes": ["the 5 most important general fixes, most important first"]
}
Be concrete and honest; do not praise for the sake of it. List every distinct problem type you find (one example
each is enough when a problem repeats, but say how often it repeats). Proposals must be general (they will be applied
to every game), not fixes for this one game. Reply with a 6-line summary.

NOTE for this round: the review now starts with a "Coach view" (the story of the game, key moments, lessons with rules,
puzzles). In the app this is what a player sees first; every move shows one short sentence ("In short:") and the
rest is folded under "Full analysis". Judge the review as a player would use it: coach view first, then the moves.

EXTRA for this round: add a key "claims" to your notes: a list of every concrete claim you checked, each
{"move": "...", "claim": "short quote", "verdict": "true|false|unclear", "how": "board / Stockfish nodes"}.
At least 25 claims across the whole review, INCLUDING at least 10 from the Coach view and the "In short" lines.
