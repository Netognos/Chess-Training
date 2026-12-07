# Repository audit (Phase 1)

Date: 2026-12-07. Branch: `dev/chess-understanding`, starting from `main` at `7e02ee2` ("v46: round 8 fixes").
Scope: the Chess Coach app in this repository **and** the research code that was developed outside it
(`nnue-explain`, ~30 local commits), which this branch imports under `research/`.

The audit was done by reading the code, not only the README. Statements marked *(measured)* were
checked by running something; the rest come from reading the source.

## 1. Current architecture

### 1.1 Chess Coach app (repository root, JavaScript, ~7,300 lines + data)

A static Progressive Web App. No server: everything runs in the browser.

| Layer | Files | What it does |
|---|---|---|
| UI / storage | `app.js` (1,855 lines), `index.html`, `style.css`, `sw.js` | tabs, per-player data in `localStorage`, offline service worker |
| Engine | `engine.js`, `vendor/stockfish/stockfish-19-lite-single.{js,wasm}` | UCI wrapper around Stockfish 19 *lite, single-threaded* WebAssembly; job queue with cancellation; score helpers (`winPct`, `moveAccuracy` = Lichess formulas) |
| Game analysis | `analysis.js` | PGN parsing, per-position evaluation (depth target 12–22 or movetime), position cache shared between games, reuse of Lichess server evals from PGN `%eval`, Lichess "Divider" phase split, blunder/mistake/inaccuracy by win-% drop, error-cause tags, aggregation per player |
| Diagnosis | `coach.js`, `deepdive.js` | strengths/weaknesses per phase vs opponents, training plan, error groups, learning resources |
| Explanation (rule-based) | `explain.js` | "Why is this move good": discovered attack, mate line, deflection/lure, double attack (with "real target" filter), material after a settled line, opponent's best reply, tempting captures that fail, alternatives; keyword check of the player's written thoughts |
| Position reading (no engine) | `reader.js` | material/imbalances, loose and hanging pieces, threats, forcing moves, king safety, pawn structure, activity, plan hints |
| LLM | `ai.js` | Google Gemini (free tier, user's own key). The engine supplies facts; Gemini only *grades the player's written reasoning* against a rubric (idea / danger / follow-up). It does not generate chess claims |
| Openings | `book.js` (Lichess chess-openings list, CC0, 880 KB), `explorer.js` (book + Lichess explorer API with the user's token + "my games"), `openings.js` (36 hand-written opening profiles: idea, plans, strengths, style fit), `openingtable.js`, `families.js` |
| Endgames | `data.js` (`ENDGAMES` drills), `tb.js` (Lichess Syzygy API, IndexedDB cache), `kpk.js` (own KPK bitbase), `defend.js` (instructive defence instead of tablebase-optimal defence) |
| Tests / training | `test.js`, `testextra.js`, `testbank.js` (2,441 Lichess puzzles CC0 + 2,204 positional positions MIT), `extrabank.js`, `lines.js`, `learn.js`, `curriculum.js`, `style.js` |
| Tools (Node) | `tools/validate.mjs`, `tools/instructive.mjs`, `tools/egsim.mjs` | check training positions with Stockfish and chess rules; simulate endgame drills |

### 1.2 Research code (`research/`, Python, imported on this branch)

Built during the explanation research ("nnue-explain"). Pipeline as documented in `research/README_nnue_explain.md`:

```
PGN → SQLite positions → patched Stockfish 17.1 (NNUE activations + search)
                       → Stockfish 15.1 classical eval terms
                       → ~30 own board features
→ PCA / probes / CCA / sparse coding (analysis.py)
→ variation analysis, elimination, piece values, coach, why_not, teaching layers v2/v3
→ evidence packet → LLM prompt
```

Key modules: `engines.py` (UCI wrappers, activation parser), `db.py`, `dataset.py`, `features.py`,
`analysis.py`, `variation.py`, `elimination.py`, `causal.py`, `piece_value.py`, `balance.py`,
`wall.py` (Fairy-Stockfish wall squares), `coach.py` (`coach`, `why_not`, `settled_line`),
`teach.py`, `teach3.py`, `contrast.py`. Scripts are in `research/scripts_legacy/`.

## 2. Existing functionality that works

* **App**: complete, released (v46) and in use. Game import, analysis, report, training, tests, endgame drills with tablebase, opening book. This branch does **not** change any app file.
* **App analysis speed**: the README states 7–12 s per game on a laptop (single-threaded WASM, depth target). The "15 minutes per game" in the project brief refers to the *research* game-review scripts (`annotate_game_v2/v3.py`), which took 25–40 minutes per game *(measured: 23 plies in ~6 min for v3)*, because they run dozens of searches per move for every move.
* **Research**: the engine-verified explanation checks (settled lines, threat/pass test, square counts with pinned defenders, contrast with alternatives, move-order test) work on individual positions; they were developed on the user's own annotated game, so that game is in-sample evidence only.

## 3. Reusable components

| Component | Reuse in this project |
|---|---|
| `engine.js` score helpers (`winPct`, `moveAccuracy`, `lineToCp`) | Same formulas re-implemented in Python (`cu/scoring.py`) so app and pipeline classify moves identically |
| `analysis.js` classification (win-% drop ≥ 5/10/15 → inaccuracy/mistake/blunder) and Divider phases | Ported to `cu/` |
| `explain.js` ideas (real targets of a double attack, lure/deflection, settled material) | The same rules appear in the Python concept detectors; the JS version stays the in-app explainer |
| `book.js` / Lichess chess-openings TSV (CC0) | Knowledge base: opening names and lines |
| `openings.js` (36 profiles, hand-written in this project) | Knowledge base: opening plans (re-licensed as project content) |
| `data.js` ENDGAMES, `kpk.js`, `tb.js` | Knowledge base: endgame positions; tablebase access pattern |
| `testbank.js` TACTICAL (Lichess CC0) | Extra puzzle source (but its categories are the app's own, not Lichess themes, so it cannot serve as motif ground truth) |
| Research modules (`settled_line`, `why_not`, `teach3`, `contrast`, `elimination`) | Understanding layer |
| `analysis.py` (PCA with stability, probes with game-level splits, cluster bootstrap) | PCA research track |

## 4. Missing components (before this branch)

1. A **fast, batch, native** engine pipeline for the research layer (multi-process, node limits, position cache, two-pass MultiPV on critical positions only).
2. A **structured knowledge base** of chess concepts with sources and licences (the app has opening profiles and endgame drills, but no concept catalogue with preconditions, detection rules and relations).
3. **Concept detectors** that turn engine lines into named concepts with explicit, testable rules (the research code has pieces of this spread over several modules).
4. A **puzzle benchmark** with an independent ground truth and a blind solver/evaluator split.
5. **Automated tests** for the research code (there were none) and for the knowledge base.
6. **Documentation** of the research history, negative results included, in the repository.
7. An **independent audit**.

## 5. Technical limitations

* **Hardware here**: 2 CPU cores, 7 GB RAM, no GPU. Benchmarks are reported for this machine.
* **Network here**: `database.lichess.org`, `tablebase.lichess.ovh`, Hugging Face and Project Gutenberg are not reachable from this environment; GitHub is. Consequences: puzzles come from a GitHub mirror of the Lichess database (`FeXd/puzzle-chess`, 24,595 puzzles with FEN, solution and rating but *without* themes); themes are recomputed with Lichess's own open-source tagger; only a small test subset of Syzygy tables is available.
* **No LLM API key** in this environment (the app uses the user's own Gemini key in the browser). The LLM step is therefore tested with separate Claude agents in the role of explainer and evaluator, and the Gemini path is documented but not exercised here.
* **WASM Stockfish in the app** is single-threaded "lite" (smaller network). The research pipeline uses native Stockfish 17.1; evaluations differ slightly between the two.
* **Research thresholds** (pass cost per phase, 150 cp "fails", 250 cp pending tactic …) were calibrated on 1,192 self-play positions and one human game. They are starting values, not validated constants.

## 6. Contradictions and questionable assumptions found

| # | Where | Issue | Status |
|---|---|---|---|
| 1 | Original proposal ("NNUE-PCA") | Assumed that PCA components of NNUE activations map onto human concepts and can explain moves. Our own experiments found: probes for some concepts work (space R² 0.79 on complicated positions), but *correlation-based move explanations* agreed with counterfactual tests only 57% of the time (chance 50%). | PCA kept as a research track (Phase 5), not as the explanation mechanism |
| 2 | `research/README_nnue_explain.md` | Demo results come from 1,192 **self-play** positions; the README itself says real conclusions need 100k+ human positions. These numbers must not be quoted as findings. | Documented in `docs/pca-research/` |
| 3 | `research/RULES.md` | Thresholds are described as calibrated, but on self-play data and one game. | Marked as hypotheses in the docs |
| 4 | Earlier game reviews (v2/v3) | Notes listed features (attacks, square counts, piece values) as if they were reasons. The user's review found most stated ideas wrong or shallow (e.g. 37.Rxc6 described as "rook attacked by the king"). | Root cause: no comparison with alternatives; fixed by the outcome-contrast design |
| 5 | App README "Error tags" | "the best move was a capture or check counts as a missed tactic" is a heuristic; correctly labelled as rule of thumb in the README. | OK |
| 6 | `testbank.js` | Categories (mate, sacrifice, quiet …) were assigned by Chess Coach itself, not by Lichess. Using them as ground truth to evaluate our own detectors would be circular. | Benchmark uses recomputed Lichess themes instead |
| 7 | Piece-value research | Sums of dynamic piece values follow the eval poorly (r 0.33 vs nominal material 0.84). Useful to compare pieces, not to evaluate positions. | Documented; values hidden from user-facing text |
| 8 | App `explain.js` | Uses `movetime` (1.5 s) so results depend on device speed; not reproducible across devices. | Noted; the Python pipeline uses node limits |

## 7. Recommended roadmap (executed on this branch)

1. Import research code and documentation; add tests (Phase 1).
2. Knowledge base with schema, sources and licences; validated endgame and opening data (Phase 2).
3. Fast analysis pipeline: worker pool, node limits, cache, two passes; benchmark against the old scripts (Phase 3).
4. Understanding layer on top of the fast analysis: triage, concept detectors, contrast with alternatives, move order, grounded text (Phase 4).
5. PCA and alternatives as a controlled experiment against an external label set (Phase 5).
6. Blind puzzle benchmark with independent ground truth (Phase 6).
7. Full-game evaluation against human notes (Phase 7).
8. Independent audit by a separate agent, comparison, corrections (Phases 8–9).
9. Final report (Phase 10).
