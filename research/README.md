# research/

* `cu/` — the game report: `review.py` (engine passes) and the modules that turn it into a coach's text. Overview:
  `docs/coach-review.md`; how to run it: `REVIEW_SETUP.md`; what is still weak: `WEAK_POINTS.md`.
* `scripts/` — `analyse.py` (one command for any game) and the checks (`briefing_check.py`, `claims_check.py`,
  `reason_check.py`, `lint_text.py`, `map_check.py`, `story_check.py`, `pattern_check.py`, `advice_check.py`, `story_facts.py`, `opening_check.py`, `depth_check.py`, `endgame_types_check.py`).
* `tests/` — `python -m pytest -q` (engine tests need `STOCKFISH`).
* `lab/` — earlier experiments (puzzle solver, concept detectors, plan claims, learned recognisers) with their own scripts and
  tests (`python -m pytest -q lab/tests`). The report does not use them; the documents under `docs/` describe them.
* `nnue_explain/`, `scripts_legacy/`, `engine_patch/`, `review_archive/` — older research, kept as it was.
* `data/` — downloaded data (not committed): `bash scripts/fetch_data.sh`.
