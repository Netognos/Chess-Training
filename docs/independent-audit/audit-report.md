# Independent audit: Chess Understanding Engine (branch dev/chess-understanding)

Auditor: separate agent. I had no access to the developer's conclusions. I read only `/home/claude/audit_pkg`, wrote only to `/home/claude/audit_out`, and used the Stockfish binary I was given.
Date: 2026-12-07. Machine: 2 cores.

All numbers below come from the raw files or from commands I ran. Paths are relative to `/home/claude/audit_pkg` unless stated otherwise.

---

## 0. What I ran

| Check | Command / method | Result |
|---|---|---|
| Test suite | `cd research && STOCKFISH=… python -m pytest -q` | **36 passed, 2 failed** (`test_integration.py::test_pgn_to_explanations`, `::test_solver_knight_fork`) |
| Knowledge validation | `KnowledgeBase.load().validate()` | `[]` (schema-level only) |
| Endgame claims | Syzygy probes (python-chess) on 10 KB example FENs | all WDL claims correct |
| Detector probes | `detect_tactics` on positions I built (see §3) | clearance false positive confirmed; quiet-move fires on discovered attacks |
| Puzzle metrics | recomputed from `benchmarks/puzzles/eval_test*.json` rows, `test.jsonl`, `solver_test*.jsonl` | see §7 |
| Which code produced which file | re-ran current `lab.concepts.detect_tactics` / `objective_of` on the stored solver lines (no engine) | current code reproduces `solver_test_refined.jsonl` 300/300, but `solver_test.jsonl` only 291/300 |
| Agent review | cross-tabulated `agent_review/grader_output.json` with `eval_test.json` | see §7 |
| Representation results | recomputed macro-AUC per label group from `benchmarks/representations.json` | see §4 |
| Determinism | `analyse_game` on the reference game, 300k nodes, workers=2 vs workers=1, no cache | evals differ at 44/95 plies, best move at 9 plies, classification at 4 plies |
| Game review re-run | `scripts/review_game.py` on `netognos_2026-12-06.pgn`, workers=2, no cache (output in `/home/claude/audit_out/netognos_rerun.md`) | 66.7 s wall; flagged moves and notes differ from the stored reviews |
| Material claims in the game notes | Stockfish 2M nodes on the end of two "wins N points" lines | both claims are false (§5) |

---

## 1. What is this system trying to achieve?

The directive (`docs/independent-audit/objectives.md` §3, §6–8, §14) asks for a system that turns engine output into human chess *ideas* (plans, motifs, what changed, what the opponent threatens), grounded in engine lines and a concept knowledge base, with an LLM used only to put verified facts into words. It must be tested on blind puzzles and on annotated games, and it must not mistake engine move-matching for understanding.

What was actually built (my reconstruction from the code):

1. **Engine layer** (`research/cu/engine.py`, `gameanalysis.py`, `scoring.py`). A pool of single-threaded Stockfish workers with node limits, a SQLite cache, and Lichess win%/accuracy/classification formulas. It runs two passes: one line for every ply, then MultiPV on the critical plies only.
2. **Knowledge base** (`knowledge/`). 101 YAML concepts plus the Lichess openings TSV and 36 opening profiles.
3. **Concept detectors** (`lab/concepts.py`). About 20 rule-based tactical detectors that run on a "settled" engine PV, plus a few pawn-structure facts (isolated, doubled, passed, Carlsbad, IQP, pawn lever).
4. **Game explanation** (`lab/understand.py`). Per critical move it runs: triage, a null-move "threat" test, motifs on the engine line, contrast with "natural" alternatives by the material left at the end of the line, a counterfactual "move-order" test, the number of good replies, and a mistake refutation with an attacker/defender count. Template sentences are built from these facts.
5. **Puzzle benchmark** (`lab/solver.py` blind solver, `lab/evaluator.py`, `lab/groundtruth.py`). Ground truth comes from Lichess's own tagger (`third_party/lichess_tagger`) run on the known solution.
6. **Representation research** (`lab/features.py`, `lab/scripts/representation_experiments.py`). PCA, autoencoder, UMAP and NNUE features, scored on predicting Lichess themes.

Not built: the LLM layer and its grounding checker (`docs/llm/grounding.md` is a design only). There is no strategic or positional detector apart from the pawn facts above, no "several moves, same plan" analysis (directive §3/§6), and no connection to the existing JS coach (ADR-009).

In practice the system is a **rule-based tactical/material annotator on top of Stockfish**. That is narrower than the directive's goal.

---

## 2. Is the proposed architecture logically sound?

**Sound in outline.** The layers are separated well: the engine does not interpret, detectors return evidence squares, and the text is built only from a `facts` dict. Node limits and a cache are sensible. Two passes (cheap pass for every ply, MultiPV only on critical plies) is a good speed design. The solver/evaluator split and the import-level independence test are the right shape.

**Logical gaps that matter:**

1. **The knowledge base does not feed the understanding layer.** `explain_move(pool, kb, …)` takes `kb` but never uses it (`lab/understand.py:307-363`). The opening book is passed in separately. The KB's only runtime uses are opening names, the book index and the evaluator's theme map (`lab/evaluator.py:32`). The arrow "KnowledgeBase → lab.understand" in `docs/architecture/overview.md` does not exist in code.
2. **The "strategic interpretation" stage is missing.** The directive's pipeline is engine → features → concepts → *strategic interpretation* → text. In the code, every explanation is reduced to the material or mate outcome of a settled line, or to a counterfactual on the same quantity. 16 KB concepts point to detectors that do not exist (§3).
3. **"Settled line" material is used as the proof of an idea, but settling stops too early.** `settle()` (`lab/solver.py:49`) extends the line only on check, on a capture just made, or on a capture next in the PV. A position with pieces still hanging but a quiet next move counts as "settled". The "wins N points" sentences are therefore unreliable (§5).
4. **Null-move counterfactuals ("threat", "makes X possible") are applied without a relevance test.** This produces claims that are true as counterfactuals but useless or misleading as explanations (§5).
5. **Reproducibility is not designed in.**
   - The hash is kept between positions of a chunk, and chunking depends on the worker count (`engine.py:146-172`, `:221`).
   - The cache silently returns deeper results (`nodes>=`, `engine.py:116`).
   - Results therefore depend on worker count and on cache history. ADR-001 ("same input → same output") does not hold (§5).
6. **Detector exceptions are swallowed** (`concepts.py:511-514`, `except Exception: continue`). A buggy detector fails silently and only shows up as lower recall.
7. **The puzzle ground truth shares its main inputs with the solver.** The same Stockfish binary produces the solver line and the `cp` that decides the tagger's advantage/equality label. The tagger's 200 cp threshold was copied into the solver (dev change #1). The independence test checks only imports (§7).

Verdict: a reasonable skeleton for a **tactical** explainer. As an architecture for "translating engine analysis into human chess understanding" it is incomplete: the knowledge and strategy stages are not wired in, and the evidence currency (material at the end of a line) is fragile.

---

## 3. Are the underlying chess concepts represented correctly?

**Knowledge base text (I sampled 40+ concepts).** Most definitions are correct and clearly written: pin, skewer, fork, discovered attack, opposition, square rule, Lucena, Philidor, Vancura, wrong bishop, queen vs pawn on the 7th, Réti, minority attack, Carlsbad, Maroczy, Hedgehog, Stonewall, outpost, weak square. All 10 tablebase-checkable claims I probed are correct (WDL via Syzygy): opposition ×2, distant opposition ×2, Q vs b/c-pawn, wrong bishop, Réti, R vs B safe corner, R vs N.

**Errors and weaknesses found:**

- **Wrong explanatory text on verified positions.** The verification checks only win/draw/loss, not the explanation.
  - `distant-opposition` example note: "kings on e1/e8 have 5 squares between them (odd)". There are 6 (`chess.between(E1,E8)` has 6 squares). With an odd count and White to move, Black would hold the opposition, so the note contradicts its own definition. The result (win) is right; the stated reason is wrong.
  - `king-activity` example `8/5k2/8/p4p2/5P2/1P2K3/8/8 w`: "outside passer for Black". Neither side has a passed pawn (`pawn_facts` returns none, and a5 is blocked by b3's file neighbour).
- **Project-specific content in "established knowledge only".** 9 concept explanations cite the developer's reference game: 27.Kg2!!, 36.Rc8/37.Rxc6, 15...a5, 21.Rb6, 12.c5, castling (`knowledge/concepts/tactics.yaml:220,284,300`, `strategy.yaml:68,113,327,342`, `openings.yaml:69`). This breaks `knowledge/README.md` rule 4. It also ties the KB to the same game later used as game-level evidence.
- **Dangling detector references.** 16 concepts name detectors that do not exist in `lab/concepts.py`: development, tempo, centre, space, king_safety, initiative, prophylaxis, activity, outpost, weak_squares, open_file, pawn_structure, bad_bishop, trade_offer, shared_plan, zugzwang, principles, structure_*. Several tactic names also do not match function names (discovered_attack, trapped_piece, hanging_piece, double_attack). `validate()` does not check this.
- **Coverage.**
  - 0/25 tactical concepts have hand-written example positions. They rely on puzzles attached automatically via the tagger.
  - 4/36 strategy/calculation concepts have examples.
  - 87/101 concepts have an empty `sources` list, although the KB README says sources are recorded per concept.
- **The KB "identify" rule differs from the code that implements it.**
  - `sacrifice` says "while the move stays within 0.5 pawn of the best". `det_sacrifice` has no such test.
  - `quiet-move` says "alternatives are much worse". `det_quiet` does not look at alternatives.
  - `perpetual-check` says "checks that repeat". `det_perpetual` only requires our first three moves to be checks and |eval| ≤ 30; it never checks repetition.
  - `defensive-resources` has three different meanings: the KB (counterattacks, stalemate, fortress…), the detector (a quiet only-move in a balanced position) and the Lichess tag it is scored against (`defensiveMove` = the last solution move is quiet).
  - YAML defect: the `sacrifice` misconceptions entry is one sentence split into two list items by a comma.
- **Detector correctness (probes and test-set output):**
  - `det_clearance` fires on an ordinary recapture: 8.d4 exd4 9.Qxd4 gives "d4 clears d2 for Qxd4". I reproduced this and it also appears in `benchmarks/games/nepo_ding_review_v4_deep.md`. Many "clearance" claims on test puzzles are actually discovered attacks (e.g. `19Whc`, `0STH7`, `3xyyd`). Test-set precision: 0/11.
  - `det_quiet` fires on check evasions. In 3 of 16 test quiet-move claims the side to move is in check. Example: `G73wm` (18...Kh7 with only Kh8/Kh7/Kf7 legal) is described as "neither a check nor a capture, but it creates a threat that cannot be met". It also fires together with discovered-attack on a discovered attack against the queen (my probe).
  - `det_remove_defender`: 0/15 test precision. Example: "capturing on d1 removes the only guard of e1" for Qxd1+ followed by Qe1+ (`7Nvvu`).
  - `det_perpetual` claimed "checks that cannot be escaped: a draw by repetition" for `1e38S`, which is a sacrificial capture sequence, not a perpetual.
  - `det_overloading`: 0/5. `det_pin`: 0.17 precision vs the tagger.
  - `det_zwischenzug` cannot fire on puzzles, because a FEN has no move stack (0 claims, 4 misses).
  - Docstrings promise more than the code does: `det_hanging` says "or defended but worth more than the capturer" but the code checks undefended only; `det_fork` says "not simply captured" but there is no such check; there is a leftover `if True:`.
- **Detectors that work reasonably** (test set, against the tagger): fork P 0.73 / R 0.80; discovered attack 0.73 / 0.58. Back-rank has P 0.12 against the tagger, but I inspected all 7 "false positives" and they are **genuine back-rank mates the tagger misses**. For example `4UIQp` (Re8#, king g8, pawns f7/g7/h7) is a textbook back-rank mate; the tagger rejects it because Bb2 also attacks g7. So the tagger is not a reliable judge either.

---

## 4. Does the PCA approach have a defensible purpose?

**Purpose.** It is defensible as an *exploratory* question: are there redundant features, and do compressed representations group positions by idea? `docs/pca-research/history.md` reconstructs the original NNUE-PCA idea honestly, including its earlier failure (57% vs 50% chance). The experiment (`lab/scripts/representation_experiments.py`) uses good split practice: research split disjoint from test, scalers and PCA fitted on the 80% fit part only, a random kNN baseline, and cost reporting.

**What the evidence shows** (my recomputation from `benchmarks/representations.json`, n=3000, held-out 600):

| representation | dims | macro AUC, 9 motif themes | macro AUC, 8 trivially-derived labels* | reported macro AUC |
|---|---|---|---|---|
| engine (20 features) | 20 | **0.820** | 0.974 | 0.874 |
| raw (board + engine) | 121 | 0.803 | 0.977 | 0.878 |
| pca90 | 46 | 0.800 | 0.929 | 0.858 |
| pca20 | 20 | 0.790 | 0.899 | 0.840 |
| ae16 | 16 | 0.783 | 0.884 | 0.827 |
| pca10 | 10 | 0.766 | 0.871 | 0.815 |
| umap10 | 10 | 0.743 | 0.861 | 0.796 |
| board only | 101 | 0.724 | 0.780 | 0.757 |
| nnue_pca32 | 32 | 0.718 | 0.793 | 0.765 |

\*advantage, crushing, equality, mate, mateIn1, mateIn2, pawnEndgame, rookEndgame.

1. **PCA never beats the raw features** on any aggregate. The 20 engine features alone beat every PCA variant and raw. Clustering NMI is also highest for `engine` (0.335). The best kNN purity is also `engine` (0.477 vs random 0.178).
2. **The reported macro AUC is inflated by labels that are tautological here.**
   - advantage/crushing/equality are set by the developer's own Stockfish eval of the position (`prepare_puzzles.py:79-86`), and the engine features contain that same eval (AUC 0.97–0.99).
   - mate is predicted by `is_mate` (AUC 1.0).
   - pawn/rook endgame labels come from material (AUC ≈ 1.0).
3. **The engine features partly encode the solution.** `best_capture`, `best_check`, `best_quiet` and `captured_value` describe Stockfish's first move, which is the puzzle's first solution move. Themes such as quietMove and hangingPiece are partly read off the solution, not off "positional characteristics".
4. **The principal components mean phase and eval, not strategy.** PC1 = material/piece count (correlates with pawnEndgame −0.32). PC3 and PC5 = eval/mate (r 0.67 with mate). That is what variance maximisation predicts.
5. **The directive's central PCA questions were not tested** (§4 Q5–Q8): grouping strategically similar positions, telling apart similar-looking positions that need different plans, improving the LLM/explanations. The labels are tactical puzzle themes from a tactics-only dataset, which cannot answer strategic questions. There is no ablation of explanation quality, a single seed and no confidence intervals.

Verdict: the purpose is defensible. The current evidence is a **negative result for PCA as a useful representation** (it loses information without improving anything measured). The experiment cannot address the strategic purpose PCA was meant to serve. PCA should not enter the explanation pipeline on this evidence.

---

## 5. Are the engine-analysis results being interpreted correctly?

**Correct parts.**
- The Lichess win% constant, accuracy formula and 5/10/15 win% thresholds match lila and the app (`cu/scoring.py`, tests pass).
- Mate-score mapping is correct.
- Mistake refutations with "pinned defender only defends on paper" are a real, useful idea, correctly applied at 9.O-O in the reference game.

**Interpretation problems:**

1. **Classifications are unstable, yet every explanation hangs on them.**
   - `benchmarks/engine_benchmark.json`: at the default 300k nodes, classification agreement with the 3M-node reference is **0.409** on flagged plies (22 plies; 0.26 at 50k, 0.46 at 1M). The reference covers only the 3 shortest games (215 plies, one of them a 37-ply game).
   - My run on the same PGN, same nodes, workers=2 vs workers=1, no cache: **evals differ at 44/95 plies, best move at 9 plies, classification at 4 of ~8 flagged plies** (e.g. 12...Nxf3+ inaccuracy vs mistake; 21...Bg6 flagged only with 1 worker).
   - So the set of "critical moves", which decides what gets explained, depends on hardware and cache state.
2. **The stored reviews cannot be reproduced and come from different code versions.**
   - `netognos_review_v4b_deep.json` timing shows `searched: 0, cached: 132`. Every evaluation came from a pre-filled cache that may hold deeper results, and the "Time: 7.9 s" is a cache replay.
   - The human-matching note "Better was Qa5" at 12...Nxf3+ appears in v4b but not in the stored v4 or in my clean re-run, both of which say "Better was e5".
   - `nepo_ding_review_v4_deep.md` uses a render wording ("prepares…") that the current `render()` no longer produces.
   - The stored v4 says 12...Nxf3+ "loses 3 points of material after 13.gxf3". That is an even knight trade; the current code no longer says it.
3. **Material claims based on truncated lines are false.** I checked both with Stockfish at 2M nodes from the end of the printed line:
   - 12...Qa5 "wins 4 point(s)" (`netognos_review_v4b_deep.md`). The line stops after 15.Rb1 with a bishop and knight still en prise. SF continues 15...Qa4 16.Nxf3 b6 17.cxb6 Nxf3+ 18.gxf3, net material **0**, eval +2.3 for Black.
   - 14...Nd7 "wins 3 point(s)". The line stops at 17...Kg8; 18.Qxc5 follows, and the material gain is gone.
4. **Null-move counterfactuals produce misleading "ideas"**:
   - "3.Nf3 makes e3 possible later: without Nf3, e3 would fail to 5...Bxd1". This is true only because the knight blocks the g4–d1 diagonal; it is not why 3.Nf3 is played.
   - In the GM review: "4.Ba4 prepares … O-O: without it, O-O fails to 5...axb5" (the bishop was attacked); "5...Be7 prepares 6.Bxc6 dxc6"; "9...O-O prepares … Nc5".
5. **The contrast sentence is inverted** (`understand.py:182-183` vs `:397`). The outcome string describes the best line ("ends with a queen instead of a rook"), but `render()` attaches it to the alternative. Output: "Why not b8=Q? After 37.b8=Q Nxb8 38.Rxb8…, the line ends with a queen instead of a rook compared with Rxc6". This is backwards for the most instructive moment of the game.
6. **The speed comparison is not like for like.**
   - The directive's "15 minutes per game" is compared with the old research scripts (docs give 15–40, 16–27 or 25–40 minutes in different places), not with the app's 7–12 s per game.
   - My measurement: about 67 s per game in the default critical-only mode on 2 cores (engine 39 s + explanations 22 s + KB 5 s), consistent with "about a minute". Deep mode on the GM game took 304 s.
   - The quality cost of the speed (41% classification agreement with a deeper search) is not surfaced as a limitation in the code or docs I was given.

---

## 6. Can the system genuinely identify chess ideas?

**Tactical ideas with a material or mate outcome: partially, yes.**
- Fork (P 0.73 / R 0.80 against the tagger), discovered attack (0.73 / 0.58), mates, back-rank mates and hanging pieces are found and backed by evidence squares.
- In the reference game it reproduces several human points: the paper defender at 9.O-O; 27.Kg2 enabling axb7 without ...Rxa1+ (deep mode only); 28...Rxb7?? with ...d2; 37.Rxc6 vs b8=Q (deep mode only, sentence inverted); 47.Qa6# missed.

**Strategic and positional ideas: no.** No strategic detector is implemented, and the explanation vocabulary is material, mate, threat and "makes X possible". Against the 19 human annotation points for the reference game (`netognos_2026-12-06_notes.json`) vs `netognos_review_v4b_deep.md`:

| outcome | points |
|---|---|
| hit (6) | 9.O-O, 12...Nxf3+ (Qa5; not reproducible on a clean run), 27.Kg2, 28...Rxb7, 37.Rxc6, 47.Qb3+ |
| partial (5) | 3...Bg4 (names ...c5 from a polyglot book that is not shipped), 8.c4, 21...Bg6 (names g5, gives no reason, although the user explicitly asked "why g5"), 30.Kf1, 36.Rc8 (threat, not "in-between move") |
| missed (8) | 5...Bd6, 6.Bg3 (tempo), 7.Bd3 (pin unaddressed, Be2), 12.c5 (queenside-majority plan refuted by ...Qa5), 15...a5 (lever), 20...Ne8 (…Nd6 plan), 21.Rb6 (prophylaxis), 32...Na6 (practical choice) |

Every missed point is strategic, plan-based or practical. On top of that, this game is **in-sample**: the v4 design was built after the user's review of earlier notes on this very game (`docs/architecture/understanding-pipeline.md`; repository audit §2), and the KB cites its moves. So these hits are not independent evidence. No other game has human annotations to compare against. The only other reviewed game, the GM game, contains many wrong or meaningless notes (§5.4; "Clearance: d4 clears d2 for Qxd4"; "26.Rxd8+ Deflection: the knight on e6 is pulled away").

The directive's "multiple valid moves / shared plan" capability (§3, §6) is not implemented in `cu/`.

---

## 7. Are the puzzle results convincing?

Recomputed from `benchmarks/puzzles/eval_test.json` (n=300, 50 per band). Headline: first move 1.00, valid 1.00, exact 0.797, objective 0.987, motif hit 0.775, precision 0.552, unsupported 0.497, **understood 0.833**. The arithmetic is correct. The interpretation does not hold, for these reasons:

1. **First move / valid = 100% shows that the engine solves Stockfish-generated puzzles, nothing more.** That includes 50/50 in the 2400–3200 band. Alternative-solution handling (directive §7) was **never exercised**: `alternative_valid = 0`.
2. **The objective score is circular.** Ground truth equality vs advantage = `cp > 200`, where cp is the developer's own Stockfish eval of the same position (`prepare_puzzles.py:79-86`). The solver says "equalise/hold" iff `eval_cp < 200` (`solver.py:92`). A one-line baseline using only the engine number (≥9000 → mate, ≥200 → advantage, else equality) scores **0.990**, against the solver's 0.987. Dev tuning raised "understood" from 0.63 to 0.78, and that gain came almost entirely from this change (objective 0.75→0.98; motif hit actually fell from 0.78 to 0.73).
3. **"Understood" is mostly granted without any motif identification.**
   - All **75 mate puzzles** count as understood automatically. The `mate` tag is not in `NON_MOTIF` and maps to `mating-attack`, which the solver emits whenever the line ends in mate. 70 of the 165 motif hits come only through this route.
   - **86 of 87 puzzles with no ground-truth motif** are "understood" with no idea required. Example: `Ta1zD`, whose explanation contains no idea sentence at all.
   - So 161 of 250 "understood" puzzles (64%) required no motif identification.
   - On the 138 non-mate puzzles that have a motif theme, the hit rate is 90/138 = **0.65** [95% CI 0.57–0.73]. A hit means any one of the solver's claims matches. Non-mate micro-precision is **0.37**.
4. **The evaluator disagrees with the manual check.** On the 30-puzzle agent review (all from the test set):
   - The evaluator marked 25/30 "understood".
   - The grader rated the rule-based explanation correct for only **11/30** [0.22–0.54]: 7 of 8 mate puzzles, but only **4/22 non-mate** [0.07–0.39].
   - Of the 25 evaluator-"understood", 11 were graded partial and 3 wrong.
   - 10/30 rule-based explanations contain at least one unsupported claim.
   - The directive asks for this check precisely to establish whether the evaluator is reliable; on this evidence it is not.
5. **The test set was used for development after the first run, and this was not logged.**
   - `solver_test_refined.jsonl` / `eval_test_refined.json` exist. The current detector code reproduces the *refined* run 300/300 but the original headline run only 291/300.
   - The changes (pin, deflection) touch 9 test puzzles, including `Zd9Qk`. That is agent-review item P25, where the grader objected to "pins the f2-pawn to the king" along the f-file. The current `det_pin` now has a "pawn pinned along its own file" exception.
   - `docs/datasets/README.md` requires such a change to be logged and a fresh test sample drawn. Neither was done, and the dev split was not re-run after the refinement (`solver_dev_after_tuning.jsonl` is reproduced only 117/120).
   - The change lowered the scores slightly (understood 0.833 → 0.827). The direction is honest, but the test set is no longer clean.
6. **The ground truth is a rule-based tagger aligned with the solver.**
   - Dev changes 3, 5, 6 and 7 (fork targets not pawns, hanging = undefended, back-rank escape squares blocked by own units, quiet move = no attacked piece) and the 200 cp objective boundary mirror `cook.py`. The import-level independence test does not prevent this.
   - The tagger also has blind spots: it misses textbook back-rank mates (see §3). Its tag in `Zd9Qk` rewards the chess-incorrect f-file pawn "pin".
   - Neither "motif hit" nor "unsupported claim rate" therefore measures chess truth.
7. **The sample is small and skewed.** 50 per band gives ±~13 points per band. Low bands are mostly mates (41/50 in 400–800). There are no endgame studies or positional puzzles, as the directive requires (§7 list).

Verdict: **not convincing** as evidence of understanding. The strongest honest statement the data supports: on non-mate tactical puzzles the detectors name a matching Lichess motif about two-thirds of the time, at roughly 37% claim precision. A blind manual check judges the rule-based explanation correct in about 1 of 5 non-mate cases.

---

## 8. Biggest weaknesses

1. **Measurement validity.** The headline "understood 83%" comes from a circular objective metric, automatic credit for mate and no-motif puzzles, and a lenient "any one claim matches" rule. The manual check contradicts it (37% correct overall, 18% on non-mate).
2. **No strategic understanding.** The KB's strategic half has no detectors (16 dangling references). The explanation layer does not use the KB. Plans, prophylaxis, structure and piece quality are never explained. All 8 missed human points are of this kind.
3. **Explanation correctness bugs.** Material claims rest on prematurely "settled" lines. Null-move counterfactuals yield nonsense "prepares" claims. The contrast sentence is inverted. Several detectors over-fire (clearance, removing-the-defender, quiet-move on check evasions, perpetual).
4. **Reproducibility.** Analysis depends on worker count and cache history. Stored artifacts come from several code versions. A shipped review depends on a non-shipped polyglot book. The test suite fails (2/38), and one assertion is vacuous (`assert … or True`, `test_integration.py:30`).
5. **Test-set hygiene and in-sample game evaluation.** The puzzle test set was used for refinement after review. The only human-annotated game was the development game and is cited inside the KB.
6. **LLM layer absent.** The grounding checker exists only on paper. The agent "LLM explainer" made claims beyond its facts (P03 inferred the discovered attack; P25 "the f-pawn cannot move", then offered 17.f4).
7. **Engine quality vs speed.** The default node count gives 41% agreement on move classification with a deeper search, and this is not surfaced as a limitation.

---

## 9. What I would change (prioritised)

1. **Rebuild the evaluation before building more features.**
   - Draw a fresh test sample and freeze the code before running it.
   - Report "understood" only on non-mate puzzles that have a motif theme, as a strict metric: every claimed motif must be correct (precision), not just one of them.
   - Remove `mate` from the motif mapping; drop the objective score or define it independently of the solver's own eval.
   - Use **blind human (or at least multi-grader) ratings of ≥100 explanations**, report inter-rater agreement, and calibrate the automatic evaluator against them.
2. **Make analysis reproducible.**
   - Add a deterministic mode (fresh hash per position or fixed chunking independent of worker count).
   - Store the exact node count actually used and never silently substitute deeper results in benchmarks.
   - Stamp every artifact with the commit hash; regenerate all benchmark files from one commit.
   - Make the test suite green and run it in CI.
3. **Fix the correctness bugs found here.**
   - Settle lines by quiescence: no hanging pieces, or static exchange evaluation, before any "wins/loses N" claim.
   - Fix the inverted contrast sentence (`understand.py:397`).
   - Gate null-move "prepares/threat" claims with a relevance test (exclude retreats of attacked pieces and blocking-piece artefacts).
   - Fix `det_clearance` (exclude recapture on the same square, separate it from discovered attack), `det_quiet` (exclude check evasions and discovered attacks), `det_perpetual` (require repetition or eval ≈ 0 over a cycle) and `det_remove_defender` (require that the guarded target is exploited).
   - Stop swallowing detector exceptions.
4. **Wire the knowledge base in, and implement the strategic detectors it promises**: outposts, weak squares, bad bishop, open files, pawn majorities and levers, king safety, space. Give each unit tests on hand-checked positions, validate that every `detector` name exists, and let `render()` cite the KB definition and decision rule.
5. **Build a held-out, annotated game set** with strategic notes: public-domain annotated master games plus several amateur games, none used in development. Remove reference-game material from the KB.
6. **Implement and test "several moves, same plan"** (directive §3/§6) on MultiPV lines, with human-checked cases.
7. **Implement the LLM grounding checker in code**, then evaluate LLM rephrasing against the checker and blind graders.
8. **Reframe or park PCA.** If kept, evaluate it on strategic labels (annotated structures and plans), against the engine-feature baseline, with seeds and confidence intervals, and with an explanation-quality ablation. Current evidence does not justify using it.
9. **Knowledge-base hygiene.** Correct the distant-opposition and king-activity notes; fill in `sources`; add hand-checked FENs for the tactical concepts; make each "identify" rule match the detector.

---

## 10. Overall conclusions

- The system's real achievement is a fast, well-structured **rule-based tactical/material annotator on Stockfish** with an honest separation of layers. It is not yet a system that explains chess *ideas* in the directive's sense: the knowledge base is not used by the explainer, there are no strategic detectors, there is no LLM layer and no "same plan, different moves" analysis.
- The engine layer is sound in its formulas, but its results are **not reproducible**. Same PGN, same nodes, different worker count: 44/95 evals, 9 best moves and 4 move classifications changed. At default settings, classification agrees with a deeper search only 41% of the time, so the choice of "critical moves" is noisy.
- Explanations contain **concrete false statements**: "wins 4/3 points" from truncated lines, an inverted queen-vs-rook contrast, null-move artefacts such as "Ba4 prepares O-O", and clearance on a plain recapture. Grounding in `facts` guarantees traceability, not correctness.
- The puzzle headline ("83% understood") is **not evidence of understanding**. First move 100% is the engine. The objective score is matched by an eval-threshold baseline (0.99 vs 0.987). 161/250 "understood" puzzles needed no motif. The independent manual sample rates rule-based explanations correct in 11/30 overall and 4/22 non-mate.
- The puzzle protocol was **compromised**. The test set was re-used to refine detectors after an agent review of test puzzles, without the logging and fresh sample the project's own rules require. Detector definitions converged on the Lichess tagger's rules, so the "independent" ground truth is partly a target the solver was tuned towards.
- Game-level validation rests on **one in-sample game**, the development game, whose moves are cited inside the knowledge base. It matches the human on tactical and material moments (about 6 of 19 points) and misses every strategic, plan or practical point (8 of 19).
- The knowledge base is mostly chess-correct and its tablebase-checked results are right. It still has wrong explanatory notes (distant-opposition square count, a non-existent "outside passer"), 16 dangling detector references, 87/101 concepts without sources, and project-specific game references in "established knowledge".
- PCA has a defensible exploratory purpose but produced a **negative result**: every PCA variant is worse than the raw features and worse than the 20 engine features alone (motif AUC 0.77–0.80 vs 0.82). Reported AUCs are inflated by eval- and material-derived labels, and the strategic questions PCA was meant to answer were not tested.
- Priority should go to **valid measurement** (fresh test set, strict metrics, blind human grading, held-out annotated games) and to **reproducibility and correctness fixes**, before adding capability.

---

## Unsupported claims found in the docs/code

| # | Claim (location) | Evidence against it |
|---|---|---|
| 1 | "Same input → same output on any machine" (`docs/decisions/README.md` ADR-001; `engine.py` docstring) | My run: worker count 2 vs 1 changes 44/95 evals and 4 classifications. Cache reuses deeper results. The test only covers one position with `fresh=True`. |
| 2 | "No detector or threshold was tuned on the test set" (`docs/puzzles/benchmark.md`); "No detector or threshold was changed after looking at test results; if that ever happens, the change must be logged … and a fresh test sample drawn" (`docs/datasets/README.md`) | `solver_test_refined.jsonl`/`eval_test_refined.json`. Current code reproduces the refined run 300/300 and the original 291/300. The pin change follows review item P25 (`Zd9Qk`, test set). Not logged, no fresh sample. |
| 3 | "the motif and objective scores carry the information" (`docs/puzzles/benchmark.md`) | The objective score equals an eval-threshold baseline (0.990 vs 0.987): it carries no information about understanding. |
| 4 | "understood … A correct first move without the right idea does not count" (`docs/puzzles/benchmark.md`, `evaluator.py` docstring) | 86 non-mate puzzles with no GT motif count as understood with no idea required. All 75 mates count via the `mate` → mating-attack mapping. |
| 5 | "unsupported … an upper bound on hallucinations" (`evaluator.py:14`, `docs/puzzles/benchmark.md`) | It only covers motif labels. A matching label with wrong evidence counts as supported (`Zd9Qk` f-file "pin"). Non-motif claims (targets, "creates a threat that cannot be met", objectives) are never checked. |
| 6 | "The concept detectors were written from the knowledge-base definitions, not from the tagger's code" / independence "enforced" (`docs/puzzles/benchmark.md`, `third_party/lichess_tagger/README.md`) | Only imports are tested. Dev changes 1, 3, 5, 6, 7 reproduce `cook.py` rules and thresholds. GT `cp` comes from the same engine as the solver. |
| 7 | Dev change #1 "as in chess terms" (`docs/puzzles/dev-iterations.md`) | The boundary is the tagger's 200 cp (stated in the same sentence). It aligns the solver with the labeller. |
| 8 | "Established knowledge only. Research hypotheses from this project live in docs/" (`knowledge/README.md`) | 9 KB explanations cite the project's reference game. |
| 9 | "Sources and licences are recorded per concept (`sources`)" (`knowledge/README.md`) | 87/101 concepts have `sources: []`. |
| 10 | `detector`: "function name in research/lab/concepts.py" (`knowledge/schema.json`) | 16+ concepts reference non-existent functions; validation does not check this. |
| 11 | Distant-opposition note "5 squares between them (odd)" (`knowledge/concepts/endgames.yaml`) | There are 6 squares between e1 and e8. |
| 12 | King-activity note "outside passer for Black" (`knowledge/concepts/endgames.yaml`, `docs/chess-knowledge/endgames/README.md:28`) | No passed pawns in the position. |
| 13 | Diagram/table: `lab.knowledge.KnowledgeBase` feeds `lab.understand` (`docs/architecture/overview.md`) | `kb` is unused in `explain_move`. |
| 14 | "every claim traceable to an engine line or a board rule" / "Every move, square and number in the text must appear in the facts" (`overview.md`, `understanding-pipeline.md`) | Traceable but wrong: "wins 4 point(s)" (12...Qa5) and "wins 3" (14...Nd7) are false at quiescence; the stored v4 says "Nxf3+ loses 3 points" for an even trade. |
| 15 | ADR-004 "Fewer but checkable statements" (`docs/decisions/README.md`) | Several checkable statements are false or inverted (contrast sentence; "Ba4 prepares O-O"; "d4 clears d2 for Qxd4"). |
| 16 | "A note that fails the checker is replaced by the rule-based text" (`docs/llm/grounding.md`) | No checker exists in the code. |
| 17 | Integration "PGN → analysis → explanation; FEN → solver → evaluator" listed as tested (`docs/validation/testing.md`) | Both explanation/solver integration tests fail on the shipped code. One assertion is vacuous (`test_integration.py:30`). |
| 18 | `python scripts/run_puzzle_benchmark.py --set test` (`docs/architecture/overview.md`) | The script does not exist (the actual scripts are `run_solver.py` and `run_evaluator.py`). |
| 19 | "Time: 7.9 s" in `benchmarks/games/netognos_review_v4b_deep.md` | `timing.searched = 0, cached = 132`: a cache replay, not an analysis time. |
| 20 | Old pipeline "15–40" / "16–27" / "25–40 minutes per game" (`understanding-pipeline.md`, `fast-analysis.md`, `repository-audit.md`) | Mutually inconsistent. The comparison is with research scripts, not the app's 7–12 s analysis. |
| 21 | Research explanation checks "were checked against the user's own annotations of one game" used as validation (`docs/audit/repository-audit.md` §2) | That game is the development game (in-sample). The KB even cites its moves. |
| 22 | `det_hanging` docstring "(or defended but worth more than the capturer)"; `det_fork` docstring "is not simply captured" (`lab/concepts.py:171,290`) | Not implemented in the code. |
| 23 | KB "identify" rules for sacrifice ("within 0.5 pawn of the best"), quiet-move ("alternatives are much worse") and perpetual ("checks that repeat") | The detectors implement none of these conditions. |
