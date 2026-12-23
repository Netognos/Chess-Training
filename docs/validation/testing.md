# Testing and quality assurance

Run from `research/`:

```bash
python -m pytest -q                      # everything (engine tests skip without a Stockfish binary)
python -m pytest -q -m "not engine"      # pure-Python tests only
python lab/scripts/build_knowledge.py        # knowledge-base validation incl. tablebase + engine checks (fails on error)
```

| Area | File | What is tested |
|---|---|---|
| Scores | `tests/test_scoring.py` | Lichess win% constant, symmetry, mate mapping like `engine.js`, classification thresholds like `analysis.js`, accuracy monotonicity |
| Engine | `tests/test_engine.py` | FEN key normalisation, PGN parsing, UCI search + MultiPV (distinct legal moves), mate-score extraction, reproducibility with fixed nodes, request dedupe + cache hits, cache reuse rules (deeper/wider only, per engine binary), full game analysis incl. a forced mate and a flagged blunder |
| Knowledge | `tests/test_knowledge.py` | schema + references, counts, relationship chains, opening names by transposition, named-structure examples really have the structure, illegal move sequences rejected |
| Knowledge (build) | `lab/scripts/build_knowledge.py` | all example positions legal; endgame claims vs Syzygy (≤ 4 pieces) or Stockfish; puzzle examples come from the research split only |
| Concepts | `tests/test_concepts.py` | detectors on hand-checked positions: fork, back-rank and smothered mate, pin creation, promotion, hanging piece, *no* fork on defended equal targets, pawn facts, pawn lever |
| Ground truth | `tests/test_groundtruth.py` | the vendored Lichess tagger still gives its own expected tags under our python-chess version |
| Independence | `tests/test_independence.py` | solver-side modules never import the ground truth |
| Integration | `tests/test_integration.py` | PGN → analysis → explanation; FEN → solver → evaluator on known puzzles |

## What the tests do not prove

* That explanations are *useful*: that is measured against human notes (Phase 7) and by the independent audit.
* That detectors have high recall: unit tests use clear textbook cases; the puzzle benchmark measures recall on real positions.
* Engine strength: node limits trade accuracy for speed (`docs/benchmarks/engine.md`).
