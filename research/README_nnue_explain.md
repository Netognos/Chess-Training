# nnue-explain

A research pipeline for explaining Stockfish recommendations through concepts that are measured and validated.

```
PGN → positions (SQLite) → [patched SF 17.1: NNUE activations + search]
                         → [SF 15.1 classical: per-term evaluation]
                         → [own feature calculator]
     → PCA (explore) → concept probes (validated) → concept registry
     → variation analysis (PV + null-move threat + deltas + tags)
     → evidence packet (JSON) → LLM explanation
```

## Layout

| Path | Purpose | Work package |
|---|---|---|
| `engine_patch/sf17.1_activations.diff` | adds UCI command `acts` (dumps every NNUE layer as JSON) | WP1 |
| `nnue_explain/engines.py` | UCI wrappers; activation, classical-trace and search parsers | WP1 |
| `nnue_explain/db.py` | SQLite schema + `.npz` activation shards | WP2 |
| `nnue_explain/dataset.py` | PGN ingestion, game-level split, batch extraction | WP2 |
| `nnue_explain/features.py` | ~30 observable features (us/them/diff) | WP3 |
| `nnue_explain/analysis.py` | PCA + stability, partial correlation, MI, probes, bootstrap, CCA, sparse coding, counterfactuals | WP4–6 |
| `nnue_explain/variation.py` | PV walk, quiet endpoint, null-move threat, classification | WP7 |
| `nnue_explain/explain.py` | evidence packet, LLM system prompt, template fallback | WP8 |
| `MATH.md` | every formula and threshold | — |

## Build the engines

**Linux / WSL (recommended on Windows):**

```bash
git clone --depth 1 --branch sf_17.1 https://github.com/official-stockfish/Stockfish.git sf17
cd sf17 && git apply ../nnue-explain/engine_patch/sf17.1_activations.diff && cd src
# nets: https://github.com/official-stockfish/networks  (nn-1c0000000000.nnue, nn-37f18f62d772.nnue)
make -j build ARCH=x86-64-avx2
cd ../..
git clone --depth 1 --branch sf_15.1 https://github.com/official-stockfish/Stockfish.git sf15
cd sf15/src   # needs nn-ad9b42354671.nnue present, even though we use Use NNUE=false
make -j build ARCH=x86-64-avx2
```

**Native Windows:** install MSYS2, open the *MINGW64* shell, run `pacman -S make mingw-w64-x86_64-gcc git`, then use the same commands. On an older CPU, use `ARCH=x86-64-sse41-popcnt`.

Check that the patch works: `echo -e "position startpos\nacts\nquit" | ./stockfish` should print one JSON line, and its `nnue_cp_stm` must match the `NNUE evaluation` from `eval`.

## Run

```bash
pip install chess numpy pandas scipy scikit-learn
python scripts/demo.py --modern sf17/src/stockfish --classical sf15/src/stockfish --pgn lichess_sample.pgn --data data
python scripts/analyse_position.py --data data --modern ... --classical ... --fen "<FEN>"
```

Outputs land in `data/out/*_packet.json` (evidence) and `*_llm.json` (messages ready for Gemini, Claude or another LLM).

## Demo results (1,192 self-play positions, CPU, 100 s)

| Concept | R² test | Controls only | Network adds | Status |
|---|---|---|---|---|
| space | 0.76 | 0.00 | +0.76 | probable |
| mobility | 0.77 | 0.51 | +0.26 | probable (counterfactual agreement 0.85) |
| king-zone pressure | 0.69 | 0.30 | +0.39 | probable |
| passed pawns | 0.55 | 0.09 | +0.45 | probable |
| SF15 king safety | 0.25 | 0.00 | +0.26 | weak (wide CI) |
| SF15 threats | −0.15 | | | rejected |

Self-play data is only a smoke test. Real conclusions need 100k+ positions from human games (Lichess/TWIC).

## Reproducibility rules

* Threads=1 and fixed node counts make searches deterministic.
* `engine_runs` stores the binary's SHA-256, the network and the options. Every row links to one run.
* `FEATURE_VERSION` is bumped whenever a feature definition changes.
* Splits are assigned per **game**. Never compare static and search evaluations as if they were the same thing.
