# Weak points of the coach, and what each one needs

From five rounds of testers on games the coach was not built on (22 Dec 2026). Overall scores: 5-6 on the locked games, 6.3 on the
final report before its last fixes. 7 means "usable as the analysis of the game".

## 1. The strategic story of a game (biggest gap)
- Now: plans come from squares that several engine lines share, plus what trades and squares changed later. Correct, but they are
  separate facts. Testers missed "this is what the game was about" in calm games.
- Do: recognise the pawn structure at each phase change, attach its standard plans, keep only those the engine lines support, and
  follow one plan per side through the game.
- Needs: about 60-80 structure descriptions with plans (about 20 usable ones exist), and 100-200 games annotated by strong players to compare with.

## 2. The reason behind a good move
- Now: "X was better: attacks the pawn" is true but sometimes not the point.
- Do: remove or change one thing at a time (take the threat away, pass a move) and see which change removes the advantage. That is the reason.
- Needs: 5-10 extra engine searches per key moment (deep mode only).

## 3. Same fact told several times
- Now: a mistake appears in the story, key moment, lesson and move list.
- Do: tell it fully once and link to it elsewhere; shorten the story to 4-6 lines.
- Needs: a layout decision and a pass over the texts, no new data.

## 4. Engine certainty
- Now: in wild positions even 4 million nodes put a wrong move first. The deepest setting now gives every candidate its own 10-million-node search.
- Do: use that for all marked moves in deep mode too, and say "close call" when the gap is small.
- Needs: computer time: more cores, or a cloud engine.

## 5. Moves in positions that are already decided
- Now: big slips are named when they lose a piece or allow mate; others stay silent.
- Do: add the "last practical chance" and "simplest win" for each side.
- Needs: a rule based on human-move percentages (available) plus testing.

## 6. Lessons and training advice
- Now: three kinds are good (castling, time, checks and captures); others are general rules.
- Do: collect the same mistake across a player's games and base advice on what returns.
- Needs: running the coach over some hundred of your 6,875 usable games (a night of computing in fast mode) and a small profile file.

## 7. Speed
- Measured on 2 cores: instant about 6 s, fast about 10 s, deep 1-2 minutes, max about 6 minutes per game.
- "instant" adds more wrong marks (23 extra against 10 for fast, in 481 moves).
- A couple of seconds needs: 8 or more cores (the search is already split in independent blocks), and the remaining 3-4 s of Python text work
  moved to a faster form or spread over cores.

## 8. How it is tested
- The testers are AI with an engine, not human coaches; scores differ by about one point between testers.
- Needs: 5-10 reports read by a real coach or strong club players, with the same score sheet.
- Few usable games below 1200 (about 50).
