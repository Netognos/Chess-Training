# Architecture

```
                         ┌──────────────────────────── Chess Coach app (browser, JS, unchanged) ───────────────┐
                         │ Stockfish 19 lite WASM · analysis.js · explain.js · reader.js · ai.js (Gemini)       │
                         └──────────────────────────────────────────────────────────────────────────────────────┘

research/ (Python) — the chess-understanding system on this branch
                                                                     knowledge/ (YAML/TSV, validated)
 PGN ──► cu.gameanalysis ──► cu.engine.EnginePool ◄── SQLite cache        │ concepts: tactics, strategy,
          (pass 1 all plies,      N × Stockfish 17.1, Threads=1,           │ endgames, openings + relations
           pass 2 MultiPV on      node limits, reverse-order chunks)       │ Lichess openings (CC0)
           critical plies)                                                  ▼
             │                                                       cu.knowledge.KnowledgeBase
             ▼                                                              │
 cu.understand (per critical move)                                          │
   triage → pass test → line motifs (cu.concepts) → contrast with natural   │
   alternatives → move-order test → opponent's task → mistake analysis ◄────┘
   (the knowledge base only supplies opening names/book and the definition +
    decision rule of each detected motif; no strategic reasoning uses it yet)
             │ facts (JSON, every claim traceable to an engine line or a board rule — traceable, not guaranteed true)
             ▼
   text: rule-based sentences (render) ──► LLM rephrasing: designed (docs/llm), checker NOT implemented

 Puzzle benchmark:   FEN ──► cu.solver (Component A, blind) ──► answer ──► cu.evaluator (Component B)
                                                                    ▲            ▲ Lichess solution +
                                                                    │            │ themes from Lichess's tagger
 Representation research: cu.features (board, engine, NNUE) ──► PCA / AE / UMAP ──► theme prediction, clusters
```

## Separation of concerns

| Layer | Module | Knows about | Must not |
|---|---|---|---|
| Engine | `cu/engine.py`, `cu/gameanalysis.py`, `cu/scoring.py` | UCI, nodes, caching, Lichess score formulas | interpret chess |
| Knowledge | `knowledge/`, `cu/knowledge.py` | established concepts, openings, endgame theory | contain project hypotheses |
| Concepts | `cu/concepts.py` | board rules over a position + a line | call an LLM; import the ground truth |
| Understanding | `cu/understand.py`, `cu/solver.py` | combining engine facts and concepts | state anything not in `facts` |
| Ground truth | `cu/groundtruth.py`, `third_party/lichess_tagger` | Lichess's own theme rules | be imported by the solver side (tested) |
| Evaluation | `cu/evaluator.py` | solution + ground truth + solver output | change the solver's answer |
| Research | `research/nnue_explain/`, `cu/features.py`, `scripts/representation_experiments.py` | NNUE activations, PCA, probes | feed unvalidated interpretations into explanations |

Each layer can be replaced on its own: another engine binary (set `STOCKFISH`), another knowledge base, another
explainer (an LLM that receives `facts`).

## Reused from earlier work

* `research/nnue_explain/` (all research modules), unchanged, importable.
* Score formulas and move classification of the app (`engine.js`, `analysis.js`), re-implemented in `cu/scoring.py`.
* Opening profiles and endgame drills of the app, exported into the knowledge base.

## Running

```bash
cd research
pip install -r requirements.txt
export STOCKFISH=/path/to/stockfish          # any recent Stockfish; the patched 17.1 is needed only for NNUE activations
bash scripts/fetch_data.sh                    # puzzles mirror, Lichess tagger source check, Syzygy 3-4 piece tables
python -m pytest -q                           # unit + engine tests
python scripts/review_game.py ../benchmarks/games/netognos_2026-12-06.pgn --out /tmp/r.json --md /tmp/r.md
python scripts/build_knowledge.py             # validates the knowledge base (tablebase + engine checks)
python scripts/prepare_puzzles.py --csv puzzles.csv --out ../benchmarks/puzzles
python scripts/run_solver.py --set test --out solver.jsonl && python scripts/run_evaluator.py --set test --solver solver.jsonl --out eval.json
python scripts/representation_experiments.py --puzzles ../benchmarks/puzzles --out ../benchmarks/representations.json
python scripts/bench_engine.py --out ../benchmarks/engine_benchmark.json
```
