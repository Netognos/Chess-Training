# PCA research track: original reasoning and what happened to it

## The original idea (reconstructed)

The project started from a proposal to explain Stockfish's moves through the internal state of its
neural network (NNUE). The reasoning was:

1. Stockfish's NNUE turns a position into a 3,072-number accumulator (first layer), then small dense layers.
2. If we collect these vectors for many positions and run **PCA**, the main components might correspond
   to recurring positional patterns ("king pressure", "space", "pawn tension").
3. If components can be **linked to concepts we understand**, we can measure how a move changes them along the
   engine's line, and say *which concept the move improves*.
4. Preventive moves would be found by comparing with "what happens if we don't move" (null move): the concept the
   opponent's plan would improve is the one the move protects.

The user framed it as: *"run the PCA values again and if we properly manage to link them to concepts we
understand, we can see how a move affects the concepts and explain the idea behind it."*

## What was built (WP1–WP6 in `research/`)

* A patched Stockfish 17.1 (`research/engine_patch/sf17.1_activations.diff`) that dumps every NNUE layer as JSON.
* Storage of activations per position, game-level splits, PCA with **stability checks** (split games into halves,
  match components with the Hungarian algorithm; only components with |cos| ≥ 0.8 are interpretable — PC1 0.97,
  PC2 0.94, PC3–5 ≈ 0.75, PC6+ < 0.6 on the pilot data).
* Partial correlations and mutual information between components and ~30 board features, CCA against Stockfish
  15.1's classical terms (test canonical correlations 0.88, 0.75, 0.57, 0.34), sparse coding for unfamiliar patterns.
* **Concept probes**: one ridge direction per concept instead of raw PCA axes (MATH.md §5), with cluster-bootstrap CIs.

## What the evidence said

* Concepts are *readable* from the activations (E01: space R² 0.79 on complicated test positions).
* PCA components were stable only for the first two; most components mix several features (variance, not meaning).
* Using concept changes to **explain moves failed** (E02: 57% agreement with counterfactuals vs 50% chance).
* So the explanation mechanism moved to engine-verified counterfactuals (pass test, piece removal, contrast with
  alternatives). PCA was **not discarded**: it stays as a separate question about *representation*.

## The question as it stands now (Phase 5)

Not "do principal components explain moves?" but:

> Do reduced representations (PCA and alternatives) of position features capture recurring tactical and positional
> patterns — measured against labels we did not design — well enough to (a) group similar positions, (b) predict
> which ideas are present, and (c) help the explanation layer choose what to test?

Principal components maximise variance. A component that varies a lot (material, number of pieces) is not
necessarily a chess concept. Any interpretation of a component must therefore be validated against external labels
on held-out data. See `results.md` for the Phase 5 experiment.
