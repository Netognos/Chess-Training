#!/usr/bin/env bash
# Download the external data used by the research code into research/data/ (not committed).
#  - Lichess puzzle database mirror (CC0) from FeXd/puzzle-chess
#  - Syzygy 3-4 piece tablebases from the python-chess test data
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data && cd data
if [ ! -f puzzles.csv ]; then
  git clone -q --depth 1 https://github.com/FeXd/puzzle-chess fexd
  cp fexd/puzzles/offline/puzzles.csv puzzles.csv && rm -rf fexd
fi
if [ ! -d syzygy ]; then
  git clone -q --depth 1 --filter=blob:none --sparse https://github.com/niklasf/python-chess pc
  (cd pc && git sparse-checkout set data/syzygy/regular)
  mkdir -p syzygy && cp pc/data/syzygy/regular/*.rtb* syzygy/ && rm -rf pc
fi
echo "data ready: $(wc -l < puzzles.csv) puzzles, $(ls syzygy | wc -l) tablebase files"
