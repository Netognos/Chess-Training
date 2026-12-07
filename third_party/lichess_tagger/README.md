# Lichess puzzle tagger (third-party, AGPL-3.0)

`cook.py`, `model.py` and `util.py` are copied unchanged from
[ornicar/lichess-puzzler](https://github.com/ornicar/lichess-puzzler) `tagger/`,
commit `8e24b6d5e2b9618e41581a327926e4ac67c610a2`, licensed under the GNU Affero General
Public License v3 (see `LICENSE`). Copyright the lichess-puzzler contributors (Thibault Duplessis et al.).

Purpose here: **ground truth only**. The puzzle benchmark recomputes the Lichess theme tags of each
puzzle from its *known solution* with the same code Lichess uses, because the puzzle mirror we can
download has no themes. Our own solver never imports this code (enforced by
`research/tests/test_independence.py`), so the solver and the ground truth stay independent.

Load it through `research/cu/groundtruth.py`, which puts this folder on `sys.path`.
