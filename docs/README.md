# Chess-understanding project: documentation

Branch `dev/chess-understanding`. The Chess Coach app (repository root) is unchanged; the new system lives in
`research/` (Python), `knowledge/`, `benchmarks/` and `third_party/`.

| Folder | Contents |
|---|---|
| [audit](audit/repository-audit.md) | Phase 1: what existed, reusable parts, gaps, contradictions |
| [architecture](architecture/overview.md) | components, data flow, [understanding pipeline](architecture/understanding-pipeline.md) |
| [chess-knowledge](chess-knowledge/README.md) | catalogue of the knowledge base: tactics, strategy, endgames, openings |
| [engine](engine/fast-analysis.md) | fast analysis design, Lichess/fishnet comparison |
| [benchmarks](benchmarks/engine.md) | engine speed and accuracy |
| [llm](llm/grounding.md) | the LLM's role and grounding rules |
| [pca-research](pca-research/history.md) | original reasoning, [Phase 5 results](pca-research/results.md) |
| [experiments](experiments/previous-experiments.md) | E01–E11 (earlier work), [game evaluation](experiments/game-evaluation.md) |
| [puzzles](puzzles/benchmark.md) | blind benchmark method, [dev log](puzzles/dev-iterations.md), [results](puzzles/results.md), [agent review](puzzles/agent-review.md) |
| [One system](ml/one-system.md) | all components combined; positions with several good moves + the user's own game |
| [Idea without moves](ml/idea-without-moves.md) | describe the plan without moves; a third party must find the move |
| [ML: idea network](ml/README.md) | network learns the idea behind puzzles; 5 generations; beats the rules on test2 |
| [LLM ↔ engine bridge](llm/bridge.md) | investigator + checker, blind test vs rules |
| [piece to move](puzzles/piece-to-move.md) | puzzles without search: understanding vs finding the piece |
| [review positions](experiments/review-positions.md) | P1–P6 re-evaluated, v4 → v5 |
| [recognition model](puzzles/training-strategy.md) | training strategy on puzzles, [results vs. detectors](puzzles/recognizer-results.md) |
| [validation](validation/testing.md) | tests and what they do / do not prove |
| [datasets](datasets/README.md) | data, splits, licences, leakage rules |
| [decisions](decisions/README.md) | architectural decisions (ADRs) |
| [independent-audit](independent-audit/README.md) | protocol, objectives, audit report, comparison |
| [final-report.md](final-report.md) | what was built, findings, limitations, next steps |

Status labels used throughout: **established** (chess knowledge or replicated), **pilot** (small data),
**negative** (hypothesis failed), **hypothesis** (not yet tested).
